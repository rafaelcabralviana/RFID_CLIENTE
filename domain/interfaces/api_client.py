"""Interface para cliente de API"""
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any
from ..entities.rfid_tag import RFIDTag


class IAPIClient(ABC):
    """Interface para envio de dados à API"""
    
    @abstractmethod
    def send_tag(self, tag: RFIDTag) -> tuple[bool, Optional[str]]:
        """Envia uma etiqueta RFID para a API
        
        Args:
            tag: Etiqueta RFID a ser enviada
            
        Returns:
            Tupla (sucesso: bool, mensagem_erro: Optional[str])
        """
        pass
    
    @abstractmethod
    def register_device(self, payload: Dict[str, Any]) -> tuple[bool, Optional[str]]:
        """Registra/reconhece dispositivo leitor no servidor

        Args:
            payload: Dados do dispositivo (DeviceInfo.to_api_payload)

        Returns:
            Tupla (sucesso: bool, mensagem_erro: Optional[str])
        """
        pass

    @abstractmethod
    def send_heartbeat(
        self,
        antenna_id: str,
        serial_status: Optional[dict] = None,
    ) -> tuple[bool, Optional[str]]:
        """Envia heartbeat/status de conexão da antena para a API
        
        Args:
            antenna_id: ID da antena/dispositivo
            serial_status: Status opcional da porta serial (leitor_serial no payload)
            
        Returns:
            Tupla (sucesso: bool, mensagem_erro: Optional[str])
        """
        pass
