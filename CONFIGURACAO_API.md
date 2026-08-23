# Configuração da API RFID

## Variáveis de Ambiente

Configure as seguintes variáveis de ambiente antes de executar o script:

### Windows (PowerShell)
```powershell
$env:RFID_API_ENDPOINT = "https://seu-servidor.com/api/rfid/dispositivo/leitura/"
$env:RFID_API_TOKEN = "seu_token_aqui"
$env:RFID_ANTENA_ID = "ANTENA_01"
```

### Windows (CMD)
```cmd
set RFID_API_ENDPOINT=https://seu-servidor.com/api/rfid/dispositivo/leitura/
set RFID_API_TOKEN=seu_token_aqui
set RFID_ANTENA_ID=ANTENA_01
```

### Linux/Mac
```bash
export RFID_API_ENDPOINT="https://seu-servidor.com/api/rfid/dispositivo/leitura/"
export RFID_API_TOKEN="seu_token_aqui"
export RFID_ANTENA_ID="ANTENA_01"
```

## Segurança Implementada

### 1. Verificação de Integridade do Arquivo
- O script calcula um hash SHA-256 do próprio arquivo
- Na primeira execução, salva o hash em `.arquivo_hash.txt`
- Nas execuções seguintes, verifica se o arquivo foi modificado
- Se o arquivo foi alterado, bloqueia o envio para a API

### 2. Conexão HTTPS Segura
- Todas as requisições usam HTTPS (não HTTP)
- Verificação rigorosa de certificados SSL/TLS
- Validação de certificados do servidor
- Timeout configurado para evitar travamentos

### 3. Headers de Segurança
- `X-Device-Token`: Token de autenticação
- `X-Request-ID`: ID único para cada requisição (prevenção de replay)
- `User-Agent`: Identificação do cliente
- `Content-Type`: application/json

### 4. Proteção de Dados
- Dados enviados via JSON seguro
- Timestamp em formato ISO 8601 com timezone UTC
- Request ID baseado em hash para rastreabilidade

## Formato da Requisição

```json
POST /api/rfid/dispositivo/leitura/
Headers:
  X-Device-Token: seu_token_aqui
  Content-Type: application/json
  X-Request-ID: abc123def456

Body:
{
  "tag_rfid": "E20034120000000000000001",
  "antena_identificador": "ANTENA_01",
  "timestamp": "2024-01-15T10:30:00Z",
  "dados_brutos": "Card UID: 60 00 00 00\nCard SAK: 08\n..."
}
```

## Instalação de Dependências

```bash
pip install pyserial requests certifi
```

Ou com proxy:
```bash
pip install pyserial requests certifi --proxy=http://usuario:senha@proxy:porta
```

## Notas Importantes

1. **Certificado SSL**: O servidor deve ter um certificado SSL válido
2. **Token**: Mantenha o token seguro e não compartilhe
3. **Integridade**: Não modifique o arquivo `RFIDCLIENTE.py` após a primeira execução
4. **Antena ID**: Configure conforme o identificador da antena no hub
