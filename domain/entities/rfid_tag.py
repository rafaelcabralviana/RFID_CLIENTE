"""Entidade RFIDTag - Representa uma etiqueta RFID"""
from dataclasses import dataclass, field
from typing import Optional, Dict, Any


@dataclass(frozen=True)
class RFIDTag:
    """Entidade imutável que representa uma etiqueta RFID"""
    uid: str
    sak: Optional[str] = None
    picc_type: Optional[str] = None
    antenna_id: Optional[str] = None
    epc: Optional[str] = None
    rssi: Optional[int] = None
    antenna_port: Optional[int] = None
    read_count: Optional[int] = None
    extra_data: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        """Validação básica"""
        if not self.uid or not self.uid.strip():
            raise ValueError("UID não pode ser vazio")
        
        # Normaliza UID removendo espaços e convertendo para maiúsculo
        object.__setattr__(self, 'uid', self.uid.strip().upper())
        if self.epc:
            object.__setattr__(self, 'epc', self.epc.strip().upper())

    def to_api_details(self, raw_data: Optional[str] = None) -> dict:
        """Retorna campos detalhados para envio ao servidor"""
        details = {}
        if self.sak:
            details["sak"] = self.sak
        if self.picc_type:
            details["picc_type"] = self.picc_type
        if self.epc:
            details["epc"] = self.epc
        if self.rssi is not None:
            details["rssi"] = self.rssi
        if self.antenna_port is not None:
            details["antenna_port"] = self.antenna_port
        if self.read_count is not None:
            details["read_count"] = self.read_count
        if raw_data:
            details["dados_brutos"] = raw_data
        if self.extra_data:
            details["extra"] = self.extra_data
        return details
