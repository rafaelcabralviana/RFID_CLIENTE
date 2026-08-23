"""Validador de integridade de arquivos"""
import hashlib
import os
from pathlib import Path
from typing import Dict, List


class IntegrityChecker:
    """Verifica integridade dos arquivos Python principais"""
    
    # Arquivos/pastas críticos para validar integridade
    CRITICAL_FILES = [
        'main.py',
        'infrastructure/config/app_config.py',
        'infrastructure/api/http_api_client.py',
        'infrastructure/repositories/sqlite_config_repository.py',
    ]
    
    CRITICAL_DIRS = [
        'infrastructure',
        'domain',
        'application',
    ]
    
    def __init__(self, project_root: str = None):
        """Inicializa validador de integridade
        
        Args:
            project_root: Caminho raiz do projeto (se None, detecta automaticamente)
        """
        if project_root is None:
            # Detecta raiz do projeto (pasta onde está main.py)
            project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        
        self._project_root = Path(project_root)
    
    def calculate_file_hash(self, file_path: Path) -> str:
        """Calcula hash SHA-256 de um arquivo"""
        sha256 = hashlib.sha256()
        try:
            with open(file_path, 'rb') as f:
                for chunk in iter(lambda: f.read(4096), b''):
                    sha256.update(chunk)
            return sha256.hexdigest()
        except Exception:
            return ''
    
    def get_critical_files(self) -> List[Path]:
        """Retorna lista de arquivos críticos para validação"""
        files = []
        
        # Adiciona arquivos individuais
        for file_rel in self.CRITICAL_FILES:
            file_path = self._project_root / file_rel
            if file_path.exists():
                files.append(file_path)
        
        # Adiciona arquivos das pastas críticas
        for dir_rel in self.CRITICAL_DIRS:
            dir_path = self._project_root / dir_rel
            if dir_path.exists() and dir_path.is_dir():
                for py_file in dir_path.rglob('*.py'):
                    # Ignora __pycache__
                    if '__pycache__' not in str(py_file):
                        files.append(py_file)
        
        return sorted(files)
    
    def calculate_integrity_hash(self) -> str:
        """Calcula hash combinado de todos os arquivos críticos
        
        Returns:
            Hash SHA-256 combinado dos arquivos críticos
        """
        files = self.get_critical_files()
        
        if not files:
            return ''
        
        # Calcula hash de cada arquivo e combina
        combined = hashlib.sha256()
        
        for file_path in files:
            file_hash = self.calculate_file_hash(file_path)
            if file_hash:
                # Inclui nome do arquivo no hash para detectar renomeações
                relative_path = str(file_path.relative_to(self._project_root))
                combined.update(f"{relative_path}:{file_hash}\n".encode())
        
        return combined.hexdigest()
    
    def get_file_hashes(self) -> Dict[str, str]:
        """Retorna dicionário com hash de cada arquivo crítico
        
        Returns:
            Dicionário {arquivo_relativo: hash_sha256}
        """
        files = self.get_critical_files()
        hashes = {}
        
        for file_path in files:
            relative_path = str(file_path.relative_to(self._project_root))
            file_hash = self.calculate_file_hash(file_path)
            if file_hash:
                hashes[relative_path] = file_hash
        
        return hashes
