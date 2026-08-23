"""Caso de uso: Ler etiquetas RFID"""
from typing import Optional
from domain.entities.rfid_reading import RFIDReading
from domain.interfaces.rfid_reader import IRFIDReader


class ReadRFIDUseCase:
    """Caso de uso para leitura de etiquetas RFID"""
    
    def __init__(self, rfid_reader: IRFIDReader):
        """Inicializa o caso de uso com um leitor RFID"""
        self._reader = rfid_reader
    
    def execute(self) -> Optional[RFIDReading]:
        """Executa a leitura de uma etiqueta RFID
        
        Returns:
            RFIDReading se uma leitura for detectada, None caso contrário
        """
        if not self._reader.is_connected():
            return None
        
        return self._reader.read()
