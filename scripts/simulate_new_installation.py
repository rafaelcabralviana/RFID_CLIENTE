#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Script para simular instalação em um novo PC
Limpa dados específicos do dispositivo (device_id, session_token) mantendo configurações básicas

NOTA: Para resetar apenas autenticação (forçar novo bootstrap), use:
      python scripts/reset_authentication.py
"""
import sys
import os

# Adiciona diretório raiz ao path para importar módulos
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from infrastructure.repositories.sqlite_config_repository import SQLiteConfigRepository


def main():
    """Função principal"""
    print("=" * 60)
    print("SIMULACAO DE INSTALACAO EM NOVO PC")
    print("=" * 60)
    
    # Caminho do banco
    script_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    db_path = os.path.join(script_dir, 'rfid_config.db')
    
    if not os.path.exists(db_path):
        print(f"\n[AVISO] Banco SQLite não encontrado: {db_path}")
        print("[*] Execute scripts/init_db_sqlite.py primeiro para criar o banco")
        sys.exit(1)
    
    print(f"\n[*] Abrindo banco: {db_path}")
    
    try:
        repo = SQLiteConfigRepository(db_path=db_path)
        
        # Mostra dados atuais
        print("\n[*] Dados atuais no banco:")
        all_configs = repo.get_all_configs()
        for key in sorted(all_configs.keys()):
            value = all_configs[key]
            # Mascara tokens por segurança
            if 'token' in key.lower():
                value_preview = '*' * min(len(value), 20) + '...' if len(value) > 20 else '*' * len(value)
            else:
                value_preview = value[:50] + "..." if len(value) > 50 else value
            print(f"    - {key}: {value_preview}")
        
        # Dados a serem removidos (específicos do dispositivo)
        device_specific_keys = [
            'device_id',      # ID único do dispositivo
            'session_token',  # Token de sessão
            'token_expires_at'  # Data de expiração do token
        ]
        
        print("\n[*] Removendo dados específicos do dispositivo...")
        removed = []
        for key in device_specific_keys:
            if repo.delete_config(key):
                removed.append(key)
                print(f"    [OK] Removido: {key}")
        
        if not removed:
            print("    [*] Nenhum dado específico encontrado (já está limpo)")
        
        # Mantém configurações essenciais
        essential_configs = ['api_endpoint', 'api_token', 'antenna_id', 
                           'serial_baudrate', 'serial_timeout', 
                           'buffer_timeout', 'heartbeat_interval']
        
        print("\n[*] Configurações mantidas:")
        kept_configs = repo.get_all_configs()
        for key in essential_configs:
            if key in kept_configs:
                value = kept_configs[key]
                if 'token' in key.lower():
                    value_preview = '*' * min(len(value), 15) + '...'
                else:
                    value_preview = value[:40] + "..." if len(value) > 40 else value
                print(f"    - {key}: {value_preview}")
        
        print("\n" + "=" * 60)
        print("[OK] Simulação de novo PC concluída!")
        print("=" * 60)
        print("\nPróxima execução:")
        print("  1. Gerará novo device_id automaticamente")
        print("  2. Tentará fazer bootstrap (se endpoint disponível)")
        print("  3. Receberá novo session_token único")
        
        print("\n[*] Execute python main.py para testar a 'nova instalação'")
        
    except Exception as e:
        print(f"\n[ERRO] Falha ao simular nova instalação: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
