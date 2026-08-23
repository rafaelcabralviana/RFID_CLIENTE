"""Coletor de informações do dispositivo leitor RFID"""
import json
import re
import time
import serial.tools.list_ports
from typing import Optional, List, Dict, Any
from domain.entities.device_info import DeviceInfo
from domain.interfaces.serial_port import ISerialPort
from infrastructure.serial.usb_chip_catalog import lookup_chip_name, parse_vid_pid_from_hwid
from infrastructure.serial.serial_port_prober import probe_open_serial_port


class DeviceInfoCollector:
    """Coleta informações detalhadas do leitor conectado via serial"""

    def __init__(self, serial_port: ISerialPort, port_name: str, baudrate: int,
                 antenna_id: str, device_id: str, antenna_ports: int = 16):
        self._serial = serial_port
        self._port_name = port_name
        self._baudrate = baudrate
        self._antenna_id = antenna_id
        self._device_id = device_id
        self._max_antenna_ports = antenna_ports

    def collect(self, serial_responding: bool = False, active_probe: bool = True) -> DeviceInfo:
        """Coleta metadados USB e, se possivel, identifica o dispositivo via sondagem ativa"""
        port_meta = self._get_port_metadata()

        vid = port_meta.get('vid')
        pid = port_meta.get('pid')
        if vid is None or pid is None:
            hwid_vid, hwid_pid = parse_vid_pid_from_hwid(port_meta.get('hwid'))
            vid = vid or hwid_vid
            pid = pid or hwid_pid

        usb_chip = lookup_chip_name(vid, pid)

        reader_response = None
        sample_lines: List[str] = []
        reader_info: Dict[str, Optional[str]] = {
            'model': None,
            'firmware': None,
            'manufacturer': None,
            'chip': None,
            'serial': None,
        }
        antenna_ports = None
        active_antennas = None
        connected_antennas = None

        if active_probe and self._serial.is_open():
            probe = probe_open_serial_port(
                self._serial,
                baudrate=self._baudrate,
                probe_seconds=2.5,
            )
            serial_responding = serial_responding or probe.device_responded or probe.bytes_received > 0
            sample_lines = list(probe.sample_lines)
            if probe.device_label:
                reader_info['model'] = probe.device_label
            if sample_lines:
                reader_response = '\n'.join(sample_lines[:10])
                parsed = self._parse_reader_info(reader_response, sample_lines)
                for key in reader_info:
                    if parsed.get(key):
                        reader_info[key] = parsed[key]
            antenna_ports = self._parse_antenna_ports_total(reader_response, sample_lines)
            active_antennas = self._parse_active_antennas(reader_response, sample_lines)
            connected_antennas = self._parse_connected_antennas(reader_response, sample_lines)

        return DeviceInfo(
            serial_port=self._port_name,
            baudrate=self._baudrate,
            port_description=port_meta.get('description'),
            port_hwid=port_meta.get('hwid'),
            device_id=self._device_id,
            antenna_id=self._antenna_id,
            antenna_ports=antenna_ports,
            active_antennas=active_antennas or [],
            connected_antennas=connected_antennas or [],
            reader_model=reader_info['model'],
            reader_firmware=reader_info['firmware'],
            reader_manufacturer=reader_info['manufacturer'],
            reader_chip=reader_info['chip'],
            reader_serial=reader_info['serial'],
            reader_response=reader_response,
            sample_raw_lines=sample_lines,
            usb_manufacturer=port_meta.get('manufacturer'),
            usb_product=port_meta.get('product'),
            usb_serial_number=port_meta.get('serial_number'),
            usb_vid=f"{vid:04X}" if vid is not None else None,
            usb_pid=f"{pid:04X}" if pid is not None else None,
            usb_chip=usb_chip,
            usb_location=port_meta.get('location'),
            usb_interface=port_meta.get('interface'),
            serial_responding=serial_responding,
        )

    def _get_port_metadata(self) -> Dict[str, Any]:
        """Retorna metadados completos da porta COM via pyserial"""
        empty: Dict[str, Any] = {
            'description': None,
            'hwid': None,
            'manufacturer': None,
            'product': None,
            'serial_number': None,
            'location': None,
            'interface': None,
            'vid': None,
            'pid': None,
        }
        for port in serial.tools.list_ports.comports():
            if port.device != self._port_name:
                continue
            vid = getattr(port, 'vid', None)
            pid = getattr(port, 'pid', None)
            return {
                'description': getattr(port, 'description', None) or None,
                'hwid': getattr(port, 'hwid', None) or None,
                'manufacturer': getattr(port, 'manufacturer', None) or None,
                'product': getattr(port, 'product', None) or None,
                'serial_number': getattr(port, 'serial_number', None) or None,
                'location': getattr(port, 'location', None) or None,
                'interface': getattr(port, 'interface', None) or None,
                'vid': vid,
                'pid': pid,
            }
        return empty

    def _probe_device(self, probe_seconds: float) -> tuple[Optional[str], List[str], bool]:
        """Escuta passivamente a serial e coleta linhas disponíveis (sem enviar comandos)"""
        responses: List[str] = []
        sample_lines: List[str] = []
        serial_responding = False

        deadline = time.time() + probe_seconds
        while time.time() < deadline:
            if self._serial.available():
                line_bytes = self._serial.readline()
                if line_bytes:
                    serial_responding = True
                    try:
                        line = line_bytes.decode('utf-8', errors='replace').strip()
                    except Exception:
                        continue
                    if line:
                        sample_lines.append(line)
                        if self._looks_like_device_info(line):
                            responses.append(line)
            else:
                time.sleep(0.05)

        reader_response = '\n'.join(responses) if responses else None
        return reader_response, sample_lines, serial_responding

    def _looks_like_device_info(self, line: str) -> bool:
        keywords = [
            'version', 'model', 'firmware', 'device', 'reader', 'antenna',
            'port', 'serial', 'hw', 'info', 'status', 'module', 'manufacturer',
            'chip', 'capabilities', 'connected', 'conectada', 'm5e',
        ]
        lower = line.lower()
        if line.startswith('{') and line.endswith('}'):
            return True
        return any(kw in lower for kw in keywords)

    def _parse_reader_info(
        self, response: Optional[str], sample_lines: Optional[List[str]] = None
    ) -> Dict[str, Optional[str]]:
        """Extrai fabricante, modelo, firmware, chip e serial da resposta do leitor"""
        result: Dict[str, Optional[str]] = {
            'model': None,
            'firmware': None,
            'manufacturer': None,
            'chip': None,
            'serial': None,
        }
        sources: List[str] = []
        if response:
            sources.append(response)
        if sample_lines:
            sources.extend(sample_lines)

        for source in sources:
            if not source:
                continue
            try:
                data = json.loads(source) if source.startswith('{') else None
            except (json.JSONDecodeError, TypeError):
                data = None

            if isinstance(data, dict):
                for key, json_keys in (
                    ('model', ('model', 'reader_model', 'device', 'reader')),
                    ('firmware', ('firmware', 'version', 'fw')),
                    ('manufacturer', ('manufacturer', 'fabricante', 'vendor', 'make')),
                    ('chip', ('chip', 'reader_chip', 'rf_chip', 'module')),
                    ('serial', ('serial', 'serial_number', 'reader_serial', 'sn')),
                ):
                    if not result[key]:
                        for jk in json_keys:
                            if data.get(jk):
                                result[key] = str(data[jk]).strip()
                                break

            patterns = {
                'model': r'(?:model|reader|device|modelo)[\s:=]+([^\n\r,;]+)',
                'firmware': r'(?:firmware|version|fw|versao)[\s:=]+([^\n\r,;]+)',
                'manufacturer': r'(?:manufacturer|fabricante|vendor|make)[\s:=]+([^\n\r,;]+)',
                'chip': r'(?:chip|rf[_\s]?chip|module|modulo)[\s:=]+([^\n\r,;]+)',
                'serial': r'(?:serial|serial[_\s]?number|sn|numero[_\s]?serie)[\s:=]+([^\n\r,;]+)',
            }
            for key, pattern in patterns.items():
                if result[key]:
                    continue
                match = re.search(pattern, source, re.IGNORECASE)
                if match:
                    result[key] = match.group(1).strip()

        return result

    def _parse_antenna_ports_total(
        self, response: Optional[str], sample_lines: List[str]
    ) -> Optional[int]:
        """Extrai total de portas de antena informado pelo leitor (nao usa config)"""
        sources: List[str] = []
        if response:
            sources.append(response)
        sources.extend(sample_lines)

        for source in sources:
            if source.startswith('{') and source.endswith('}'):
                try:
                    data = json.loads(source)
                    for key in (
                        'antenna_ports_total', 'antenna_ports', 'num_antennas',
                        'antenna_count', 'portas_antena', 'antennaPortCount',
                    ):
                        val = data.get(key)
                        if val is not None:
                            try:
                                n = int(val)
                                if 1 <= n <= self._max_antenna_ports:
                                    return n
                            except (ValueError, TypeError):
                                continue
                except (json.JSONDecodeError, TypeError):
                    pass

            match = re.search(
                r'(?:antenna[_\s]?ports?[_\s]?total|total[_\s]?portas?[_\s]?antena|num[_\s]?antennas?)[\s:=]+(\d{1,2})',
                source,
                re.IGNORECASE,
            )
            if match:
                try:
                    n = int(match.group(1))
                    if 1 <= n <= self._max_antenna_ports:
                        return n
                except ValueError:
                    pass

        return None

    def _parse_active_antennas(
        self, response: Optional[str], sample_lines: List[str]
    ) -> Optional[List[int]]:
        """Extrai lista de antenas ativas da resposta do leitor ou amostras brutas"""
        sources: List[str] = []
        if response:
            sources.append(response)
        sources.extend(sample_lines)

        active_keywords = re.compile(
            r'(?:active[_\s]?antennas?|antenas?[_\s]?ativas?|enabled[_\s]?antennas?)',
            re.IGNORECASE,
        )

        for source in sources:
            if source.startswith('{') and source.endswith('}'):
                try:
                    data = json.loads(source)
                    active = (
                        data.get('antenas_ativas')
                        or data.get('active_antennas')
                        or data.get('antennas_active')
                        or data.get('enabled_antennas')
                    )
                    if active is not None:
                        parsed = self._normalize_antenna_list(active)
                        if parsed:
                            return parsed
                except (json.JSONDecodeError, TypeError):
                    pass

            if not active_keywords.search(source):
                continue

            patterns = [
                r'(?:active[_\s]?antennas?|antenas?[_\s]?ativas?|enabled[_\s]?antennas?)[\s:=]+\[?([\d,\s\-]+)\]?',
                r'(?:antenna[_\s]?ports?|portas?[_\s]?antena)[\s:=]+\[?([\d,\s\-]+)\]?',
            ]
            for pattern in patterns:
                match = re.search(pattern, source, re.IGNORECASE)
                if match:
                    parsed = self._normalize_antenna_list(match.group(1))
                    if parsed:
                        return parsed

            bitmap_match = re.search(
                r'(?:active[_\s]?)?(?:bitmap|bitmask|mask)[\s:=]+(?:0x)?([0-9A-Fa-f]+)',
                source,
                re.IGNORECASE,
            )
            if bitmap_match:
                parsed = self._antennas_from_bitmap(bitmap_match.group(1))
                if parsed:
                    return parsed

        return None

    def _parse_connected_antennas(
        self, response: Optional[str], sample_lines: List[str]
    ) -> Optional[List[int]]:
        """Extrai antenas fisicamente conectadas (distinto de ativas)"""
        sources: List[str] = []
        if response:
            sources.append(response)
        sources.extend(sample_lines)

        connected_keywords = re.compile(
            r'(?:connected[_\s]?antennas?|antenas?[_\s]?conectadas?|antenna[_\s]?detect)',
            re.IGNORECASE,
        )

        for source in sources:
            if source.startswith('{') and source.endswith('}'):
                try:
                    data = json.loads(source)
                    connected = (
                        data.get('antenas_conectadas')
                        or data.get('connected_antennas')
                        or data.get('antennas_connected')
                        or data.get('detected_antennas')
                    )
                    if connected is not None:
                        parsed = self._normalize_antenna_list(connected)
                        if parsed:
                            return parsed
                except (json.JSONDecodeError, TypeError):
                    pass

            if not connected_keywords.search(source):
                continue

            patterns = [
                r'(?:connected[_\s]?antennas?|antenas?[_\s]?conectadas?|detected[_\s]?antennas?)[\s:=]+\[?([\d,\s\-]+)\]?',
                r'(?:antenna[_\s]?detect|portas?[_\s]?conectadas?)[\s:=]+\[?([\d,\s\-]+)\]?',
            ]
            for pattern in patterns:
                match = re.search(pattern, source, re.IGNORECASE)
                if match:
                    parsed = self._normalize_antenna_list(match.group(1))
                    if parsed:
                        return parsed

            bitmap_match = re.search(
                r'connected[_\s]?(?:bitmap|bitmask|mask)[\s:=]+(?:0x)?([0-9A-Fa-f]+)',
                source,
                re.IGNORECASE,
            )
            if bitmap_match:
                parsed = self._antennas_from_bitmap(bitmap_match.group(1))
                if parsed:
                    return parsed

        return None

    def _normalize_antenna_list(self, value) -> List[int]:
        """Normaliza valor para lista de portas de antena (1..antenna_ports)"""
        if isinstance(value, list):
            nums = []
            for item in value:
                try:
                    n = int(item)
                    if 1 <= n <= self._max_antenna_ports:
                        nums.append(n)
                except (ValueError, TypeError):
                    continue
            return sorted(set(nums)) if nums else []

        if isinstance(value, str):
            nums = []
            for part in value.replace(';', ',').split(','):
                part = part.strip()
                if not part:
                    continue
                if '-' in part:
                    try:
                        start, end = part.split('-', 1)
                        for n in range(int(start.strip()), int(end.strip()) + 1):
                            if 1 <= n <= self._max_antenna_ports:
                                nums.append(n)
                    except ValueError:
                        continue
                elif part.isdigit():
                    n = int(part)
                    if 1 <= n <= self._max_antenna_ports:
                        nums.append(n)
            return sorted(set(nums)) if nums else []

        if isinstance(value, int) and 1 <= value <= self._max_antenna_ports:
            return [value]

        return []

    def _antennas_from_bitmap(self, hex_str: str) -> List[int]:
        """Converte bitmask hexadecimal em lista de antenas (1-indexed)"""
        try:
            bitmask = int(hex_str, 16)
            antennas = [
                i + 1 for i in range(self._max_antenna_ports) if bitmask & (1 << i)
            ]
            return antennas
        except ValueError:
            return []
