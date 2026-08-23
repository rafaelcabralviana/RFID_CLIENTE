#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Script para inicializar banco de dados MySQL automaticamente
Executa o script SQL de inicialização usando mysql-connector-python
"""
import sys
import os

# Adiciona diretório raiz ao path para importar módulos
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    import mysql.connector
except ImportError:
    print("\n[ERRO] mysql-connector-python não está instalado!")
    print("\nPara instalar, execute:")
    print("  pip install mysql-connector-python")
    sys.exit(1)


def execute_sql_file(connection, sql_file_path):
    """Executa arquivo SQL linha por linha"""
    with open(sql_file_path, 'r', encoding='utf-8') as f:
        content = f.read()
        
        # Remove comentários de linha (-- comentário)
        lines = []
        for line in content.split('\n'):
            # Remove comentários de linha
            if '--' in line:
                line = line[:line.index('--')]
            lines.append(line.strip())
        
        # Junta linhas e separa por ponto e vírgula
        sql_content = ' '.join(lines)
        commands = [cmd.strip() for cmd in sql_content.split(';') if cmd.strip()]
        
        cursor = connection.cursor()
        try:
            for command in commands:
                if command:
                    cursor.execute(command)
            connection.commit()
            print("[OK] Script SQL executado com sucesso!")
        except Exception as e:
            connection.rollback()
            raise e
        finally:
            cursor.close()


def main():
    """Função principal"""
    print("=" * 60)
    print("INICIALIZAÇÃO DO BANCO DE DADOS RFID_CONFIG")
    print("=" * 60)
    
    # Configuração de conexão
    host = os.getenv('MYSQL_HOST', 'localhost')
    port = int(os.getenv('MYSQL_PORT', '3306'))
    user = os.getenv('MYSQL_USER', 'root')
    password = os.getenv('MYSQL_PASSWORD', '')
    
    print(f"\n[*] Conectando ao MySQL...")
    print(f"    Host: {host}")
    print(f"    Port: {port}")
    print(f"    User: {user}")
    
    try:
        # Conecta ao MySQL (sem especificar database ainda)
        conn = mysql.connector.connect(
            host=host,
            port=port,
            user=user,
            password=password
        )
        
        print("[OK] Conectado ao MySQL com sucesso!")
        
        # Caminho do script SQL
        script_dir = os.path.dirname(os.path.abspath(__file__))
        sql_file = os.path.join(script_dir, 'init_database.sql')
        
        if not os.path.exists(sql_file):
            print(f"[ERRO] Arquivo SQL não encontrado: {sql_file}")
            sys.exit(1)
        
        print(f"\n[*] Executando script SQL: {sql_file}")
        execute_sql_file(conn, sql_file)
        
        # Verifica se funcionou
        cursor = conn.cursor()
        cursor.execute("USE rfid_config")
        cursor.execute("SELECT COUNT(*) FROM app_config")
        count = cursor.fetchone()[0]
        cursor.close()
        
        print(f"\n[OK] Banco 'rfid_config' inicializado com sucesso!")
        print(f"[OK] {count} configurações inseridas na tabela 'app_config'")
        
        # Mostra configurações inseridas
        cursor = conn.cursor()
        cursor.execute("SELECT config_key, description FROM app_config ORDER BY config_key")
        print("\n[*] Configurações disponíveis:")
        for key, desc in cursor.fetchall():
            print(f"    - {key}: {desc}")
        cursor.close()
        
        conn.close()
        
        print("\n" + "=" * 60)
        print("[OK] Inicialização concluída!")
        print("=" * 60)
        print("\nAgora você pode executar o programa RFID Client com MySQL ativado.")
        print("O MySQL já está ativado por padrão no main.py")
        
    except mysql.connector.Error as e:
        print(f"\n[ERRO] Erro do MySQL: {e}")
        print("\nVerifique:")
        print("  1. Se o MySQL está instalado e rodando")
        print("  2. Se as credenciais estão corretas (MYSQL_USER, MYSQL_PASSWORD)")
        print("  3. Se o usuário tem permissões para criar bancos")
        sys.exit(1)
    except FileNotFoundError as e:
        print(f"\n[ERRO] Arquivo não encontrado: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n[ERRO] Erro inesperado: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
