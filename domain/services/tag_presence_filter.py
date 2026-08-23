"""Filtro de presenca: uma emissao por aproximacao, sem repetir enquanto a tag permanece."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Dict, Optional, Set

from domain.entities.rfid_tag import RFIDTag


@dataclass
class _PresenceEntry:
    last_seen: float
    present: bool
    miss_polls: int = 0


class TagPresenceFilter:
    """Suprime leituras repetidas da mesma etiqueta enquanto ela permanece no campo.

    Pensado para pilhas de varias etiquetas na mesma antena: a mesma EPC pode
    demorar varios ciclos de inventario para voltar a responder (colisao RF),
    sem ter sido fisicamente removida.

    - Entrada (ausente -> presente): emite uma vez (log + API).
    - Permanencia: suprime duplicatas; inventario continua normalmente.
    - Saida: silenciosa; so apos ausencia prolongada (timeout + polls sem leitura).
    """

    def __init__(
        self,
        enabled: bool = True,
        absent_seconds: float = 20.0,
        absent_miss_polls: int = 8,
    ):
        self._enabled = enabled
        self._absent_seconds = max(1.0, float(absent_seconds))
        self._absent_miss_polls = max(1, int(absent_miss_polls))
        self._entries: Dict[str, _PresenceEntry] = {}
        self._poll_seen: Set[str] = set()

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def absent_seconds(self) -> float:
        return self._absent_seconds

    def configure(
        self,
        enabled: Optional[bool] = None,
        absent_seconds: Optional[float] = None,
        absent_miss_polls: Optional[int] = None,
    ) -> None:
        if enabled is not None:
            self._enabled = bool(enabled)
        if absent_seconds is not None:
            self._absent_seconds = max(1.0, float(absent_seconds))
        if absent_miss_polls is not None:
            self._absent_miss_polls = max(1, int(absent_miss_polls))

    @staticmethod
    def _key(tag: RFIDTag) -> str:
        return (tag.epc or tag.uid or "").strip().upper()

    def begin_poll(self) -> None:
        self._poll_seen = set()

    def end_poll(self) -> None:
        if not self._enabled or not self._entries:
            return

        now = time.monotonic()
        for key, entry in self._entries.items():
            if not entry.present:
                continue

            if key in self._poll_seen:
                entry.miss_polls = 0
                continue

            entry.miss_polls += 1
            elapsed = now - entry.last_seen
            if (
                elapsed >= self._absent_seconds
                and entry.miss_polls >= self._absent_miss_polls
            ):
                entry.present = False
                entry.miss_polls = 0

    def observe(self, tag: RFIDTag) -> bool:
        if not self._enabled:
            return True

        key = self._key(tag)
        if not key:
            return True

        self._poll_seen.add(key)
        now = time.monotonic()
        entry = self._entries.get(key)

        if entry is None or not entry.present:
            self._entries[key] = _PresenceEntry(last_seen=now, present=True, miss_polls=0)
            return True

        entry.last_seen = now
        entry.miss_polls = 0
        return False

    def reset(self) -> None:
        self._entries.clear()
        self._poll_seen = set()
