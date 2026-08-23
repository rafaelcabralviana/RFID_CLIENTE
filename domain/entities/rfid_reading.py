"""Entidade RFIDReading - Representa uma leitura RFID completa"""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from .rfid_tag import RFIDTag


@dataclass(frozen=True)
class RFIDReading:
    """Entidade imutável que representa uma leitura RFID com timestamp"""
    tag: RFIDTag
    timestamp: datetime
    raw_data: Optional[str] = None
    
    def __post_init__(self):
        """Validação"""
        if not isinstance(self.tag, RFIDTag):
            raise ValueError("tag deve ser uma instância de RFIDTag")
