# INSTRUCAO — Agente SSH no servidor (reader_config RFID)

> **Objetivo:** implementar no backend remoto a configuracao operacional do leitor UHF Invelion E710 (`reader_config`), consumida pelo cliente Python em `RFID CLIENTE`.
>
> **Base URL existente do cliente:** `https://vps63627.publiccloud.com.br/api/rfid/dispositivo/`
>
> **Regra:** nao alterar contratos ja usados (`/leitura/`, `/bootstrap/`, `/registro/`, `/heartbeat/`). Apenas estender.

---

## 0) PRE-FLIGHT (SSH)

```bash
# Conectar
ssh usuario@vps63627.publiccloud.com.br

# Descobrir stack
whoami && pwd
ls -la /var/www /opt /home 2>/dev/null
sudo systemctl status nginx apache2 2>/dev/null | head -20
sudo systemctl status gunicorn uwsgi 2>/dev/null | head -20

# Achar projeto Django/Flask
sudo grep -r "dispositivo/leitura" /var/www /opt /home 2>/dev/null | head -20
sudo grep -r "rfid" /etc/nginx/sites-enabled 2>/dev/null
find /var/www /opt -name "manage.py" -o -name "wsgi.py" 2>/dev/null | head -20
```

**Anotar:**
- `PROJECT_ROOT` (onde esta manage.py ou app principal)
- `VENV` (caminho do virtualenv)
- `SERVICE` (gunicorn/uwsgi unit name)
- `DB` (postgres/mysql/sqlite)

---

## 1) CONTRATO API (espelho exato do cliente Python)

### Headers obrigatorios (todas as rotas)

| Header | Valor |
|--------|-------|
| `Content-Type` | `application/json` |
| `X-Device-Token` | token bootstrap ou session |
| `X-Token-Type` | `bootstrap` ou `session` |
| `X-Request-ID` | string curta (opcional log) |

### Rotas

| Metodo | Path | Uso |
|--------|------|-----|
| POST | `/api/rfid/dispositivo/leitura/` | tag lida (ja existe) |
| POST | `/api/rfid/dispositivo/bootstrap/` | auth + opcional reader_config |
| POST | `/api/rfid/dispositivo/registro/` | cadastro hardware + config aplicada |
| POST | `/api/rfid/dispositivo/heartbeat/` | online + sync config |
| **GET** | **`/api/rfid/dispositivo/config/`** | **NOVO — cliente busca config** |
| **PATCH** | **`/api/rfid/dispositivo/config/`** | **NOVO — painel admin altera config** |

Query GET/PATCH: `?device_id=<uuid>`

---

## 2) SCHEMA `reader_config` (JSON)

Campos que o cliente aceita (`domain/entities/reader_config.py`):

```json
{
  "config_version": "2026-07-07T01",
  "freq_region": "FCC",
  "rf_link_profile": 1,
  "output_power_dbm": 30,
  "antenna_ports": 16,
  "work_antenna": 15,
  "auto_scan_antenna": false,
  "active_antennas": [16],
  "inventory_mode": "realtime",
  "inventory_interval": 0.15,
  "inventory_repeat": 1,
  "reader_mode": "auto",
  "reader_address": null
}
```

### Validacao servidor

| Campo | Tipo | Regras |
|-------|------|--------|
| config_version | string | obrigatorio; mudar para forcar push ao cliente |
| freq_region | enum | FCC, ETSI, CHN |
| rf_link_profile | int | 0-3 |
| output_power_dbm | int | 20-33 |
| antenna_ports | int | 1, 4, 8, 16 |
| work_antenna | int | 0..(antenna_ports-1) |
| auto_scan_antenna | bool | |
| active_antennas | int[] | SMA 1-based; se preenchido, cliente usa active_antennas[0] |
| inventory_mode | string | realtime (unico suportado hoje) |
| inventory_interval | float | 0.05-2.0 |
| inventory_repeat | int | 1-255 |

### Default recomendado (E710 16 portas, antena SMA16 como no UHFDemo)

```json
{
  "config_version": "default-v1",
  "freq_region": "FCC",
  "rf_link_profile": 1,
  "output_power_dbm": 30,
  "antenna_ports": 16,
  "work_antenna": 15,
  "auto_scan_antenna": false,
  "active_antennas": [16],
  "inventory_mode": "realtime",
  "inventory_interval": 0.15,
  "inventory_repeat": 1,
  "reader_mode": "auto"
}
```

---

## 3) BANCO DE DADOS

### Tabela nova: `rfid_device_reader_config`

```sql
CREATE TABLE rfid_device_reader_config (
    id              BIGSERIAL PRIMARY KEY,
    device_id       UUID NOT NULL UNIQUE,
    antenna_id      VARCHAR(64),
    config_version  VARCHAR(128) NOT NULL,
    config_json     JSONB NOT NULL,
    applied_json    JSONB,
    applied_status  VARCHAR(32),
    applied_at      TIMESTAMPTZ,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_rfid_reader_cfg_antenna ON rfid_device_reader_config(antenna_id);
```

### Tabela log opcional: `rfid_device_config_history`

```sql
CREATE TABLE rfid_device_config_history (
    id          BIGSERIAL PRIMARY KEY,
    device_id   UUID NOT NULL,
    config_version VARCHAR(128),
    source      VARCHAR(32),  -- admin|heartbeat|register|bootstrap
    payload     JSONB,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

**Regra de negocio:**
- Chave primaria logica = `device_id` (UUID enviado pelo cliente)
- `antenna_id` = ANTENA_01 (identificador hub, nao SMA fisica)
- Ao salvar no admin: incrementar `config_version` (ex: ISO timestamp)

---

## 4) IMPLEMENTACAO DJANGO (se stack for Django)

> Ajustar `APP_NAME` e paths apos descoberta no passo 0.

### 4.1 Model (`rfid/models.py`)

```python
from django.db import models
import uuid

class DeviceReaderConfig(models.Model):
    device_id = models.UUIDField(unique=True, db_index=True)
    antenna_id = models.CharField(max_length=64, blank=True, null=True)
    config_version = models.CharField(max_length=128)
    config_json = models.JSONField()
    applied_json = models.JSONField(null=True, blank=True)
    applied_status = models.CharField(max_length=32, blank=True, null=True)
    applied_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "rfid_device_reader_config"
```

### 4.2 Serializer

```python
DEFAULT_READER_CONFIG = {
    "config_version": "default-v1",
    "freq_region": "FCC",
    "rf_link_profile": 1,
    "output_power_dbm": 30,
    "antenna_ports": 16,
    "work_antenna": 15,
    "auto_scan_antenna": False,
    "active_antennas": [16],
    "inventory_mode": "realtime",
    "inventory_interval": 0.15,
    "inventory_repeat": 1,
    "reader_mode": "auto",
}

def get_or_create_config(device_id, antenna_id=None):
    obj, created = DeviceReaderConfig.objects.get_or_create(
        device_id=device_id,
        defaults={
            "antenna_id": antenna_id,
            "config_version": DEFAULT_READER_CONFIG["config_version"],
            "config_json": DEFAULT_READER_CONFIG,
        },
    )
    return obj
```

### 4.3 View GET/PATCH `/config/`

```python
@api_view(["GET", "PATCH"])
def device_config(request):
    device_id = request.GET.get("device_id") or request.data.get("device_id")
    if not device_id:
        return Response({"erro": "device_id obrigatorio"}, status=400)
    # autenticar X-Device-Token (mesma funcao das outras rotas)
    obj = get_or_create_config(device_id)
    if request.method == "GET":
        return Response({"reader_config": obj.config_json, "config_version": obj.config_version})
    # PATCH — admin/painel
    body = request.data.get("reader_config") or request.data
    body["config_version"] = request.data.get("config_version") or timezone.now().isoformat()
    obj.config_json = body
    obj.config_version = body["config_version"]
    obj.save()
    return Response({"ok": True, "reader_config": obj.config_json})
```

### 4.4 Estender rotas existentes

**Bootstrap response** — adicionar dentro de `dados`:

```python
"dados": {
    "session_token": "...",
    "expires_in": 86400,
    "reader_config": obj.config_json,
}
```

**Registro POST** — salvar `dispositivo.reader_config_aplicada`:

```python
applied = payload.get("dispositivo", {}).get("reader_config_aplicada")
if applied:
    obj.applied_json = applied
    obj.applied_status = applied.get("applied_status")
    obj.applied_at = parse_iso(applied.get("applied_at"))
    obj.save()
```

**Registro response:**

```python
return {"ok": True, "dados": {"reader_config": obj.config_json}}
```

**Heartbeat POST** — receber:

```json
{
  "antenna_id": "ANTENA_01",
  "status": "online",
  "leitor_serial": {...},
  "reader_config_applied": {...},
  "reader_config_version": "..."
}
```

**Heartbeat response** — retornar config se versao servidor > versao cliente:

```python
client_ver = request.data.get("reader_config_version")
if client_ver != obj.config_version:
    return {"status": "online", "reader_config": obj.config_json}
return {"status": "online"}
```

### 4.5 urls.py

```python
path("dispositivo/config/", device_config, name="rfid-device-config"),
```

### 4.6 Migracao

```bash
cd $PROJECT_ROOT
source $VENV/bin/activate
python manage.py makemigrations rfid
python manage.py migrate
sudo systemctl restart $SERVICE
```

---

## 5) TEMPLATE ADMIN (painel web)

Criar pagina simples: `/admin/rfid/dispositivo/<device_id>/config/`

Campos do formulario (espelho UHFDemo):

| Campo UI | JSON |
|----------|------|
| Regiao RF | freq_region (select FCC/ETSI/CHN) |
| Perfil RF | rf_link_profile (0-3) |
| Potencia dBm | output_power_dbm (20-33) |
| Portas antena | antenna_ports (16) |
| Antena SMA trabalho | work_antenna (0-15) → exibir "SMA {n+1}" |
| Auto-scan antena | auto_scan_antenna (checkbox) |
| Antenas ativas | active_antennas (multi-select 1-16) |
| Modo inventario | inventory_mode (readonly realtime) |
| Intervalo (s) | inventory_interval |
| Repeat | inventory_repeat |

**Ao salvar:** gerar novo `config_version = datetime.utcnow().isoformat()`.

Template minimo (Bootstrap):

```html
<form method="post">
  {% csrf_token %}
  {{ form.as_p }}
  <button type="submit">Salvar e enviar ao leitor</button>
</form>
<p>Versao atual: {{ config.config_version }}</p>
<p>Ultima aplicacao: {{ config.applied_status }} em {{ config.applied_at }}</p>
```

---

## 6) TESTES CURL (no servidor ou local)

Substituir `TOKEN` e `DEVICE_ID`.

```bash
BASE="https://vps63627.publiccloud.com.br/api/rfid/dispositivo"
TOKEN="..."
DEVICE_ID="00000000-0000-0000-0000-000000000001"

# GET config
curl -sS "$BASE/config/?device_id=$DEVICE_ID" \
  -H "X-Device-Token: $TOKEN" \
  -H "X-Token-Type: session" | jq .

# PATCH config (admin)
curl -sS -X PATCH "$BASE/config/?device_id=$DEVICE_ID" \
  -H "Content-Type: application/json" \
  -H "X-Device-Token: $TOKEN" \
  -d '{
    "config_version": "2026-07-07T20:00:00",
    "reader_config": {
      "freq_region": "FCC",
      "output_power_dbm": 30,
      "work_antenna": 15,
      "active_antennas": [16],
      "inventory_interval": 0.15
    }
  }' | jq .

# Heartbeat simulado
curl -sS -X POST "$BASE/heartbeat/" \
  -H "Content-Type: application/json" \
  -H "X-Device-Token: $TOKEN" \
  -d "{
    \"antenna_id\": \"ANTENA_01\",
    \"status\": \"online\",
    \"reader_config_version\": \"old-version\",
    \"reader_config_applied\": {\"config_version\":\"old-version\",\"applied_status\":\"ok\"}
  }" | jq .
```

**Esperado:** heartbeat retorna `reader_config` quando `reader_config_version` != versao no banco.

---

## 7) CHECKLIST POS-DEPLOY

- [ ] GET `/config/?device_id=` retorna 200 + `reader_config`
- [ ] PATCH `/config/` persiste e incrementa `config_version`
- [ ] Bootstrap inclui `dados.reader_config` (opcional mas recomendado)
- [ ] Registro salva `reader_config_aplicada` recebida do cliente
- [ ] Registro responde com `reader_config` desejada
- [ ] Heartbeat retorna nova config quando versao difere
- [ ] Cliente Python loga: `[OK] Config do servidor atualizada: ...`
- [ ] Cliente reaplica no E710 sem reiniciar (heartbeat ~30s)
- [ ] Template admin editavel para operador

---

## 8) ORDEM DE EXECUCAO DO AGENTE

1. SSH + descobrir stack (secao 0)
2. Criar migration/tabela (secao 3)
3. Implementar GET/PATCH `/config/` (secao 4.3)
4. Estender bootstrap/registro/heartbeat (secao 4.4)
5. Criar template admin (secao 5)
6. Restart servico + curl tests (secao 6)
7. Validar com cliente real Windows (`python main.py COM1`)

---

## 9) NAO IMPLEMENTAR AINDA (fase 2)

- `inventory_mode: fast_switch` (cmd 0x8A multi-antena como UHFDemo Multi)
- Potencia individual por SMA (`per_antenna_dbm`)
- Frequencia custom fora FCC/ETSI/CHN presets

---

## 10) PROMPT CURTO (colar no agente SSH)

```
Voce esta no servidor vps63627. Implemente reader_config para API RFID em /api/rfid/dispositivo/.

Siga docs/INSTRUCAO_SERVIDOR_READER_CONFIG.md deste repositorio (ou instrucoes abaixo).

1) Descubra PROJECT_ROOT, venv e servico web.
2) Crie tabela rfid_device_reader_config (device_id UUID, config_json JSONB, config_version).
3) Crie GET e PATCH /api/rfid/dispositivo/config/?device_id=
4) Estenda POST /registro/ e /heartbeat/ para ler/gravar reader_config_aplicada e retornar reader_config quando config_version diferir.
5) Crie formulario admin para editar freq_region, output_power_dbm, work_antenna (SMA16=15), active_antennas, inventory_interval.
6) Teste com curl. Default: FCC, 30dBm, work_antenna=15, active_antennas=[16].

Contrato JSON identico ao cliente Python (ReaderConfig). Headers: X-Device-Token, X-Token-Type.
```
