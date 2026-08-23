#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Script para inicializar banco de dados SQLite automaticamente
Cria o arquivo rfid_config.db e insere as configurações padrão
"""
import sys
import os

# Adiciona diretório raiz ao path para importar módulos
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from infrastructure.repositories.sqlite_config_repository import SQLiteConfigRepository
from infrastructure.config.reader_config_store import ReaderConfigStore


def main():
    """Função principal"""
    print("=" * 60)
    print("INICIALIZAÇÃO DO BANCO DE DADOS SQLITE RFID_CONFIG")
    print("=" * 60)
    
    # Caminho do banco (na pasta do projeto)
    script_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    db_path = os.path.join(script_dir, 'rfid_config.db')
    
    print(f"\n[*] Criando banco SQLite em: {db_path}")
    
    try:
        # Cria repositório (já cria a tabela automaticamente)
        repo = SQLiteConfigRepository(db_path=db_path)
        
        print("[OK] Banco SQLite criado/aberto com sucesso!")
        
        # Lê token e endpoint de variáveis de ambiente (dados sensíveis não devem estar no código)
        api_endpoint = os.getenv('RFID_API_ENDPOINT', 'https://vps63627.publiccloud.com.br/api/rfid/dispositivo/leitura/')
        api_token = os.getenv('RFID_API_TOKEN')
        
        if not api_token:
            print("\n[ERRO] Token não encontrado!")
            print("\nConfigure o token antes de executar este script:")
            print("  Windows PowerShell:")
            print("    $env:RFID_API_TOKEN = 'seu_token_aqui'")
            print("\n  Windows CMD:")
            print("    set RFID_API_TOKEN=seu_token_aqui")
            print("\n  Linux/Mac:")
            print("    export RFID_API_TOKEN='seu_token_aqui'")
            print("\nOu execute:")
            print("  python scripts/init_db_sqlite.py")
            sys.exit(1)
        
        # Insere configurações (token e endpoint vêm de env vars, não hardcoded)
        configs = [
            ('api_endpoint', api_endpoint, 'Endpoint da API RFID'),
            ('api_token', api_token, 'Token de autenticação da API'),
            ('antenna_id', os.getenv('RFID_ANTENA_ID', 'ANTENA_01'), 'Identificador da antena/dispositivo'),
            ('serial_baudrate', os.getenv('RFID_SERIAL_BAUDRATE', '115200'), 'Baudrate da comunicação serial (Invelion RS232)'),
            ('serial_timeout', os.getenv('RFID_SERIAL_TIMEOUT', '1.0'), 'Timeout da comunicação serial em segundos'),
            ('buffer_timeout', os.getenv('RFID_BUFFER_TIMEOUT', '0.5'), 'Timeout do buffer em segundos'),
            ('heartbeat_interval', os.getenv('RFID_HEARTBEAT_INTERVAL', '30'), 'Intervalo de envio de heartbeat em segundos')
        ]
        
        print(f"\n[*] Inserindo {len(configs)} configurações...")
        inserted = 0
        for key, value, desc in configs:
            if repo.set_config(key, value, desc):
                inserted += 1
                print(f"    [OK] {key}")
        
        store = ReaderConfigStore(repo)
        repo.set_config('reader_config', store.default_json_seed(), 'Config operacional do leitor UHF (JSON)')
        print('    [OK] reader_config (defaults UHFDemo)')
        print(f"\n[OK] {inserted} configurações inseridas/atualizadas!")
        
        # Mostra configurações disponíveis (token mascarado por segurança)
        all_configs = repo.get_all_configs()
        print(f"\n[*] Configurações no banco ({len(all_configs)}):")
        for key in sorted(all_configs.keys()):
            value = all_configs[key]
            # Mascara tokens por segurança
            if 'token' in key.lower():
                value_preview = '*' * min(len(value), 20) + '...' if len(value) > 20 else '*' * len(value)
            else:
                value_preview = value[:50] + "..." if len(value) > 50 else value
            print(f"    - {key}: {value_preview}")
        
        print("\n" + "=" * 60)
        print("[OK] Inicialização concluída!")
        print("=" * 60)
        print(f"\nBanco criado em: {db_path}")
        print("\nAgora você pode executar o programa RFID Client.")
        print("SQLite está ativado por padrão no AppConfig.")
        
    except Exception as e:
        print(f"\n[ERRO] Falha ao inicializar banco SQLite: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
