"""Parser para dados RFID recebidos do Arduino"""
import json
import re
from typing import Optional
from domain.entities.rfid_tag import RFIDTag


class RFIDParser:
    """Parser responsável por extrair informações RFID de strings"""
    
    # Padrões de erro que devem ser ignorados
    ERROR_PATTERNS = [
        r'PCD_Authenticate.*failed',
        r'Timeout in communication',
        r'Communication.*failed',
        r'No card detected',
        r'mifare_read.*failed',
        r'crc.*does not match',
        r'CRC.*does not match',
    ]
    
    # Mapeamento de códigos de tipo PICC
    PICC_TYPE_MAP = {
        '0': 'Unknown',
        '4': 'MIFARE 1KB',
        '8': 'MIFARE 4KB',
        '18': 'MIFARE Ultralight',
        '24': 'NTAG213',
        '25': 'NTAG215',
        '26': 'NTAG216',
        '04': 'MIFARE 1KB',
        '08': 'MIFARE 4KB',
        '12': 'MIFARE Ultralight',
        '18': 'NTAG213',
        '19': 'NTAG215',
        '1A': 'NTAG216',
    }
    
    def parse(self, data: str) -> Optional[RFIDTag]:
        """Parseia dados recebidos e retorna RFIDTag se válido
        
        Args:
            data: String com dados recebidos do Arduino
            
        Returns:
            RFIDTag se dados válidos foram encontrados, None caso contrário
        """
        if not data or not data.strip():
            return None
        
        # Verifica se é mensagem de erro
        if self._is_error_message(data):
            return None
        
        # Tenta parsear como JSON primeiro
        tag = self._parse_json(data)
        if tag:
            return tag
        
        # Parseia formato texto
        tag = self._parse_text(data)
        return tag
    
    def _is_error_message(self, data: str) -> bool:
        """Verifica se a mensagem é um erro/debug"""
        has_card_data = bool(re.search(r'(?:Card UID|UID|SAK|PICC)', data, re.IGNORECASE))
        
        for pattern in self.ERROR_PATTERNS:
            if re.search(pattern, data, re.IGNORECASE) and not has_card_data:
                return True
        return False
    
    def _parse_json(self, data: str) -> Optional[RFIDTag]:
        """Tenta parsear como JSON"""
        try:
            parsed = json.loads(data)
            uid = parsed.get('uid') or parsed.get('UID') or parsed.get('card_uid')
            epc = parsed.get('epc') or parsed.get('EPC') or parsed.get('tag_rfid')
            if not uid and epc:
                uid = epc
            if not uid:
                return None

            uid_normalized = self._normalize_uid(str(uid))
            if not uid_normalized:
                return None

            antenna_port = self._extract_antenna_port_from_fields(parsed)
            hub_antenna_id = self._extract_hub_antenna_id(parsed)

            rssi = parsed.get('rssi') or parsed.get('RSSI')
            if rssi is not None:
                try:
                    rssi = int(rssi)
                except (ValueError, TypeError):
                    rssi = None

            return RFIDTag(
                uid=uid_normalized,
                sak=parsed.get('sak') or parsed.get('SAK') or parsed.get('card_sak'),
                picc_type=parsed.get('type') or parsed.get('TYPE') or parsed.get('picc_type'),
                antenna_id=hub_antenna_id,
                epc=str(epc).upper() if epc else None,
                rssi=rssi,
                antenna_port=antenna_port,
            )
        except (json.JSONDecodeError, ValueError):
            return None
    
    def _parse_text(self, data: str) -> Optional[RFIDTag]:
        """Parseia formato de texto do leitor"""
        uid = self._extract_uid(data)
        if not uid:
            return None

        rssi = self._extract_rssi(data)
        
        return RFIDTag(
            uid=uid,
            sak=self._extract_sak(data),
            picc_type=self._extract_picc_type(data),
            antenna_port=self._extract_antenna_port(data),
            rssi=rssi,
            epc=uid if re.search(r'(?:EPC|epc)[\s:]', data) else None,
        )
    
    def _extract_uid(self, data: str) -> Optional[str]:
        """Extrai UID/EPC dos dados (8-64 caracteres hex para leitores UHF)"""
        patterns = [
            r'Card\s+UID[\s:]+([A-Fa-f0-9\s]{1,70}?)(?=\s*(?:Card\s+SAK|Card\s+UID|SAK|PICC|TYPE|ANTENNA|\n|$))',
            r'(?:^|\s)(?:UID|uid|card_uid)[\s:]+([A-Fa-f0-9\s]{1,70}?)(?=\s*(?:Card\s+SAK|Card\s+UID|SAK|PICC|TYPE|ANTENNA|\n|$))',
            r'(?:EPC|epc)[\s:]+([A-Fa-f0-9\s]{1,70}?)(?=\s*(?:Card|SAK|PICC|TYPE|ANTENNA|RSSI|\n|$))',
        ]

        for pattern in patterns:
            match = re.search(pattern, data, re.IGNORECASE)
            if match:
                uid_normalized = self._normalize_uid(match.group(1))
                if uid_normalized:
                    return uid_normalized

        return None

    def _normalize_uid(self, raw: str) -> Optional[str]:
        """Normaliza e valida UID/EPC (8-64 caracteres hexadecimais)"""
        uid_raw = re.sub(r'[^\dA-Fa-f]', '', raw)
        if uid_raw and 8 <= len(uid_raw) <= 64:
            return uid_raw.upper()
        return None
    
    def _extract_sak(self, data: str) -> Optional[str]:
        """Extrai SAK dos dados"""
        # Formato "Card SAK:"
        match = re.search(r'Card\s+SAK[\s:]+([A-Fa-f0-9]+)', data, re.IGNORECASE)
        if match:
            return match.group(1).strip().upper()
        
        # Formato "SAK:"
        match = re.search(r'(?:^|\s)(?:SAK|sak|card_sak)[\s:]+([A-Fa-f0-9]+)', data, re.IGNORECASE)
        if match:
            return match.group(1).strip().upper()
        
        return None
    
    def _extract_picc_type(self, data: str) -> Optional[str]:
        """Extrai tipo PICC dos dados"""
        # Formato "PICC type:"
        match = re.search(r'PICC\s+type[\s:]+([A-Za-z0-9\s\-/]+)', data, re.IGNORECASE)
        if match:
            return match.group(1).strip()
        
        # Formato "TYPE:"
        match = re.search(r'(?:^|\s)(?:TYPE|type|picc_type|PICC_TYPE|PICC Type)[\s:]+([A-Za-z0-9\s\-/]+)', data, re.IGNORECASE)
        if match:
            return match.group(1).strip()
        
        return None
    
    def _extract_antenna_port_from_fields(self, parsed: dict) -> Optional[int]:
        """Extrai porta fisica da antena (1-16) de campos JSON do leitor"""
        for key in (
            'antenna_port', 'antennaPort', 'port', 'porta', 'PORT', 'PORTA',
            'ant', 'ANT', 'reader_antenna', 'antenna_num', 'antennaNum',
        ):
            if key in parsed and parsed[key] is not None:
                port = self._coerce_antenna_port(parsed[key])
                if port is not None:
                    return port

        for key in ('antenna', 'ANTENNA', 'Antenna'):
            if key in parsed and parsed[key] is not None:
                value = parsed[key]
                if str(value).isdigit():
                    port = self._coerce_antenna_port(value)
                    if port is not None:
                        return port
        return None

    def _extract_hub_antenna_id(self, parsed: dict) -> Optional[str]:
        """Extrai identificador do hub/dispositivo (nao confundir com porta fisica)"""
        for key in ('antenna_id', 'antenna_identificador', 'antena_identificador', 'hub_id'):
            value = parsed.get(key)
            if value and not str(value).isdigit():
                return str(value).strip()
        return None

    def _coerce_antenna_port(self, value) -> Optional[int]:
        """Converte valor para numero de porta de antena valido (1-16)"""
        try:
            port = int(value)
            if 1 <= port <= 16:
                return port
        except (ValueError, TypeError):
            pass
        return None

    def _extract_antenna_port(self, data: str) -> Optional[int]:
        """Extrai porta fisica da antena de formato texto"""
        patterns = [
            r'(?:antenna[_\s]?port|porta[_\s]?(?:de[_\s]?)?antena|port[_\s]?antena)[\s:=#-]+(\d{1,2})',
            r'(?:^|\s)(?:ANT|ant)[\s:=#-]+(\d{1,2})(?=\s|$|[,;])',
            r'(?:ANTENNA|Antenna|antena)[\s:=#-]+(\d{1,2})(?=\s|$|[,;])',
            r'(?:^|\s)(?:PORT|Port|porta)[\s:=#-]+(\d{1,2})(?=\s|$|[,;])',
        ]
        for pattern in patterns:
            match = re.search(pattern, data, re.IGNORECASE)
            if match:
                port = self._coerce_antenna_port(match.group(1))
                if port is not None:
                    return port
        return None

    def _extract_rssi(self, data: str) -> Optional[int]:
        """Extrai RSSI dos dados em formato texto"""
        match = re.search(r'(?:RSSI|rssi)[\s:=#-]+(-?\d+)', data, re.IGNORECASE)
        if match:
            try:
                return int(match.group(1))
            except ValueError:
                pass
        return None
