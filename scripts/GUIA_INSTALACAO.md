# Guia de Instalação - RFID Client

Este guia descreve como instalar e configurar o RFID Client em um novo computador.

---

## 📋 Pré-requisitos

1. **Python 3.8+** instalado
2. **Arduino Uno** com módulo RFID RC522 conectado
3. **Conexão com a Internet** (para enviar dados à API)
4. **Token de Bootstrap** fornecido pelo administrador (para primeira autenticação)

---

## 🔧 Passo 1: Preparar Ambiente

### 1.1 Clonar/Baixar o Projeto

```bash
# Baixe o projeto para a pasta desejada
cd "C:\Projetos\RFID CLIENTE"
```

### 1.2 Criar Ambiente Virtual (Recomendado)

```powershell
# Criar venv
python -m venv .venv

# Ativar venv (PowerShell)
.\.venv\Scripts\Activate.ps1

# Ativar venv (CMD)
.venv\Scripts\activate.bat
```

### 1.3 Instalar Dependências

```bash
pip install pyserial requests
```

**Nota:** `sqlite3` já vem com Python, não precisa instalar.

---

## 📦 Passo 2: Configurar Banco de Dados

### 2.1 Configurar Token Inicial (Bootstrap Token)

Configure o token inicial que será usado para fazer bootstrap:

**Windows PowerShell:**
```powershell
$env:RFID_API_TOKEN = "seu_token_inicial_aqui"
```

**Windows CMD:**
```cmd
set RFID_API_TOKEN=seu_token_inicial_aqui
```

**Linux/Mac:**
```bash
export RFID_API_TOKEN="seu_token_inicial_aqui"
```

### 2.2 Configurar Endpoint (Opcional)

Se o endpoint for diferente do padrão:

**Windows PowerShell:**
```powershell
$env:RFID_API_ENDPOINT = "https://seu-servidor.com/api/rfid/dispositivo/leitura/"
```

### 2.3 Inicializar Banco SQLite

Execute o script para criar o banco e inserir configurações:

```bash
python scripts/init_db_sqlite.py
```

O script irá:
- Criar arquivo `rfid_config.db` na pasta do projeto
- Inserir configurações básicas (endpoint, token, etc.)
- Salvar tudo no banco SQLite local

**Importante:** O token inicial será salvo no banco como `bootstrap_token`.

---

## 🚀 Passo 3: Conectar Arduino

### 3.1 Verificar Conexão

1. Conecte o Arduino via USB
2. Certifique-se de que o driver USB está instalado
3. Verifique se a porta COM aparece no Gerenciador de Dispositivos

### 3.2 Carregar Código no Arduino

1. Abra `arduino_rfid_rc522.ino` no Arduino IDE
2. Instale bibliotecas necessárias (MFRC522, SPI)
3. Carregue o código no Arduino

---

## ▶️ Passo 4: Executar o Cliente

### 4.1 Executar Pela Primeira Vez

```bash
python main.py
```

**O que acontece na primeira execução:**

1. **Detecção de Dispositivo:**
   - Sistema gera um `device_id` único (UUID)
   - Salva no banco SQLite

2. **Validação de Integridade:**
   - Calcula hash SHA-256 dos arquivos críticos
   - Detecta se código foi modificado

3. **Bootstrap (Autenticação Inicial):**
   - Envia token inicial + hash de integridade ao servidor
   - Servidor valida e retorna `session_token` único
   - Cliente salva `session_token` no banco SQLite

4. **Início Normal:**
   - Usa `session_token` nas requisições
   - Conecta à porta serial do Arduino
   - Inicia leitura de etiquetas RFID

---

## 🔄 Passo 5: Funcionamento Contínuo

Após a primeira execução, o sistema funciona automaticamente:

- **Lê etiquetas RFID** do Arduino
- **Envia dados** para a API usando `session_token`
- **Envia heartbeat** a cada 30 segundos
- **Renova token** automaticamente quando expira

---

## 🛠️ Simular Nova Instalação (Teste)

Para testar como seria em um PC novo:

```bash
python scripts/simulate_new_installation.py
```

Este script:
- Remove `device_id` (será gerado novo)
- Remove `session_token` (fará bootstrap novamente)
- Mantém configurações básicas (endpoint, token inicial, etc.)

---

## ⚙️ Configurações Avançadas

### Variáveis de Ambiente Opcionais

| Variável | Descrição | Padrão |
|----------|-----------|--------|
| `RFID_API_ENDPOINT` | Endpoint da API | (do banco ou padrão) |
| `RFID_API_TOKEN` | Token inicial (bootstrap) | (obrigatório) |
| `RFID_ANTENA_ID` | ID da antena | `ANTENA_01` |
| `RFID_SERIAL_BAUDRATE` | Baudrate serial (Invelion RS232) | `115200` |
| `USE_SQLITE_CONFIG` | Usar SQLite | `true` |
| `DISABLE_BOOTSTRAP` | Desabilitar bootstrap | `false` |

### Desabilitar Bootstrap (Modo Compatibilidade)

Se o servidor não tiver endpoint de bootstrap implementado:

```powershell
$env:DISABLE_BOOTSTRAP = "true"
python main.py
```

O sistema usará o token diretamente (modo compatibilidade).

---

## 📁 Estrutura de Arquivos

```
RFID CLIENTE/
├── main.py                          # Arquivo principal
├── rfid_config.db                   # Banco SQLite (criado automaticamente)
├── infrastructure/
│   ├── auth/                        # Sistema de autenticação
│   │   ├── token_manager.py        # Gerencia tokens
│   │   └── integrity_checker.py    # Valida integridade
│   ├── api/
│   │   └── http_api_client.py      # Cliente HTTP
│   └── repositories/
│       └── sqlite_config_repository.py  # Acesso ao banco
├── scripts/
│   ├── init_db_sqlite.py           # Inicializa banco
│   └── simulate_new_installation.py # Simula novo PC
└── ...
```

---

## 🔍 Verificar Instalação

### Verificar Banco SQLite

```python
python -c "from infrastructure.repositories.sqlite_config_repository import SQLiteConfigRepository; repo = SQLiteConfigRepository(); print(repo.get_all_configs())"
```

### Verificar Portas Seriais Disponíveis

```python
python -c "from infrastructure.serial.serial_port_adapter import SerialPortAdapter; print(SerialPortAdapter.list_ports())"
```

---

## ❓ Troubleshooting

### Problema: "Token de bootstrap não encontrado"

**Solução:**
1. Configure `RFID_API_TOKEN` como variável de ambiente
2. Ou execute `scripts/init_db_sqlite.py` com a variável configurada

### Problema: "Endpoint de bootstrap não encontrado (404)"

**Solução:**
- Servidor ainda não implementou o endpoint
- Sistema continua em modo compatibilidade automaticamente
- Ou defina `DISABLE_BOOTSTRAP=true` para desabilitar bootstrap

### Problema: "Nenhuma porta serial encontrada"

**Solução:**
1. Verifique se Arduino está conectado via USB
2. Verifique drivers USB no Gerenciador de Dispositivos
3. Tente outra porta USB

### Problema: "Falha ao enviar dados para API"

**Solução:**
1. Verifique conexão com Internet
2. Verifique se token está correto
3. Verifique se servidor está acessível

---

## 🔐 Segurança

- **Token inicial (bootstrap)**: Mantenha seguro, não compartilhe
- **Token de sessão**: Armazenado no banco SQLite local (seguro)
- **Banco SQLite**: Fica na pasta do projeto, proteja o acesso
- **Hash de integridade**: Detecta código modificado automaticamente

---

## 📞 Suporte

Em caso de problemas:
1. Verifique logs de erro na saída do terminal
2. Verifique se todas as dependências estão instaladas
3. Verifique configurações no banco SQLite
4. Execute `scripts/simulate_new_installation.py` para resetar

---

## ✅ Checklist de Instalação

- [ ] Python 3.8+ instalado
- [ ] Ambiente virtual criado (opcional mas recomendado)
- [ ] Dependências instaladas (`pyserial`, `requests`)
- [ ] Token inicial configurado (`RFID_API_TOKEN`)
- [ ] Banco SQLite inicializado (`scripts/init_db_sqlite.py`)
- [ ] Arduino conectado e código carregado
- [ ] Porta serial detectada
- [ ] Primeira execução bem-sucedida
- [ ] Bootstrap concluído (ou modo compatibilidade ativo)
- [ ] Leituras RFID funcionando

---

**Pronto!** O sistema está instalado e configurado. Execute `python main.py` para iniciar.
