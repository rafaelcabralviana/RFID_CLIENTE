"""Coleta telemetria operacional do leitor UHF para heartbeat."""
from __future__ import annotations

import threading
import time
from typing import Any, Dict, Optional, TYPE_CHECKING

from domain.entities.device_info import DeviceInfo
from infrastructure.serial.invelion_protocol import (
    FirmwareInfo,
    get_reader_temperature,
)

if TYPE_CHECKING:
    from domain.interfaces.serial_port import ISerialPort


class ReaderTelemetryCollector:
    """Monta payload de telemetria (leitor_serial) para POST /heartbeat/."""

    def __init__(
        self,
        serial_port: Optional["ISerialPort"],
        port_name: str,
        baudrate: int,
        device_info: Optional[DeviceInfo] = None,
        firmware_info: Optional[FirmwareInfo] = None,
        reader_address: int = 0x01,
        invelion_mode: bool = False,
        io_lock: Optional[threading.Lock] = None,
        cached_temperature: Optional[float] = None,
    ):
        self._serial = serial_port
        self._port_name = port_name
        self._baudrate = baudrate
        self._device_info = device_info
        self._firmware_info = firmware_info
        self._reader_address = reader_address & 0xFF
        self._invelion_mode = invelion_mode
        self._io_lock = io_lock or threading.Lock()
        self._cached_temperature = cached_temperature
        self._cached_temperature_at = time.monotonic() if cached_temperature is not None else 0.0

    def build_heartbeat_fields(self) -> Dict[str, Any]:
        return {
            "serial_port": self._port_name,
            "baudrate": self._baudrate,
            "leitor_serial": self._build_leitor_serial(),
        }

    def _build_leitor_serial(self) -> Dict[str, Any]:
        info = self._device_info
        leitor: Dict[str, Any] = {
            "fabricante": (info.reader_manufacturer if info and info.reader_manufacturer else "Invelion"),
            "modelo": (info.reader_model if info and info.reader_model else "E710"),
            "chip": (info.reader_chip if info and info.reader_chip else "Impinj E710"),
        }

        firmware = self._resolve_firmware()
        if firmware:
            leitor["firmware"] = firmware

        serial_number = self._resolve_serial_number()
        if serial_number:
            leitor["serial"] = serial_number

        temp = self._poll_temperature()
        if temp is not None:
            leitor["temperatura_c"] = temp

        if info and info.serial_responding:
            leitor["serial_responding"] = True

        return leitor

    def _resolve_firmware(self) -> Optional[str]:
        if self._firmware_info:
            return self._firmware_info.version_str
        if self._device_info and self._device_info.reader_firmware:
            return self._device_info.reader_firmware
        return None

    def _resolve_serial_number(self) -> Optional[str]:
        if self._device_info:
            if self._device_info.reader_serial:
                return self._device_info.reader_serial
            if self._device_info.usb_serial_number:
                return self._device_info.usb_serial_number
        return None

    def note_temperature(self, temp: Optional[float]) -> None:
        if temp is None:
            return
        self._cached_temperature = float(temp)
        self._cached_temperature_at = time.monotonic()

    def _poll_temperature(self) -> Optional[float]:
        if not self._invelion_mode or not self._serial or not self._serial.is_open():
            return self._cached_temperature

        acquired = self._io_lock.acquire(timeout=2.0)
        if not acquired:
            return self._cached_temperature

        try:
            temp = get_reader_temperature(self._serial, self._reader_address)
            if temp is not None:
                self.note_temperature(temp)
                return float(temp)
            return self._cached_temperature
        finally:
            self._io_lock.release()

    def format_heartbeat_log(self, leitor_serial: Dict[str, Any]) -> str:
        fw = leitor_serial.get("firmware", "-")
        return f"[OK] Heartbeat enviado — {self._port_name} @ {self._baudrate} | firmware={fw}"
