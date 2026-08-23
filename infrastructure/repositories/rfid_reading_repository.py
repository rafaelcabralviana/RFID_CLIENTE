"""Repositório para armazenar leituras RFID no SQLite"""
import sqlite3
import os
from typing import Optional, List, Dict
from datetime import datetime, timezone
from domain.entities.rfid_tag import RFIDTag


class RFIDReadingRepository:
    """Repositório para armazenar e recuperar leituras RFID"""
    
    def __init__(self, db_path: str = 'rfid_config.db'):
        """Inicializa repositório
        
        Args:
            db_path: Caminho do arquivo SQLite
        """
        self._db_path = db_path
        self._ensure_table()
    
    def _get_connection(self):
        """Obtém conexão com SQLite"""
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def _ensure_table(self):
        """Garante que a tabela existe"""
        conn = self._get_connection()
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS rfid_readings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tag_uid TEXT NOT NULL,
                    sak TEXT,
                    picc_type TEXT,
                    antenna_id TEXT,
                    timestamp TEXT NOT NULL,
                    sent_at TEXT,
                    sent_success BOOLEAN DEFAULT 0,
                    error_message TEXT,
                    retry_count INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT (datetime('now', 'utc'))
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_sent_success 
                ON rfid_readings(sent_success)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_created_at 
                ON rfid_readings(created_at)
            """)
            self._migrate_columns(conn)
            conn.commit()
        finally:
            conn.close()

    def _migrate_columns(self, conn):
        """Adiciona colunas ausentes em bancos existentes"""
        cursor = conn.execute("PRAGMA table_info(rfid_readings)")
        columns = {row[1] for row in cursor.fetchall()}
        if 'antenna_port' not in columns:
            conn.execute("ALTER TABLE rfid_readings ADD COLUMN antenna_port INTEGER")
    
    def save_reading(self, tag: RFIDTag, timestamp: datetime, 
                     sent_success: bool, error_message: Optional[str] = None) -> int:
        """Salva leitura RFID no banco
        
        Args:
            tag: Tag RFID lida
            timestamp: Timestamp da leitura
            sent_success: True se enviado com sucesso, False caso contrário
            error_message: Mensagem de erro (se houver)
            
        Returns:
            ID da leitura salva
        """
        conn = self._get_connection()
        try:
            timestamp_iso = timestamp.isoformat().replace('+00:00', 'Z')
            sent_at_iso = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
            
            cursor = conn.execute("""
                INSERT INTO rfid_readings 
                (tag_uid, sak, picc_type, antenna_id, antenna_port, timestamp, sent_at, sent_success, error_message, retry_count)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
            """, (
                tag.uid,
                tag.sak,
                tag.picc_type,
                tag.antenna_id,
                tag.antenna_port,
                timestamp_iso,
                sent_at_iso,
                1 if sent_success else 0,
                error_message
            ))
            conn.commit()
            return cursor.lastrowid
        finally:
            conn.close()
    
    def update_sent_status(self, reading_id: int, sent_success: bool, 
                          error_message: Optional[str] = None):
        """Atualiza status de envio de uma leitura
        
        Args:
            reading_id: ID da leitura
            sent_success: True se enviado com sucesso
            error_message: Mensagem de erro (se houver)
        """
        conn = self._get_connection()
        try:
            sent_at_iso = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
            conn.execute("""
                UPDATE rfid_readings 
                SET sent_success = ?, 
                    error_message = ?, 
                    sent_at = ?,
                    retry_count = retry_count + 1
                WHERE id = ?
            """, (1 if sent_success else 0, error_message, sent_at_iso, reading_id))
            conn.commit()
        finally:
            conn.close()
    
    def get_pending_readings(self, max_retries: int = 5, limit: int = 100) -> List[Dict]:
        """Obtém leituras pendentes (não enviadas com sucesso)
        
        Args:
            max_retries: Máximo de tentativas antes de desistir
            limit: Limite de leituras a retornar
            
        Returns:
            Lista de leituras pendentes
        """
        conn = self._get_connection()
        try:
            cursor = conn.execute("""
                SELECT id, tag_uid, sak, picc_type, antenna_id, antenna_port, timestamp, 
                       error_message, retry_count
                FROM rfid_readings
                WHERE sent_success = 0 AND retry_count < ?
                ORDER BY created_at ASC
                LIMIT ?
            """, (max_retries, limit))
            
            rows = cursor.fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()
    
    def get_statistics(self) -> Dict:
        """Obtém estatísticas das leituras
        
        Returns:
            Dicionário com estatísticas
        """
        conn = self._get_connection()
        try:
            cursor = conn.execute("""
                SELECT 
                    COUNT(*) as total,
                    COALESCE(SUM(CASE WHEN sent_success = 1 THEN 1 ELSE 0 END), 0) as sent_success,
                    COALESCE(SUM(CASE WHEN sent_success = 0 THEN 1 ELSE 0 END), 0) as pending
                FROM rfid_readings
            """)
            row = cursor.fetchone()
            if row:
                return {
                    'total': row['total'] or 0,
                    'sent_success': row['sent_success'] or 0,
                    'pending': row['pending'] or 0
                }
            return {'total': 0, 'sent_success': 0, 'pending': 0}
        finally:
            conn.close()
