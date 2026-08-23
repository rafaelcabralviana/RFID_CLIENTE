# Como Executar o Script SQL de Inicialização

## Opções para Executar o Script

### Opção 1: MySQL Command Line (se MySQL estiver instalado)

Se o MySQL estiver instalado mas não estiver no PATH, localize o executável e execute:

```powershell
# Localize o MySQL (geralmente está em)
C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe -u root -p < scripts/init_database.sql
```

Ou adicione o MySQL ao PATH e execute:
```powershell
mysql -u root -p < scripts/init_database.sql
```

### Opção 2: MySQL Workbench

1. Abra o MySQL Workbench
2. Conecte ao servidor MySQL
3. Abra o arquivo `scripts/init_database.sql`
4. Execute o script (Ctrl+Shift+Enter)

### Opção 3: phpMyAdmin (se disponível)

1. Acesse phpMyAdmin no navegador
2. Vá em "SQL"
3. Cole o conteúdo do arquivo `scripts/init_database.sql`
4. Execute

### Opção 4: Script Python Automático

Crie um script Python para executar o SQL automaticamente (veja abaixo)

## Script Python para Executar Automaticamente

```python
# scripts/init_db_python.py
import mysql.connector
import os

try:
    conn = mysql.connector.connect(
        host=os.getenv('MYSQL_HOST', 'localhost'),
        port=int(os.getenv('MYSQL_PORT', '3306')),
        user=os.getenv('MYSQL_USER', 'root'),
        password=os.getenv('MYSQL_PASSWORD', '')
    )
    
    cursor = conn.cursor()
    
    # Lê e executa o script SQL
    with open('scripts/init_database.sql', 'r', encoding='utf-8') as f:
        sql_script = f.read()
        
        # Remove comentários e executa comandos
        commands = [cmd.strip() for cmd in sql_script.split(';') if cmd.strip() and not cmd.strip().startswith('--')]
        
        for command in commands:
            if command:
                cursor.execute(command)
    
    conn.commit()
    cursor.close()
    conn.close()
    print("[OK] Banco de dados criado com sucesso!")
    
except Exception as e:
    print(f"[ERRO] Falha ao criar banco: {e}")
```

Execute:
```powershell
python scripts/init_db_python.py
```

## Verificar se Funcionou

Após executar, verifique se o banco foi criado:

```sql
SHOW DATABASES LIKE 'rfid_config';
USE rfid_config;
SELECT * FROM app_config;
```
