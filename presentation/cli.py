"""Interface de linha de comando"""
import time
import threading
from datetime import datetime, timezone
from queue import Queue, Empty
from typing import Optional, Callable, Tuple, Union

from domain.entities.rfid_reading import RFIDReading
from domain.entities.rfid_tag import RFIDTag
from domain.entities.device_info import DeviceInfo
from application.use_cases.read_rfid_use_case import ReadRFIDUseCase
from application.use_cases.send_tag_api_use_case import SendTagToAPIUseCase
from infrastructure.config.app_config import AppConfig
from infrastructure.api.http_api_client import HTTPAPIClient
from infrastructure.serial.serial_activity_tracker import SerialActivityTracker


TagQueueItem = Union[RFIDTag, Tuple[RFIDTag, datetime]]


class CLI:
    """Interface de linha de comando para aplicacao RFID"""

    def __init__(
        self,
        read_use_case: ReadRFIDUseCase,
        send_use_case: SendTagToAPIUseCase,
        config: AppConfig,
        api_client: Optional[HTTPAPIClient] = None,
        bootstrap_retry_func: Optional[Callable[[], bool]] = None,
        device_info: Optional[DeviceInfo] = None,
        activity_tracker: Optional[SerialActivityTracker] = None,
        reader_config_store=None,
        telemetry_collector=None,
    ):
        self._read_use_case = read_use_case
        self._send_use_case = send_use_case
        self._config = config
        self._api_client = api_client
        self._bootstrap_retry_func = bootstrap_retry_func
        self._device_info = device_info
        self._activity_tracker = activity_tracker
        self._reader_config_store = reader_config_store
        self._telemetry_collector = telemetry_collector
        self._running = False
        self._send_queue: Queue = Queue()
        self._sender_thread: Optional[threading.Thread] = None
        self._heartbeat_thread: Optional[threading.Thread] = None
        self._retry_thread: Optional[threading.Thread] = None
        self._bootstrap_lock = threading.Lock()
        self._bootstrap_attempted = False
        self._last_bootstrap_attempt = 0.0

    def run(self) -> None:
        self._print_header()
        self._print_config()
        self._running = True

        self._sender_thread = threading.Thread(target=self._sender_worker, daemon=True)
        self._sender_thread.start()

        if self._api_client:
            self._heartbeat_thread = threading.Thread(
                target=self._heartbeat_worker, daemon=True
            )
            self._heartbeat_thread.start()

        repo = getattr(self._send_use_case, '_reading_repository', None)
        if repo:
            self._retry_thread = threading.Thread(target=self._retry_worker, daemon=True)
            self._retry_thread.start()

        try:
            while self._running:
                reading = self._read_use_case.execute()
                if reading:
                    self._display_reading(reading)
                    self._handle_reading(reading.tag, reading.timestamp)
                time.sleep(0.01)
        except KeyboardInterrupt:
            self._handle_interrupt()
        finally:
            self._running = False
            if self._sender_thread:
                self._send_queue.put(None)
                self._sender_thread.join(timeout=1.0)

    def _print_header(self) -> None:
        device_name = (
            self._device_info.get_display_name()
            if self._device_info
            else "Leitor RFID"
        )
        print("\n" + "=" * 60)
        print(f"LEITOR RFID - {device_name}")
        print("=" * 60)

    def _print_config(self) -> None:
        if self._device_info:
            self._device_info.print_dynamic_info()
        print("\n[*] CONFIGURACOES DA API:")
        print(f"    Endpoint: {self._config.api_endpoint}")
        token_display = '*' * min(len(self._config.api_token), 20) + '...'
        print(f"    Token: {token_display}")
        print(f"    Antena: {self._config.antenna_id}")
        if self._reader_config_store:
            cfg = self._reader_config_store.config
            print(f"    Antenas ativas: {cfg.active_antennas_label()}")
            print(
                f"    RF: {cfg.freq_region} | potencia={cfg.output_power_dbm}dBm "
                f"| perfil={cfg.rf_link_profile} | v{cfg.config_version}"
            )
            if cfg.reading_dedupe_enabled:
                print(
                    f"    Leitura unica: ATIVO "
                    f"(1x por EPC; repete apos {cfg.presence_absent_seconds}s ausente)"
                )
            else:
                print("    Leitura unica: DESATIVADO (todas as leituras geram log)")
        print("=" * 60)
        print("\nAGUARDANDO LEITURA DE ETIQUETAS UHF...")
        print("Pressione Ctrl+C para sair")
        print("=" * 60 + "\n")

    def _format_antenna(self, tag: RFIDTag) -> str:
        if tag.antenna_port is not None:
            return f"SMA{tag.antenna_port}"
        if self._reader_config_store:
            sma = self._reader_config_store.config.work_antenna + 1
            return f"SMA{sma}"
        return "?"

    def _display_reading(self, reading: RFIDReading) -> None:
        timestamp = reading.timestamp.strftime("%Y-%m-%d %H:%M:%S")
        tag = reading.tag
        epc = tag.epc or tag.uid
        antena = self._format_antenna(tag)
        parts = [f"Antena {antena}", f"EPC {epc}"]
        if tag.rssi is not None:
            parts.append(f"RSSI {tag.rssi} dBm")
        print(f"[{timestamp}] TAG | {' | '.join(parts)}")

    def _handle_reading(
        self,
        tag: RFIDTag,
        reading_timestamp: Optional[datetime] = None,
    ) -> None:
        if reading_timestamp is None:
            reading_timestamp = datetime.now(timezone.utc)
        self._send_immediately((tag, reading_timestamp))

    def _send_immediately(self, tag_data: TagQueueItem) -> None:
        self._send_queue.put_nowait(tag_data)

    def _sender_worker(self) -> None:
        while self._running:
            try:
                tag_data = self._send_queue.get(timeout=0.1)
            except Empty:
                continue

            if tag_data is None:
                break

            if isinstance(tag_data, tuple):
                tag, reading_timestamp = tag_data
            else:
                tag, reading_timestamp = tag_data, datetime.now(timezone.utc)

            success, error_msg = self._send_use_case.execute(tag, reading_timestamp)
            timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

            if success:
                antena = self._format_antenna(tag)
                epc = tag.epc or tag.uid
                print(f"[{timestamp}] [OK] Antena {antena} | EPC {epc} enviada para API")
            else:
                antena = self._format_antenna(tag)
                epc = tag.epc or tag.uid
                print(f"[{timestamp}] [ERRO] Antena {antena} | EPC {epc} — {error_msg}")
                if error_msg and '401' in error_msg:
                    self._try_bootstrap_retry()

    def _try_bootstrap_retry(self) -> None:
        if not self._bootstrap_retry_func:
            return
        with self._bootstrap_lock:
            now = time.time()
            if self._bootstrap_attempted and (now - self._last_bootstrap_attempt) < 60:
                return
            self._bootstrap_attempted = True
            self._last_bootstrap_attempt = now
        print("[*] Token expirado — tentando bootstrap novamente...")
        try:
            self._bootstrap_retry_func()
        except Exception as exc:
            print(f"[ERRO] Bootstrap retry falhou: {exc}")

    def _retry_worker(self) -> None:
        repo = getattr(self._send_use_case, '_reading_repository', None)
        if not repo:
            return

        while self._running:
            try:
                time.sleep(30)
                if not self._running:
                    break
                pending = repo.get_pending_readings(max_retries=5, limit=20)
                for reading_data in pending:
                    tag = RFIDTag(
                        uid=reading_data['tag_uid'],
                        sak=reading_data.get('sak'),
                        picc_type=reading_data.get('picc_type'),
                        antenna_id=reading_data.get('antenna_id'),
                        antenna_port=reading_data.get('antenna_port'),
                    )
                    ts_raw = reading_data.get('timestamp')
                    try:
                        ts = datetime.fromisoformat(
                            ts_raw.replace('Z', '+00:00')
                        ) if ts_raw else datetime.now(timezone.utc)
                    except ValueError:
                        ts = datetime.now(timezone.utc)

                    success, error_msg = self._send_use_case.execute(tag, ts)
                    if success:
                        repo.update_sent_status(reading_data['id'], True, None)
                    else:
                        repo.update_sent_status(reading_data['id'], False, error_msg)
            except Exception:
                continue

    def _heartbeat_telemetry_kwargs(self) -> dict:
        if self._telemetry_collector:
            return self._telemetry_collector.build_heartbeat_fields()
        kwargs = {}
        if self._device_info:
            kwargs["serial_port"] = self._device_info.serial_port
            kwargs["baudrate"] = self._device_info.baudrate
        return kwargs

    def _reader_config_applied_payload(self) -> Optional[dict]:
        if not self._reader_config_store:
            return None
        return self._reader_config_store.config.to_api_applied()

    def _apply_server_config_response(self, response_data: Optional[dict]) -> None:
        if not response_data or not self._reader_config_store:
            return
        changed, msg = self._reader_config_store.merge_api_response(response_data)
        if changed:
            ts = time.strftime("%Y-%m-%d %H:%M:%S")
            cfg = self._reader_config_store.config
            print(f"[{ts}] [OK] Nova config do servidor: {msg} | {cfg.summary_line()}")

    def _send_heartbeat_once(self) -> None:
        if not self._api_client:
            return
        telemetry = self._heartbeat_telemetry_kwargs()
        leitor_serial = telemetry.get("leitor_serial") or {}
        success, error_msg, response_data = self._api_client.send_heartbeat(
            self._config.antenna_id,
            serial_port=telemetry.get("serial_port"),
            baudrate=telemetry.get("baudrate"),
            leitor_serial=leitor_serial or None,
            reader_config_applied=self._reader_config_applied_payload(),
        )
        self._apply_server_config_response(response_data)
        if not success and error_msg:
            ts = time.strftime("%Y-%m-%d %H:%M:%S")
            if "401" in error_msg:
                self._try_bootstrap_retry()
            else:
                print(f"[{ts}] [AVISO] Heartbeat falhou: {error_msg}")

    def _heartbeat_worker(self) -> None:
        try:
            self._send_heartbeat_once()
        except Exception:
            pass

        while self._running:
            try:
                time.sleep(self._config.heartbeat_interval)
                if not self._running:
                    break
                self._send_heartbeat_once()
            except Exception:
                continue
    def _handle_interrupt(self) -> None:
        print("\n[*] Encerrando aplicacao...")
