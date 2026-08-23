# PROMPT — Adaptar servidor às mudanças do cliente RFID (Jul/2026)

> **Copie e cole este prompt inteiro para o agente conectado ao servidor** (`vps63627.publiccloud.com.br`).

---

## Contexto

O cliente Python **RFID CLIENTE** (Invelion E710, 16 portas SMA, RS-232 COM1 @ 115200) foi atualizado. O servidor precisa ser adaptado para **espelhar o contrato atual** do cliente.

**Base URL:** `https://vps63627.publiccloud.com.br/api/rfid/dispositivo/`

**Regra:** não quebrar rotas existentes (`/leitura/`, `/bootstrap/`, `/registro/`, `/heartbeat/`). Apenas estender/corrigir.

---

## 1) Configuração POR DISPOSITIVO (obrigatório)

Cada `device_id` (UUID) cadastrado deve ter **sua própria** `reader_config` no banco — **não** config global única.

| Chave | Tipo | Descrição |
|-------|------|-----------|
| `device_id` | UUID | FK do dispositivo cadastrado |
| `config_json` | JSONB | schema `reader_config` abaixo |
| `config_version` | string | muda a cada "Salvar e enviar" |
| `applied_config_json` | JSONB | última config confirmada pelo cliente |
| `applied_at` | datetime | |
| `applied_status` | string | `pending`, `ok`, `error` |

---

## 2) MUDANÇA CRÍTICA NO PAINEL — Antenas

### REMOVER
- Campo texto **"ANTENA SMA"** (input numérico isolado)

### MANTER como única fonte
- Flags **"ANTENAS ATIVAS (conforme portas)"** → SMA1 … SMA16

### Regra no backend ao salvar
```python
active_antennas = [1, 3, 16]  # SMA marcadas (1-based)
work_antenna = active_antennas[0] - 1  # derivado, NÃO editável no painel
```

**Validação:**
- `active_antennas` obrigatório, mínimo 1 porta
- cada valor entre `1` e `antenna_ports`
- **não** aceitar `work_antenna` do formulário se conflitar com `active_antennas[0]-1`

---

## 3) Schema `reader_config` completo (cliente Python)

```json
{
  "config_version": "2026-07-09T15:30:00",
  "freq_region": "FCC",
  "rf_link_profile": 1,
  "output_power_dbm": 30,
  "antenna_ports": 16,
  "active_antennas": [16],
  "work_antenna": 15,
  "auto_scan_antenna": false,
  "inventory_mode": "realtime",
  "inventory_interval": 0.15,
  "inventory_repeat": 1,
  "reading_dedupe_enabled": true,
  "presence_absent_seconds": 20.0,
  "presence_absent_miss_polls": 8,
  "reader_mode": "auto",
  "reader_address": null
}
```

### Campos — validação servidor

| Campo | Tipo | Regras |
|-------|------|--------|
| `config_version` | string | **obrigatório**; novo timestamp ISO a cada save |
| `freq_region` | enum | `FCC`, `ETSI`, `CHN` |
| `rf_link_profile` | int | 0–3 |
| `output_power_dbm` | int | 20–33 |
| `antenna_ports` | int | 1, 4, 8 ou 16 |
| **`active_antennas`** | int[] | **fonte da verdade**; SMA 1-based; ≥1 item |
| `work_antenna` | int | **derivado**: `active_antennas[0] - 1` |
| `auto_scan_antenna` | bool | default `false` |
| `inventory_mode` | string | `realtime` ou `multi` / `fast_switch` |
| `inventory_interval` | float | 0.05–2.0 (segundos; no Multi vira ms no cmd 0x8A) |
| `inventory_repeat` | int | 1–255 |
| `reading_dedupe_enabled` | bool | default `true` |
| `presence_absent_seconds` | float | ≥ 5 |
| `presence_absent_miss_polls` | int | ≥ 1 |

---

## 4) Modo de inventário — como o cliente interpreta

| Situação no `reader_config` | Comportamento do cliente |
|-----------------------------|--------------------------|
| `active_antennas` com **1 porta** | Modo **realtime** (cmd `0x89`) — só essa porta |
| `active_antennas` com **2+ portas** | Modo **Multi** (cmd `0x8A`) — leitor alterna antenas como UHFDemo |
| `inventory_mode: "multi"` ou `"fast_switch"` | Força modo Multi mesmo com 1 antena |

**Importante:** marcar todas as flags SMA1–SMA16 no painel deve gravar:
```json
"active_antennas": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]
```
**Não** gravar só `[16]` se o usuário marcou todas.

---

## 5) API — contrato atualizado

### GET `/api/rfid/dispositivo/config/?device_id=<uuid>`

**Resposta 200:**
```json
{
  "device_id": "127abab5-803d-4974-944a-7725401ee134",
  "config_version": "2026-07-09T15:30:00",
  "reader_config": { "...schema acima..." }
}
```

### PATCH `/api/rfid/dispositivo/config/?device_id=<uuid>`

Body do painel (sem campo ANTENA SMA texto):
```json
{
  "reader_config": {
    "freq_region": "FCC",
    "rf_link_profile": 1,
    "output_power_dbm": 30,
    "antenna_ports": 16,
    "active_antennas": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16],
    "auto_scan_antenna": false,
    "inventory_mode": "realtime",
    "inventory_interval": 0.15,
    "inventory_repeat": 1,
    "reading_dedupe_enabled": true,
    "presence_absent_seconds": 20.0,
    "presence_absent_miss_polls": 8
  }
}
```

**Servidor ao salvar:**
1. Validar `active_antennas`
2. Calcular `work_antenna = active_antennas[0] - 1`
3. Gerar `config_version` novo (ex.: `datetime.utcnow().isoformat()`)
4. `applied_status = "pending"`
5. Retornar `reader_config` completo

---

### POST `/api/rfid/dispositivo/heartbeat/`

**Cliente envia:**
```json
{
  "device_id": "127abab5-803d-4974-944a-7725401ee134",
  "antenna_id": "ANTENA_01",
  "status": "online",
  "serial_port": "COM1",
  "baudrate": 115200,
  "leitor_serial": {
    "firmware": "45.05.0D",
    "temperatura_c": 29
  },
  "reader_config_version": "2026-07-09T15:30:00",
  "reader_config_applied": {
    "config_version": "2026-07-09T15:30:00",
    "applied_status": "ok",
    "active_antennas": [16],
    "work_antenna": 15,
    "reading_dedupe_enabled": true
  }
}
```

**Servidor deve:**
1. Persistir `reader_config_applied` → `applied_config_json`, `applied_at`, `applied_status`
2. Se `reader_config_version` ≠ versão no banco → retornar config nova:

```json
{
  "status": "online",
  "reader_config": { "...config desejada do device..." }
}
```

---

### POST `/api/rfid/dispositivo/registro/`

Retornar config do dispositivo:
```json
{
  "ok": true,
  "dados": {
    "reader_config": { "..." }
  }
}
```

Salvar `dispositivo.reader_config_aplicada` recebida.

---

### POST `/api/rfid/dispositivo/leitura/`

**Cliente envia `antenna_port` parseado do leitor** (porta real 1–16), não valor fixo:

```json
{
  "tag_rfid": "E280691500005017AAE49EB7",
  "antenna_id": "ANTENA_01",
  "device_id": "127abab5-803d-4974-944a-7725401ee134",
  "antenna_port": 1,
  "rssi": -24,
  "timestamp": "2026-07-09T18:30:00.000Z"
}
```

**Painel de leituras:** coluna **Porta** deve exibir `antenna_port` recebido (1–16).

---

## 6) Fluxo completo

```
[Painel] PATCH /config/?device_id=X
         → active_antennas=[...flags...]
         → nova config_version
                ↓
[Cliente]  GET /config/?device_id=X  (após bootstrap)
                ↓
[Cliente]  aplica no E710:
           - 1 antena  → SetWorkAntenna + 0x89
           - 2+ antenas → 0x8A Multi (UHFDemo)
                ↓
[Cliente]  POST /heartbeat/ com reader_config_applied status=ok
                ↓
[Painel]   status "Aplicada" / verde
```

---

## 7) Defaults para dispositivo novo

```json
{
  "config_version": "default-v1",
  "freq_region": "FCC",
  "rf_link_profile": 1,
  "output_power_dbm": 30,
  "antenna_ports": 16,
  "active_antennas": [16],
  "work_antenna": 15,
  "auto_scan_antenna": false,
  "inventory_mode": "realtime",
  "inventory_interval": 0.15,
  "inventory_repeat": 1,
  "reading_dedupe_enabled": true,
  "presence_absent_seconds": 20.0,
  "presence_absent_miss_polls": 8,
  "reader_mode": "auto"
}
```

---

## 8) O que NÃO fazer

- Config global única para todos os dispositivos
- Campo texto "ANTENA SMA" no painel
- Salvar `active_antennas: [16]` quando usuário marcou SMA1–SMA16
- `work_antenna: 0` com `active_antennas: [16]` (inconsistente)
- Reutilizar `config_version` após alteração no painel
- Ignorar `device_id` no GET/PATCH `/config/`
- Forçar `antenna_port` fixo no servidor — usar o valor enviado pelo cliente

---

## 9) Checklist de aceite

- [ ] Painel sem campo "ANTENA SMA" texto; só flags SMA1–SMA16
- [ ] Save grava **todas** as flags marcadas em `active_antennas`
- [ ] `work_antenna` calculado no backend, não editável
- [ ] Config isolada por `device_id`
- [ ] GET/PATCH `/config/?device_id=` funcionando
- [ ] Heartbeat retorna `reader_config` quando versão difere
- [ ] Registro retorna `reader_config` e grava `reader_config_applied`
- [ ] Leituras mostram `antenna_port` correto (1–16) no painel
- [ ] `reading_dedupe_enabled` persistido e enviado ao cliente
- [ ] Nova `config_version` a cada save

---

## 10) Prompt curto (copiar para o agente SSH)

```
Adapte o backend RFID em /api/rfid/dispositivo/ às mudanças do cliente Python (Jul/2026).

MUDANÇAS OBRIGATÓRIAS:

1. reader_config POR device_id (tabela rfid_device_reader_config), não config global.

2. PAINEL: remover campo texto "ANTENA SMA". Usar APENAS flags "ANTENAS ATIVAS" SMA1-SMA16.
   Salvar como active_antennas: [1,2,...,16] conforme flags marcados.
   Calcular work_antenna = active_antennas[0] - 1 no backend (não editável).

3. GET/PATCH /config/?device_id=<uuid> — retornar/salvar reader_config do dispositivo.
   Nova config_version (ISO timestamp) a cada save. applied_status=pending após save.

4. POST /heartbeat/: receber device_id + reader_config_applied + reader_config_version.
   Salvar applied. Se versão diferir, retornar reader_config nova.

5. POST /registro/: retornar dados.reader_config do device_id.

6. POST /leitura/: aceitar antenna_port 1-16 do cliente (porta real parseada do leitor).
   Exibir na coluna Porta do painel.

7. Campos reader_config: freq_region, rf_link_profile, output_power_dbm, antenna_ports,
   active_antennas, work_antenna (derivado), auto_scan_antenna, inventory_mode,
   inventory_interval, inventory_repeat, reading_dedupe_enabled,
   presence_absent_seconds, presence_absent_miss_polls.

8. Cliente usa modo Multi (0x8A) quando active_antennas tem 2+ portas.
   Garantir que painel grava TODAS as flags marcadas, não só [16].

Default novo device: antenna_ports=16, active_antennas=[16], work_antenna=15,
auto_scan_antenna=false, reading_dedupe_enabled=true, inventory_interval=0.15.

Schema e exemplos completos: ver docs/PROMPT_SERVIDOR_ADAPTAR_MUDANCAS_CLIENTE.md no repo cliente.
```

---

## 11) Referência — arquivos no cliente Python

| Arquivo | Função |
|---------|--------|
| `domain/entities/reader_config.py` | Schema + `active_antennas` fonte da verdade |
| `infrastructure/config/reader_config_store.py` | Sync SQLite + merge servidor |
| `infrastructure/serial/invelion_protocol.py` | Modo realtime 0x89 e Multi 0x8A |
| `infrastructure/serial/serial_rfid_reader.py` | Aplica config no leitor |
| `infrastructure/api/http_api_client.py` | GET /config/, heartbeat, leitura |
| `presentation/cli.py` | Heartbeat ~30s, aplica config do servidor |
