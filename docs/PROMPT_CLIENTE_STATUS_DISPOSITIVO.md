# Telemetria no Heartbeat — RFID CLIENTE

## Objetivo

Enviar telemetria operacional no `POST /heartbeat/` (a cada 30 s) para alimentar o painel **Status Dispositivo** no servidor.

## Endpoint

`POST https://vps63627.publiccloud.com.br/api/rfid/dispositivo/heartbeat/`

## Headers

- `Content-Type: application/json`
- `X-Device-Token`: session token
- `X-Token-Type`: session

## Payload

```json
{
  "antenna_id": "ANTENA_01",
  "status": "online",
  "serial_port": "COM1",
  "baudrate": 115200,
  "leitor_serial": {
    "fabricante": "Invelion",
    "modelo": "E710",
    "firmware": "45.05.0D",
    "chip": "Impinj E710",
    "serial": "USB-SERIAL-XXX",
    "temperatura_c": 42
  },
  "reader_config_version": "default-v1",
  "reader_config_applied": { }
}
```

## Implementacao no cliente

| Componente | Arquivo |
|------------|---------|
| Coleta telemetria | `infrastructure/serial/reader_telemetry.py` |
| Temperatura cmd 0x7B | `infrastructure/serial/invelion_protocol.py` |
| POST heartbeat | `infrastructure/api/http_api_client.py` |
| Loop 30 s | `presentation/cli.py` |

## Comportamento

- A cada heartbeat: `GetReaderTemperature` (0x7B) no E710 quando modo Invelion.
- Firmware vem do bootstrap inicial (`FirmwareInfo`).
- Serial: `device_info.reader_serial` ou USB serial do adaptador.
- Se temperatura indisponivel: heartbeat segue sem `temperatura_c`.
- Lock serial (`io_lock`) evita conflito com inventario 0x89.

## Log esperado

```
[2026-07-07 23:58:00] [OK] Heartbeat enviado — COM1 @ 115200 | temp=42.0°C | firmware=45.05.0D
```
