"""Persistencia e sincronizacao da config do leitor (SQLite + servidor)."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from domain.entities.reader_config import ReaderConfig
from infrastructure.repositories.sqlite_config_repository import SQLiteConfigRepository

SQLITE_KEY = "reader_config"
SQLITE_VERSION_KEY = "reader_config_version"


def extract_reader_config_from_api(data: Optional[Dict[str, Any]]) -> Optional[ReaderConfig]:
    if not data or not isinstance(data, dict):
        return None

    candidates: list = []
    if isinstance(data.get("reader_config"), dict):
        candidates.append(data["reader_config"])
    dados = data.get("dados")
    if isinstance(dados, dict):
        if isinstance(dados.get("reader_config"), dict):
            candidates.append(dados["reader_config"])
        dispositivo = dados.get("dispositivo")
        if isinstance(dispositivo, dict) and isinstance(dispositivo.get("reader_config"), dict):
            candidates.append(dispositivo["reader_config"])

    for raw in candidates:
        if (
            raw.get("config_version")
            or raw.get("freq_region")
            or raw.get("active_antennas")
            or raw.get("output_power_dbm") is not None
        ):
            return ReaderConfig.from_dict(raw)
    return None


def _sanitize_active_antennas(ports: Any, antenna_ports: int) -> List[int]:
    if not isinstance(ports, list):
        return []
    max_p = max(1, int(antenna_ports))
    out: List[int] = []
    for item in ports:
        try:
            p = int(item)
        except (TypeError, ValueError):
            continue
        if 1 <= p <= max_p and p not in out:
            out.append(p)
    return out


class ReaderConfigStore:
    def __init__(self, repository: SQLiteConfigRepository):
        self._repo = repository
        self._config = self._load_initial()
        self._dirty = False

    @property
    def config(self) -> ReaderConfig:
        return self._config

    @property
    def version(self) -> str:
        return self._config.config_version

    def _load_initial(self) -> ReaderConfig:
        raw = self._repo.get_config(SQLITE_KEY)
        if raw:
            cfg = ReaderConfig.from_json(raw)
            cfg = self._normalize_dedupe_config(cfg, persist=False)
            cfg = self._normalize_power_config(cfg, persist=False)
            return self._normalize_antenna_config(cfg, persist=True)
        cfg = self._defaults_from_env()
        self._repo.set_config(SQLITE_KEY, cfg.to_json(), "Config operacional do leitor UHF (JSON)")
        return cfg

    def _normalize_dedupe_config(self, cfg: ReaderConfig, persist: bool = False) -> ReaderConfig:
        changed = False
        dedupe_env = os.getenv("RFID_READING_DEDUPE", "1").lower()
        if dedupe_env in ("0", "false", "no"):
            if cfg.reading_dedupe_enabled:
                cfg.reading_dedupe_enabled = False
                changed = True
        elif not cfg.reading_dedupe_enabled:
            cfg.reading_dedupe_enabled = True
            changed = True
        if cfg.presence_absent_seconds < 5.0:
            cfg.presence_absent_seconds = 20.0
            changed = True
        if cfg.presence_absent_miss_polls < 1:
            cfg.presence_absent_miss_polls = 8
            changed = True
        if changed and persist:
            self._repo.set_config(
                SQLITE_KEY,
                cfg.to_json(),
                "Config operacional do leitor UHF (JSON)",
            )
        return cfg

    def _normalize_power_config(self, cfg: ReaderConfig, persist: bool = False) -> ReaderConfig:
        changed = False
        try:
            power = int(cfg.output_power_dbm)
        except (TypeError, ValueError):
            power = 30
        clamped = max(20, min(power, 33))
        if cfg.output_power_dbm != clamped:
            cfg.output_power_dbm = clamped
            changed = True
        if changed and persist:
            self._repo.set_config(
                SQLITE_KEY,
                cfg.to_json(),
                "Config operacional do leitor UHF (JSON)",
            )
        return cfg

    def _normalize_antenna_config(self, cfg: ReaderConfig, persist: bool = False) -> ReaderConfig:
        """active_antennas (flags SMA) e a fonte; work_antenna e derivado."""
        changed = False
        if int(cfg.antenna_ports) < 1:
            cfg.antenna_ports = 16
            changed = True

        env_active = os.getenv("RFID_ACTIVE_ANTENNAS", "").strip()
        if env_active:
            parts = []
            for part in env_active.replace(";", ",").split(","):
                part = part.strip()
                if part.isdigit():
                    parts.append(int(part))
            clean = _sanitize_active_antennas(parts, cfg.antenna_ports)
            if clean and cfg.active_antennas != clean:
                cfg.active_antennas = clean
                changed = True
        else:
            clean = _sanitize_active_antennas(cfg.active_antennas, cfg.antenna_ports)
            if clean != cfg.active_antennas:
                cfg.active_antennas = clean
                changed = True

        env_work = os.getenv("RFID_WORK_ANTENNA", "").strip()
        if env_work.isdigit():
            work = int(env_work)
            if cfg.work_antenna != work:
                cfg.work_antenna = work
                changed = True
            sma = work + 1
            if not cfg.active_antennas or cfg.active_antennas != [sma]:
                cfg.active_antennas = [sma]
                changed = True
        elif cfg.active_antennas:
            prev_work = cfg.work_antenna
            cfg.sync_work_antenna_from_active()
            if cfg.work_antenna != prev_work:
                changed = True
        elif int(cfg.antenna_ports) >= 16 and int(cfg.work_antenna) == 0:
            cfg.work_antenna = 15
            cfg.active_antennas = [16]
            changed = True
        elif cfg.work_antenna >= 0:
            sma = int(cfg.work_antenna) + 1
            if not cfg.active_antennas:
                cfg.active_antennas = [sma]
                changed = True

        if changed:
            cfg.applied_status = "pending"
            cfg.applied_at = None
            if persist:
                self._repo.set_config(
                    SQLITE_KEY,
                    cfg.to_json(),
                    "Config operacional do leitor UHF (JSON)",
                )
        return cfg

    @staticmethod
    def _defaults_from_env() -> ReaderConfig:
        addr_raw = os.getenv("RFID_READER_ADDRESS", "").strip()
        reader_address = None
        if addr_raw:
            try:
                reader_address = (
                    int(addr_raw, 16) if addr_raw.lower().startswith("0x") else int(addr_raw)
                ) & 0xFF
            except ValueError:
                reader_address = None

        active_raw = os.getenv("RFID_ACTIVE_ANTENNAS", "").strip()
        active_antennas: list = []
        if active_raw:
            for part in active_raw.replace(";", ",").split(","):
                part = part.strip()
                if part.isdigit():
                    active_antennas.append(int(part))
        if not active_antennas:
            work = int(os.getenv("RFID_WORK_ANTENNA", "15"))
            active_antennas = [work + 1]

        cfg = ReaderConfig(
            config_version=os.getenv("RFID_CONFIG_VERSION", "local-default"),
            freq_region=os.getenv("RFID_FREQ_REGION", "FCC").upper(),
            rf_link_profile=int(os.getenv("RFID_RF_LINK_PROFILE", "1")),
            output_power_dbm=int(os.getenv("RFID_OUTPUT_POWER", "30")),
            antenna_ports=int(os.getenv("RFID_ANTENNA_PORTS", "16")),
            work_antenna=int(os.getenv("RFID_WORK_ANTENNA", "15")),
            auto_scan_antenna=os.getenv("RFID_AUTO_SCAN_ANTENNA", "0").lower() in ("1", "true", "yes"),
            active_antennas=active_antennas,
            inventory_mode=os.getenv("RFID_INVENTORY_MODE", "realtime"),
            inventory_interval=float(os.getenv("RFID_INVENTORY_INTERVAL", "0.15")),
            inventory_repeat=int(os.getenv("RFID_INVENTORY_REPEAT", "1")),
            reading_dedupe_enabled=os.getenv("RFID_READING_DEDUPE", "1").lower()
            in ("1", "true", "yes"),
            presence_absent_seconds=float(os.getenv("RFID_PRESENCE_ABSENT_SECONDS", "20")),
            presence_absent_miss_polls=int(os.getenv("RFID_PRESENCE_ABSENT_MISS_POLLS", "8")),
            reader_mode=os.getenv("RFID_READER_MODE", "auto"),
            reader_address=reader_address,
        )
        cfg.sync_work_antenna_from_active()
        return cfg

    def save_local(self, config: Optional[ReaderConfig] = None) -> None:
        cfg = config or self._config
        self._repo.set_config(SQLITE_KEY, cfg.to_json(), "Config operacional do leitor UHF (JSON)")
        self._repo.set_config(SQLITE_VERSION_KEY, cfg.config_version, "Versao da config do leitor")

    def _prepare_incoming(self, incoming: ReaderConfig) -> ReaderConfig:
        merged = ReaderConfig.from_dict(incoming.to_dict())
        merged = self._normalize_antenna_config(merged)
        merged = self._normalize_dedupe_config(merged, persist=False)
        merged = self._normalize_power_config(merged, persist=False)
        return merged

    def _server_config_differs(self, incoming: ReaderConfig) -> bool:
        current = self._config
        if str(incoming.config_version) != str(current.config_version):
            return True
        if incoming.operational_key() != current.operational_key():
            return True
        if bool(incoming.reading_dedupe_enabled) != bool(current.reading_dedupe_enabled):
            return True
        if float(incoming.presence_absent_seconds) != float(current.presence_absent_seconds):
            return True
        if int(incoming.presence_absent_miss_polls) != int(current.presence_absent_miss_polls):
            return True
        return False

    def apply_server_config(self, server_cfg: ReaderConfig, force: bool = False) -> Tuple[bool, str]:
        if not force and server_cfg.config_version == self._config.config_version:
            return False, "versao igual"
        prev = self._config.config_version
        merged = self._prepare_incoming(server_cfg)
        merged.applied_status = "pending"
        merged.applied_at = None
        merged.apply_errors = []
        self._config = merged
        self._dirty = True
        self.save_local()
        return True, f"{prev} -> {merged.config_version}"

    def merge_api_response(self, data: Optional[Dict[str, Any]]) -> Tuple[bool, str]:
        server_cfg = extract_reader_config_from_api(data)
        if server_cfg is None:
            return False, "sem reader_config na resposta"
        incoming = self._prepare_incoming(server_cfg)
        if not self._server_config_differs(incoming):
            fixed = self._normalize_antenna_config(self._config)
            fixed = self._normalize_dedupe_config(fixed, persist=False)
            fixed = self._normalize_power_config(fixed, persist=False)
            if fixed.to_dict() != self._config.to_dict():
                self._config = fixed
                self._dirty = True
                self.save_local()
                return True, "config normalizada localmente"
            return False, "versao igual"
        return self.apply_server_config(incoming, force=True)

    def mark_applied(self, status: str = "ok", errors: Optional[list] = None) -> None:
        self._config.applied_status = status
        self._config.applied_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        self._config.apply_errors = errors or []
        self._dirty = False
        self.save_local()

    def needs_reapply(self) -> bool:
        return self._config.applied_status != "ok" or self._dirty

    def default_json_seed(self) -> str:
        return self._defaults_from_env().to_json()


def sync_reader_config_from_server(api_client, store: ReaderConfigStore, device_id: str) -> None:
    """Busca reader_config do dispositivo no servidor (GET /config/?device_id=)."""
    if not device_id:
        print("[AVISO] Sync reader_config: device_id ausente")
        return
    ok, err, data = api_client.fetch_reader_config(device_id)
    if ok and data:
        changed, msg = store.merge_api_response(data)
        if changed:
            cfg = store.config
            print(
                f"[OK] Config do servidor (device {device_id[:8]}...): {msg} | "
                f"{cfg.summary_line()}"
            )
        else:
            print(f"[OK] Config do servidor ja atual (v{store.version})")
        return
    if err and "404" not in str(err):
        print(f"[AVISO] Sync reader_config: {err}")
