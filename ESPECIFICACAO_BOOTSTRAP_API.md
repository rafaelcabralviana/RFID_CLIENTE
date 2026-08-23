# Especificação do Endpoint de Bootstrap/Token de Sessão

## 📋 Resumo

Este documento especifica como o servidor deve implementar o endpoint de bootstrap para autenticação em duas etapas com tokens de sessão únicos.

O cliente Python faz bootstrap na primeira conexão (ou quando o token de sessão expira), enviando o token inicial e hash de integridade do código. O servidor valida e retorna um token de sessão único que será usado nas requisições subsequentes.

---

## 🔌 Endpoint de Bootstrap

### URL Base
```
https://vps63627.publiccloud.com.br/api/rfid/dispositivo/bootstrap/
```

**Nota:** O endpoint é construído automaticamente substituindo `/leitura/` por `/bootstrap/` no endpoint de leitura.

### Método HTTP
```
POST
```

---

## 📤 Request (Cliente → Servidor)

### Headers Obrigatórios

```
Content-Type: application/json
X-Bootstrap-Token: <token_inicial>
User-Agent: RFID-Client/1.0
```

| Header | Descrição | Exemplo |
|--------|-----------|---------|
| `Content-Type` | Tipo de conteúdo (sempre JSON) | `application/json` |
| `X-Bootstrap-Token` | Token inicial (bootstrap) para primeira autenticação | Token fornecido pelo administrador |
| `User-Agent` | Identificação do cliente | `RFID-Client/1.0` |

### Body (JSON)

```json
{
  "antenna_id": "ANTENA_01",
  "device_id": "550e8400-e29b-41d4-a716-446655440000",
  "script_hash": "a1b2c3d4e5f6789012345678901234567890abcdef1234567890abcdef123456"
}
```

#### Campos do Payload

| Campo | Tipo | Obrigatório | Descrição | Exemplo |
|-------|------|-------------|-----------|---------|
| `antenna_id` | string | Sim | Identificador único da antena/dispositivo | `ANTENA_01` |
| `device_id` | string | Sim | UUID único do dispositivo (gerado pelo cliente) | `550e8400-e29b-41d4-a716-446655440000` |
| `script_hash` | string | Sim | Hash SHA-256 combinado dos arquivos críticos do código (validação de integridade) | Hash de 64 caracteres hex |

---

## ✅ Response (Servidor → Cliente)

### Status Code Esperado

| Status Code | Significado | Comportamento do Cliente |
|-------------|-------------|--------------------------|
| `200` (OK) | Sucesso | Salva token de sessão e continua |
| `201` (Created) | Sucesso | Salva token de sessão e continua |
| `401` (Unauthorized) | Token inicial inválido | Para e registra erro |
| `403` (Forbidden) | Hash de integridade inválido (código modificado) | Para e registra erro |
| `404` (Not Found) | Endpoint não existe | Registra erro mas continua tentando |
| Outros | Erro genérico | Registra erro mas continua tentando |

### Resposta de Sucesso (JSON)

```json
{
  "success": true,
  "session_token": "sess_abc123def456ghi789jkl012mno345pqr678stu901vwx234yz",
  "expires_at": "2024-01-20T10:30:00Z",
  "expires_in": 86400,
  "message": "Bootstrap concluído com sucesso"
}
```

#### Campos da Resposta

| Campo | Tipo | Obrigatório | Descrição | Exemplo |
|-------|------|-------------|-----------|---------|
| `success` | boolean | Sim | Indica sucesso da operação | `true` |
| `session_token` | string | Sim | Token de sessão único gerado pelo servidor | `sess_abc123...` |
| `expires_at` | string | Não | Data/hora de expiração em ISO 8601 | `2024-01-20T10:30:00Z` |
| `expires_in` | integer | Não | Segundos até expiração | `86400` (24 horas) |
| `message` | string | Não | Mensagem opcional | `"Bootstrap concluído com sucesso"` |

---

## 🔐 Validações que o Servidor Deve Fazer

### 1. Validar Token Inicial (X-Bootstrap-Token)

- Verificar se o token existe na lista de tokens válidos
- Verificar se o token não foi revogado
- Verificar se o token tem permissão para a `antenna_id` fornecida
- Retornar `401 Unauthorized` se inválido

### 2. Validar Hash de Integridade (script_hash)

- Comparar `script_hash` com hash conhecido do código original
- Permitir múltiplos hashes (para diferentes versões do código)
- Manter whitelist de hashes válidos no servidor
- Retornar `403 Forbidden` se hash não estiver na whitelist

**Objetivo:** Prevenir uso de código modificado/malicioso

### 3. Validar Device ID

- Verificar se `device_id` não está banido/bloqueado
- Opcional: Associar `device_id` à `antenna_id` para rastreamento

### 4. Gerar Token de Sessão Único

- Gerar token aleatório e único (recomendado: 64+ caracteres)
- Associar token a: `device_id`, `antenna_id`, data/hora
- Definir tempo de expiração (recomendado: 24-168 horas)
- Armazenar no banco de dados do servidor

---

## 💾 Ações Recomendadas no Servidor

### 1. Armazenar Token de Sessão no Banco

Sugestão de tabela:

```sql
CREATE TABLE device_sessions (
    id SERIAL PRIMARY KEY,
    device_id VARCHAR(100) UNIQUE NOT NULL,
    antenna_id VARCHAR(50) NOT NULL,
    session_token VARCHAR(255) UNIQUE NOT NULL,
    bootstrap_token_used VARCHAR(255),
    script_hash VARCHAR(64),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP NOT NULL,
    last_used_at TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE,
    INDEX idx_token (session_token),
    INDEX idx_device (device_id),
    INDEX idx_expires (expires_at)
);
```

### 2. Armazenar Hash de Integridade Válido

```sql
CREATE TABLE allowed_script_hashes (
    id SERIAL PRIMARY KEY,
    hash_value VARCHAR(64) UNIQUE NOT NULL,
    version VARCHAR(50),
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE
);
```

### 3. Validar Token de Sessão nas Requisições

Após bootstrap, o cliente usa `session_token` nas requisições normais:

```
X-Device-Token: sess_abc123def456...
```

O servidor deve:
- Verificar se `session_token` existe e está ativo
- Verificar se não expirou (`expires_at`)
- Atualizar `last_used_at` ao usar
- Retornar `401 Unauthorized` se inválido/expirado

### 4. Renovação Automática

Opcional: Implementar renovação automática do token quando próximo da expiração.

---

## 🔄 Fluxo Completo

```
1. Cliente inicia pela primeira vez
   ↓
2. Cliente não tem session_token no SQLite
   ↓
3. Cliente calcula hash de integridade do código
   ↓
4. Cliente faz POST /bootstrap/ com:
   - X-Bootstrap-Token: <token_inicial>
   - Body: {antenna_id, device_id, script_hash}
   ↓
5. Servidor valida:
   - Token inicial válido?
   - Hash na whitelist?
   - Device ID não banido?
   ↓
6. Servidor gera session_token único
   ↓
7. Servidor retorna session_token + expires_at
   ↓
8. Cliente salva session_token no SQLite
   ↓
9. Próximas requisições usam session_token
   ↓
10. Quando session_token expira:
    → Cliente detecta expiração
    → Faz bootstrap novamente (volta ao passo 4)
```

---

## 🛡️ Segurança

### Vantagens deste Esquema

1. **Token inicial de uso único (bootstrap)**
   - Mesmo se vazar, só serve para primeira autenticação
   - Cada cliente recebe token único após bootstrap

2. **Validação de integridade**
   - Detecta código modificado/malicioso
   - Previne manipulação do código do cliente

3. **Token de sessão único**
   - Cada dispositivo tem token próprio
   - Pode ser revogado individualmente
   - Rastreamento por dispositivo

4. **Expiração automática**
   - Tokens expiram automaticamente
   - Força renovação periódica

### Recomendações

- **Token inicial (bootstrap)**: Mantenha em local seguro, não compartilhe
- **Hash whitelist**: Atualize quando código legítimo for modificado
- **Revogação**: Implemente endpoint para revogar tokens se necessário
- **Auditoria**: Logue todos os bootstraps para rastreamento

---

## 📝 Exemplo de Implementação no Servidor (Pseudocódigo)

```python
@app.route('/api/rfid/dispositivo/bootstrap/', methods=['POST'])
def bootstrap():
    # 1. Validar headers
    bootstrap_token = request.headers.get('X-Bootstrap-Token')
    if not is_valid_bootstrap_token(bootstrap_token):
        return jsonify({'error': 'Token inicial inválido'}), 401
    
    # 2. Validar payload
    data = request.get_json()
    antenna_id = data.get('antenna_id')
    device_id = data.get('device_id')
    script_hash = data.get('script_hash')
    
    # 3. Validar hash de integridade
    if not is_hash_whitelisted(script_hash):
        return jsonify({'error': 'Hash de integridade inválido'}), 403
    
    # 4. Verificar se device_id não está banido
    if is_device_banned(device_id):
        return jsonify({'error': 'Device ID banido'}), 403
    
    # 5. Gerar token de sessão único
    session_token = generate_unique_session_token()
    expires_in = 86400  # 24 horas
    expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
    
    # 6. Salvar no banco
    save_session_token(
        device_id=device_id,
        antenna_id=antenna_id,
        session_token=session_token,
        bootstrap_token_used=bootstrap_token,
        script_hash=script_hash,
        expires_at=expires_at
    )
    
    # 7. Retornar resposta
    return jsonify({
        'success': True,
        'session_token': session_token,
        'expires_at': expires_at.isoformat() + 'Z',
        'expires_in': expires_in,
        'message': 'Bootstrap concluído com sucesso'
    }), 200
```

---

## ⚠️ Notas Importantes

1. O endpoint `/bootstrap/` deve estar acessível apenas via HTTPS
2. Tokens de bootstrap devem ser diferentes dos tokens de sessão
3. Hash de integridade deve ser calculado de forma consistente (mesmos arquivos)
4. Tokens de sessão devem ser imprevisíveis (use bibliotecas seguras)
5. Considere rate limiting no endpoint de bootstrap para prevenir brute force
