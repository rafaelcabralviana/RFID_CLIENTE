# Especificação do Endpoint de Heartbeat/Status da Antena

## 📋 Resumo

Este documento especifica como o servidor deve receber os dados de status/heartbeat da antena RFID.

O cliente Python envia automaticamente o status da antena a cada **30 segundos** para que o servidor saiba que o dispositivo está online e conectado.

---

## 🔌 Endpoint

### URL Base
```
https://vps63627.publiccloud.com.br/api/rfid/dispositivo/heartbeat/
```

**Nota:** O endpoint é construído automaticamente substituindo `/leitura/` por `/heartbeat/` no endpoint de leitura.

### Método HTTP
```
POST
```

---

## 📤 Request (Cliente → Servidor)

### Headers Obrigatórios

```
Content-Type: application/json
X-Device-Token: Eq0HGNjscTI58qVrOEuYb8tatB4jjzVvgAilqbViq30
X-Request-ID: abc12345
User-Agent: RFID-Client/1.0
```

| Header | Descrição | Exemplo |
|--------|-----------|---------|
| `Content-Type` | Tipo de conteúdo (sempre JSON) | `application/json` |
| `X-Device-Token` | Token de autenticação do dispositivo | `Eq0HGNjscTI58qVrOEuYb8tatB4jjzVvgAilqbViq30` |
| `X-Request-ID` | ID único da requisição (8 caracteres hex) | `abc12345` |
| `User-Agent` | Identificação do cliente | `RFID-Client/1.0` |

### Body (JSON)

```json
{
  "antenna_id": "ANTENA_01",
  "status": "online"
}
```

#### Campos do Payload

| Campo | Tipo | Obrigatório | Descrição | Exemplo |
|-------|------|-------------|-----------|---------|
| `antenna_id` | string | Sim | Identificador único da antena/dispositivo | `ANTENA_01` |
| `status` | string | Sim | Status da conexão (sempre "online" quando enviado) | `online` |

---

## ✅ Response (Servidor → Cliente)

### Status Code Esperado

O cliente espera uma das seguintes respostas:

| Status Code | Significado | Comportamento do Cliente |
|-------------|-------------|--------------------------|
| `200` (OK) | Sucesso | Continua enviando heartbeat |
| `201` (Created) | Sucesso | Continua enviando heartbeat |
| `401` (Unauthorized) | Token inválido/expirado | Para de enviar e registra erro |
| `404` (Not Found) | Endpoint não existe | Registra erro mas continua tentando |
| Outros | Erro genérico | Registra erro mas continua tentando |

### Resposta Recomendada (JSON)

```json
{
  "success": true,
  "message": "Heartbeat recebido",
  "antenna_id": "ANTENA_01",
  "last_heartbeat": "2024-01-17T22:50:46Z"
}
```

**Nota:** O cliente não processa o corpo da resposta, apenas verifica o status code. O corpo da resposta é opcional.

---

## ⏱️ Frequência de Envio

- **Intervalo:** A cada **30 segundos**
- **Tipo:** Automático (não requer interação do usuário)
- **Timeout:** 0.5s para conexão, 1.0s total

---

## 🔐 Autenticação

O servidor **deve validar** o header `X-Device-Token` antes de processar o heartbeat.

### Validação Recomendada

1. Verificar se o token existe no header
2. Verificar se o token é válido para o `antenna_id` fornecido
3. Retornar `401 Unauthorized` se o token for inválido

---

## 💾 Ações Recomendadas no Servidor

### 1. Salvar Status no Banco de Dados

Sugestão de tabela/coleção:

```sql
CREATE TABLE antenna_status (
    id SERIAL PRIMARY KEY,
    antenna_id VARCHAR(50) NOT NULL,
    status VARCHAR(20) NOT NULL,
    last_heartbeat TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### 2. Atualizar Última Conexão

- Atualizar o campo `last_heartbeat` para a data/hora atual
- Atualizar o campo `updated_at` 
- Se a antena não existir no banco, criar um novo registro

### 3. Detectar Antenas Offline

- Se uma antena não enviar heartbeat por **90 segundos** (3x o intervalo), considerar como **offline**
- Opcional: Criar um job/cron que marca antenas como offline após timeout

### 4. Usar para Dashboard/Painel

- Exibir status em tempo real no painel web
- Mostrar quais antenas estão online/offline
- Exibir última atualização de status

---

## 📝 Exemplo Completo de Requisição

### cURL

```bash
curl -X POST https://vps63627.publiccloud.com.br/api/rfid/dispositivo/heartbeat/ \
  -H "Content-Type: application/json" \
  -H "X-Device-Token: Eq0HGNjscTI58qVrOEuYb8tatB4jjzVvgAilqbViq30" \
  -H "X-Request-ID: abc12345" \
  -H "User-Agent: RFID-Client/1.0" \
  -d '{
    "antenna_id": "ANTENA_01",
    "status": "online"
  }'
```

### Python (requests)

```python
import requests

url = "https://vps63627.publiccloud.com.br/api/rfid/dispositivo/heartbeat/"
headers = {
    "Content-Type": "application/json",
    "X-Device-Token": "Eq0HGNjscTI58qVrOEuYb8tatB4jjzVvgAilqbViq30",
    "X-Request-ID": "abc12345",
    "User-Agent": "RFID-Client/1.0"
}
payload = {
    "antenna_id": "ANTENA_01",
    "status": "online"
}

response = requests.post(url, json=payload, headers=headers)
print(f"Status: {response.status_code}")
```

---

## 🗄️ Estrutura de Dados Sugerida no Banco

### Tabela: `antenna_status`

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `id` | INT/SERIAL | ID único |
| `antenna_id` | VARCHAR(50) | Identificador da antena |
| `status` | VARCHAR(20) | Status atual (online/offline) |
| `last_heartbeat` | TIMESTAMP | Data/hora do último heartbeat recebido |
| `ip_address` | VARCHAR(45) | IP de origem (opcional) |
| `created_at` | TIMESTAMP | Data de criação do registro |
| `updated_at` | TIMESTAMP | Data da última atualização |

### Query de Atualização (PostgreSQL)

```sql
INSERT INTO antenna_status (antenna_id, status, last_heartbeat, updated_at)
VALUES ('ANTENA_01', 'online', NOW(), NOW())
ON CONFLICT (antenna_id) 
DO UPDATE SET 
    status = 'online',
    last_heartbeat = NOW(),
    updated_at = NOW();
```

### Query de Atualização (MySQL)

```sql
INSERT INTO antenna_status (antenna_id, status, last_heartbeat, updated_at)
VALUES ('ANTENA_01', 'online', NOW(), NOW())
ON DUPLICATE KEY UPDATE
    status = 'online',
    last_heartbeat = NOW(),
    updated_at = NOW();
```

---

## ⚠️ Observações Importantes

1. **Timeout:** O cliente tem timeout de **1 segundo**, então o servidor deve responder rapidamente
2. **Erro 404:** Se o endpoint não existir (404), o cliente registra o erro mas **continua tentando** periodicamente
3. **Erro 401:** Se o token for inválido (401), o cliente **para de enviar** e registra erro de autenticação
4. **Intervalo:** O intervalo padrão é **30 segundos**, mas pode ser configurado via variável de ambiente `RFID_HEARTBEAT_INTERVAL`
5. **Não Bloqueia Leituras:** O heartbeat não interfere nas leituras de tags RFID (envio separado e assíncrono)

---

## 🔍 Troubleshooting

### Cliente retorna erro 404
- **Causa:** Endpoint `/api/rfid/dispositivo/heartbeat/` não existe no servidor
- **Solução:** Criar o endpoint no servidor conforme esta especificação

### Cliente retorna erro 401
- **Causa:** Token inválido ou não autenticado
- **Solução:** Verificar se o token no header `X-Device-Token` está correto e válido

### Cliente não envia heartbeat
- **Causa:** Pode estar configurado para não enviar ou intervalo muito longo
- **Solução:** Verificar variável de ambiente `RFID_HEARTBEAT_INTERVAL` (padrão: 30 segundos)

---

## 📞 Resumo para o Desenvolvedor do Servidor

**Criar endpoint:**
- **URL:** `POST /api/rfid/dispositivo/heartbeat/`
- **Autenticação:** Validar header `X-Device-Token`
- **Payload:** `{"antenna_id": "string", "status": "online"}`
- **Resposta:** Status `200` ou `201` para sucesso
- **Ação:** Atualizar status da antena no banco de dados com `last_heartbeat = NOW()`

**Frequência:**
- Recebido a cada **30 segundos** por antena conectada

**Uso:**
- Detectar quais antenas estão online
- Monitorar saúde da conexão
- Exibir status no painel/dashboard
