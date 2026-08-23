# Especificação do Header X-Token-Type

## 📋 Resumo

O cliente RFID envia o header `X-Token-Type` em **todas as requisições** (leituras, heartbeat) para informar ao servidor se já fez bootstrap ou não.

Isso permite ao servidor:
- Saber se o cliente já possui `session_token` (já fez bootstrap)
- Saber se o cliente ainda está usando `bootstrap_token` (primeira conexão)
- Implementar lógica diferenciada baseada no estado do cliente

---

## 🔌 Header `X-Token-Type`

### Valores Possíveis

| Valor | Significado | Quando é Enviado |
|-------|-------------|------------------|
| `session` | Cliente já fez bootstrap e possui `session_token` válido | Após bootstrap bem-sucedido |
| `bootstrap` | Cliente ainda não fez bootstrap ou token expirou | Antes do bootstrap ou quando `session_token` expirou |

---

## 📤 Requisições que Incluem o Header

### 1. Requisições de Leitura RFID

```http
POST /api/rfid/dispositivo/leitura/
Headers:
  X-Device-Token: sess_abc123def456...  ← Token (session ou bootstrap)
  X-Token-Type: session                  ← INFORMATIVO: tipo do token
  X-Request-ID: abc12345
  Content-Type: application/json

Body:
{
  "tag_rfid": "E20034120000000000000001",
  "antenna_id": "ANTENA_01",
  "timestamp": "2024-01-18T10:44:00Z"
}
```

### 2. Requisições de Heartbeat

```http
POST /api/rfid/dispositivo/heartbeat/
Headers:
  X-Device-Token: sess_abc123def456...  ← Token (session ou bootstrap)
  X-Token-Type: session                  ← INFORMATIVO: tipo do token
  X-Request-ID: abc12345
  Content-Type: application/json

Body:
{
  "antenna_id": "ANTENA_01",
  "status": "online"
}
```

### 3. Requisição de Bootstrap

```http
POST /api/rfid/dispositivo/bootstrap/
Headers:
  X-Bootstrap-Token: 5JY5MyVxVvTfvEle...  ← Token padrão inicial
  Content-Type: application/json
  (X-Token-Type NÃO é enviado no bootstrap - usa X-Bootstrap-Token)

Body:
{
  "device_id": "550e8400-e29b-41d4-a716-446655440000",
  "antenna_id": "ANTENA_01",
  "script_hash": "a1b2c3d4e5f6..."
}
```

---

## 🔍 Como o Servidor Deve Usar

### Lógica de Validação

1. **Se `X-Token-Type: session`**:
   - O servidor **DEVE** validar se o `X-Device-Token` é um `session_token` válido
   - Verificar se o `session_token` existe na tabela `device_sessions`
   - Verificar se não expirou (`expires_at`)
   - Atualizar `last_used_at`
   - Se válido: Processar requisição normalmente
   - Se inválido/expirado: Retornar `401 Unauthorized`

2. **Se `X-Token-Type: bootstrap`**:
   - O servidor **DEVE** validar se o `X-Device-Token` é um `bootstrap_token` válido
   - Verificar se o `bootstrap_token` está na lista de tokens permitidos
   - Se válido: Processar requisição, mas pode alertar que bootstrap é necessário
   - Se inválido: Retornar `401 Unauthorized`
   - **Opcional**: Servidor pode retornar resposta especial sugerindo fazer bootstrap

### Exemplo de Validação no Servidor (Pseudocódigo)

```python
def validate_request(request):
    token_type = request.headers.get('X-Token-Type')
    device_token = request.headers.get('X-Device-Token')
    
    if token_type == 'session':
        # Valida session_token
        session = get_session_by_token(device_token)
        if not session or session.expires_at < now():
            return 401, "Session token inválido ou expirado"
        # Atualiza último uso
        update_last_used(session.id)
        return 200, "OK"
    
    elif token_type == 'bootstrap':
        # Valida bootstrap_token
        if not is_valid_bootstrap_token(device_token):
            return 401, "Bootstrap token inválido"
        # Opcional: retornar mensagem sugerindo bootstrap
        return 200, "OK (bootstrap token - fazer bootstrap recomendado)"
    
    else:
        # Header não enviado ou valor inválido
        return 400, "X-Token-Type inválido ou ausente"
```

---

## ⚠️ Comportamento do Cliente

### Quando Envia `X-Token-Type: session`

- Cliente **tem** `session_token` válido no banco SQLite
- Cliente **já fez** bootstrap anteriormente
- Cliente **usa** `session_token` em todas as requisições
- Cliente **NÃO usa** mais `bootstrap_token` em requisições normais

### Quando Envia `X-Token-Type: bootstrap`

- Cliente **não tem** `session_token` válido (ou expirou)
- Cliente **ainda não fez** bootstrap ou precisa fazer novamente
- Cliente **usa** `bootstrap_token` (token padrão) nas requisições
- Cliente **tentará** fazer bootstrap na próxima execução (se ainda não fez)

---

## 🔄 Fluxo Completo com X-Token-Type

```
1. Cliente inicia pela primeira vez
   ↓
2. Cliente não tem session_token
   ↓
3. Cliente faz requisições com:
   X-Device-Token: <bootstrap_token>
   X-Token-Type: bootstrap
   ↓
4. Cliente faz POST /bootstrap/
   ↓
5. Servidor retorna session_token
   ↓
6. Cliente salva session_token no banco
   ↓
7. Próximas requisições usam:
   X-Device-Token: <session_token>
   X-Token-Type: session
   ↓
8. Servidor valida session_token (mais rápido)
```

---

## ✅ Vantagens

1. **Servidor sabe o estado do cliente**: Pode implementar lógica diferenciada
2. **Validação mais eficiente**: Servidor sabe qual tabela consultar
3. **Melhor rastreamento**: Logs podem indicar clientes que ainda não fizeram bootstrap
4. **Alertas opcionais**: Servidor pode alertar administradores sobre clientes sem session_token

---

## 📝 Notas Importantes

- O header `X-Token-Type` é **informativo** e **opcional** para validação
- O servidor **DEVE** sempre validar o `X-Device-Token` independente do `X-Token-Type`
- O `X-Token-Type` apenas **ajuda** o servidor a saber qual tipo de validação fazer
- Se `X-Token-Type` não for enviado, o servidor deve inferir pelo tipo de token
