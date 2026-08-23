#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Diagnostico RS-232 Invelion — testa firmware byte a byte.

Uso:
  python scripts/diagnose_invelion.py COM1
  python scripts/diagnose_invelion.py COM2 --baudrate 115200
  python scripts/diagnose_invelion.py COM1 --try-all-baudrates
"""
import argparse
import sys
import time
from typing import Optional, Tuple

try:
    import serial
except ImportError:
    print("[ERRO] Instale pyserial: pip install pyserial")
    sys.exit(1)

sys.path.insert(0, ".")
from infrastructure.serial.invelion_protocol import (  # noqa: E402
    PROBE_ADDRESSES,
    build_command,
    CMD_GET_FIRMWARE_VERSION,
    try_parse_response,
)


BAUDRATES = (115200, 57600, 38400, 19200, 9600)


def _hex(data: bytes) -> str:
    return data.hex(" ").upper() if data else "(vazio)"


def probe_once(ser: serial.Serial, address: int, wait_s: float = 0.4) -> Tuple[bytes, bytes, Optional[str]]:
    cmd = build_command(address, CMD_GET_FIRMWARE_VERSION)
    ser.reset_input_buffer()
    ser.write(cmd)
    ser.flush()

    deadline = time.time() + wait_s
    chunks: list[bytes] = []
    while time.time() < deadline:
        waiting = ser.in_waiting
        if waiting:
            chunks.append(ser.read(waiting))
            deadline = time.time() + 0.15
        else:
            time.sleep(0.02)

    rx = b"".join(chunks)
    firmware = None
    response, _ = try_parse_response(rx)
    if response and response.firmware_version:
        firmware = response.firmware_version
    return cmd, rx, firmware


def main() -> int:
    parser = argparse.ArgumentParser(description="Diagnostico firmware Invelion/E710 via RS-232")
    parser.add_argument("port", help="Porta serial, ex: COM1")
    parser.add_argument("--baudrate", type=int, default=115200, help="Baudrate (padrao 115200)")
    parser.add_argument("--try-all-baudrates", action="store_true", help="Testa varios baudrates")
    parser.add_argument("--address", action="append", help="Endereco hex/dec, ex: 0x03 ou 3")
    parser.add_argument("--rts-dtr", action="store_true", help="Ativa RTS e DTR na abertura")
    args = parser.parse_args()

    addresses = PROBE_ADDRESSES
    if args.address:
        addresses = tuple()
        for raw in args.address:
            raw = raw.strip()
            if raw.lower().startswith("0x"):
                addresses += (int(raw, 16) & 0xFF,)
            else:
                addresses += (int(raw) & 0xFF,)

    baudrates = BAUDRATES if args.try_all_baudrates else (args.baudrate,)

    print("=" * 60)
    print("DIAGNOSTICO INVELION — GetFirmwareVersion (0x72)")
    print("=" * 60)
    print(f"Porta informada : {args.port}")
    print(f"Baudrates       : {', '.join(str(b) for b in baudrates)}")
    print(f"Enderecos       : {', '.join(f'0x{a:02X}' for a in addresses)}")
    print("=" * 60)

    any_response = False
    any_firmware = False

    for baud in baudrates:
        print(f"\n--- Baudrate {baud} ---")
        try:
            ser = serial.Serial(
                port=args.port,
                baudrate=baud,
                timeout=0.1,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                rtscts=False,
            )
        except serial.SerialException as exc:
            print(f"[ERRO] Nao abriu {args.port} @ {baud}: {exc}")
            continue

        if args.rts_dtr:
            ser.rts = True
            ser.dtr = True

        time.sleep(1.0)

        for address in addresses:
            tx, rx, firmware = probe_once(ser, address)
            if rx:
                any_response = True
            if firmware:
                any_firmware = True
                print(f"  [OK] addr=0x{address:02X} firmware={firmware}")
            else:
                status = "sem resposta" if not rx else "resposta sem firmware valido"
                print(f"  [--] addr=0x{address:02X} {status}")
            print(f"       TX: {_hex(tx)}")
            print(f"       RX: {_hex(rx)}")

        ser.close()

    print("\n" + "=" * 60)
    if any_firmware:
        print("[OK] Leitor respondeu firmware — comunicacao RS-232 OK nesta COM/baudrate.")
        print("     Use RFID_READER_ADDRESS com o endereco que funcionou.")
    elif any_response:
        print("[AVISO] Houve bytes na serial, mas nao parsearam como firmware Invelion.")
        print("        Pode ser COM errada, baudrate errado ou protocolo diferente.")
    else:
        print("[ERRO] ZERO bytes recebidos em todos os testes.")
        print()
        print("Se o demo Invelion tambem mostra 'conectado' sem firmware:")
        print("  1. COM errada — teste COM1 e COM2 (so uma tem o cabo RS-232)")
        print("  2. Cabo — use cabo serial cruzado (null modem) DB9")
        print("  3. Alimentacao — leitor precisa 12V ligado (LED/placa ativa)")
        print("  4. DIP — endereco pode ser 0x03 (chaves 7-8 ON na sua foto)")
        print("  5. Demo — RS232, 115200, mesma COM do cabo")
        print("  6. Tente: python scripts/diagnose_invelion.py COMx --rts-dtr")
    print("=" * 60)

    return 0 if any_firmware else 1


if __name__ == "__main__":
    sys.exit(main())
