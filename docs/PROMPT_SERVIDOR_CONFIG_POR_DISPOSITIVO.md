# PROMPT — Configuração por dispositivo (servidor RFID)

> **Enviar este documento ao agente/desenvolvedor do servidor.**  
> **Base URL:** `https://vps63627.publiccloud.com.br/api/rfid/dispositivo/`  
> **Cliente:** Python `RFID CLIENTE` (Invelion E710, 16 portas SMA)

---

## 1) Objetivo

Implementar e corrigir o painel/API para que **cada dispositivo cadastrado** (`device_id` UUID) tenha **sua própria** `reader_config` salva no servidor — **não** uma configuração global única.

O cliente Python:

1. Autentica com `device_id` + token (bootstrap → session)
2. Busca config **do dispositivo** via `GET /config/?device_id=`
3. Recebe config atualizada em `POST /registro/`, `POST /heartbeat/` e bootstrap
4. Aplica no leitor serial e confirma com `reader_config_applied`

---

## 2) Correção obrigatória no painel (UI)

### Remover campo texto "ANTENA SMA"

O campo numérico **"ANTENA SMA"** deve ser **removido** do formulário.

### Fonte única: flags "ANTENAS ATIVAS (conforme portas)"

Os botões **SMA1 … SMA16** são a **única** forma de definir quais antenas estão ativas.

| UI (painel) | JSON enviado ao cliente |
|-------------|-------------------------|
| SMA16 selecionado | `"active_antennas": [16]` |
| SMA1 e SMA3 selecionados | `"active_antennas": [1, 3]` |
| Nenhum selecionado | **erro de validação** (obrigatório ≥ 1) |

### Campo derivado (não editável no painel)

O servidor pode calcular internamente para compatibilidade:

```text
work_antenna = active_antennas[0] - 1    // índice 0-based (SMA16 → 15)
```

**Não** exibir `work_antenna` como campo editável separado no painel.

---

## 3) Modelo de dados (1 registro por dispositivo)

### Tabela sugerida: `rfid_device_reader_config`

| Coluna | Tipo | Descrição |
|--------|------|-----------|
| `id` | PK | |
| `device_id` | UUID UNIQUE FK | **Vincula ao dispositivo cadastrado** |
| `antenna_id` | string | ex.: `ANTENA_01` (hub lógico) |
| `config_json` | JSONB | schema `reader_config` abaixo |
| `config_version` | string | timestamp ISO ou semver; **muda a cada save** |
| `applied_config_json` | JSONB nullable | última config confirmada pelo cliente |
| `applied_at` | datetime nullable | |
| `applied_status` | string | `pending`, `ok`, `error` |
| `updated_at` | datetime | |

**Regra:** `device_id` é a chave. Dois PCs com o mesmo `device_id` compartilham config; PCs diferentes têm configs independentes.

---

## 4) Schema `reader_config` (JSON completo)

```json
{
  "config_version": "2026-07-08T01:55:55",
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

### Campos e validação

| Campo | Tipo | Regras |
|-------|------|--------|
| `config_version` | string | **obrigatório**; gerar novo a cada "Salvar e enviar" |
| `freq_region` | enum | `FCC`, `ETSI`, `CHN` |
| `rf_link_profile` | int | 0–3 |
| `output_power_dbm` | int | 20–33 |
| `antenna_ports` | int | 1, 4, 8 ou 16 |
| **`active_antennas`** | int[] | **obrigatório**; valores 1..`antenna_ports`; SMA1-based |
| `work_antenna` | int | derivado: `active_antennas[0]-1` |
| `auto_scan_antenna` | bool | default `false` |
| `inventory_mode` | string | `realtime` (único suportado hoje) |
| `inventory_interval` | float | 0.05–2.0 |
| `inventory_repeat` | int | 1–255 |
| `reading_dedupe_enabled` | bool | default `true` |
| `presence_absent_seconds` | float | ≥ 5 |
| `presence_absent_miss_polls` | int | ≥ 1 |

### Default ao cadastrar dispositivo novo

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

## 5) Endpoints (contrato com o cliente)

### GET `/api/rfid/dispositivo/config/?device_id=<uuid>`

**Headers:** `X-Device-Token`, `X-Token-Type: session`

**Resposta 200:**

```json
{
  "reader_config": { "...schema acima..." },
  "config_version": "2026-07-08T01:55:55",
  "device_id": "127abab5-803d-4974-944a-7725401ee134"
}
```

**404** se `device_id` não cadastrado.

---

### PATCH `/api/rfid/dispositivo/config/?device_id=<uuid>`

Usado pelo **painel admin** ao clicar "Salvar e enviar".

**Body:**

```json
{
  "reader_config": {
    "active_antennas": [16],
    "freq_region": "FCC",
    "output_power_dbm": 30,
    "antenna_ports": 16,
    "auto_scan_antenna": false,
    "reading_dedupe_enabled": true,
    "inventory_interval": 0.15,
    "inventory_repeat": 1,
    "presence_absent_seconds": 20.0,
    "presence_absent_miss_polls": 8
  }
}
```

**Servidor deve:**

1. Validar `active_antennas` (não aceitar campo texto SMA separado)
2. Calcular `work_antenna = active_antennas[0] - 1`
3. Gerar **novo** `config_version` (ex.: timestamp ISO UTC)
4. Persistir em `rfid_device_reader_config` WHERE `device_id = ?`
5. Marcar `applied_status = pending`

**Resposta:**

```json
{
  "ok": true,
  "reader_config": { "...completo..." },
  "config_version": "2026-07-08T02:00:00"
}
```

---

### POST `/api/rfid/dispositivo/heartbeat/`

**Body (cliente envia):**

```json
{
  "device_id": "127abab5-803d-4974-944a-7725401ee134",
  "antenna_id": "ANTENA_01",
  "status": "online",
  "serial_port": "COM1",
  "baudrate": 115200,
  "reader_config_version": "2026-07-08T01:55:55",
  "reader_config_applied": {
    "config_version": "2026-07-08T01:55:55",
    "applied_status": "ok",
    "active_antennas": [16],
    "work_antenna": 15
  }
}
```

**Servidor deve:**

1. Salvar `reader_config_applied` em `applied_config_json` / `applied_at`
2. Se `reader_config_version` ≠ versão no banco → retornar config nova:

```json
{
  "status": "online",
  "reader_config": { "...config desejada do device..." }
}
```

---

### POST `/api/rfid/dispositivo/registro/`

Ao registrar hardware, retornar config do `device_id`:

```json
{
  "ok": true,
  "dados": {
    "reader_config": { "..." }
  }
}
```

Salvar `dispositivo.reader_config_aplicada` recebida do cliente.

---

### POST `/api/rfid/dispositivo/bootstrap/`

Opcional: incluir `dados.reader_config` se já existir registro para o `device_id`.

---

## 6) Fluxo completo

```
[Painel] PATCH /config/?device_id=X  →  salva active_antennas=[16], nova config_version
                ↓
[Cliente] GET /config/?device_id=X   →  baixa reader_config
                ↓
[Cliente] aplica no leitor E710      →  SetWorkAntenna SMA16
                ↓
[Cliente] POST /heartbeat/           →  reader_config_applied status=ok
                ↓
[Painel] status "Aplicada" / verde   →  applied_at preenchido
```

**Intervalo:** cliente verifica heartbeat a cada ~30s; após save no painel, cliente recebe em até 30s (ou imediato no próximo GET).

---

## 7) O que NÃO fazer

- **Não** usar config global única para todos os dispositivos
- **Não** manter campo "ANTENA SMA" texto no painel (usar só flags)
- **Não** enviar `work_antenna: 0` com `active_antennas: [16]` (inconsistente)
- **Não** reutilizar `config_version` após alteração no painel
- **Não** ignorar `device_id` no GET/PATCH (sempre filtrar por dispositivo)

---

## 8) Checklist de aceite

- [ ] Painel sem campo texto "ANTENA SMA"; só flags SMA1–SMA16
- [ ] Save gera nova `config_version` e vincula ao `device_id`
- [ ] GET `/config/?device_id=` retorna config **daquele** dispositivo
- [ ] Heartbeat retorna `reader_config` quando versão difere
- [ ] Registro retorna `reader_config` e grava `reader_config_aplicada`
- [ ] `active_antennas: [16]` → cliente aplica SMA16 e reporta porta 16 nas leituras
- [ ] Dois `device_id` diferentes podem ter configs diferentes

---

## 9) Prompt curto (copiar e colar para o agente SSH)

```
Implemente/corrija reader_config POR DISPOSITIVO na API RFID.

Base: https://vps63627.publiccloud.com.br/api/rfid/dispositivo/

1. Tabela rfid_device_reader_config com FK device_id (UUID único por dispositivo cadastrado).

2. REMOVER do painel o campo texto "ANTENA SMA". Usar APENAS os flags "ANTENAS ATIVAS" (SMA1-SMA16) → salvar como active_antennas: [16] etc. Calcular work_antenna = active_antennas[0]-1 no backend.

3. GET e PATCH /config/?device_id=<uuid> — config isolada por dispositivo, não global.

4. PATCH gera nova config_version (timestamp ISO) a cada "Salvar e enviar".

5. POST /heartbeat/ — receber device_id + reader_config_applied; retornar reader_config se reader_config_version != banco.

6. POST /registro/ — retornar dados.reader_config do device_id; persistir reader_config_aplicada.

Schema JSON: ver docs/PROMPT_SERVIDOR_CONFIG_POR_DISPOSITIVO.md no repo cliente.

Default novo device: antenna_ports=16, active_antennas=[16], work_antenna=15, auto_scan_antenna=false, reading_dedupe_enabled=true.
```

---

## 10) Referência cliente (já implementado)

| Arquivo | Função |
|---------|--------|
| `domain/entities/reader_config.py` | Schema + `sync_work_antenna_from_active()` |
| `infrastructure/config/reader_config_store.py` | Cache SQLite + merge servidor |
| `infrastructure/api/http_api_client.py` | GET `/config/`, heartbeat com `device_id` |
| `main.py` | Sync após bootstrap por `device_id` |
| `presentation/cli.py` | Aplica config em heartbeat ~30s |

O cliente deriva `work_antenna` de `active_antennas[0]` automaticamente. O servidor deve enviar `active_antennas` correto nos flags do painel.
