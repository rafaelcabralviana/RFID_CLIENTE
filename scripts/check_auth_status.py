#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Script para verificar status de autenticação"""
import sys
import os
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from infrastructure.repositories.sqlite_config_repository import SQLiteConfigRepository
from infrastructure.auth.token_manager import TokenManager

def main():
    print("=" * 60)
    print("VERIFICAÇÃO DE STATUS DE AUTENTICAÇÃO")
    print("=" * 60)
    
    repo = SQLiteConfigRepository()
    token_manager = TokenManager(repo)
    
    print("\n[*] Tokens no banco:")
    
    bootstrap_token = token_manager.get_bootstrap_token()
    if bootstrap_token:
        print(f"  [OK] Bootstrap Token: {bootstrap_token[:30]}...")
    else:
        print(f"  [ERRO] Bootstrap Token: NÃO ENCONTRADO")
    
    session_token = token_manager.get_session_token()
    expires_str = repo.get_config('token_expires_at')
    
    if session_token:
        print(f"  [OK] Session Token: {session_token[:30]}...")
        if expires_str:
            try:
                expires_at = datetime.fromisoformat(expires_str.replace('Z', '+00:00'))
                now = datetime.now(timezone.utc)
                if expires_at.tzinfo is None:
                    expires_at = expires_at.replace(tzinfo=timezone.utc)
                
                if now < expires_at:
                    delta = expires_at - now
                    hours = delta.total_seconds() / 3600
                    print(f"  [OK] Token expira em: {hours:.1f} horas")
                else:
                    print(f"  [ERRO] Token EXPIRADO em: {expires_at}")
            except Exception as e:
                print(f"  [AVISO] Não foi possível verificar expiração: {e}")
        else:
            print(f"  [OK] Token não tem data de expiração (válido)")
    else:
        print(f"  [AVISO] Session Token: NÃO ENCONTRADO")
        print(f"  [*] Cliente precisa fazer bootstrap")
    
    print("\n[*] Device ID:")
    device_id = token_manager.device_id
    print(f"  Device ID: {device_id}")
    
    print("\n[*] Token usado nas requisições:")
    token, is_bootstrap = token_manager.get_token_for_request()
    if token:
        if is_bootstrap:
            print(f"  [AVISO] Usando BOOTSTRAP TOKEN (primeira vez)")
            print(f"  [*] Cliente precisa fazer bootstrap para obter session_token")
        else:
            print(f"  [OK] Usando SESSION TOKEN (já fez bootstrap)")
            print(f"  Token: {token[:30]}...")
    else:
        print(f"  [ERRO] Nenhum token disponível!")
    
    print("\n" + "=" * 60)

if __name__ == '__main__':
    main()
