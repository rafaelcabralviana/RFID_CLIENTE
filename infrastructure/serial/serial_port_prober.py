"""Varredura de portas COM — detecta o dispositivo leitor, nao apenas a porta"""
import os
import re
import time
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Tuple

import serial

from infrastructure.serial.rfid_parser import RFIDParser
from infrastructure.serial.usb_chip_catalog import lookup_chip_name, parse_vid_pid_from_hwid
from infrastructure.serial.invelion_protocol import (
    describe_response,
    probe_commands as invelion_probe_commands,
    try_parse_response,
)


_RFID_LINE_HINT = re.compile(
    r'(?:uid|epc|card|rssi|antenna|antena|tag|mifare|ntag|picc|rfid|reader|leitor)',
    re.IGNORECASE,
)

_DEVICE_INFO_HINT = re.compile(
    r'(?:ready|version|firmware|model|reader|leitor|uhf|m5e|impinj|mercury|rc522|antenna)',
    re.IGNORECASE,
)

_DEVICE_LABEL_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r'RFID\s+RC522\s+Ready', re.IGNORECASE), 'Arduino RC522'),
    (re.compile(r'(?:reader|leitor)[\s:=]+([^\n\r,;]{2,60})', re.IGNORECASE), 'Leitor RFID'),
    (re.compile(r'(?:model|modelo)[\s:=]+([^\n\r,;]{2,60})', re.IGNORECASE), 'Leitor'),
    (re.compile(r'(?:firmware|version|versao|fw)[\s:=]+([^\n\r,;]{2,40})', re.IGNORECASE), 'Leitor'),
    (re.compile(r'Invelion', re.IGNORECASE), 'Invelion UHF'),
    (re.compile(r'(?:uhf|m5e|impinj|mercury|thingmagic)', re.IGNORECASE), 'Leitor UHF'),
    (re.compile(r'RFID', re.IGNORECASE), 'Dispositivo RFID'),
]

_PROBE_COMMANDS: List[bytes] = [
    b'\r\n',
    b'?\r\n',
    b'VER\r\n',
    b'VERSION\r\n',
    b'INFO\r\n',
    b'STATUS\r\n',
    b'AT\r\n',
    b'AT+VER?\r\n',
    b'AT+VERSION?\r\n',
    b'help\r\n',
    b'who\r\n',
]

_DEFAULT_BAUDRATES = [115200, 9600]


def _log_progress(message: str) -> None:
    print(message, flush=True)


@dataclass
class PortProbeResult:
    """Resultado da sondagem em uma porta COM"""

    device: str
    description: str = ''
    manufacturer: str = ''
    product: str = ''
    usb_chip: Optional[str] = None
    is_native_com: bool = False
    baudrate_used: int = 115200
    opened: bool = False
    error: Optional[str] = None
    bytes_received: int = 0
    lines_received: int = 0
    rfid_like_lines: int = 0
    tags_parsed: int = 0
    device_responded: bool = False
    device_label: Optional[str] = None
    probe_commands_hit: List[str] = field(default_factory=list)
    sample_lines: List[str] = field(default_factory=list)

    @property
    def score(self) -> int:
        if not self.opened:
            return -1
        score = 0
        if self.device_responded:
            score += 80
        if self.device_label:
            score += 120
        if self.bytes_received > 0:
            score += 10
        if self.lines_received > 0:
            score += 20
        if self.rfid_like_lines > 0:
            score += 50
        if self.tags_parsed > 0:
            score += 200
        return score

    @property
    def is_likely_reader(self) -> bool:
        return self.score >= 30

    @property
    def is_confirmed_reader(self) -> bool:
        return self.device_responded or self.tags_parsed > 0 or self.rfid_like_lines > 0

    def status_label(self) -> str:
        if not self.opened:
            return f"nao abriu ({self.error or 'erro'})"
        if self.tags_parsed > 0:
            return (
                f"LEITOR CONFIRMADO — {self.tags_parsed} tag(s), "
                f"{self.device_label or 'resposta RFID'}"
            )
        if self.device_label and self.device_responded:
            return f"DISPOSITIVO DETECTADO — {self.device_label} @ {self.baudrate_used}bps"
        if self.rfid_like_lines > 0:
            return (
                f"LEITOR PROVAVEL — {self.rfid_like_lines} linha(s) RFID, "
                f"{self.bytes_received} bytes @ {self.baudrate_used}bps"
            )
        if self.device_responded:
            return (
                f"dispositivo respondeu — {self.bytes_received} bytes, "
                f"{self.lines_received} linha(s) @ {self.baudrate_used}bps"
            )
        if self.bytes_received > 0:
            return f"dados genericos — {self.bytes_received} bytes @ {self.baudrate_used}bps"
        return (
            f"sem resposta do dispositivo @ {self.baudrate_used}bps "
            f"(porta aberta — cabo errado, leitor desligado ou baudrate incorreto)"
        )


def _parse_probe_baudrates(primary: int) -> List[int]:
    env_val = os.getenv('RFID_PROBE_BAUDRATES', '').strip()
    if env_val:
        rates: List[int] = []
        for part in env_val.split(','):
            part = part.strip()
            if part.isdigit():
                rates.append(int(part))
        if rates:
            if primary not in rates:
                rates.insert(0, primary)
            return rates
    rates: List[int] = []
    for rate in (115200, primary, 9600):
        if rate not in rates:
            rates.append(rate)
    return rates


def _identify_device_label(lines: List[str]) -> Optional[str]:
    for line in lines:
        for pattern, default_label in _DEVICE_LABEL_PATTERNS:
            match = pattern.search(line)
            if match:
                if match.lastindex and match.group(1):
                    detail = match.group(1).strip()
                    if detail:
                        return f"{default_label}: {detail[:50]}"
                return default_label
    return None


def _process_incoming_line(
    line: str,
    result: PortProbeResult,
    parser: RFIDParser,
) -> None:
    if not line:
        return
    result.lines_received += 1
    if len(result.sample_lines) < 8:
        result.sample_lines.append(line[:120])
    if _RFID_LINE_HINT.search(line) or _DEVICE_INFO_HINT.search(line):
        result.rfid_like_lines += 1
        result.device_responded = True
    if parser.parse(line):
        result.tags_parsed += 1
        result.device_responded = True
    label = _identify_device_label([line])
    if label and not result.device_label:
        result.device_label = label


def _read_available_lines(
    ser: serial.Serial,
    result: PortProbeResult,
    parser: RFIDParser,
    buffer: bytes,
    max_wait: float = 0.4,
) -> bytes:
    deadline = time.time() + max_wait
    while time.time() < deadline:
        waiting = ser.in_waiting
        if waiting > 0:
            chunk = ser.read(waiting)
            result.bytes_received += len(chunk)
            buffer += chunk
            deadline = time.time() + max_wait

            while b'\n' in buffer or b'\r' in buffer:
                for sep in (b'\r\n', b'\n', b'\r'):
                    if sep in buffer:
                        line_bytes, buffer = buffer.split(sep, 1)
                        break
                else:
                    break
                try:
                    line = line_bytes.decode('utf-8', errors='replace').strip()
                except Exception:
                    continue
                _process_incoming_line(line, result, parser)
        else:
            time.sleep(0.02)
    return buffer


def _pulse_dtr_reset(ser: serial.Serial) -> None:
    """Pulso DTR — reinicia Arduino e pode acordar alguns conversores seriais"""
    try:
        ser.dtr = False
        time.sleep(0.05)
        ser.dtr = True
    except Exception:
        pass


def _process_invelion_buffer(
    buffer: bytes,
    result: PortProbeResult,
) -> bytes:
    while buffer:
        response, buffer = try_parse_response(buffer)
        if response is None:
            break
        result.device_responded = True
        result.rfid_like_lines += 1
        label = describe_response(response)
        result.sample_lines.append(label[:120])
        if not result.device_label:
            result.device_label = label
    return buffer


def _read_binary_chunk(
    ser: serial.Serial,
    result: PortProbeResult,
    buffer: bytes,
    max_wait: float = 0.5,
) -> bytes:
    deadline = time.time() + max_wait
    while time.time() < deadline:
        waiting = ser.in_waiting
        if waiting > 0:
            chunk = ser.read(waiting)
            result.bytes_received += len(chunk)
            buffer += chunk
            buffer = _process_invelion_buffer(buffer, result)
            deadline = time.time() + max_wait
        else:
            time.sleep(0.02)
    return buffer


def _send_invelion_probes(
    ser: serial.Serial,
    result: PortProbeResult,
    fast: bool = True,
) -> None:
    buffer = b''
    wait_per_cmd = 0.35 if fast else 0.6
    for label, cmd_bytes in invelion_probe_commands(fast=fast):
        try:
            ser.write(cmd_bytes)
            ser.flush()
        except Exception:
            continue
        before = result.bytes_received
        buffer = _read_binary_chunk(ser, result, buffer, max_wait=wait_per_cmd)
        if result.bytes_received > before and label not in result.probe_commands_hit:
            result.probe_commands_hit.append(label)
        if fast and result.device_responded:
            return


def _active_probe_on_port(
    ser: serial.Serial,
    result: PortProbeResult,
    parser: RFIDParser,
    listen_seconds: float,
    fast: bool = True,
) -> None:
    buffer = b''

    ser.reset_input_buffer()
    _pulse_dtr_reset(ser)
    time.sleep(0.1)
    buffer = _read_available_lines(ser, result, parser, buffer, max_wait=0.5)

    _send_invelion_probes(ser, result, fast=fast)
    buffer = _read_binary_chunk(ser, result, buffer, max_wait=0.2)

    if result.is_confirmed_reader:
        if not result.device_label:
            result.device_label = _identify_device_label(result.sample_lines)
        return

    passive_deadline = time.time() + (listen_seconds * 0.15 if fast else listen_seconds * 0.2)
    while time.time() < passive_deadline:
        buffer = _read_available_lines(ser, result, parser, buffer, max_wait=0.1)

    ascii_commands = _PROBE_COMMANDS[:3] if fast else _PROBE_COMMANDS
    ascii_wait = 0.25 if fast else 0.45
    for cmd in ascii_commands:
        try:
            ser.write(cmd)
            ser.flush()
        except Exception:
            continue

        cmd_label = cmd.decode('ascii', errors='replace').strip() or 'CRLF'
        before_bytes = result.bytes_received
        buffer = _read_available_lines(ser, result, parser, buffer, max_wait=ascii_wait)
        if result.bytes_received > before_bytes:
            result.device_responded = True
            if cmd_label not in result.probe_commands_hit:
                result.probe_commands_hit.append(cmd_label)

    if not fast:
        remaining = time.time() + listen_seconds * 0.25
        while time.time() < remaining:
            buffer = _read_available_lines(ser, result, parser, buffer, max_wait=0.15)

    if not result.device_label:
        result.device_label = _identify_device_label(result.sample_lines)


def probe_port(
    device: str,
    baudrate: int,
    probe_seconds: float = 3.0,
    timeout: float = 0.2,
    port_meta: Optional[dict] = None,
    on_progress: Optional[Callable[[str], None]] = None,
) -> PortProbeResult:
    """Abre porta, sonda ativamente o dispositivo e classifica se e leitor RFID"""
    log = on_progress or _log_progress
    meta = port_meta or {}
    vid = meta.get('vid')
    pid = meta.get('pid')
    if vid is None or pid is None:
        hwid_vid, hwid_pid = parse_vid_pid_from_hwid(meta.get('hwid'))
        vid = vid or hwid_vid
        pid = pid or hwid_pid

    result = PortProbeResult(
        device=device,
        description=meta.get('description') or '',
        manufacturer=meta.get('manufacturer') or '',
        product=meta.get('product') or '',
        usb_chip=lookup_chip_name(vid, pid),
        is_native_com=vid is None and pid is None,
        baudrate_used=baudrate,
    )
    parser = RFIDParser()
    baudrates = _parse_probe_baudrates(baudrate)
    best_result: Optional[PortProbeResult] = None

    for rate in baudrates:
        log(f"[*] Sondando {device} @ {rate}bps...")
        attempt = PortProbeResult(
            device=result.device,
            description=result.description,
            manufacturer=result.manufacturer,
            product=result.product,
            usb_chip=result.usb_chip,
            is_native_com=result.is_native_com,
            baudrate_used=rate,
        )
        ser: Optional[serial.Serial] = None
        try:
            ser = serial.Serial(
                port=device,
                baudrate=rate,
                timeout=timeout,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
            )
            attempt.opened = True
            _active_probe_on_port(ser, attempt, parser, probe_seconds, fast=True)
            if attempt.is_confirmed_reader:
                log(f"[OK] {device} @ {rate}bps — {attempt.device_label or 'dispositivo respondeu'}")
            else:
                log(f"[*] {device} @ {rate}bps — sem resposta")
        except Exception as exc:
            attempt.opened = False
            attempt.error = str(exc)[:120]
            log(f"[AVISO] {device} @ {rate}bps — nao abriu ({attempt.error})")
        finally:
            if ser and ser.is_open:
                ser.close()

        if best_result is None or attempt.score > best_result.score:
            best_result = attempt
        if attempt.is_confirmed_reader:
            return attempt

    return best_result or result


def probe_all_ports(
    ports_detail: List[dict],
    baudrate: int,
    probe_seconds: float = 3.0,
) -> List[PortProbeResult]:
    """Sonda todas as portas e retorna resultados ordenados por score"""
    results: List[PortProbeResult] = []
    total = len(ports_detail)
    for idx, port_info in enumerate(ports_detail, 1):
        device = port_info['device']
        _log_progress(f"[*] Porta {idx}/{total}: {device}")
        result = probe_port(
            device,
            baudrate=baudrate,
            probe_seconds=probe_seconds,
            port_meta=port_info,
            on_progress=_log_progress,
        )
        results.append(result)
    results.sort(key=lambda r: r.score, reverse=True)
    return results


def probe_open_serial_port(
    serial_port,
    baudrate: int,
    probe_seconds: float = 3.0,
) -> PortProbeResult:
    """Sonda ativamente um dispositivo em porta ja aberta (pos-selecao)"""
    result = PortProbeResult(device=getattr(serial_port, 'port_name', 'COM?'), baudrate_used=baudrate)
    result.opened = serial_port.is_open()
    if not result.opened:
        result.error = 'porta fechada'
        return result

    parser = RFIDParser()
    serial_port.flush_input()

    if hasattr(serial_port, '_serial'):
        _pulse_dtr_reset(serial_port._serial)
        time.sleep(0.15)

    buffer = b''
    buffer = _read_available_lines_from_port(serial_port, result, parser, buffer, max_wait=1.0)

    if hasattr(serial_port, '_serial'):
        _send_invelion_probes(serial_port._serial, result, fast=False)

    for cmd in _PROBE_COMMANDS:
        try:
            serial_port.write(cmd)
        except Exception:
            continue
        cmd_label = cmd.decode('ascii', errors='replace').strip() or 'CRLF'
        before = result.bytes_received
        buffer = _read_available_lines_from_port(serial_port, result, parser, buffer, max_wait=0.45)
        if result.bytes_received > before:
            result.device_responded = True
            if cmd_label not in result.probe_commands_hit:
                result.probe_commands_hit.append(cmd_label)

    deadline = time.time() + probe_seconds
    while time.time() < deadline:
        buffer = _read_available_lines_from_port(serial_port, result, parser, buffer, max_wait=0.2)

    if not result.device_label:
        result.device_label = _identify_device_label(result.sample_lines)
    return result


def _read_available_lines_from_port(
    serial_port,
    result: PortProbeResult,
    parser: RFIDParser,
    buffer: bytes,
    max_wait: float = 0.4,
) -> bytes:
    deadline = time.time() + max_wait
    while time.time() < deadline:
        if serial_port.available():
            line_bytes = serial_port.readline()
            if line_bytes:
                result.bytes_received += len(line_bytes)
                try:
                    line = line_bytes.decode('utf-8', errors='replace').strip()
                except Exception:
                    continue
                _process_incoming_line(line, result, parser)
            deadline = time.time() + max_wait
        else:
            time.sleep(0.02)
    return buffer


def pick_best_port(results: List[PortProbeResult]) -> Optional[str]:
    """Retorna a melhor porta com dispositivo detectado, ou None"""
    if not results:
        return None
    best = results[0]
    if not best.opened:
        return None
    if best.is_confirmed_reader:
        return best.device
    if best.score > 0:
        return best.device
    return best.device
