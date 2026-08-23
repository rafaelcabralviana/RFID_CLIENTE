"""Protocolo serial Invelion / R200 / E710 � leitores UHF (UHFDemo V5.3)"""
import os
import time
from dataclasses import dataclass
from typing import List, Optional, Tuple

START_BYTE = 0xA0

CMD_GET_FIRMWARE_VERSION = 0x72
CMD_GET_INTERNAL_VERSION = 0xAA
CMD_GET_READER_TEMPERATURE = 0x7B
CMD_GET_WORK_ANTENNA = 0x75
CMD_SET_RF_LINK_PROFILE = 0x69
CMD_GET_RF_LINK_PROFILE = 0x6A
CMD_SET_ANTENNA_GROUP = 0x6C
CMD_GET_ANTENNA_GROUP = 0x6D
CMD_SET_WORK_ANTENNA = 0x74
CMD_SET_OUTPUT_POWER = 0x76
CMD_GET_OUTPUT_POWER = 0x77
CMD_SET_FREQUENCY_REGION = 0x78
CMD_GET_FREQUENCY_REGION = 0x79
CMD_RESET = 0x70
CMD_REAL_TIME_INVENTORY = 0x89
CMD_CUSTOM_INVENTORY = 0x8B
CMD_FAST_SWITCH_INVENTORY = 0x8A
INVENTORY_COMMANDS = (
    CMD_REAL_TIME_INVENTORY,
    CMD_CUSTOM_INVENTORY,
    CMD_FAST_SWITCH_INVENTORY,
)

RESPONSE_SUCCESS = 0x10
RESPONSE_NO_TAG = 0x36
RESPONSE_ANTENNA_MISSING = 0x22

# Presets UHFDemo (btRegion, btStartFreq, btEndFreq)
FREQ_REGION_PRESETS = {
    'FCC': (0x01, 0x07, 0x38),
    'ETSI': (0x02, 0x00, 0x0F),
    'CHN': (0x03, 0x2B, 0x48),
}

STATUS_LABELS = {
    0x10: 'OK',
    0x11: 'comando falhou',
    0x22: 'antena ausente',
    0x25: 'erro potencia de saida',
    0x31: 'erro no inventario',
    0x36: 'sem tag',
    0x41: 'parametro invalido',
}

DEFAULT_READER_ADDRESS = 0x01
DEFAULT_BAUDRATE = 115200

PROBE_ADDRESSES: Tuple[int, ...] = (
    0xFF, 0x01, 0x03, 0x00,
    0x02, 0x04, 0x05, 0x06, 0x07, 0x08,
)


@dataclass
class FirmwareInfo:
    address: int
    major: int
    minor: int
    internal: Optional[int] = None

    @property
    def version_str(self) -> str:
        base = f"{self.major:02x}.{self.minor:02x}"
        if self.internal is not None:
            return f"{base}.{self.internal:02X}"
        return base


@dataclass
class InvelionResponse:
    address: int
    command: int
    data: bytes
    raw: bytes
    status: Optional[int] = None

    @property
    def firmware_version(self) -> Optional[str]:
        if self.command == CMD_GET_FIRMWARE_VERSION and len(self.data) >= 2:
            return f"{self.data[0]:02x}.{self.data[1]:02x}"
        return None

    @property
    def temperature_celsius(self) -> Optional[int]:
        if self.command == CMD_GET_READER_TEMPERATURE and len(self.data) >= 2:
            temp = int(self.data[1])
            if self.data[0] == 0x00:
                temp = -temp
            return temp
        return None

    @property
    def work_antenna(self) -> Optional[int]:
        if self.command == CMD_GET_WORK_ANTENNA and self.data:
            return int(self.data[0])
        return None



def is_valid_epc_hex(epc: str, min_len: int = 8, max_len: int = 64) -> bool:
    """Valida EPC hex (mesma regra da API: 8-64 caracteres hexadecimais)."""
    if not epc:
        return False
    value = epc.strip().upper()
    if len(value) < min_len or len(value) > max_len:
        return False
    if len(value) % 2 != 0:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True
@dataclass
class InvelionInventoryTag:
    epc: str
    rssi: int
    antenna_port: int
    raw_hex: str


def calculate_checksum(data: bytes) -> int:
    sum_val = sum(data) & 0xFF
    return ((~sum_val) + 1) & 0xFF


def build_command(address: int, command: int, payload: bytes = b'') -> bytes:
    pkt_len = len(payload) + 3
    frame = bytes([START_BYTE, pkt_len, address, command]) + payload
    return frame + bytes([calculate_checksum(frame)])


def build_real_time_inventory(address: int, repeat: int = 0x01) -> bytes:
    return build_command(address, CMD_REAL_TIME_INVENTORY, bytes([repeat & 0xFF]))


def build_fast_switch_inventory(
    address: int,
    antenna_pairs: List[Tuple[int, int]],
    interval: int = 0,
    repeat: int = 1,
) -> bytes:
    """Inventario Multi UHFDemo (0x8A): ate 8 pares (idx_no_grupo, stay) + interval + repeat."""
    payload = bytearray()
    for i in range(8):
        if i < len(antenna_pairs):
            ant, stay = antenna_pairs[i]
            payload.append(int(ant) & 0xFF)
            payload.append(max(1, int(stay)) & 0xFF)
        else:
            payload.extend([0xFF, 0x00])
    payload.append(int(interval) & 0xFF)
    payload.append(int(repeat) & 0xFF)
    return build_command(address, CMD_FAST_SWITCH_INVENTORY, bytes(payload))


def start_multi_antenna_inventory(
    serial_port,
    address: int,
    active_sma_ports: List[int],
    antenna_ports: int = 16,
    interval: int = 0,
    repeat: int = 1,
    stay: int = 1,
) -> List[Tuple[str, Optional[InvelionResponse]]]:
    """Inicia inventario Multi (0x8A) — leitor alterna antenas como UHFDemo."""
    results: List[Tuple[str, Optional[InvelionResponse]]] = []
    sixteen = int(antenna_ports) > 8
    ports = sorted({int(p) for p in active_sma_ports if int(p) >= 1})
    g1 = [p for p in ports if p <= 8]
    g2 = [p for p in ports if p > 8]

    if g1:
        if sixteen:
            resp_g = send_command_wait_response(
                serial_port, build_set_antenna_group(address, 0)
            )
            results.append(("SetAntennaGroup G1 (multi)", resp_g))
        pairs = [(p - 1, stay) for p in g1]
        serial_port.flush_input()
        serial_port.write(build_fast_switch_inventory(address, pairs, interval, repeat))
        time.sleep(0.12)
        buffer = read_bytes_with_timeout(serial_port, 0.45)
        resp, _ = try_parse_response(buffer)
        label = "FastSwitchInventory G1 " + ",".join(f"SMA{p}" for p in g1)
        results.append((label, resp))

    if g2 and sixteen:
        resp_g = send_command_wait_response(
            serial_port, build_set_antenna_group(address, 1)
        )
        results.append(("SetAntennaGroup G2 (multi)", resp_g))
        pairs = [(p - 9, stay) for p in g2]
        serial_port.flush_input()
        serial_port.write(build_fast_switch_inventory(address, pairs, interval, repeat))
        time.sleep(0.12)
        buffer = read_bytes_with_timeout(serial_port, 0.45)
        resp, _ = try_parse_response(buffer)
        label = "FastSwitchInventory G2 " + ",".join(f"SMA{p}" for p in g2)
        results.append((label, resp))

    return results


def inventory_response_to_tag_auto(
    response: InvelionResponse,
    active_sma_ports: Optional[List[int]] = None,
    antenna_ports: int = 16,
) -> Optional[InvelionInventoryTag]:
    """Parseia antena tentando grupo 0 e 1 (modo Multi 0x8A)."""
    ports = set(active_sma_ports or [])
    candidates: List[InvelionInventoryTag] = []
    for group in (0, 1) if antenna_ports > 8 else (0,):
        tag = inventory_response_to_tag(response, ant_group=group)
        if tag:
            candidates.append(tag)
    if not candidates:
        return None
    if ports:
        for tag in candidates:
            if tag.antenna_port in ports:
                return tag
    return candidates[-1]


def build_set_work_antenna(address: int, antenna_id: int = 0) -> bytes:
    return build_command(address, CMD_SET_WORK_ANTENNA, bytes([antenna_id & 0xFF]))


def build_set_antenna_group(address: int, group_id: int) -> bytes:
    return build_command(address, CMD_SET_ANTENNA_GROUP, bytes([group_id & 0xFF]))

def build_set_rf_link_profile(address: int, profile: int = 1) -> bytes:
    return build_command(address, CMD_SET_RF_LINK_PROFILE, bytes([profile & 0xFF]))

def build_set_frequency_region(
    address: int,
    region: int,
    start_freq: int,
    end_freq: int,
) -> bytes:
    payload = bytes([region & 0xFF, start_freq & 0xFF, end_freq & 0xFF])
    return build_command(address, CMD_SET_FREQUENCY_REGION, payload)


def build_set_output_power(address: int, powers: List[int]) -> bytes:
    payload = bytes([int(p) & 0xFF for p in powers])
    return build_command(address, CMD_SET_OUTPUT_POWER, payload)


def build_get_frequency_region(address: int) -> bytes:
    return build_command(address, CMD_GET_FREQUENCY_REGION)


def status_label(status: Optional[int]) -> str:
    if status is None:
        return 'desconhecido'
    return STATUS_LABELS.get(status, f'0x{status:02X}')


def response_is_success(response: Optional[InvelionResponse]) -> bool:
    if response is None:
        return False
    if response.status == RESPONSE_SUCCESS:
        return True
    return bool(response.data) and response.data[0] == RESPONSE_SUCCESS


def _commands_without_status(command: int, pkt_len: int) -> bool:
    if command in (
        CMD_GET_FIRMWARE_VERSION,
        CMD_GET_INTERNAL_VERSION,
        CMD_GET_READER_TEMPERATURE,
        CMD_GET_WORK_ANTENNA,
    ):
        return True
    if command in INVENTORY_COMMANDS and pkt_len == 4:
        return False
    if command in INVENTORY_COMMANDS:
        return True
    return False


def _extract_response_fields(frame: bytes) -> Tuple[int, int, Optional[int], bytes]:
    address = frame[2]
    command = frame[3]
    pkt_len = frame[1]
    body = frame[4:-1]

    if _commands_without_status(command, pkt_len):
        return address, command, None, body

    if not body:
        return address, command, None, b''

    status = body[0]
    return address, command, status, body[1:]


def probe_commands(fast: bool = False) -> List[Tuple[str, bytes]]:
    commands: List[Tuple[str, bytes]] = []
    addresses = (0xFF, 0x01, 0x03) if fast else PROBE_ADDRESSES
    for address in addresses:
        commands.append((
            f"GetFirmwareVersion addr=0x{address:02X}",
            build_command(address, CMD_GET_FIRMWARE_VERSION),
        ))
        if not fast:
            commands.append((
                f"GetTemperature addr=0x{address:02X}",
                build_command(address, CMD_GET_READER_TEMPERATURE),
            ))
    return commands


def try_parse_response(buffer: bytes) -> Tuple[Optional[InvelionResponse], bytes]:
    while buffer:
        start = buffer.find(bytes([START_BYTE]))
        if start < 0:
            return None, b''
        buffer = buffer[start:]
        if len(buffer) < 2:
            return None, buffer

        frame_len = buffer[1] + 2
        if frame_len < 5 or frame_len > 512:
            buffer = buffer[1:]
            continue
        if len(buffer) < frame_len:
            return None, buffer

        frame = buffer[:frame_len]
        buffer = buffer[frame_len:]

        if frame[0] != START_BYTE:
            continue

        expected = calculate_checksum(frame[:-1])
        if frame[-1] != expected:
            continue

        address, command, status, data = _extract_response_fields(frame)
        return InvelionResponse(
            address=address,
            command=command,
            data=data,
            raw=frame,
            status=status,
        ), buffer

    return None, buffer


def _rssi_dbm(rssi_raw: int) -> int:
    return int(rssi_raw & 0x7F) - 129


def _calc_antenna_port(freq_ant: int, rssi_raw: int, ant_group: int = 0) -> int:
    """Mesma regra do UHFDemo: porta 1-8 (grupo 0) ou 9-16 (grupo 1)."""
    ant_base = freq_ant & 0x03
    rssi_h = (rssi_raw & 0x80) >> 7
    return ant_base + (4 if rssi_h else 0) + (8 if ant_group else 0) + 1


def antenna_group_for_work_antenna(work_antenna: int, sixteen_port: bool = True) -> int:
    """Grupo 0x6C ativo no leitor 16 portas: SMA1-8=0, SMA9-16=1."""
    if sixteen_port and int(work_antenna) >= 8:
        return 1
    return 0


def parse_inventory_tag(
    data: bytes,
    read_phase: bool = False,
    ant_group: int = 0,
) -> Optional[InvelionInventoryTag]:
    if len(data) in (1, 7):
        return None
    if read_phase:
        if len(data) < 8:
            return None
        epc_len = len(data) - 6
    else:
        if len(data) < 5:
            return None
        epc_len = len(data) - 4
    if epc_len < 2:
        return None

    idx = 0
    freq_ant = data[idx]
    idx += 1
    idx += 2
    epc_bytes = data[idx:idx + epc_len]
    idx += epc_len
    rssi_raw = data[idx]

    group = ant_group if ant_group is not None else 0
    antenna_port = _calc_antenna_port(freq_ant, rssi_raw, group)

    epc = epc_bytes.hex().upper()
    if not is_valid_epc_hex(epc):
        return None

    return InvelionInventoryTag(
        epc=epc,
        rssi=_rssi_dbm(rssi_raw),
        antenna_port=antenna_port,
        raw_hex=data.hex(),
    )


def inventory_response_to_tag(
    response: InvelionResponse,
    ant_group: int = 0,
) -> Optional[InvelionInventoryTag]:
    if response.command not in INVENTORY_COMMANDS:
        return None
    if response.status is not None and response.status not in (
        RESPONSE_SUCCESS,
        RESPONSE_NO_TAG,
    ):
        return None
    if response.status == RESPONSE_NO_TAG and not response.data:
        return None
    read_phase = response.command == CMD_CUSTOM_INVENTORY and len(response.data) > 6
    tag = parse_inventory_tag(response.data, read_phase=read_phase, ant_group=ant_group)
    if tag:
        return tag
    if response.data and response.data[0] == RESPONSE_SUCCESS and len(response.data) > 5:
        return parse_inventory_tag(
            response.data[1:],
            read_phase=read_phase,
            ant_group=ant_group,
        )
    return None


def describe_response(response: InvelionResponse) -> str:
    if response.firmware_version:
        return f"Invelion firmware {response.firmware_version}"
    if response.temperature_celsius is not None:
        return f"Invelion temperatura {response.temperature_celsius}C"
    if response.work_antenna is not None:
        return f"Invelion antena ativa {response.work_antenna}"
    tag = inventory_response_to_tag(response)
    if tag:
        return f"Invelion EPC {tag.epc}"
    if response.command in INVENTORY_COMMANDS and response.status is not None:
        return (
            f"Invelion inventario cmd=0x{response.command:02X} "
            f"status={status_label(response.status)}"
        )
    if response.status is not None:
        return (
            f"Invelion cmd=0x{response.command:02X} "
            f"status={status_label(response.status)}"
        )
    return f"Invelion resposta cmd=0x{response.command:02X} data={response.data.hex()}"


def read_bytes_with_timeout(serial_port, timeout: float = 0.35) -> bytes:
    deadline = time.time() + timeout
    chunks: List[bytes] = []
    while time.time() < deadline:
        if hasattr(serial_port, 'read_available_bytes'):
            chunk = serial_port.read_available_bytes()
        elif hasattr(serial_port, '_serial'):
            waiting = serial_port._serial.in_waiting
            chunk = serial_port._serial.read(waiting) if waiting > 0 else b''
        else:
            chunk = b''
        if chunk:
            chunks.append(chunk)
            deadline = time.time() + timeout
        else:
            time.sleep(0.02)
    return b''.join(chunks)


def get_firmware_version(
    serial_port,
    address: int,
    timeout: float = 0.5,
    fetch_internal: bool = True,
) -> Optional[FirmwareInfo]:
    try:
        serial_port.flush_input()
        serial_port.write(build_command(address, CMD_GET_FIRMWARE_VERSION))
        buffer = read_bytes_with_timeout(serial_port, timeout)
        response, _ = try_parse_response(buffer)
        if not response or len(response.data) < 2:
            return None

        info = FirmwareInfo(
            address=response.address,
            major=response.data[0],
            minor=response.data[1],
        )

        if not fetch_internal:
            return info

        serial_port.flush_input()
        serial_port.write(build_command(info.address, CMD_GET_INTERNAL_VERSION))
        buffer = read_bytes_with_timeout(serial_port, timeout)
        internal_resp, _ = try_parse_response(buffer)
        if (
            internal_resp
            and internal_resp.command == CMD_GET_INTERNAL_VERSION
            and internal_resp.data
        ):
            info.internal = internal_resp.data[0]
        return info
    except Exception:
        return None


def get_reader_temperature(
    serial_port,
    address: int,
    timeout: float = 0.35,
) -> Optional[int]:
    """GetReaderTemperature (cmd 0x7B) — espelha UHFDemo."""
    response = send_command_wait_response(
        serial_port,
        build_command(address & 0xFF, CMD_GET_READER_TEMPERATURE),
        timeout=timeout,
    )
    if response and response.temperature_celsius is not None:
        return response.temperature_celsius
    return None


def discover_firmware(
    serial_port,
    addresses: Optional[Tuple[int, ...]] = None,
    timeout: float = 0.5,
) -> Optional[FirmwareInfo]:
    for address in addresses or PROBE_ADDRESSES:
        info = get_firmware_version(serial_port, address, timeout=timeout)
        if info:
            return info
    return None


def discover_reader_address(
    serial_port,
    addresses: Optional[Tuple[int, ...]] = None,
    timeout: float = 0.5,
) -> Optional[int]:
    info = discover_firmware(serial_port, addresses=addresses, timeout=timeout)
    if info:
        return info.address
    return None


def send_command_wait_response(
    serial_port,
    frame: bytes,
    timeout: float = 0.65,
) -> Optional[InvelionResponse]:
    try:
        serial_port.flush_input()
        serial_port.write(frame)
        buffer = read_bytes_with_timeout(serial_port, timeout)
        response, _ = try_parse_response(buffer)
        return response
    except Exception:
        return None


def _clamp_output_power(power: int) -> int:
    return max(20, min(int(power), 33))


def apply_output_power(
    serial_port,
    address: int,
    power: int,
    antenna_ports: int = 16,
) -> List[Tuple[str, Optional[InvelionResponse]]]:
    """Define potencia conforme UHFDemo (16 portas = 8+8 com grupo 0x6C)."""
    results: List[Tuple[str, Optional[InvelionResponse]]] = []
    power = _clamp_output_power(power)
    antenna_ports = max(1, int(antenna_ports))

    if antenna_ports <= 1:
        resp = send_command_wait_response(
            serial_port,
            build_set_output_power(address, [power]),
        )
        results.append((f'SetOutputPower {power}dBm x1', resp))
        return results

    if antenna_ports <= 8:
        resp = send_command_wait_response(
            serial_port,
            build_set_output_power(address, [power] * antenna_ports),
        )
        results.append((f'SetOutputPower {power}dBm x{antenna_ports}', resp))
        return results

    group0 = [power] * 8
    group1 = [power] * 8

    resp_g0 = send_command_wait_response(
        serial_port,
        build_set_antenna_group(address, 0),
    )
    results.append(('SetAntennaGroup G1', resp_g0))
    if not response_is_success(resp_g0):
        return results

    resp_p0 = send_command_wait_response(
        serial_port,
        build_set_output_power(address, group0),
    )
    results.append((f'SetOutputPower {power}dBm SMA1-8', resp_p0))
    if not response_is_success(resp_p0):
        return results

    resp_g1 = send_command_wait_response(
        serial_port,
        build_set_antenna_group(address, 1),
    )
    results.append(('SetAntennaGroup G2', resp_g1))
    if not response_is_success(resp_g1):
        return results

    resp_p1 = send_command_wait_response(
        serial_port,
        build_set_output_power(address, group1),
    )
    results.append((f'SetOutputPower {power}dBm SMA9-16', resp_p1))

    resp_back = send_command_wait_response(
        serial_port,
        build_set_antenna_group(address, 0),
    )
    results.append(('SetAntennaGroup G1 (volta)', resp_back))
    return results


def apply_work_antenna(
    serial_port,
    address: int,
    work_antenna: int,
    sixteen_port: bool = True,
) -> List[Tuple[str, Optional[InvelionResponse]]]:
    """Seleciona antena de trabalho (16 portas exige grupo 0x6C se SMA >= 9)."""
    results: List[Tuple[str, Optional[InvelionResponse]]] = []
    work_antenna = int(work_antenna) & 0xFF

    if sixteen_port and work_antenna >= 8:
        resp = send_command_wait_response(
            serial_port,
            build_set_antenna_group(address, 1),
        )
        results.append(('SetAntennaGroup G2 (antena)', resp))
        if not response_is_success(resp):
            return results
        work_byte = work_antenna - 8
    else:
        # SMA 1-8: UHFDemo startRealtimeInv usa SetWorkAntenna direto
        work_byte = work_antenna

    resp = send_command_wait_response(
        serial_port,
        build_set_work_antenna(address, work_byte),
    )
    results.append((f'SetWorkAntenna SMA{work_antenna + 1}', resp))
    return results


def switch_work_antenna(
    serial_port,
    address: int,
    work_antenna: int,
    sixteen_port: bool = True,
) -> bool:
    """Troca antena de trabalho (sem log) — usado na rotacao multi-porta."""
    work_antenna = int(work_antenna) & 0xFF
    if sixteen_port and work_antenna >= 8:
        resp = send_command_wait_response(
            serial_port,
            build_set_antenna_group(address, 1),
            timeout=0.25,
        )
        if not response_is_success(resp):
            return False
        work_byte = work_antenna - 8
    else:
        work_byte = work_antenna
    resp = send_command_wait_response(
        serial_port,
        build_set_work_antenna(address, work_byte),
        timeout=0.25,
    )
    return response_is_success(resp)


def probe_inventory_status(
    serial_port,
    address: int,
    timeout: float = 0.35,
) -> Optional[InvelionResponse]:
    serial_port.flush_input()
    serial_port.write(build_real_time_inventory(address, 1))
    buffer = read_bytes_with_timeout(serial_port, timeout)
    response, _ = try_parse_response(buffer)
    return response


def auto_detect_work_antenna(
    serial_port,
    address: int,
    max_antennas: int = 16,
    preferred: Optional[List[int]] = None,
    only_preferred: bool = False,
) -> Tuple[Optional[int], Optional[InvelionResponse]]:
    """Varre SMA 1..N ate o inventario nao retornar 0x22.

    preferred: indices 0-based para testar primeiro (ex.: [15] para SMA16).
    only_preferred: se True, nao varre outras portas (evita cair na SMA8 por engano).
    """
    sixteen = max_antennas > 8
    order: List[int] = []
    seen = set()
    for ant in preferred or []:
        idx = int(ant) & 0xFF
        if 0 <= idx < max_antennas and idx not in seen:
            order.append(idx)
            seen.add(idx)
    if not only_preferred:
        for ant in range(max(1, max_antennas)):
            if ant not in seen:
                order.append(ant)

    for ant in order:
        apply_work_antenna(serial_port, address, ant, sixteen_port=sixteen)
        time.sleep(0.12)
        resp = probe_inventory_status(serial_port, address)
        if resp is None:
            continue
        if resp.status == 0x22:
            continue
        return ant, resp
    return None, None
def configure_e710_for_inventory(
    serial_port,
    address: int,
    reader_config=None,
) -> Tuple[List[Tuple[str, Optional[InvelionResponse]]], int]:
    """Configura regiao, potencia e antena antes do inventario (como UHFDemo)."""
    from domain.entities.reader_config import ReaderConfig as RC

    cfg = reader_config or RC()
    cfg.sync_work_antenna_from_active()
    results: List[Tuple[str, Optional[InvelionResponse]]] = []
    work_antenna = int(cfg.work_antenna) & 0xFF

    region_name = str(cfg.freq_region).strip().upper()
    region, start_freq, end_freq = FREQ_REGION_PRESETS.get(
        region_name,
        FREQ_REGION_PRESETS['FCC'],
    )
    results.append((
        f'SetFrequencyRegion {region_name}',
        send_command_wait_response(
            serial_port,
            build_set_frequency_region(address, region, start_freq, end_freq),
        ),
    ))

    rf_profile = int(cfg.rf_link_profile)
    results.append((
        f'SetRfLinkProfile {rf_profile}',
        send_command_wait_response(
            serial_port,
            build_set_rf_link_profile(address, rf_profile),
        ),
    ))

    output_power = int(cfg.output_power_dbm)
    antenna_ports = int(cfg.antenna_ports)
    results.extend(
        apply_output_power(serial_port, address, output_power, antenna_ports)
    )

    if cfg.active_antennas:
        preferred = [max(0, int(a) - 1) for a in cfg.active_antennas]
    else:
        preferred = [work_antenna]

    sixteen_port = antenna_ports > 8
    results.extend(
        apply_work_antenna(serial_port, address, work_antenna, sixteen_port)
    )

    get_ant = send_command_wait_response(
        serial_port,
        build_command(address, CMD_GET_WORK_ANTENNA),
    )
    results.append(('GetWorkAntenna', get_ant))

    time.sleep(0.15)
    probe = probe_inventory_status(serial_port, address)
    if probe and probe.status == 0x22 and cfg.auto_scan_antenna:
        scan_all = os.getenv("RFID_AUTO_SCAN_ALL", "").lower() in ("1", "true", "yes")
        found, found_resp = auto_detect_work_antenna(
            serial_port,
            address,
            max_antennas=antenna_ports,
            preferred=preferred,
            only_preferred=not scan_all,
        )
        if found is not None:
            work_antenna = found
            results.append((
                f'AutoScanAntenna SMA{found + 1}',
                found_resp,
            ))
        else:
            results.append(('ProbeInventory (antena ausente em todas)', probe))
    elif probe:
        label = 'ProbeInventory'
        if probe.status == 0x36:
            label = 'ProbeInventory (sem tag, leitor OK)'
        results.append((label, probe))

    return results, work_antenna


def format_setup_step(name: str, response: Optional[InvelionResponse]) -> str:
    if response is None:
        return f"    {name}: sem resposta"
    if response_is_success(response):
        extra = ''
        if response.work_antenna is not None:
            extra = f" (SMA {response.work_antenna + 1})"
        return f"    {name}: OK{extra}"
    status = response.status
    if status is None and response.data:
        status = response.data[0]
    return f"    {name}: {status_label(status)}"


def resolve_reader_address(serial_port) -> int:
    env_addr = os.getenv('RFID_READER_ADDRESS', '').strip()
    if env_addr:
        try:
            if env_addr.lower().startswith('0x'):
                return int(env_addr, 16) & 0xFF
            return int(env_addr) & 0xFF
        except ValueError:
            pass

    discovered = discover_reader_address(serial_port)
    if discovered is not None:
        return discovered
    return DEFAULT_READER_ADDRESS
