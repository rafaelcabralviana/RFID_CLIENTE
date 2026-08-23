"""Repositórios de persistência"""
from .sqlite_config_repository import SQLiteConfigRepository
from .rfid_reading_repository import RFIDReadingRepository

__all__ = ['SQLiteConfigRepository', 'RFIDReadingRepository']
