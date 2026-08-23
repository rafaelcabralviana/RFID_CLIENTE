"""Interface para leitores RFID"""
from abc import ABC, abstractmethod
from typing import Optional
from ..entities.rfid_reading import RFIDReading


class IRFIDReader(ABC):
    """Interface para leitura de etiquetas RFID"""
    
    @abstractmethod
    def read(self) -> Optional[RFIDReading]:
        """Lê uma etiqueta RFID do dispositivo
        
        Returns:
            RFIDReading se uma leitura for detectada, None caso contrário
        """
        pass
    
    @abstractmethod
    def is_connected(self) -> bool:
        """Verifica se o dispositivo está conectado"""
        pass
    
    @abstractmethod
    def close(self):
        """Fecha a conexão com o dispositivo"""
        pass
