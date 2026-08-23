"""Leitor RFID com suporte a texto (Arduino) e inventario Invelion UHF E710"""
import os
import time
from collections import deque
from typing import Deque, Optional, TYPE_CHECKING
from datetime import datetime, timezone
from contextlib import contextmanager

from domain.entities.rfid_reading import RFIDReading
from domain.entities.rfid_tag import RFIDTag
from domain.interfaces.rfid_reader import IRFIDReader
from domain.interfaces.serial_port import ISerialPort
from infrastructure.config.app_config import AppConfig
from infrastructure.serial.invelion_protocol import (
    RESPONSE_ANTENNA_MISSING,
    RESPONSE_NO_TAG,
    build_real_time_inventory,
    configure_e710_for_inventory,
    format_setup_step,
    inventory_response_to_tag,
    inventory_response_to_tag_auto,
    start_multi_antenna_inventory,
    status_label,
    switch_work_antenna,
    try_parse_response,
)
from infrastructure.serial.rfid_parser import RFIDParser

if TYPE_CHECKING:
    from infrastructure.serial.serial_activity_tracker import SerialActivityTracker
    from infrastructure.config.reader_config_store import ReaderConfigStore
    from domain.services.tag_presence_filter import TagPresenceFilter


class SerialRFIDReader(IRFIDReader):
    """Leitor RFID serial — modo texto ou inventario Invelion UHF (cmd 0x89)"""

    def __init__(
        self,
        serial_port: ISerialPort,
        config: AppConfig,
        parser: RFIDParser,
        activity_tracker: Optional["SerialActivityTracker"] = None,
        invelion_mode: bool = False,
        reader_address: int = 0x01,
        reader_config_store: Optional["ReaderConfigStore"] = None,
        presence_filter: Optional["TagPresenceFilter"] = None,
    ):
        self._serial = serial_port
        self._config = config
        self._parser = parser
        self._activity_tracker = activity_tracker
        self._seen_raw_patterns: set[str] = set()
        self._invelion_mode = invelion_mode
        self._reader_address = reader_address & 0xFF
        self._reader_config_store = reader_config_store
        self._presence_filter = presence_filter
        self._io_lock = getattr(serial_port, 'io_lock', None)
        self._applied_config_version: Optional[str] = None
        self._binary_buffer = b''
        self._pending_tags: Deque[RFIDTag] = deque()
        self._last_inventory_at = 0.0
        self._inventory_interval = 0.15
        self._inventory_repeat = 1
        self._work_antenna = 0
        self._inventory_ant_group = 0
        self._active_antenna_indices: list[int] = []
        self._rotation_idx = 0
        self._fast_switch_mode = False
        self._active_sma_ports: list[int] = []
        self._inventory_initialized = False
        self._tags_recognized = 0
        self._inventory_no_tag_count = 0
        self._last_inventory_status_log = 0.0
        self._last_antenna_warn = 0.0
        self._last_setup_attempt = 0.0
        self._debug = os.getenv('RFID_DEBUG_INVENTORY', '').lower() in ('1', 'true', 'yes')
        self._sync_runtime_from_config_store()
        self._sync_presence_filter_from_config()


    @contextmanager
    def _serial_locked(self):
        if self._io_lock:
            self._io_lock.acquire()
        try:
            yield
        finally:
            if self._io_lock:
                self._io_lock.release()

    def _sync_presence_filter_from_config(self) -> None:
        if not self._presence_filter or not self._reader_config_store:
            return
        cfg = self._reader_config_store.config
        self._presence_filter.configure(
            enabled=cfg.reading_dedupe_enabled,
            absent_seconds=cfg.presence_absent_seconds,
            absent_miss_polls=cfg.presence_absent_miss_polls,
        )

    def _sync_runtime_from_config_store(self) -> None:
        if self._reader_config_store:
            cfg = self._reader_config_store.config
            self._inventory_interval = float(cfg.inventory_interval)
            self._inventory_repeat = int(cfg.inventory_repeat)
            self._active_antenna_indices = cfg.active_antenna_indices()
            self._active_sma_ports = cfg.active_sma_ports()
            self._fast_switch_mode = False
            self._work_antenna = int(cfg.work_antenna)
            ports = int(cfg.antenna_ports)
            self._inventory_ant_group = (
                1 if ports > 8 and self._work_antenna >= 8 else 0
            )
            return
        self._inventory_interval = float(os.getenv('RFID_INVENTORY_INTERVAL', '0.15'))
        self._inventory_repeat = int(os.getenv('RFID_INVENTORY_REPEAT', '1'))
        env_work = os.getenv('RFID_WORK_ANTENNA', '').strip()
        self._work_antenna = int(env_work) if env_work.isdigit() else 15

    def reconfigure_if_needed(self) -> None:
        if not self._invelion_mode or not self._reader_config_store:
            return
        version = self._reader_config_store.version
        cfg = self._reader_config_store.config
        same_version = self._inventory_initialized and version == self._applied_config_version
        if same_version and not self._reader_config_store.needs_reapply():
            return
        prev_key = getattr(self, '_applied_operational_key', None)
        new_key = cfg.operational_key()
        if prev_key is not None and prev_key == new_key:
            self._applied_config_version = version
            if self._reader_config_store.config.applied_status != 'ok':
                self._reader_config_store.mark_applied('ok')
            return
        self._sync_runtime_from_config_store()
        self._sync_presence_filter_from_config()
        self._inventory_initialized = False
        self._fast_switch_mode = False

    @staticmethod
    def _setup_responded(setup_steps) -> bool:
        for _name, response in setup_steps:
            if response is not None:
                return True
        return False

    def read(self) -> Optional[RFIDReading]:
        if self._invelion_mode:
            return self._read_invelion()
        return self._read_text()

    def _read_text(self) -> Optional[RFIDReading]:
        if not self.available():
            return None

        line_bytes = self._serial.readline()
        if not line_bytes:
            return None

        self._track_bytes(len(line_bytes))

        try:
            line = line_bytes.decode('utf-8').strip()
        except UnicodeDecodeError:
            return None

        if not line:
            return None

        if self._activity_tracker:
            self._activity_tracker.record_line(line)

        if self._presence_filter:
            self._presence_filter.begin_poll()

        tag = self._parser.parse(line)
        if tag and tag.uid:
            if self._presence_filter and not self._presence_filter.observe(tag):
                return None
            self._track_tag()
            reading = RFIDReading(
                tag=tag,
                timestamp=datetime.now(timezone.utc),
                raw_data=line,
            )
            if self._presence_filter:
                self._presence_filter.end_poll()
            return reading

        if self._presence_filter:
            self._presence_filter.end_poll()

        pattern = line[:80]
        if pattern not in self._seen_raw_patterns:
            self._seen_raw_patterns.add(pattern)
            print(f"[DEBUG RAW] Linha nao parseada: {line[:120]}")

        return None

    def _read_invelion(self) -> Optional[RFIDReading]:
        self._sync_presence_filter_from_config()
        with self._serial_locked():
            self.reconfigure_if_needed()
            self._ensure_inventory_started()
            self._maybe_send_inventory()
            self._drain_serial_to_buffer(timeout=0.12)
            if self._presence_filter:
                self._presence_filter.begin_poll()
            self._extract_tags_from_buffer()
            if self._presence_filter:
                self._presence_filter.end_poll()

        if not self._pending_tags:
            return None

        tag = self._pending_tags.popleft()
        self._track_tag()
        return RFIDReading(
            tag=tag,
            timestamp=datetime.now(timezone.utc),
            raw_data=tag.extra_data.get('raw_hex'),
        )

    def _ensure_inventory_started(self) -> None:
        if self._inventory_initialized:
            return
        now = time.time()
        if now - self._last_setup_attempt < 5.0:
            return
        self._last_setup_attempt = now
        self._fast_switch_mode = False
        try:
            print("[*] Configurando leitor E710 (regiao, potencia, antena)...")
            rcfg = self._reader_config_store.config if self._reader_config_store else None
            setup_steps, detected_ant = configure_e710_for_inventory(
                self._serial,
                self._reader_address,
                rcfg,
            )
            self._work_antenna = detected_ant
            if rcfg:
                ports = int(rcfg.antenna_ports)
                self._inventory_ant_group = (
                    1 if ports > 8 and detected_ant >= 8 else 0
                )
            for step_name, response in setup_steps:
                print(format_setup_step(step_name, response))

            multi_steps = []
            if rcfg and rcfg.uses_fast_switch_inventory():
                interval_ms = max(0, int(float(rcfg.inventory_interval) * 1000)) & 0xFF
                multi_steps = start_multi_antenna_inventory(
                    self._serial,
                    self._reader_address,
                    rcfg.active_sma_ports(),
                    antenna_ports=int(rcfg.antenna_ports),
                    interval=interval_ms,
                    repeat=int(rcfg.inventory_repeat),
                    stay=1,
                )
                for step_name, response in multi_steps:
                    print(format_setup_step(step_name, response))
                if self._setup_responded(multi_steps):
                    self._fast_switch_mode = True
                    print(
                        f"[*] Modo Multi (0x8A) — antenas {rcfg.active_antennas_label()} "
                        f"(como UHFDemo)"
                    )

            if not self._setup_responded(setup_steps) and not self._setup_responded(multi_steps):
                print(
                    "[AVISO] Leitor sem resposta na configuracao — "
                    "feche UHFDemo, confira COM1/cabo, aguardando retry..."
                )
                return

            self._serial.flush_input()
            time.sleep(0.1)
            self._drain_serial_to_buffer(timeout=0.3)
            self._inventory_initialized = True

            if self._reader_config_store:
                cfg = self._reader_config_store.config
                self._active_antenna_indices = cfg.active_antenna_indices()
                self._active_sma_ports = cfg.active_sma_ports()
                self._applied_operational_key = cfg.operational_key()
                self._reader_config_store.mark_applied('ok')
                self._applied_config_version = cfg.config_version
                print(
                    f"[*] Inventario UHF — {cfg.summary_line()} "
                    f"(config v{cfg.config_version})"
                )
                if cfg.is_multi_antenna_mode() and not self._fast_switch_mode:
                    print(
                        f"[*] Modo multi-antena: rotacao entre "
                        f"{cfg.active_antennas_label()} "
                        f"(intervalo {self._inventory_interval}s por porta)"
                    )
            else:
                region = os.getenv('RFID_FREQ_REGION', 'FCC').upper()
                power = os.getenv('RFID_OUTPUT_POWER', '30')
                print(
                    f"[*] Inventario UHF iniciado — regiao {region}, {power} dBm, "
                    f"antena SMA {self._work_antenna + 1}, cmd 0x89 a cada "
                    f"{self._inventory_interval}s"
                )
        except Exception as exc:
            if self._reader_config_store:
                self._reader_config_store.mark_applied('error', [str(exc)])
            print(f"[AVISO] Falha ao configurar leitor para inventario: {exc}")

    def _maybe_send_inventory(self) -> None:
        if self._fast_switch_mode:
            return
        now = time.time()
        if now - self._last_inventory_at < self._inventory_interval:
            return
        try:
            if len(self._active_antenna_indices) > 1:
                self._work_antenna = self._active_antenna_indices[self._rotation_idx]
                self._rotation_idx = (
                    (self._rotation_idx + 1) % len(self._active_antenna_indices)
                )
                antenna_ports = 16
                if self._reader_config_store:
                    antenna_ports = int(self._reader_config_store.config.antenna_ports)
                sixteen = antenna_ports > 8
                switch_work_antenna(
                    self._serial,
                    self._reader_address,
                    self._work_antenna,
                    sixteen_port=sixteen,
                )
                self._inventory_ant_group = 1 if sixteen and self._work_antenna >= 8 else 0
            self._serial.write(
                build_real_time_inventory(self._reader_address, self._inventory_repeat)
            )
            self._last_inventory_at = now
        except Exception:
            pass

    def _drain_serial_to_buffer(self, timeout: float = 0.05) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            chunk = self._serial.read_available_bytes()
            if chunk:
                self._binary_buffer += chunk
                self._track_bytes(len(chunk))
                if self._debug:
                    print(f"[DEBUG INV] RX {len(chunk)} bytes: {chunk.hex()[:120]}")
                deadline = time.time() + timeout
            else:
                if timeout <= 0.05:
                    break
                time.sleep(0.005)

    def _extract_tags_from_buffer(self) -> None:
        while True:
            response, self._binary_buffer = try_parse_response(self._binary_buffer)
            if response is None:
                break

            inv_tag = (
                inventory_response_to_tag_auto(
                    response,
                    active_sma_ports=self._active_sma_ports,
                    antenna_ports=(
                        int(self._reader_config_store.config.antenna_ports)
                        if self._reader_config_store
                        else 16
                    ),
                )
                if self._fast_switch_mode
                else inventory_response_to_tag(
                    response,
                    ant_group=self._inventory_ant_group,
                )
            )
            if not inv_tag:
                if response.command == 0x89 and response.status == RESPONSE_ANTENNA_MISSING:
                    self._maybe_warn_antenna_missing()
                elif response.command == 0x89 and response.status == RESPONSE_NO_TAG:
                    self._inventory_no_tag_count += 1
                    self._maybe_log_inventory_status()
                elif self._activity_tracker:
                    self._activity_tracker.record_line(
                        describe_response_safe(response)
                    )
                elif self._debug and response.command == 0x89:
                    print(
                        f"[DEBUG INV] 0x89 status={status_label(response.status)} "
                        f"len={len(response.data)} data={response.data.hex()}"
                    )
                continue

            if self._activity_tracker:
                self._activity_tracker.record_line(describe_response_safe(response))

            rfid_tag = RFIDTag(
                uid=inv_tag.epc,
                epc=inv_tag.epc,
                rssi=inv_tag.rssi,
                antenna_port=inv_tag.antenna_port,
                picc_type='UHF EPC Gen2',
                extra_data={'raw_hex': inv_tag.raw_hex, 'reader': 'invelion_e710'},
            )
            if self._presence_filter and not self._presence_filter.observe(rfid_tag):
                continue
            self._pending_tags.append(rfid_tag)
            self._tags_recognized += 1
            if self._tags_recognized == 1:
                print(
                    f"[OK] Primeira tag UHF reconhecida — Antena SMA{inv_tag.antenna_port} | EPC {inv_tag.epc}"
                )

    def _track_bytes(self, nbytes: int) -> None:
        if self._activity_tracker:
            self._activity_tracker.record_bytes(nbytes)
            self._activity_tracker.set_port_open(self._serial.is_open())

    def _track_tag(self) -> None:
        if self._activity_tracker:
            self._activity_tracker.record_tag()

    def _maybe_warn_antenna_missing(self) -> None:
        """Suprimido: auto-scan corrige antena na configuracao inicial."""
        return

    def _maybe_log_inventory_status(self) -> None:
        now = time.time()
        if now - self._last_inventory_status_log < 30.0:
            return
        self._last_inventory_status_log = now
        print(
            f"[MONITOR INV] inventario ativo — respostas sem tag: "
            f"{self._inventory_no_tag_count} (status 0x36 = campo vazio, leitor OK)"
        )

    def available(self) -> bool:
        if self._invelion_mode:
            return bool(self._pending_tags) or self._serial.available()
        return self._serial.available()

    def is_connected(self) -> bool:
        return self._serial.is_open()

    def close(self) -> None:
        self._serial.close()


def describe_response_safe(response) -> str:
    from infrastructure.serial.invelion_protocol import describe_response
    return describe_response(response)[:200]
