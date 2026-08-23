"""Interface para comunicação serial"""
from abc import ABC, abstractmethod
from typing import Optional, List


class ISerialPort(ABC):
    """Interface para comunicação serial"""
    
    @abstractmethod
    def readline(self) -> Optional[bytes]:
        """Lê uma linha do buffer serial"""
        pass
    
    @abstractmethod
    def available(self) -> bool:
        """Verifica se há dados disponíveis"""
        pass
    
    @abstractmethod
    def close(self):
        """Fecha a porta serial"""
        pass
    
    @abstractmethod
    def is_open(self) -> bool:
        """Verifica se a porta está aberta"""
        pass

    @abstractmethod
    def flush_input(self):
        """Descarta dados pendentes no buffer de entrada"""
        pass

    @abstractmethod
    def write(self, data: bytes) -> int:
        """Envia bytes para a porta serial"""
        pass

    def read_available_bytes(self) -> bytes:
        """Le todos os bytes disponiveis no buffer (opcional na interface)"""
        return b''
    
    @staticmethod
    @abstractmethod
    def list_ports() -> List[str]:
        """Lista portas seriais disponíveis"""
        pass
