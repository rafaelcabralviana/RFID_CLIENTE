# Fluxo de Autenticação - Sistema de Tokens

## 🔐 Como Funciona

Este documento explica o fluxo completo de autenticação usando token padrão inicial e token aleatório de sessão.

---

## 📋 Resumo do Fluxo

### **Primeira Vez em Cada Máquina:**

1. ✅ Cliente não tem `session_token` no banco SQLite
2. ✅ Cliente usa `bootstrap_token` (token padrão inicial) para conectar
3. ✅ Cliente faz bootstrap enviando token padrão ao servidor
4. ✅ Servidor valida e retorna `session_token` (aleatório, único)
5. ✅ Cliente salva `session_token` no banco SQLite
6. ✅ **A partir de agora: usa APENAS o token aleatório**

### **Próximas Execuções (Mesma Máquina):**

1. ✅ Cliente lê `session_token` do banco SQLite
2. ✅ Cliente usa **APENAS** `session_token` nas requisições
3. ✅ Token padrão inicial **NÃO é mais usado** nas requisições normais
4. ✅ Se `session_token` expirar → faz bootstrap novamente

---

## 🔄 Fluxo Detalhado

### **Execução 1: Primeira Vez na Máquina**

```
┌─────────────────────────────────────────────────────────┐
│ 1. Cliente inicia (python main.py)                     │
└─────────────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────────────┐
│ 2. Verifica banco SQLite                                │
│    - Não tem session_token                              │
│    - Tem bootstrap_token (token padrão)                 │
└─────────────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────────────┐
│ 3. Faz Bootstrap                                         │
│    POST /api/rfid/dispositivo/bootstrap/                │
│    Headers: X-Bootstrap-Token: <token_padrão>           │
│    Body: {device_id, antenna_id, script_hash}           │
└─────────────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────────────┐
│ 4. Servidor valida e responde:                          │
│    {                                                     │
│      "session_token": "sess_abc123...",  ← ALEATÓRIO   │
│      "expires_at": "2024-01-20T10:00:00Z"              │
│    }                                                     │
└─────────────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────────────┐
│ 5. Cliente salva session_token no banco SQLite          │
│    - session_token: "sess_abc123..."                    │
│    - token_expires_at: "2024-01-20T10:00:00Z"          │
└─────────────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────────────┐
│ 6. Inicia leituras RFID                                 │
│    ✅ Todas as requisições usam session_token           │
│    ❌ Token padrão NÃO é mais usado                     │
└─────────────────────────────────────────────────────────┘
```

### **Execução 2+: Próximas Execuções**

```
┌─────────────────────────────────────────────────────────┐
│ 1. Cliente inicia                                       │
└─────────────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────────────┐
│ 2. Verifica banco SQLite                                │
│    ✅ Tem session_token válido                          │
│    ✅ Token não expirou                                 │
└─────────────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────────────┐
│ 3. Pula bootstrap (não precisa)                         │
└─────────────────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────────────────┐
│ 4. Inicia leituras RFID                                 │
│    ✅ Todas as requisições usam session_token           │
│    ❌ Token padrão NÃO é usado                          │
└─────────────────────────────────────────────────────────┘
```

---

## 🔑 Tipos de Tokens

### **1. Bootstrap Token (Token Padrão Inicial)**

- **O que é:** Token fixo/padrão fornecido pelo administrador
- **Onde fica:** Banco SQLite (campo `bootstrap_token`) ou variável de ambiente
- **Quando é usado:** 
  - ✅ **APENAS na primeira conexão** (bootstrap)
  - ✅ Quando `session_token` expira (renovação)
  - ❌ **NÃO é usado** em requisições normais (após bootstrap)

- **Exemplo:**
  ```
  Token padrão: "Eq0HGNjscTI58qVrOEuYb8tatB4jjzVvgAilqbViq30"
  ```

### **2. Session Token (Token Aleatório)**

- **O que é:** Token único e aleatório gerado pelo servidor
- **Onde fica:** Banco SQLite (campo `session_token`)
- **Quando é usado:**
  - ✅ **SEMPRE** em requisições normais (após bootstrap)
  - ✅ Todas as leituras RFID usam este token
  - ✅ Todos os heartbeats usam este token
  - ❌ **NÃO é usado** para fazer bootstrap (apenas para requisições)

- **Exemplo:**
  ```
  Token aleatório: "sess_a1b2c3d4e5f6789012345678901234567890abcdef..."
  ```

---

## 📊 Requisições HTTP

### **Bootstrap (Primeira Vez) - Usa Token Padrão**

```http
POST /api/rfid/dispositivo/bootstrap/
Headers:
  X-Bootstrap-Token: Eq0HGNjscTI58qVrOEuYb8tatB4jjzVvgAilqbViq30  ← TOKEN PADRÃO
  Content-Type: application/json

Body:
{
  "device_id": "550e8400-e29b-41d4-a716-446655440000",
  "antenna_id": "ANTENA_01",
  "script_hash": "a1b2c3d4e5f6..."
}
```

### **Leituras RFID (Depois) - Usa Token Aleatório**

```http
POST /api/rfid/dispositivo/leitura/
Headers:
  X-Device-Token: sess_a1b2c3d4e5f678901234567890...  ← TOKEN ALEATÓRIO
  Content-Type: application/json

Body:
{
  "tag_rfid": "E20034120000000000000001",
  "antenna_id": "ANTENA_01",
  "timestamp": "2024-01-18T10:44:00Z"
}
```

**Nota:** O token padrão **NÃO** aparece mais nas requisições normais!

---

## 💾 Armazenamento no Banco SQLite

### **Tabela `app_config`**

| Campo | Valor | Quando é Criado | Quando é Usado |
|-------|-------|-----------------|----------------|
| `bootstrap_token` | Token padrão inicial | Primeira vez | Apenas para bootstrap |
| `session_token` | Token aleatório único | Após bootstrap | **Sempre** nas requisições |
| `device_id` | UUID único da máquina | Primeira vez | Identificação |
| `token_expires_at` | Data de expiração | Após bootstrap | Validação de expiração |

### **Exemplo no Banco:**

```
bootstrap_token: "Eq0HGNjscTI58qVrOEuYb8tatB4jjzVvgAilqbViq30"  (nunca muda)
session_token: "sess_abc123def456..."  (único desta máquina, salvo após bootstrap)
device_id: "550e8400-e29b-41d4-a716-446655440000"  (único desta máquina)
```

---

## ✅ Garantias do Sistema

1. ✅ **Primeira conexão sempre usa token padrão**
   - Token padrão é obrigatório para fazer bootstrap
   - Sem token padrão, não pode fazer bootstrap

2. ✅ **Após bootstrap, usa APENAS token aleatório**
   - `session_token` tem prioridade total
   - Token padrão não é usado em requisições normais

3. ✅ **Token aleatório único por máquina**
   - Cada PC/dispositivo recebe seu próprio token
   - Token é salvo no banco SQLite local

4. ✅ **Renovação automática se expirar**
   - Se `session_token` expirar, faz bootstrap novamente
   - Usa token padrão para renovar e recebe novo token aleatório

---

## 🔍 Verificação

### **Como Verificar Qual Token Está Sendo Usado:**

No log do programa, você verá:

**Após Bootstrap Bem-Sucedido:**
```
[OK] Bootstrap concluído com sucesso!
[OK] Token ALEATÓRIO recebido do servidor: sess_abc123...
[OK] Token aleatório salvo no banco SQLite
[*] IMPORTANTE: A partir de agora:
    - Token PADRÃO (inicial) NÃO será mais usado
    - Todas as requisições usarão APENAS o token aleatório do banco
```

**Execuções Normais:**
```
[*] AUTENTICAÇÃO ATIVA
[*] Token usado: TOKEN ALEATÓRIO (do banco SQLite)
[*] Próximas requisições: usarão APENAS token aleatório
[*] Token padrão: NÃO será mais usado nas requisições
```

### **Verificar no Banco SQLite:**

```python
import sqlite3
conn = sqlite3.connect('rfid_config.db')
cursor = conn.cursor()

# Verifica tokens
cursor.execute("SELECT config_key, config_value FROM app_config WHERE config_key LIKE '%token%'")
for row in cursor.fetchall():
    print(f"{row[0]}: {row[1][:30]}..." if len(row[1]) > 30 else f"{row[0]}: {row[1]}")

conn.close()
```

---

## 🎯 Resumo Final

**✅ Primeira vez:**
- Conecta com token padrão inicial
- Recebe token aleatório do servidor
- Salva token aleatório no banco

**✅ Depois:**
- Usa APENAS token aleatório do banco
- Token padrão inicial não é mais usado
- Todas as requisições usam token aleatório

**✅ Segurança:**
- Token padrão só serve para bootstrap
- Cada máquina tem token aleatório único
- Tokens podem expirar e renovar automaticamente
