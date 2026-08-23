#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Script para resetar autenticação e forçar novo bootstrap
Remove session_token para que o sistema faça bootstrap novamente na próxima execução
"""
import sys
import os

# Adiciona diretório raiz ao path para importar módulos
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from infrastructure.repositories.sqlite_config_repository import SQLiteConfigRepository


def reset_session(reset_device_id: bool = False):
    """Reseta autenticação removendo tokens de sessão
    
    Args:
        reset_device_id: Se True, também remove device_id (simula PC completamente novo)
    """
    print("=" * 60)
    print("RESET DE AUTENTICACAO")
    print("=" * 60)
    
    # Caminho do banco
    script_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    db_path = os.path.join(script_dir, 'rfid_config.db')
    
    if not os.path.exists(db_path):
        print(f"\n[ERRO] Banco SQLite não encontrado: {db_path}")
        print("[*] Execute scripts/init_db_sqlite.py primeiro para criar o banco")
        sys.exit(1)
    
    print(f"\n[*] Abrindo banco: {db_path}")
    
    try:
        repo = SQLiteConfigRepository(db_path=db_path)
        
        # Mostra estado atual
        session_token = repo.get_config('session_token')
        device_id = repo.get_config('device_id')
        bootstrap_token = repo.get_config('bootstrap_token')
        
        print("\n[*] Estado atual:")
        if session_token:
            print(f"    [*] Session Token: {session_token[:30]}... (presente)")
        else:
            print(f"    [*] Session Token: (não encontrado)")
        
        if device_id:
            print(f"    [*] Device ID: {device_id} (presente)")
        else:
            print(f"    [*] Device ID: (não encontrado)")
        
        if bootstrap_token:
            print(f"    [*] Bootstrap Token: {bootstrap_token[:20]}... (mantido)")
        else:
            print(f"    [*] Bootstrap Token: (não encontrado)")
        
        # Remove tokens de sessão
        print("\n[*] Removendo dados de sessão...")
        removed_items = []
        
        if repo.delete_config('session_token'):
            removed_items.append('session_token')
            print("    [OK] Removido: session_token")
        
        if repo.delete_config('token_expires_at'):
            removed_items.append('token_expires_at')
            print("    [OK] Removido: token_expires_at")
        
        if reset_device_id and device_id:
            if repo.delete_config('device_id'):
                removed_items.append('device_id')
                print("    [OK] Removido: device_id")
        
        if not removed_items:
            print("    [*] Nenhum dado de sessão encontrado (já está limpo)")
        else:
            print(f"\n[OK] {len(removed_items)} item(ns) removido(s)")
        
        # Mantém configurações essenciais
        print("\n[*] Configurações mantidas (não alteradas):")
        kept_configs = repo.get_all_configs()
        essential = ['api_endpoint', 'bootstrap_token', 'antenna_id', 
                    'serial_baudrate', 'serial_timeout', 
                    'buffer_timeout', 'heartbeat_interval']
        
        for key in essential:
            if key in kept_configs:
                value = kept_configs[key]
                if 'token' in key.lower():
                    preview = '*' * min(len(value), 15) + '...' if len(value) > 15 else '*' * len(value)
                else:
                    preview = value[:40] + "..." if len(value) > 40 else value
                print(f"    - {key}: {preview}")
        
        print("\n" + "=" * 60)
        print("[OK] Reset de autenticação concluído!")
        print("=" * 60)
        
        if reset_device_id:
            print("\nPróxima execução:")
            print("  1. Gerará novo device_id")
            print("  2. Fará bootstrap novamente (primeira vez)")
            print("  3. Receberá novo session_token aleatório")
        else:
            print("\nPróxima execução:")
            print("  1. Usará device_id existente")
            print("  2. Fará bootstrap novamente")
            print("  3. Receberá novo session_token aleatório")
        
        print("\n[*] Execute python main.py para fazer bootstrap novamente")
        
    except Exception as e:
        print(f"\n[ERRO] Falha ao resetar autenticação: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


def main():
    """Função principal"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description='Reseta autenticação e força novo bootstrap',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemplos:
  python scripts/reset_authentication.py              # Remove apenas session_token
  python scripts/reset_authentication.py --full       # Remove session_token e device_id
        """
    )
    parser.add_argument(
        '--full',
        action='store_true',
        help='Reset completo: remove também device_id (simula PC completamente novo)'
    )
    
    args = parser.parse_args()
    reset_session(reset_device_id=args.full)


if __name__ == "__main__":
    main()
