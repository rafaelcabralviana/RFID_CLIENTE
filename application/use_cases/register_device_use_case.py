"""Caso de uso: Registrar dispositivo no servidor"""
from typing import Optional, Tuple, Dict, Any
from domain.entities.device_info import DeviceInfo
from domain.interfaces.api_client import IAPIClient


class RegisterDeviceUseCase:
    """Caso de uso para registro/reconhecimento do dispositivo leitor RFID"""

    def __init__(self, api_client: IAPIClient):
        self._api_client = api_client

    def execute(
        self,
        device_info: DeviceInfo,
        extra_dispositivo: Optional[Dict[str, Any]] = None,
    ) -> Tuple[bool, Optional[str], dict, Optional[dict]]:
        payload = device_info.to_api_payload()
        if extra_dispositivo:
            payload.setdefault("dispositivo", {}).update(extra_dispositivo)
        success, error_msg, response_data = self._api_client.register_device(payload)
        return success, error_msg, payload, response_data