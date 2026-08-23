# Configuração MySQL para RFID Client

Este projeto agora suporta armazenamento de configurações (tokens, endpoints, etc.) no MySQL.

## Instalação

### 1. Instalar dependência Python

```bash
pip install mysql-connector-python
```

Ou com proxy:
```bash
pip install mysql-connector-python --proxy=http://usuario:senha@proxy:porta
```

### 2. Configurar MySQL

Execute o script SQL para criar o banco:

```bash
mysql -u root -p < scripts/init_database.sql
```

Ou execute manualmente no MySQL:

```sql
CREATE DATABASE IF NOT EXISTS rfid_config;
USE rfid_config;
-- ... resto do script
```

### 3. Configurar variáveis de ambiente (opcional)

Você pode configurar conexão MySQL via variáveis de ambiente:

**Windows (PowerShell):**
```powershell
$env:USE_MYSQL_CONFIG = "true"
$env:MYSQL_HOST = "localhost"
$env:MYSQL_PORT = "3306"
$env:MYSQL_DATABASE = "rfid_config"
$env:MYSQL_USER = "root"
$env:MYSQL_PASSWORD = "sua_senha"
```

**Windows (CMD):**
```cmd
set USE_MYSQL_CONFIG=true
set MYSQL_HOST=localhost
set MYSQL_PORT=3306
set MYSQL_DATABASE=rfid_config
set MYSQL_USER=root
set MYSQL_PASSWORD=sua_senha
```

**Linux/Mac:**
```bash
export USE_MYSQL_CONFIG=true
export MYSQL_HOST=localhost
export MYSQL_PORT=3306
export MYSQL_DATABASE=rfid_config
export MYSQL_USER=root
export MYSQL_PASSWORD=sua_senha
```

## Como Funciona

### Modo MySQL (USE_MYSQL_CONFIG=true)

- Carrega configurações do banco MySQL
- Se uma configuração não existir no banco, usa env vars como fallback
- Permite gerenciar tokens/configurações via banco de dados

### Modo Ambiente (padrão, USE_MYSQL_CONFIG=false)

- Usa variáveis de ambiente como antes
- Compatível com instalações sem MySQL

## Gerenciar Configurações via MySQL

### Atualizar token via SQL:

```sql
UPDATE app_config 
SET config_value = 'novo_token_aqui', updated_at = CURRENT_TIMESTAMP 
WHERE config_key = 'api_token';
```

### Adicionar nova configuração:

```sql
INSERT INTO app_config (config_key, config_value, description)
VALUES ('nova_config', 'valor', 'Descrição da config');
```

### Listar todas as configurações:

```sql
SELECT config_key, config_value, description, updated_at 
FROM app_config;
```

## Estrutura da Tabela

- `config_key`: Chave única da configuração (ex: 'api_token')
- `config_value`: Valor da configuração
- `description`: Descrição opcional
- `created_at`: Data de criação
- `updated_at`: Data da última atualização

## Segurança

⚠️ **Importante**: O token é armazenado em texto plano no banco. Para produção, considere:

1. Criptografar valores sensíveis antes de salvar
2. Usar permissões adequadas no MySQL (usuário só para leitura)
3. Fazer backup regular do banco
4. Não compartilhar credenciais do banco

## Fallback Automático

O sistema tenta MySQL primeiro (se habilitado), mas se falhar, automaticamente usa variáveis de ambiente. Isso garante que a aplicação continue funcionando mesmo se o MySQL estiver indisponível.
