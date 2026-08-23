"""Catalogo de chips USB-serial conhecidos (VID/PID)"""
import re
from typing import Optional, Tuple


# Mapa (vid, pid) -> nome do chip/conversor USB
KNOWN_USB_CHIPS: dict[Tuple[int, int], str] = {
    (0x1A86, 0x7523): "WCH CH340",
    (0x1A86, 0x5523): "WCH CH341",
    (0x10C4, 0xEA60): "Silicon Labs CP2102",
    (0x10C4, 0xEA70): "Silicon Labs CP2105",
    (0x10C4, 0xEA71): "Silicon Labs CP2108",
    (0x0403, 0x6001): "FTDI FT232R",
    (0x0403, 0x6010): "FTDI FT2232",
    (0x0403, 0x6014): "FTDI FT232H",
    (0x067B, 0x2303): "Prolific PL2303",
    (0x067B, 0x23A3): "Prolific PL2303HX",
    (0x2341, 0x0043): "Arduino Uno (ATmega16U2)",
    (0x2341, 0x0001): "Arduino Uno (ATmega8U2)",
    (0x0483, 0x5740): "STMicroelectronics Virtual COM",
}


def lookup_chip_name(vid: Optional[int], pid: Optional[int]) -> Optional[str]:
    """Retorna nome do chip a partir de VID/PID USB"""
    if vid is None or pid is None:
        return None
    return KNOWN_USB_CHIPS.get((vid, pid))


def parse_vid_pid_from_hwid(hwid: Optional[str]) -> Tuple[Optional[int], Optional[int]]:
    """Extrai VID e PID do campo hwid do pyserial (ex: USB VID:PID=1A86:7523)"""
    if not hwid:
        return None, None
    match = re.search(
        r'VID[_:]*PID[=:\s]*([0-9A-Fa-f]{4})[_:\s]+([0-9A-Fa-f]{4})',
        hwid,
        re.IGNORECASE,
    )
    if not match:
        return None, None
    try:
        return int(match.group(1), 16), int(match.group(2), 16)
    except ValueError:
        return None, None
