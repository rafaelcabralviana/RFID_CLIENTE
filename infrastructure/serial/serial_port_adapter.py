"""Adaptador para porta serial usando pyserial"""
import serial
import serial.tools.list_ports
import threading
from typing import Optional, List
from domain.interfaces.serial_port import ISerialPort


class SerialPortAdapter(ISerialPort):
    """Adaptador concreto para porta serial"""
    
    def __init__(self, port: str, baudrate: int = 115200, timeout: float = 1.0):
        """Inicializa o adaptador serial"""
        self.port_name = port
        self._io_lock = threading.Lock()
        self._serial = serial.Serial(
            port=port,
            baudrate=baudrate,
            timeout=timeout,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE
        )
    
    def readline(self) -> Optional[bytes]:
        """Lê uma linha do buffer serial"""
        if self._serial.in_waiting > 0:
            return self._serial.readline()
        return None

    def flush_input(self):
        """Descarta dados pendentes no buffer de entrada"""
        if self._serial.is_open:
            self._serial.reset_input_buffer()

    def write(self, data: bytes) -> int:
        """Envia bytes para a porta serial"""
        return self._serial.write(data)

    def read_available_bytes(self) -> bytes:
        """Le todos os bytes disponiveis no buffer de entrada"""
        waiting = self._serial.in_waiting
        if waiting > 0:
            return self._serial.read(waiting)
        return b''
    
    def available(self) -> bool:
        """Verifica se há dados disponíveis"""
        return self._serial.in_waiting > 0
    
    def close(self):
        """Fecha a porta serial"""
        if self._serial.is_open:
            self._serial.close()
    
    def is_open(self) -> bool:
        """Verifica se a porta está aberta"""
        return self._serial.is_open

    @property
    def io_lock(self) -> threading.Lock:
        """Lock compartilhado para comandos de telemetria vs inventario."""
        return self._io_lock
    
    @staticmethod
    def list_ports() -> List[str]:
        """Lista portas seriais disponíveis"""
        return [port.device for port in serial.tools.list_ports.comports()]

    @staticmethod
    def list_ports_detailed() -> List[dict]:
        """Lista portas com descricao e metadados USB (quando disponivel)"""
        result = []
        for port in serial.tools.list_ports.comports():
            vid = getattr(port, 'vid', None)
            pid = getattr(port, 'pid', None)
            result.append({
                'device': port.device,
                'description': port.description or '',
                'hwid': port.hwid or '',
                'manufacturer': getattr(port, 'manufacturer', None) or '',
                'product': getattr(port, 'product', None) or '',
                'serial_number': getattr(port, 'serial_number', None) or '',
                'vid': vid,
                'pid': pid,
            })
        return result
