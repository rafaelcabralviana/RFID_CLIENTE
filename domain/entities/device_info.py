"""Entidade DeviceInfo - Informações do leitor RFID conectado"""
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any, Tuple


@dataclass(frozen=True)
class DeviceInfo:
    """Informações coletadas do dispositivo leitor RFID"""
    serial_port: str
    baudrate: int
    port_description: Optional[str] = None
    port_hwid: Optional[str] = None
    device_id: Optional[str] = None
    antenna_id: Optional[str] = None
    antenna_ports: Optional[int] = None
    active_antennas: List[int] = field(default_factory=list)
    connected_antennas: List[int] = field(default_factory=list)
    reader_model: Optional[str] = None
    reader_firmware: Optional[str] = None
    reader_manufacturer: Optional[str] = None
    reader_chip: Optional[str] = None
    reader_serial: Optional[str] = None
    reader_response: Optional[str] = None
    sample_raw_lines: List[str] = field(default_factory=list)
    usb_manufacturer: Optional[str] = None
    usb_product: Optional[str] = None
    usb_serial_number: Optional[str] = None
    usb_vid: Optional[str] = None
    usb_pid: Optional[str] = None
    usb_chip: Optional[str] = None
    usb_location: Optional[str] = None
    usb_interface: Optional[str] = None
    serial_responding: bool = False
    extra: Dict[str, Any] = field(default_factory=dict)

    def get_display_name(self) -> str:
        """Nome amigavel do leitor para exibicao na interface"""
        if self.reader_model:
            return self.reader_model.strip()
        if self.usb_product:
            return self.usb_product.strip()
        if self.port_description:
            return self.port_description.strip()
        if self.usb_chip:
            return f"{self.usb_chip} ({self.serial_port})"
        return f"Leitor RFID ({self.serial_port})"

    def get_dynamic_fields(self) -> List[Tuple[str, str]]:
        """Retorna apenas campos com valor real coletado do dispositivo/USB"""
        fields: List[Tuple[str, str]] = []
        fields.append(("Porta COM", self.serial_port))

        if self.port_description:
            fields.append(("Descricao SO", self.port_description))
        if self.port_hwid:
            fields.append(("HWID", self.port_hwid))
        if self.usb_manufacturer:
            fields.append(("Adaptador USB Fabricante", self.usb_manufacturer))
        if self.usb_product:
            fields.append(("Adaptador USB Produto", self.usb_product))
        if self.usb_serial_number:
            fields.append(("Adaptador USB Serial", self.usb_serial_number))
        if self.usb_vid and self.usb_pid:
            fields.append(("Adaptador USB VID:PID", f"{self.usb_vid}:{self.usb_pid}"))
        if self.usb_chip:
            fields.append(("Adaptador USB Chip", self.usb_chip))
        if self.usb_location:
            fields.append(("Adaptador USB Location", self.usb_location))
        if self.usb_interface:
            fields.append(("Adaptador USB Interface", self.usb_interface))

        if self.serial_responding:
            fields.append(("Serial", "Dispositivo respondeu na sondagem ativa"))
        else:
            fields.append((
                "Serial",
                "Sem resposta na sondagem (leitor desligado, COM errada ou baudrate)",
            ))

        if self.serial_responding:
            if self.reader_manufacturer:
                fields.append(("Leitor Fabricante", self.reader_manufacturer))
            if self.reader_model:
                fields.append(("Leitor Modelo", self.reader_model))
            if self.reader_firmware:
                fields.append(("Leitor Firmware", self.reader_firmware))
            if self.reader_chip:
                fields.append(("Leitor Chip RFID", self.reader_chip))
            if self.reader_serial:
                fields.append(("Leitor Serial", self.reader_serial))
            if self.antenna_ports is not None:
                fields.append(("Portas antena (leitor)", str(self.antenna_ports)))
            if self.active_antennas:
                fields.append(("Antenas ativas (leitor)", ", ".join(map(str, self.active_antennas))))
            if self.connected_antennas:
                fields.append(("Antenas conectadas (leitor)", ", ".join(map(str, self.connected_antennas))))
            if self.reader_response:
                fields.append(("Resposta leitor", self.reader_response[:120]))
            if self.sample_raw_lines:
                fields.append(("Amostras serial", f"{len(self.sample_raw_lines)} linha(s)"))

        return fields

    def print_dynamic_info(self, title: str = "[*] DISPOSITIVO CONECTADO (dados reais):"):
        """Exibe somente informacoes dinamicas coletadas do hardware"""
        fields = self.get_dynamic_fields()
        print(f"\n{title}")
        print(f"    Baudrate              : {self.baudrate}")
        if self.serial_responding:
            print("    [OK] Dispositivo respondeu na sondagem ativa")
        else:
            print("    [AVISO] Dispositivo NAO respondeu — verifique COM, alimentacao e baudrate")
        for label, value in fields:
            print(f"    {label:<24}: {value}")

    def print_collection_report(self):
        """Alias para relatorio de coleta — apenas dados dinamicos"""
        self.print_dynamic_info()

    def to_api_payload(self) -> dict:
        """Payload para registro/reconhecimento do dispositivo no servidor"""
        from datetime import datetime, timezone
        timestamp = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')

        antenas: Dict[str, Any] = {}
        if self.antenna_ports is not None:
            antenas["portas_total"] = self.antenna_ports
        if self.active_antennas:
            antenas["ativas"] = self.active_antennas
        if self.connected_antennas:
            antenas["conectadas_detectadas"] = self.connected_antennas

        usb = {
            k: v for k, v in {
                "manufacturer": self.usb_manufacturer,
                "product": self.usb_product,
                "serial_number": self.usb_serial_number,
                "vid": self.usb_vid,
                "pid": self.usb_pid,
                "chip": self.usb_chip,
                "location": self.usb_location,
                "interface": self.usb_interface,
            }.items() if v
        }

        leitor = {
            k: v for k, v in {
                "fabricante": self.reader_manufacturer,
                "modelo": self.reader_model,
                "firmware": self.reader_firmware,
                "chip": self.reader_chip,
                "serial": self.reader_serial,
            }.items() if v
        }

        dispositivo: Dict[str, Any] = {
            "serial_port": self.serial_port,
            "baudrate": self.baudrate,
            "serial_responding": self.serial_responding,
        }
        if self.port_description:
            dispositivo["port_description"] = self.port_description
        if self.port_hwid:
            dispositivo["port_hwid"] = self.port_hwid
        if usb:
            dispositivo["usb"] = usb
        if leitor:
            dispositivo["leitor"] = leitor
        if antenas:
            dispositivo["antenas"] = antenas
        if self.reader_response:
            dispositivo["reader_response"] = self.reader_response
        if self.sample_raw_lines:
            dispositivo["sample_raw_lines"] = self.sample_raw_lines[:20]
        if self.extra:
            dispositivo["extra"] = self.extra

        return {
            "device_id": self.device_id,
            "antenna_id": self.antenna_id,
            "evento": "conexao",
            "timestamp": timestamp,
            "dispositivo": dispositivo,
        }
