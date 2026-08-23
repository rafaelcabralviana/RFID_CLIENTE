"""Rastreador de atividade da porta serial para monitoramento remoto"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional
import threading


@dataclass
class SerialActivityTracker:
    """Acumula métricas de atividade serial para heartbeat e log local."""

    port_name: str
    baudrate: int
    port_open: bool = True
    bytes_received: int = 0
    lines_received: int = 0
    tags_parsed: int = 0
    last_activity_at: Optional[datetime] = None
    last_raw_line: Optional[str] = None
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def record_bytes(self, nbytes: int) -> None:
        with self._lock:
            self.bytes_received += nbytes
            self.last_activity_at = datetime.now(timezone.utc)

    def record_line(self, line: str) -> None:
        with self._lock:
            self.lines_received += 1
            self.last_raw_line = line[:200] if line else None
            self.last_activity_at = datetime.now(timezone.utc)

    def record_tag(self) -> None:
        with self._lock:
            self.tags_parsed += 1

    def set_port_open(self, port_open: bool) -> None:
        with self._lock:
            self.port_open = port_open

    def to_status_dict(self) -> dict:
        with self._lock:
            return {
                "port_name": self.port_name,
                "baudrate": self.baudrate,
                "port_open": self.port_open,
                "bytes_received": self.bytes_received,
                "lines_received": self.lines_received,
                "tags_parsed": self.tags_parsed,
                "last_activity_at": (
                    self.last_activity_at.isoformat().replace("+00:00", "Z")
                    if self.last_activity_at
                    else None
                ),
                "last_raw_line": self.last_raw_line,
            }

    def format_monitor_line(self) -> str:
        with self._lock:
            status = "aberta" if self.port_open else "fechada"
            if self.last_activity_at:
                last_at = self.last_activity_at.strftime("%Y-%m-%d %H:%M:%S")
            else:
                last_at = "nenhuma"
            raw_preview = (
                self.last_raw_line[:80] + "..."
                if self.last_raw_line and len(self.last_raw_line) > 80
                else (self.last_raw_line or "-")
            )
            return (
                f"[MONITOR] {self.port_name} @ {self.baudrate}bps | porta {status} | "
                f"bytes={self.bytes_received} linhas={self.lines_received} tags={self.tags_parsed} | "
                f"ultima atividade: {last_at} | ultima linha: {raw_preview}"
            )
