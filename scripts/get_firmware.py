#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""GetFirmwareVersion E710 — equivalente ao botao do UHFDemo V5.3.

Uso:
  python scripts/get_firmware.py COM1
  python scripts/get_firmware.py COM2 --address 0xFF
"""
import argparse
import sys
import time

try:
    import serial
except ImportError:
    print("[ERRO] pip install pyserial")
    sys.exit(1)

sys.path.insert(0, ".")
from infrastructure.serial.invelion_protocol import (  # noqa: E402
    PROBE_ADDRESSES,
    discover_firmware,
    get_firmware_version,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="GetFirmwareVersion (0x72) UHFDemo E710")
    parser.add_argument("port", help="COM1, COM2, etc.")
    parser.add_argument("--baudrate", type=int, default=115200)
    parser.add_argument("--address", help="Endereco fixo, ex: FF ou 0x03")
    parser.add_argument("--timeout", type=float, default=0.6)
    args = parser.parse_args()

    try:
        ser = serial.Serial(
            port=args.port,
            baudrate=args.baudrate,
            timeout=0.1,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
        )
    except serial.SerialException as exc:
        print(f"[ERRO] {exc}")
        return 1

    time.sleep(1.0)
    info = None
    if args.address:
        raw = args.address.strip()
        addr = int(raw, 16) if raw.lower().startswith("0x") else int(raw)
        info = get_firmware_version(ser, addr & 0xFF, timeout=args.timeout)
    else:
        info = discover_firmware(ser, timeout=args.timeout)

    ser.close()

    if not info:
        print("[ERRO] Sem resposta GetFirmwareVersion (0x72)")
        print("No UHFDemo: selecione E710, RS232, 115200, Connect, GetFirmwareVersion")
        return 1

    print(f"[OK] Firmware: {info.version_str}")
    print(f"     Endereco: 0x{info.address:02X}")
    print(f"     Porta: {args.port} @ {args.baudrate}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
