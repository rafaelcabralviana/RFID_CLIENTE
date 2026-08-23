"""Repositório de configurações usando SQLite"""
import sqlite3
import os
from typing import Optional, Dict
from domain.interfaces.config_repository import IConfigRepository


class SQLiteConfigRepository(IConfigRepository):
    """Repositório SQLite para configurações"""
    
    def __init__(self, db_path: str = 'rfid_config.db'):
        """Inicializa repositório SQLite
        
        Args:
            db_path: Caminho do arquivo SQLite (pode ser absoluto ou relativo)
        """
        # Se não for caminho absoluto, cria na pasta do projeto
        if not os.path.isabs(db_path):
            db_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), db_path)
        
        self._db_path = db_path
        self._ensure_table()
    
    def _get_connection(self):
        """Obtém conexão SQLite"""
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row  # Permite acesso por nome de coluna
        return conn
    
    def _ensure_table(self):
        """Cria tabela se não existir"""
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS app_config (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    config_key TEXT UNIQUE NOT NULL,
                    config_value TEXT NOT NULL,
                    description TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Cria trigger para atualizar updated_at
            cursor.execute("""
                CREATE TRIGGER IF NOT EXISTS update_app_config_timestamp 
                AFTER UPDATE ON app_config
                FOR EACH ROW
                BEGIN
                    UPDATE app_config SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
                END
            """)
            
            conn.commit()
            cursor.close()
            conn.close()
        except Exception as e:
            raise ConnectionError(f"Falha ao criar tabela SQLite: {e}")
    
    def get_config(self, key: str) -> Optional[str]:
        """Obtém configuração por chave"""
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "SELECT config_value FROM app_config WHERE config_key = ?",
                (key,)
            )
            result = cursor.fetchone()
            cursor.close()
            conn.close()
            return result[0] if result else None
        except Exception as e:
            return None
    
    def set_config(self, key: str, value: str, description: Optional[str] = None) -> bool:
        """Salva configuração"""
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO app_config (config_key, config_value, description)
                VALUES (?, ?, ?)
                ON CONFLICT(config_key) DO UPDATE SET
                    config_value = excluded.config_value,
                    updated_at = CURRENT_TIMESTAMP
            """, (key, value, description))
            conn.commit()
            cursor.close()
            conn.close()
            return True
        except Exception as e:
            return False
    
    def get_all_configs(self) -> Dict[str, str]:
        """Obtém todas as configurações"""
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT config_key, config_value FROM app_config")
            results = cursor.fetchall()
            cursor.close()
            conn.close()
            return {row[0]: row[1] for row in results}
        except Exception as e:
            return {}
    
    def delete_config(self, key: str) -> bool:
        """Remove configuração"""
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM app_config WHERE config_key = ?", (key,))
            deleted = cursor.rowcount > 0
            conn.commit()
            cursor.close()
            conn.close()
            return deleted
        except Exception as e:
            return False
