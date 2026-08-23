#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Aplicação RFID Client - Arquitetura Limpa
Sistema para leitura de etiquetas RFID via Arduino e envio para API
"""
import sys
import os
import time
import json
from dataclasses import replace
from typing import Optional, Tuple
try:
    import serial
except ImportError:
    print("\n[ERRO] Modulo 'serial' (pyserial) nao encontrado!")
    print("\nPara instalar, execute:")
    print("  pip install pyserial")
    sys.exit(1)

try:
    import requests
except ImportError:
    print("\n[ERRO] Modulo 'requests' nao encontrado!")
    print("\nPara instalar, execute:")
    print("  pip install requests")
    sys.exit(1)

# Importações da aplicação
from infrastructure.config.app_config import AppConfig
from infrastructure.repositories.sqlite_config_repository import SQLiteConfigRepository
from infrastructure.config.reader_config_store import ReaderConfigStore, sync_reader_config_from_server
from infrastructure.auth.token_manager import TokenManager
from infrastructure.auth.integrity_checker import IntegrityChecker
from domain.interfaces.serial_port import ISerialPort
from infrastructure.serial.serial_port_adapter import SerialPortAdapter
from infrastructure.serial.invelion_protocol import (
    FirmwareInfo,
    discover_firmware,
    get_firmware_version,
    get_reader_temperature,
    resolve_reader_address,
)
from infrastructure.serial.rfid_parser import RFIDParser
from infrastructure.serial.serial_rfid_reader import SerialRFIDReader
from infrastructure.serial.serial_activity_tracker import SerialActivityTracker
from infrastructure.serial.reader_telemetry import ReaderTelemetryCollector
from infrastructure.serial.device_info_collector import DeviceInfoCollector
from infrastructure.api.http_api_client import HTTPAPIClient
from application.use_cases.read_rfid_use_case import ReadRFIDUseCase
from application.use_cases.send_tag_api_use_case import SendTagToAPIUseCase
from application.use_cases.register_device_use_case import RegisterDeviceUseCase
from domain.services.tag_presence_filter import TagPresenceFilter
from presentation.cli import CLI


def select_serial_port() -> Optional[str]:
    """Lista portas disponiveis e permite escolha manual pelo usuario."""
    ports_detail = SerialPortAdapter.list_ports_detailed()

    if not ports_detail:
        print("[ERRO] Nenhuma porta serial encontrada!")
        return None

    ports = [p['device'] for p in ports_detail]

    if len(ports) == 1:
        selected = ports[0]
        print(f"[*] Porta unica detectada: {selected}")
        return selected

    print("\n" + "=" * 60)
    print("PORTAS SERIAIS DISPONIVEIS:")
    print("=" * 60)
    for idx, p in enumerate(ports_detail, 1):
        desc = p['description'] or '(sem descricao)'
        print(f"  {idx} - {p['device']}  |  {desc}")
    print("=" * 60)
    print("[*] Escolha a porta do LEITOR RFID")
    print("[*] Baudrate fixo: 115200 bps")
    print("=" * 60 + "\n")
    sys.stdout.flush()

    try:
        choice = input(f"Escolha a porta (1-{len(ports)}) ou Enter para primeira: ").strip()

        if not choice:
            selected = ports[0]
            print(f"[*] Usando primeira porta: {selected}")
            return selected

        choice_num = int(choice)
        if 1 <= choice_num <= len(ports):
            selected = ports[choice_num - 1]
            print(f"[*] Porta selecionada: {selected}")
            return selected
        print(f"[ERRO] Escolha invalida! Usando primeira porta: {ports[0]}")
        return ports[0]

    except (ValueError, KeyboardInterrupt, EOFError):
        print(f"[*] Usando primeira porta automaticamente: {ports[0]}")
        return ports[0]


def verify_reader_port(serial_port: ISerialPort, wait_seconds: float = 2.0) -> bool:
    """Verifica se ha dados no buffer serial (leitor UHF pode estar ocioso sem tag)."""
    deadline = time.time() + wait_seconds
    while time.time() < deadline:
        if serial_port.available():
            return True
        time.sleep(0.05)
    return False


def setup_invelion_reader(
    serial_port: ISerialPort,
) -> Tuple[bool, int, Optional[FirmwareInfo]]:
    """Modo Invelion/E710: descobre endereco e consulta firmware (UHFDemo V5.3)."""
    mode = os.getenv('RFID_READER_MODE', 'auto').lower()
    if mode == 'text':
        return False, 0x01, None

    timeout = float(os.getenv('RFID_FIRMWARE_TIMEOUT', '0.6'))
    firmware = discover_firmware(serial_port, timeout=timeout)

    if firmware is None:
        address = resolve_reader_address(serial_port)
        firmware = get_firmware_version(serial_port, address, timeout=timeout)

    if firmware:
        print(
            f"[OK] GetFirmwareVersion — firmware {firmware.version_str} "
            f"(endereco 0x{firmware.address:02X})"
        )
        return True, firmware.address, firmware

    address = resolve_reader_address(serial_port)
    print(
        "\n[AVISO] Leitor nao respondeu GetFirmwareVersion (0x72).\n"
        "        Igual ao UHFDemo: Connect abre a COM, firmware e comando separado.\n"
        "        No demo: marque E710, RS232, 115200, depois GetFirmwareVersion.\n"
        "        Teste: python scripts/diagnose_invelion.py COM1  e  COM2\n"
        "        DIP 7-8 ON costuma ser endereco 0x03: set RFID_READER_ADDRESS=3"
    )
    return True, address, None


def create_serial_port(
    port: Optional[str], config: AppConfig
) -> Tuple[Optional[SerialPortAdapter], Optional[str], int]:
    """Cria e configura porta serial. Retorna (adapter, porta, baudrate ativo)."""
    baudrate = config.serial_baudrate

    if port is None:
        port = select_serial_port()
        if not port:
            return None, None, baudrate

    print(f"[*] Abrindo porta serial: {port}")

    try:
        adapter = SerialPortAdapter(
            port=port,
            baudrate=baudrate,
            timeout=config.serial_timeout
        )

        time.sleep(1.5)

        print(f"[OK] Conectado com sucesso na porta {port}")
        print(f"[*] Baudrate: {baudrate}")
        print(f"[*] Timeout: {config.serial_timeout} segundo(s)")
        if verify_reader_port(adapter, wait_seconds=2.0):
            print(f"[OK] Dados recebidos na serial — dispositivo respondendo em {port}")
        else:
            print(
                f"[*] Sem dados imediatos em {port}. "
                f"Normal sem tag — aproxime uma etiqueta UHF na antena."
            )

        return adapter, port, baudrate

    except Exception as e:
        print(f"[ERRO] Erro ao conectar na porta {port}: {e}")
        return None, None, baudrate


def bootstrap_if_needed(config: AppConfig, token_manager: TokenManager, api_client: HTTPAPIClient, integrity_checker: IntegrityChecker) -> bool:
    """Faz bootstrap se necessário (não tem token de sessão válido)
    
    Returns:
        True se bootstrap foi bem-sucedido ou se pode continuar sem bootstrap, False caso contrário
    """
    if not token_manager.needs_bootstrap():
        session_token = token_manager.get_session_token()
        print("\n" + "=" * 60)
        print("[*] TOKEN DE SESSÃO ENCONTRADO NO BANCO")
        print("=" * 60)
        print("[OK] Cliente já possui session_token válido salvo no banco SQLite")
        print(f"[*] Token: {session_token[:30]}... (do banco)")
        print("[*] Bootstrap NÃO será feito (não é primeira vez)")
        print("[*] Cliente usará APENAS o session_token do banco")
        print("=" * 60)
        return True  # Já tem token de sessão válido
    
    # Verifica se bootstrap está desabilitado via env var
    bootstrap_disabled = os.getenv('DISABLE_BOOTSTRAP', 'false').lower() == 'true'
    if bootstrap_disabled:
        print("[AVISO] Bootstrap desabilitado via DISABLE_BOOTSTRAP=true")
        print("[*] Usando token do config diretamente (modo compatibilidade)")
        return True  # Permite continuar sem bootstrap
    
    print("\n[*] Iniciando processo de bootstrap...")
    
    # Obtém bootstrap token
    bootstrap_token = token_manager.get_bootstrap_token()
    if not bootstrap_token:
        bootstrap_token = config.api_token  # Usa token do config como bootstrap
    
    # DEBUG: Verifica se o token está completo
    if bootstrap_token:
        print(f"\n[*] Bootstrap Token obtido:")
        print(f"    Token: {bootstrap_token[:30]}...{bootstrap_token[-10:]} (tamanho: {len(bootstrap_token)} caracteres)")
        print(f"    Token completo: {'SIM' if len(bootstrap_token) >= 60 else 'NÃO - TOKEN PODE ESTAR INCOMPLETO!'}")
    
    if not bootstrap_token:
        print("[AVISO] Token de bootstrap não encontrado!")
        print("[*] Continuando sem bootstrap (modo compatibilidade)")
        return True  # Permite continuar sem bootstrap
    
    # Calcula hash de integridade
    print("[*] Validando integridade do código...")
    script_hash = integrity_checker.calculate_integrity_hash()
    if not script_hash:
        print("[AVISO] Não foi possível calcular hash de integridade")
    
    device_id = token_manager.device_id
    antenna_id = config.antenna_id
    
    print(f"\n[*] Bootstrap - Usando TOKEN INICIAL (padrão):")
    print(f"    Token inicial: {bootstrap_token[:20]}... (padrão para primeira conexão)")
    print(f"\n[*] Enviando requisição de bootstrap ao servidor...")
    print(f"    Device ID: {device_id}")
    print(f"    Antenna ID: {antenna_id}")
    print(f"    Script Hash: {script_hash[:16]}..." if script_hash else "    Script Hash: (não disponível)")
    print(f"\n[*] Aguardando resposta do servidor...")
    print(f"[*] Servidor deve retornar token aleatório (session_token)...")
    
    # Faz bootstrap usando token inicial (padrão) - SEMPRE solicita token aleatório
    success, error_msg, response_data = api_client.bootstrap(
        bootstrap_token=bootstrap_token,
        script_hash=script_hash,
        antenna_id=antenna_id,
        device_id=device_id
    )
    
    if success and response_data:
        session_token = response_data.get('session_token')
        expires_in = response_data.get('expires_in')
        
        # Salva token de sessão (aleatório) no banco SQLite PERMANENTEMENTE
        if session_token:
            token_manager.set_session_token(session_token, expires_in_seconds=expires_in)
            print(f"\n" + "=" * 60)
            print(f"[OK] Bootstrap concluído com sucesso!")
            print(f"=" * 60)
            print(f"[OK] Token ALEATÓRIO recebido do servidor: {session_token[:30]}...")
            print(f"[OK] Token aleatório SALVO PERMANENTEMENTE no banco SQLite")
            print(f"\n[*] IMPORTANTE - PRIMEIRA VEZ (MARCADO):")
            print(f"    ✅ Esta foi a PRIMEIRA conexão nesta máquina")
            print(f"    ✅ Token aleatório foi SALVO NO BANCO SQLite (persistente)")
            print(f"    ✅ Token aleatório será usado MESMO APÓS DESLIGAR O APP")
            print(f"\n[*] PRÓXIMAS EXECUÇÕES:")
            print(f"    ✅ Cliente lerá session_token do banco automaticamente")
            print(f"    ✅ Cliente usará APENAS session_token (NÃO fará bootstrap novamente)")
            print(f"    ✅ Token padrão inicial NÃO será mais usado nas requisições")
            if expires_in:
                hours = expires_in // 3600
                print(f"\n[*] Token aleatório válido por {hours} horas")
                print(f"[*] Após expirar, fará bootstrap novamente automaticamente")
            print("=" * 60)
            return True
        else:
            print("[ERRO] Resposta de bootstrap não contém session_token")
            print("[*] Servidor deve retornar session_token na resposta")
            return False
    else:
        # Se endpoint não existe (404), permite continuar em modo compatibilidade
        if "404" in str(error_msg) or "Not Found" in str(error_msg):
            print(f"\n[AVISO] Endpoint de bootstrap não encontrado no servidor (404)")
            print("[*] Servidor ainda não implementou endpoint /bootstrap/")
            print("[*] Continuando em modo compatibilidade (usando token inicial diretamente)")
            print("[*] Configure DISABLE_BOOTSTRAP=true para evitar tentativas")
            return True  # Permite continuar em modo compatibilidade
        
        # Outros erros
        print(f"\n[ERRO] Bootstrap falhou: {error_msg}")
        print("[*] Verifique:")
        print("  1. Se o token inicial está correto")
        print("  2. Se o servidor está acessível")
        print("  3. Se o hash de integridade foi aceito")
        return False  # Falha no bootstrap - não tem token aleatório


def main():
    """Função principal - Composição de dependências"""
    # Carrega configuração (SQLite por padrão, pode desativar com USE_SQLITE_CONFIG=false)
    use_sqlite = os.getenv('USE_SQLITE_CONFIG', 'true').lower() == 'true'
    config = AppConfig.from_source(use_sqlite=use_sqlite)
    
    # Cria repositório SQLite para tokens
    repository = SQLiteConfigRepository(db_path='rfid_config.db')
    reader_config_store = ReaderConfigStore(repository)
    print("[*] Config do leitor (cache local):")
    print(f"    Versao : {reader_config_store.version}")
    print(f"    Parametros: {reader_config_store.config.summary_line()}")

    
    # Cria gerenciador de tokens e validador de integridade
    token_manager = TokenManager(repository)
    integrity_checker = IntegrityChecker()
    
    # Porta pode ser passada como argumento
    port_arg = sys.argv[1] if len(sys.argv) > 1 else None
    if port_arg:
        print(f"[*] Porta especificada via argumento: {port_arg}")
    
    # Cria porta serial
    serial_port, port_name, active_baudrate = create_serial_port(port_arg, config)
    if not serial_port or not port_name:
        print("\n[ERRO] Nao foi possivel conectar ao leitor serial")
        print("\nVerifique:")
        print("  1. Se o leitor esta conectado na COM correta")
        print("  2. Se o leitor esta ligado e com cabo serial ok")
        print("  3. Baudrate Invelion RS232: 115200 (RFID_SERIAL_BAUDRATE)")
        sys.exit(1)

    use_invelion, reader_address, firmware_info = setup_invelion_reader(serial_port)
    if use_invelion:
        print("\n" + "=" * 60)
        print("[*] MODO INVELION UHF E710 — inventario ativo")
        print("=" * 60)
        print(f"    Endereco leitor : 0x{reader_address:02X}")
        fw = firmware_info.version_str if firmware_info else "(nao detectado)"
        print(f"    Firmware        : {fw}")
        print(f"    Baudrate        : {active_baudrate}")
        print(f"    Intervalo invent: {os.getenv('RFID_INVENTORY_INTERVAL', '0.15')}s")
        print(f"    Antenas ativas  : {reader_config_store.config.active_antennas_label()} (servidor)")
        print("=" * 60)
        print("[*] Conecte antena SMA + aproxime etiqueta UHF para leitura")
        print("=" * 60)
    elif os.getenv('RFID_READER_MODE', 'auto').lower() == 'text':
        print("[*] Modo texto/linha (RFID_READER_MODE=text)")

    if not verify_reader_port(serial_port, wait_seconds=0.5) and not use_invelion:
        print(
            f"\n[*] Serial ociosa no momento (normal sem tag). "
            f"Baudrate: {active_baudrate}. Aproxime uma tag."
        )
    
    # Cria parser
    parser = RFIDParser()

    activity_tracker = SerialActivityTracker(
        port_name=port_name,
        baudrate=active_baudrate,
        port_open=serial_port.is_open(),
    )
    print(
        f"[OK] Porta {port_name} aberta e escutando — "
        f"monitoramento ativo (heartbeat 30s)"
    )
    
    presence_filter = TagPresenceFilter(
        enabled=reader_config_store.config.reading_dedupe_enabled,
        absent_seconds=reader_config_store.config.presence_absent_seconds,
        absent_miss_polls=reader_config_store.config.presence_absent_miss_polls,
    )

    # Cria leitor RFID
    rfid_reader = SerialRFIDReader(
        serial_port=serial_port,
        config=config,
        parser=parser,
        activity_tracker=activity_tracker,
        invelion_mode=use_invelion,
        reader_address=reader_address,
        reader_config_store=reader_config_store,
        presence_filter=presence_filter,
    )
    
    # Cria cliente de API (com token_manager para gerenciar tokens)
    api_client = HTTPAPIClient(config, token_manager=token_manager)
    
    # Faz bootstrap se necessário (primeira vez em cada máquina)
    # IMPORTANTE: Bootstrap usa token inicial (padrão), depois usa apenas token aleatório
    bootstrap_success = bootstrap_if_needed(config, token_manager, api_client, integrity_checker)
    sync_reader_config_from_server(api_client, reader_config_store, token_manager.device_id)
    cfg_after_sync = reader_config_store.config
    print(
        f"[*] Config vinculada ao device {token_manager.device_id[:8]}... | "
        f"{cfg_after_sync.summary_line()} (v{cfg_after_sync.config_version})"
    )
    
    # Verifica qual token será usado nas requisições
    session_token = token_manager.get_session_token()
    bootstrap_token, _ = token_manager.get_token_for_request()
    
    # Confirma qual token será usado nas requisições normais
    if session_token:
        print(f"\n" + "=" * 60)
        print(f"[*] AUTENTICAÇÃO ATIVA")
        print("=" * 60)
        print(f"[*] Token usado: TOKEN ALEATÓRIO (do banco SQLite)")
        print(f"[*] Device ID: {token_manager.device_id}")
        print(f"[*] Status: Token aleatório salvo no banco após bootstrap")
        print(f"[*] Próximas requisições: usarão APENAS token aleatório")
        print(f"[*] Token padrão: NÃO será mais usado nas requisições")
        print("=" * 60)
    else:
        # Modo compatibilidade - usando token inicial diretamente
        if bootstrap_token:
            print(f"\n" + "=" * 60)
            print(f"[*] MODO COMPATIBILIDADE")
            print("=" * 60)
            print(f"[*] Token usado: TOKEN INICIAL (padrão)")
            print(f"[*] Motivo: Bootstrap não concluído ou não disponível no servidor")
            print(f"[*] Todas as requisições usarão token inicial diretamente")
            print("=" * 60)
        else:
            print(f"\n[ERRO] Nenhum token disponível!")
            rfid_reader.close()
            serial_port.close()
            sys.exit(1)

    # Fluxo 1: Registro/reconhecimento do dispositivo (separado de leituras)
    print("\n" + "=" * 60)
    print("[*] REGISTRO DO DISPOSITIVO NO SERVIDOR")
    print("=" * 60)

    device_collector = DeviceInfoCollector(
        serial_port=serial_port,
        port_name=port_name,
        baudrate=active_baudrate,
        antenna_id=config.antenna_id,
        device_id=token_manager.device_id,
        antenna_ports=config.antenna_ports,
    )
    serial_responding = verify_reader_port(serial_port, wait_seconds=0.5)
    device_info = device_collector.collect(serial_responding=serial_responding, active_probe=False)
    if firmware_info:
        device_info = replace(
            device_info,
            reader_firmware=firmware_info.version_str,
            reader_model=device_info.reader_model or "Impinj E710",
            serial_responding=True,
        )
    device_info.print_collection_report()
    register_use_case = RegisterDeviceUseCase(api_client)
    reg_success, reg_error, reg_payload, reg_response = register_use_case.execute(
        device_info,
        extra_dispositivo={
            'reader_config_aplicada': reader_config_store.config.to_api_applied(),
            'reader_config_version_local': reader_config_store.version,
        },
    )
    if reg_response:
        changed, msg = reader_config_store.merge_api_response(reg_response)
        if changed:
            print(f'[OK] Config recebida no registro: {msg}')

    print("\n[*] Payload JSON para endpoint /registro/ (implementar no servidor):")
    print(json.dumps(reg_payload, indent=2, ensure_ascii=False))

    if reg_success:
        print("\n[OK] Dispositivo registrado no servidor com sucesso")
    else:
        print(f"\n[AVISO] Registro do dispositivo falhou: {reg_error}")
        print("[*] Use o payload JSON acima para criar o endpoint no servidor")
    print("=" * 60)
    
    # Cria repositório para leituras RFID (persistência e retry)
    from infrastructure.repositories.rfid_reading_repository import RFIDReadingRepository
    reading_repository = RFIDReadingRepository(db_path='rfid_config.db')
    
    # Cria casos de uso
    read_use_case = ReadRFIDUseCase(rfid_reader)
    send_use_case = SendTagToAPIUseCase(api_client, reading_repository=reading_repository)
    
    # Função para retry de bootstrap quando receber erro 401
    def retry_bootstrap():
        """Função para tentar fazer bootstrap novamente"""
        return bootstrap_if_needed(config, token_manager, api_client, integrity_checker)
    
    serial_io_lock = getattr(serial_port, "io_lock", None)

    initial_temperature = None
    if use_invelion:
        try:
            initial_temperature = get_reader_temperature(serial_port, reader_address)
        except Exception:
            pass

    telemetry_collector = ReaderTelemetryCollector(
        serial_port=serial_port,
        port_name=port_name,
        baudrate=active_baudrate,
        device_info=device_info,
        firmware_info=firmware_info,
        reader_address=reader_address,
        invelion_mode=use_invelion,
        io_lock=serial_io_lock,
        cached_temperature=float(initial_temperature) if initial_temperature is not None else None,
    )

    cli = CLI(
        read_use_case=read_use_case,
        send_use_case=send_use_case,
        config=config,
        api_client=api_client,
        bootstrap_retry_func=retry_bootstrap,
        device_info=device_info,
        activity_tracker=activity_tracker,
        reader_config_store=reader_config_store,
        telemetry_collector=telemetry_collector,
    )
    
    try:
        # Executa aplicação
        cli.run()
    finally:
        # Cleanup
        rfid_reader.close()
        serial_port.close()


if __name__ == "__main__":
    main()
