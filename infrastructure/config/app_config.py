"""Configurações da aplicação"""
import os
from typing import Optional
from dataclasses import dataclass

# SQLite sempre disponível (vem com Python)
from infrastructure.repositories.sqlite_config_repository import SQLiteConfigRepository


@dataclass(frozen=True)
class AppConfig:
    """Configurações imutáveis da aplicação"""
    api_endpoint: str
    api_token: str
    antenna_id: str
    serial_baudrate: int = 115200  # Padrao Invelion UHF (manual RS232)
    serial_timeout: float = 0.5  # Reduzido para resposta mais rápida
    buffer_timeout: float = 0.3  # Reduzido para processar mais rápido
    api_timeout: tuple = (5.0, 10.0)  # 5s conexão, 10s total (mais tolerante a latência)
    heartbeat_interval: int = 30  # Intervalo em segundos para envio de heartbeat
    antenna_ports: int = 16  # Total de portas de antena do leitor UHF
    @classmethod
    def from_env(cls) -> 'AppConfig':
        """Cria configuração a partir de variáveis de ambiente
        
        Nota: Dados sensíveis (token, endpoint) devem ser configurados via
        variáveis de ambiente ou SQLite. Não há valores padrão hardcoded por segurança.
        """
        # Valores obrigatórios - devem estar nas env vars
        api_endpoint = os.getenv('RFID_API_ENDPOINT')
        api_token = os.getenv('RFID_API_TOKEN')
        
        if not api_endpoint or not api_token:
            raise ValueError(
                "Configurações obrigatórias não encontradas. Configure:\n"
                "  - RFID_API_ENDPOINT\n"
                "  - RFID_API_TOKEN\n\n"
                "Ou use SQLite: execute scripts/init_db_sqlite.py"
            )
        
        # API timeout: pode ser configurado via env var (formato: "conexao,total" ou apenas número)
        api_timeout_str = os.getenv('RFID_API_TIMEOUT', '5.0,10.0')
        if ',' in api_timeout_str:
            parts = api_timeout_str.split(',')
            api_timeout = (float(parts[0].strip()), float(parts[1].strip()))
        else:
            timeout_val = float(api_timeout_str)
            api_timeout = (timeout_val, timeout_val * 2)
        
        return cls(
            api_endpoint=api_endpoint.strip(),
            api_token=api_token.strip(),
            antenna_id=os.getenv('RFID_ANTENA_ID', 'ANTENA_01'),
            serial_baudrate=int(os.getenv('RFID_SERIAL_BAUDRATE', '115200')),
            serial_timeout=float(os.getenv('RFID_SERIAL_TIMEOUT', '1.0')),
            buffer_timeout=float(os.getenv('RFID_BUFFER_TIMEOUT', '0.5')),
            api_timeout=api_timeout,
            heartbeat_interval=int(os.getenv('RFID_HEARTBEAT_INTERVAL', '30')),
            antenna_ports=int(os.getenv('RFID_ANTENNA_PORTS', '16')),
        )
    
    @classmethod
    def from_sqlite(cls, db_path: Optional[str] = None) -> 'AppConfig':
        """Cria configuração a partir do SQLite (banco de dados local)
        
        Args:
            db_path: Caminho do arquivo SQLite (padrão: rfid_config.db no diretório do projeto)
            
        Returns:
            AppConfig carregado do SQLite
        """
        repository = SQLiteConfigRepository(db_path=db_path or 'rfid_config.db')
        
        # Lê do SQLite primeiro (fonte primária)
        api_endpoint = repository.get_config('api_endpoint')
        api_token = repository.get_config('api_token')
        
        # Se não encontrou no SQLite, tenta env vars (mas sem valores hardcoded)
        if not api_endpoint:
            api_endpoint = os.getenv('RFID_API_ENDPOINT')
        if not api_token:
            api_token = os.getenv('RFID_API_TOKEN')
        
        # Validação: endpoint é obrigatório, mas token pode ser bootstrap_token (primeira vez)
        if not api_endpoint:
            raise ValueError(
                "Endpoint da API não encontrado no SQLite nem em variáveis de ambiente.\n"
                "Configure RFID_API_ENDPOINT ou execute scripts/init_db_sqlite.py"
            )
        
        # Se não tem token, tenta bootstrap_token (para primeira autenticação)
        if not api_token:
            api_token = repository.get_config('bootstrap_token')
            if not api_token:
                api_token = os.getenv('RFID_API_TOKEN')
        
        # Se ainda não tem token (nem bootstrap), é erro
        if not api_token:
            raise ValueError(
                "Token não encontrado (nem api_token, nem bootstrap_token).\n"
                "Configure RFID_API_TOKEN (bootstrap token) ou execute scripts/init_db_sqlite.py"
            )
        
        # Outras configurações com fallback
        antenna_id = (repository.get_config('antenna_id') or 
                     os.getenv('RFID_ANTENA_ID', 'ANTENA_01'))
        serial_baudrate = (repository.get_config('serial_baudrate') or
                          os.getenv('RFID_SERIAL_BAUDRATE', '115200'))
        serial_timeout = (repository.get_config('serial_timeout') or 
                         os.getenv('RFID_SERIAL_TIMEOUT', '1.0'))
        buffer_timeout = (repository.get_config('buffer_timeout') or 
                         os.getenv('RFID_BUFFER_TIMEOUT', '0.5'))
        heartbeat_interval = (repository.get_config('heartbeat_interval') or 
                             os.getenv('RFID_HEARTBEAT_INTERVAL', '30'))
        antenna_ports = (repository.get_config('antenna_ports') or
                        os.getenv('RFID_ANTENNA_PORTS', '16'))
        
        # API timeout: pode ser configurado via env var (formato: "conexao,total" ou apenas número)
        api_timeout_str = repository.get_config('api_timeout') or os.getenv('RFID_API_TIMEOUT', '5.0,10.0')
        if isinstance(api_timeout_str, str):
            if ',' in api_timeout_str:
                parts = api_timeout_str.split(',')
                api_timeout = (float(parts[0].strip()), float(parts[1].strip()))
            else:
                timeout_val = float(api_timeout_str)
                api_timeout = (timeout_val, timeout_val * 2)
        else:
            api_timeout = api_timeout_str if isinstance(api_timeout_str, tuple) else (5.0, 10.0)
        
        baud = int(serial_baudrate) if isinstance(serial_baudrate, str) else serial_baudrate
        stored_baud = repository.get_config('serial_baudrate')
        # Migracao: instalacoes antigas (9600) -> padrao Invelion RS232 115200
        if baud == 9600 and not os.getenv('RFID_SERIAL_BAUDRATE'):
            baud = 115200
            if stored_baud == '9600':
                repository.set_config(
                    'serial_baudrate',
                    '115200',
                    'Baudrate da comunicação serial (Invelion RS232)',
                )

        return cls(
            api_endpoint=api_endpoint.strip(),
            api_token=api_token.strip(),
            antenna_id=antenna_id,
            serial_baudrate=baud,
            serial_timeout=float(serial_timeout) if isinstance(serial_timeout, str) else serial_timeout,
            buffer_timeout=float(buffer_timeout) if isinstance(buffer_timeout, str) else buffer_timeout,
            api_timeout=api_timeout,
            heartbeat_interval=int(heartbeat_interval) if isinstance(heartbeat_interval, str) else heartbeat_interval,
            antenna_ports=int(antenna_ports) if isinstance(antenna_ports, str) else antenna_ports,
        )
    
    @classmethod
    def from_source(cls, use_sqlite: bool = True) -> 'AppConfig':
        """Cria configuração da melhor fonte disponível
        
        Args:
            use_sqlite: Se True, usa SQLite (padrão). Se False, usa env vars.
            
        Returns:
            AppConfig carregado da fonte disponível
            
        Raises:
            ValueError: Se configurações obrigatórias não forem encontradas
        """
        # Usa SQLite por padrão (mais simples)
        if use_sqlite:
            try:
                return cls.from_sqlite()
            except ValueError:
                # Se SQLite falhar, tenta env vars
                return cls.from_env()
        
        # Usa env vars
        return cls.from_env()