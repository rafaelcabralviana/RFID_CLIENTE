"""Caso de uso: Enviar etiqueta para API"""
from typing import Optional
from datetime import datetime, timezone
from domain.entities.rfid_tag import RFIDTag
from domain.interfaces.api_client import IAPIClient


class SendTagToAPIUseCase:
    """Caso de uso para envio de etiquetas RFID à API"""
    
    def __init__(self, api_client: IAPIClient, reading_repository=None):
        """Inicializa o caso de uso com um cliente de API
        
        Args:
            api_client: Cliente de API
            reading_repository: Repositório para salvar leituras (opcional)
        """
        self._api_client = api_client
        self._reading_repository = reading_repository
    
    def execute(self, tag: RFIDTag, timestamp: Optional[datetime] = None) -> tuple[bool, Optional[str]]:
        """Executa o envio da etiqueta para a API
        
        Args:
            tag: Etiqueta RFID a ser enviada
            timestamp: Timestamp da leitura (padrão: agora)
            
        Returns:
            Tupla (sucesso: bool, mensagem_erro: Optional[str])
        """
        if timestamp is None:
            timestamp = datetime.now(timezone.utc)
        
        # Tenta enviar para API
        success, error_msg = self._api_client.send_tag(tag)
        
        # Salva no banco se repositório disponível
        if self._reading_repository:
            try:
                self._reading_repository.save_reading(
                    tag=tag,
                    timestamp=timestamp,
                    sent_success=success,
                    error_message=error_msg
                )
            except Exception as e:
                # Não falha o envio se houver erro ao salvar no banco
                # Log silencioso - não interrompe o fluxo
                pass
        
        return success, error_msg
