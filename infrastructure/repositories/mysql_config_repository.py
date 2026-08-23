"""Repositório de configurações usando MySQL"""
from typing import Optional, Dict
from domain.interfaces.config_repository import IConfigRepository


class MySQLConfigRepository(IConfigRepository):
    """Repositório MySQL para configurações"""
    
    def __init__(self, host: str = 'localhost', port: int = 3306,
                 database: str = 'rfid_config', user: str = 'root',
                 password: str = ''):
        """Inicializa repositório MySQL
        
        Args:
            host: Host do MySQL
            port: Porta do MySQL
            database: Nome do banco de dados
            user: Usuário do MySQL
            password: Senha do MySQL
        """
        try:
            import mysql.connector
            self._mysql = mysql.connector
        except ImportError:
            raise ImportError(
                "mysql-connector-python não instalado. Execute: "
                "pip install mysql-connector-python"
            )
        
        self._host = host
        self._port = port
        self._database = database
        self._user = user
        self._password = password
        self._connection = None
        self._ensure_table()
    
    def _get_connection(self):
        """Obtém conexão MySQL (com reutilização)"""
        if self._connection is None or not self._connection.is_connected():
            self._connection = self._mysql.connect(
                host=self._host,
                port=self._port,
                database=self._database,
                user=self._user,
                password=self._password,
                autocommit=False
            )
        return self._connection
    
    def _ensure_table(self):
        """Cria tabela se não existir"""
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS app_config (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    config_key VARCHAR(100) UNIQUE NOT NULL,
                    config_value TEXT NOT NULL,
                    description VARCHAR(255),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX idx_key (config_key)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            conn.commit()
            cursor.close()
        except Exception as e:
            # Se falhar, tenta reconectar na próxima operação
            if self._connection:
                try:
                    self._connection.close()
                except:
                    pass
            self._connection = None
            raise ConnectionError(f"Falha ao criar tabela MySQL: {e}")
    
    def get_config(self, key: str) -> Optional[str]:
        """Obtém configuração por chave"""
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "SELECT config_value FROM app_config WHERE config_key = %s",
                (key,)
            )
            result = cursor.fetchone()
            cursor.close()
            return result[0] if result else None
        except Exception as e:
            # Reconecta em caso de erro
            if self._connection:
                try:
                    self._connection.close()
                except:
                    pass
            self._connection = None
            return None
    
    def set_config(self, key: str, value: str, description: Optional[str] = None) -> bool:
        """Salva configuração"""
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO app_config (config_key, config_value, description)
                VALUES (%s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    config_value = VALUES(config_value),
                    updated_at = CURRENT_TIMESTAMP
            """, (key, value, description))
            conn.commit()
            cursor.close()
            return True
        except Exception as e:
            # Reconecta em caso de erro
            if self._connection:
                try:
                    self._connection.close()
                except:
                    pass
            self._connection = None
            return False
    
    def get_all_configs(self) -> Dict[str, str]:
        """Obtém todas as configurações"""
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT config_key, config_value FROM app_config")
            results = cursor.fetchall()
            cursor.close()
            return {key: value for key, value in results}
        except Exception as e:
            # Reconecta em caso de erro
            if self._connection:
                try:
                    self._connection.close()
                except:
                    pass
            self._connection = None
            return {}
    
    def delete_config(self, key: str) -> bool:
        """Remove configuração"""
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM app_config WHERE config_key = %s", (key,))
            conn.commit()
            deleted = cursor.rowcount > 0
            cursor.close()
            return deleted
        except Exception as e:
            # Reconecta em caso de erro
            if self._connection:
                try:
                    self._connection.close()
                except:
                    pass
            self._connection = None
            return False
    
    def close(self):
        """Fecha conexão"""
        if self._connection and self._connection.is_connected():
            self._connection.close()
            self._connection = None
