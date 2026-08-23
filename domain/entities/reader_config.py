"""Configuracao operacional do leitor UHF Invelion/E710 (espelha UHFDemo)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ReaderConfig:
    """Parametros RF/inventario configuraveis pelo servidor."""

    config_version: str = "local-default"
    freq_region: str = "FCC"
    rf_link_profile: int = 1
    output_power_dbm: int = 30
    antenna_ports: int = 16
    work_antenna: int = 15
    auto_scan_antenna: bool = True
    active_antennas: List[int] = field(default_factory=lambda: [16])
    inventory_mode: str = "realtime"
    inventory_interval: float = 0.15
    inventory_repeat: int = 1
    reading_dedupe_enabled: bool = True
    presence_absent_seconds: float = 20.0
    presence_absent_miss_polls: int = 8
    reader_mode: str = "auto"
    reader_address: Optional[int] = None
    applied_at: Optional[str] = None
    applied_status: str = "pending"
    apply_errors: List[str] = field(default_factory=list)

    def sync_work_antenna_from_active(self) -> None:
        """Deriva work_antenna do primeiro flag em active_antennas (SMA 1-based)."""
        if not self.active_antennas:
            return
        valid = []
        for item in self.active_antennas:
            try:
                port = int(item)
            except (TypeError, ValueError):
                continue
            if port >= 1:
                valid.append(port)
        if valid:
            self.work_antenna = valid[0] - 1

    def active_antennas_label(self) -> str:
        if self.active_antennas:
            ports = []
            for item in self.active_antennas:
                try:
                    ports.append(int(item))
                except (TypeError, ValueError):
                    continue
            if ports:
                return ",".join(f"SMA{p}" for p in ports)
        return f"SMA{self.work_antenna + 1}"

    def active_antenna_indices(self) -> List[int]:
        """Indices 0-based das portas SMA marcadas em active_antennas."""
        indices: List[int] = []
        max_ports = max(1, int(self.antenna_ports))
        for item in self.active_antennas:
            try:
                port = int(item)
            except (TypeError, ValueError):
                continue
            if 1 <= port <= max_ports:
                idx = port - 1
                if idx not in indices:
                    indices.append(idx)
        if indices:
            return indices
        return [max(0, int(self.work_antenna))]

    def is_multi_antenna_mode(self) -> bool:
        return len(self.active_antenna_indices()) > 1

    def uses_fast_switch_inventory(self) -> bool:
        mode = str(self.inventory_mode or "").strip().lower()
        if mode in ("multi", "fast_switch", "fast"):
            return True
        return self.is_multi_antenna_mode()

    def active_sma_ports(self) -> List[int]:
        ports: List[int] = []
        for item in self.active_antennas:
            try:
                p = int(item)
            except (TypeError, ValueError):
                continue
            if p >= 1:
                ports.append(p)
        if ports:
            return ports
        return [int(self.work_antenna) + 1]

    def operational_key(self) -> tuple:
        """Campos que exigem reconfigurar o leitor serial."""
        return (
            str(self.freq_region).upper(),
            int(self.rf_link_profile),
            int(self.output_power_dbm),
            int(self.antenna_ports),
            tuple(self.active_sma_ports()),
            bool(self.auto_scan_antenna),
            str(self.inventory_mode or "").lower(),
            float(self.inventory_interval),
            int(self.inventory_repeat),
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)

    @staticmethod
    def _coerce_field(key: str, value: Any) -> Any:
        int_fields = {
            "rf_link_profile",
            "output_power_dbm",
            "antenna_ports",
            "work_antenna",
            "inventory_repeat",
            "presence_absent_miss_polls",
            "reader_address",
        }
        float_fields = {"inventory_interval", "presence_absent_seconds"}
        bool_fields = {"auto_scan_antenna", "reading_dedupe_enabled"}
        if key in int_fields:
            return int(value)
        if key in float_fields:
            return float(value)
        if key in bool_fields:
            if isinstance(value, str):
                return value.strip().lower() in ("1", "true", "yes", "on")
            return bool(value)
        if key == "active_antennas" and isinstance(value, list):
            ports: List[int] = []
            for item in value:
                try:
                    port = int(item)
                except (TypeError, ValueError):
                    continue
                if port >= 1 and port not in ports:
                    ports.append(port)
            return ports
        if key == "freq_region":
            return str(value).strip().upper()
        if key == "inventory_mode":
            return str(value).strip().lower()
        return value

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "ReaderConfig":
        if not data:
            return cls()
        base = cls()
        fields = {f.name for f in base.__dataclass_fields__.values()}
        kwargs: Dict[str, Any] = {}
        for key, value in data.items():
            if key not in fields or value is None:
                continue
            try:
                kwargs[key] = cls._coerce_field(key, value)
            except (TypeError, ValueError):
                continue
        cfg = cls(**kwargs)
        cfg.sync_work_antenna_from_active()
        return cfg

    @classmethod
    def from_json(cls, raw: str) -> "ReaderConfig":
        if not raw or not raw.strip():
            return cls()
        try:
            return cls.from_dict(json.loads(raw))
        except (json.JSONDecodeError, TypeError):
            return cls()

    def summary_line(self) -> str:
        ant = self.active_antennas_label()
        return (
            f"regiao={self.freq_region} potencia={self.output_power_dbm}dBm "
            f"antenas={ant} modo={self.inventory_mode} intervalo={self.inventory_interval}s"
        )

    def to_api_applied(self) -> Dict[str, Any]:
        return {
            "config_version": self.config_version,
            "freq_region": self.freq_region,
            "rf_link_profile": self.rf_link_profile,
            "output_power_dbm": self.output_power_dbm,
            "antenna_ports": self.antenna_ports,
            "work_antenna": self.work_antenna,
            "work_antenna_sma": self.work_antenna + 1,
            "active_antennas": self.active_antennas,
            "active_antennas_sma": self.active_antennas,
            "auto_scan_antenna": self.auto_scan_antenna,
            "inventory_mode": self.inventory_mode,
            "inventory_interval": self.inventory_interval,
            "inventory_repeat": self.inventory_repeat,
            "reading_dedupe_enabled": self.reading_dedupe_enabled,
            "presence_absent_seconds": self.presence_absent_seconds,
            "presence_absent_miss_polls": self.presence_absent_miss_polls,
            "applied_at": self.applied_at,
            "applied_status": self.applied_status,
        }
