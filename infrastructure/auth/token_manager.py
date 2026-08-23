"""Gerenciador de tokens de autenticação"""
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional, Tuple
from infrastructure.repositories.sqlite_config_repository import SQLiteConfigRepository


class TokenManager:
    """Gerencia tokens de autenticação (bootstrap e sessão)"""
    
    def __init__(self, repository: SQLiteConfigRepository):
        """Inicializa gerenciador de tokens
        
        Args:
            repository: Repositório para armazenar tokens
        """
        self._repo = repository
        self._device_id = self._get_or_create_device_id()
    
    def _get_or_create_device_id(self) -> str:
        """Obtém ou cria ID único do dispositivo"""
        device_id = self._repo.get_config('device_id')
        
        if not device_id:
            # Gera UUID único para o dispositivo
            device_id = str(uuid.uuid4())
            self._repo.set_config('device_id', device_id, 'ID único do dispositivo')
        
        return device_id
    
    @property
    def device_id(self) -> str:
        """Retorna ID único do dispositivo"""
        return self._device_id
    
    def get_bootstrap_token(self) -> Optional[str]:
        """Obtém token inicial (bootstrap) do banco"""
        return self._repo.get_config('bootstrap_token')
    
    def set_bootstrap_token(self, token: str) -> bool:
        """Salva token inicial (bootstrap) no banco"""
        return self._repo.set_config('bootstrap_token', token, 'Token inicial para bootstrap')
    
    def get_session_token(self) -> Optional[str]:
        """Obtém token de sessão do banco
        
        Returns:
            Token de sessão se existir e não expirou, None caso contrário
        """
        token = self._repo.get_config('session_token')
        expires_str = self._repo.get_config('token_expires_at')
        
        if not token:
            return None
        
        # Se não tem data de expiração, assume que é válido (compatibilidade)
        if not expires_str:
            return token
        
        # Verifica se expirou
        try:
            expires_at = datetime.fromisoformat(expires_str.replace('Z', '+00:00'))
            now = datetime.now(timezone.utc)
            
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            
            if now < expires_at:
                return token
            else:
                # Token expirado
                self.clear_session_token()
                return None
        except Exception:
            # Em caso de erro ao parsear data, assume válido
            return token
    
    def set_session_token(self, token: str, expires_in_seconds: Optional[int] = None) -> bool:
        """Salva token de sessão no banco
        
        Args:
            token: Token de sessão recebido do servidor
            expires_in_seconds: Tempo de expiração em segundos (se None, não expira)
        """
        expires_at = None
        if expires_in_seconds:
            expires_at = (datetime.now(timezone.utc) + 
                         timedelta(seconds=expires_in_seconds))
            expires_at_str = expires_at.isoformat().replace('+00:00', 'Z')
        else:
            expires_at_str = None
        
        success = self._repo.set_config('session_token', token, 'Token de sessão único')
        if success and expires_at_str:
            self._repo.set_config('token_expires_at', expires_at_str, 'Data de expiração do token')
        
        return success
    
    def clear_session_token(self) -> bool:
        """Remove token de sessão (força novo bootstrap)"""
        deleted = self._repo.delete_config('session_token')
        self._repo.delete_config('token_expires_at')
        return deleted
    
    def needs_bootstrap(self) -> bool:
        """Verifica se precisa fazer bootstrap (não tem token de sessão válido)"""
        return self.get_session_token() is None
    
    def get_token_for_request(self) -> Tuple[Optional[str], bool]:
        """Obtém token para usar em requisições
        
        Returns:
            Tupla (token, is_bootstrap_token)
            - token: Token a usar (session_token ou bootstrap_token)
            - is_bootstrap_token: True se for bootstrap token, False se for session token
        """
        session_token = self.get_session_token()
        if session_token:
            return session_token, False
        
        # Se não tem session_token, usa bootstrap_token
        bootstrap_token = self.get_bootstrap_token()
        return bootstrap_token, True
