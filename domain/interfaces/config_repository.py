"""Interface para repositório de configurações"""
from abc import ABC, abstractmethod
from typing import Optional, Dict


class IConfigRepository(ABC):
    """Interface para persistência de configurações"""
    
    @abstractmethod
    def get_config(self, key: str) -> Optional[str]:
        """Obtém valor de configuração por chave
        
        Args:
            key: Chave da configuração
            
        Returns:
            Valor da configuração ou None se não existir
        """
        pass
    
    @abstractmethod
    def set_config(self, key: str, value: str, description: Optional[str] = None) -> bool:
        """Define valor de configuração
        
        Args:
            key: Chave da configuração
            value: Valor da configuração
            description: Descrição opcional da configuração
            
        Returns:
            True se salvou com sucesso, False caso contrário
        """
        pass
    
    @abstractmethod
    def get_all_configs(self) -> Dict[str, str]:
        """Obtém todas as configurações
        
        Returns:
            Dicionário com todas as configurações (chave -> valor)
        """
        pass
    
    @abstractmethod
    def delete_config(self, key: str) -> bool:
        """Remove configuração
        
        Args:
            key: Chave da configuração a ser removida
            
        Returns:
            True se removeu com sucesso, False caso contrário
        """
        pass
