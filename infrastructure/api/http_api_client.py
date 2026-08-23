"""Cliente HTTP para API RFID - Otimizado para máxima velocidade"""
import hashlib
from typing import Optional
from datetime import datetime, timezone
from domain.entities.rfid_tag import RFIDTag
from domain.interfaces.api_client import IAPIClient
from infrastructure.config.app_config import AppConfig
import requests


class HTTPAPIClient(IAPIClient):
    """Cliente HTTP para envio de etiquetas RFID à API"""
    
    def __init__(self, config: AppConfig, token_manager=None):
        """Inicializa o cliente de API com otimizações de velocidade
        
        Args:
            config: Configuração da aplicação
            token_manager: Gerenciador de tokens (opcional, se None usa token do config)
        """
        self._config = config
        self._token_manager = token_manager
        self._session = requests.Session()
        self._session.verify = True
        # Otimizações máximas: connection pooling, keep-alive, sem retries
        adapter = requests.adapters.HTTPAdapter(
            pool_connections=1,
            pool_maxsize=1,
            max_retries=0,  # Sem retries para velocidade
            pool_block=False
        )
        self._session.mount('https://', adapter)
        # Headers base (token será atualizado dinamicamente se usar token_manager)
        self._base_headers = {
            'Content-Type': 'application/json',
            'X-Device-Token': config.api_token,
            'User-Agent': 'RFID-Client/1.0',
        }
    
    def send_tag(self, tag: RFIDTag) -> tuple[bool, Optional[str]]:
        """Envia etiqueta RFID para a API - Otimizado para velocidade máxima
        
        Args:
            tag: Etiqueta RFID a ser enviada
            
        Returns:
            Tupla (sucesso, erro, resposta_json)
        """
        # antenna_id = identificador do dispositivo no hub (config)
        # antenna_port = porta fisica do leitor (1-16) onde a tag foi lida
        antenna_id = self._config.antenna_id
        timestamp_iso = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
        payload = {
            "tag_rfid": tag.uid,
            "antenna_id": antenna_id,
            "timestamp": timestamp_iso,
        }
        if tag.antenna_port is not None:
            payload["antenna_port"] = tag.antenna_port
        if tag.rssi is not None:
            payload["rssi"] = tag.rssi
        if self._token_manager and self._token_manager.device_id:
            payload["device_id"] = self._token_manager.device_id
        
        # Headers otimizados: reutiliza base + adiciona apenas request_id dinâmico
        headers = self._build_headers_fast(tag.uid)
        
        try:
            # POST direto - timeout mínimo para tempo real
            response = self._session.post(
                self._config.api_endpoint,
                json=payload,
                headers=headers,
                timeout=self._config.api_timeout,
                verify=True,
                stream=False  # Não precisa stream para resposta pequena
            )
            
            # Verifica status code
            if response.status_code in [200, 201]:
                return True, None
            elif response.status_code == 401:
                return False, f"Autenticacao falhou (401). Token invalido ou expirado"
            else:
                error_msg = response.text[:200] if response.text else "Sem resposta"
                return False, f"API retornou status {response.status_code}: {error_msg}"
            
        except requests.exceptions.Timeout:
            connect_timeout, read_timeout = self._config.api_timeout
            return False, f"Timeout ao conectar com a API (timeout: {connect_timeout}s conexão, {read_timeout}s total). Servidor não respondeu a tempo."
        except requests.exceptions.ConnectionError as e:
            return False, f"Erro de conexao: {str(e)[:150]}"
        except requests.exceptions.SSLError as e:
            return False, f"Erro SSL/TLS: {str(e)[:150]}"
        except requests.exceptions.RequestException as e:
            return False, f"Erro na requisicao: {str(e)[:150]}"
        except Exception as e:
            return False, f"Erro inesperado: {str(e)[:150]}"
    
    def register_device(self, payload: dict) -> tuple[bool, Optional[str], Optional[dict]]:
        """Registra dispositivo leitor no servidor (fluxo separado de leituras)

        Args:
            payload: Dados do dispositivo coletados na conexão

        Returns:
            Tupla (sucesso, erro, resposta_json)
        """
        registro_endpoint = self._config.api_endpoint.replace('/leitura/', '/registro/')
        headers = self._build_headers_fast(payload.get('device_id') or 'registro')

        try:
            response = self._session.post(
                registro_endpoint,
                json=payload,
                headers=headers,
                timeout=self._config.api_timeout,
                verify=True,
                stream=False,
            )

            if response.status_code in [200, 201]:
                return True, None, self._parse_json_response(response)
            elif response.status_code == 401:
                return False, "Autenticacao falhou (401). Token invalido ou expirado"
            else:
                error_msg = response.text[:200] if response.text else "Sem resposta"
                return False, f"API retornou status {response.status_code}: {error_msg}", None

        except requests.exceptions.Timeout:
            connect_timeout, read_timeout = self._config.api_timeout
            return False, (
                f"Timeout ao registrar dispositivo "
                f"(timeout: {connect_timeout}s conexão, {read_timeout}s total)"
            )
        except requests.exceptions.ConnectionError as e:
            return False, f"Erro de conexao: {str(e)[:150]}"
        except requests.exceptions.SSLError as e:
            return False, f"Erro SSL/TLS: {str(e)[:150]}"
        except requests.exceptions.RequestException as e:
            return False, f"Erro na requisicao: {str(e)[:150]}"
        except Exception as e:
            return False, f"Erro inesperado: {str(e)[:150]}"


    def _parse_json_response(self, response) -> Optional[dict]:
        try:
            return response.json()
        except Exception:
            return None

    def fetch_reader_config(self, device_id: str) -> tuple[bool, Optional[str], Optional[dict]]:
        config_endpoint = self._config.api_endpoint.replace('/leitura/', '/config/')
        headers = self._build_headers_fast(device_id or 'config')
        params = {'device_id': device_id} if device_id else None
        try:
            response = self._session.get(
                config_endpoint,
                headers=headers,
                params=params,
                timeout=self._config.api_timeout,
                verify=True,
            )
            if response.status_code in (200, 201):
                return True, None, self._parse_json_response(response)
            if response.status_code == 404:
                return False, 'Endpoint /config/ nao encontrado (404)', None
            error_msg = response.text[:200] if response.text else 'Sem resposta'
            return False, f'Config API status {response.status_code}: {error_msg}', None
        except Exception as exc:
            return False, str(exc)[:150], None
    def send_heartbeat(
        self,
        antenna_id: str,
        serial_port: Optional[str] = None,
        baudrate: Optional[int] = None,
        leitor_serial: Optional[dict] = None,
        reader_config_applied: Optional[dict] = None,
    ) -> tuple[bool, Optional[str], Optional[dict]]:
        """Envia heartbeat/status de conexao da antena para a API."""
        heartbeat_endpoint = self._config.api_endpoint.replace('/leitura/', '/heartbeat/')

        payload = {
            "antenna_id": antenna_id,
            "status": "online",
        }
        if serial_port:
            payload["serial_port"] = serial_port
        if baudrate is not None:
            payload["baudrate"] = baudrate
        if leitor_serial is not None:
            payload["leitor_serial"] = leitor_serial
        if reader_config_applied is not None:
            payload["reader_config_applied"] = reader_config_applied
            payload["reader_config_version"] = reader_config_applied.get("config_version")
        if self._token_manager and self._token_manager.device_id:
            payload["device_id"] = self._token_manager.device_id
        
        # Headers: reutiliza base + request_id simples baseado em timestamp
        import time
        request_id = hashlib.md5(f"{antenna_id}{time.time()}".encode()).hexdigest()[:8]
        
        # Obtém token e verifica se é bootstrap ou session
        token, is_bootstrap = self._get_token()
        
        headers = self._base_headers.copy()
        headers['X-Device-Token'] = token  # Atualiza token dinamicamente
        headers['X-Request-ID'] = request_id
        
        # INFORMATIVO PARA O SERVIDOR: Indica se já fez bootstrap
        headers['X-Token-Type'] = 'bootstrap' if is_bootstrap else 'session'
        
        try:
            # POST para endpoint de heartbeat
            response = self._session.post(
                heartbeat_endpoint,
                json=payload,
                headers=headers,
                timeout=self._config.api_timeout,
                verify=True,
                stream=False
            )
            
            # Verifica status code
            if response.status_code in [200, 201]:
                return True, None, self._parse_json_response(response)
            elif response.status_code == 401:
                return False, f"Autenticacao falhou (401). Token invalido ou expirado", None
            else:
                error_msg = response.text[:200] if response.text else "Sem resposta"
                return False, f"API retornou status {response.status_code}: {error_msg}", None
            
        except requests.exceptions.Timeout:
            connect_timeout, read_timeout = self._config.api_timeout
            return False, f"Timeout ao conectar com a API (timeout: {connect_timeout}s conexão, {read_timeout}s total). Servidor não respondeu a tempo."
        except requests.exceptions.ConnectionError as e:
            return False, f"Erro de conexao: {str(e)[:150]}"
        except requests.exceptions.SSLError as e:
            return False, f"Erro SSL/TLS: {str(e)[:150]}"
        except requests.exceptions.RequestException as e:
            return False, f"Erro na requisicao: {str(e)[:150]}"
        except Exception as e:
            return False, f"Erro inesperado: {str(e)[:150]}"
    
    def _get_token(self) -> tuple[str, bool]:
        """Obtém token para usar em requisições e indica se é bootstrap
        
        IMPORTANTE: Sempre prioriza session_token (token aleatório) sobre bootstrap_token
        - Se tiver session_token válido: usa ele (token aleatório recebido do servidor)
        - Se não tiver session_token: usa bootstrap_token (token padrão inicial) apenas em modo compatibilidade
        
        Returns:
            Tupla (token, is_bootstrap):
            - token: Token a usar (session_token se disponível, senão bootstrap_token/config.api_token)
            - is_bootstrap: True se está usando bootstrap_token (primeira vez), False se já tem session_token
        """
        if self._token_manager:
            token, is_bootstrap = self._token_manager.get_token_for_request()
            if token:
                return token, is_bootstrap
        
        # Fallback para token do config (bootstrap token inicial)
        return self._config.api_token, True
    
    def _build_headers_fast(self, tag_uid: str) -> dict:
        """Constrói headers HTTP de forma otimizada - mínimo processamento
        
        Adiciona header X-Token-Type para o servidor identificar:
        - 'session': Cliente já fez bootstrap e tem session_token
        - 'bootstrap': Cliente ainda não fez bootstrap (primeira vez)
        """
        # Request ID simplificado (8 chars ao invés de 16 para menos overhead)
        request_id = hashlib.md5(tag_uid.encode()).hexdigest()[:8]
        
        # Obtém token e verifica se é bootstrap ou session
        token, is_bootstrap = self._get_token()
        
        # Copia headers base e atualiza token dinamicamente
        headers = self._base_headers.copy()
        headers['X-Device-Token'] = token
        headers['X-Request-ID'] = request_id
        
        # INFORMATIVO PARA O SERVIDOR: Indica se já fez bootstrap
        # 'session' = já fez bootstrap e tem token aleatório
        # 'bootstrap' = ainda não fez bootstrap (primeira conexão)
        headers['X-Token-Type'] = 'bootstrap' if is_bootstrap else 'session'
        
        return headers
    
    def bootstrap(self, bootstrap_token: str, script_hash: str, antenna_id: str, device_id: str) -> tuple[bool, Optional[str], Optional[dict]]:
        """Faz bootstrap e obtém token de sessão único
        
        Args:
            bootstrap_token: Token inicial para bootstrap
            script_hash: Hash SHA-256 dos arquivos críticos (validação de integridade)
            antenna_id: ID da antena
            device_id: ID único do dispositivo
            
        Returns:
            Tupla (sucesso: bool, erro: Optional[str], resposta: Optional[dict])
            resposta contém: session_token, expires_at (se sucesso)
        """
        # Constrói endpoint de bootstrap a partir do endpoint de leitura
        bootstrap_endpoint = self._config.api_endpoint.replace('/leitura/', '/bootstrap/')
        
        payload = {
            "antenna_id": antenna_id,
            "device_id": device_id,
            "script_hash": script_hash
        }
        
        headers = {
            'Content-Type': 'application/json',
            'X-Device-Token': bootstrap_token,  # Servidor espera token no header X-Device-Token
            'User-Agent': 'RFID-Client/1.0',
        }
        
        # DEBUG: Mostra o que está sendo enviado
        print(f"\n" + "=" * 60)
        print(f"[DEBUG] Bootstrap - Dados que serão enviados:")
        print("=" * 60)
        print(f"    Endpoint: {bootstrap_endpoint}")
        print(f"    Método: POST")
        print(f"\n    Headers:")
        print(f"      Content-Type: {headers['Content-Type']}")
        print(f"      X-Device-Token: {bootstrap_token[:30]}...{bootstrap_token[-10:]} (tamanho: {len(bootstrap_token)} chars)")
        print(f"      User-Agent: {headers['User-Agent']}")
        print(f"\n    Payload JSON:")
        print(f"      device_id: {device_id}")
        print(f"      antenna_id: {antenna_id}")
        print(f"      script_hash: {script_hash[:20]}..." if script_hash else "      script_hash: (não disponível)")
        print("=" * 60)
        
        try:
            response = self._session.post(
                bootstrap_endpoint,
                json=payload,
                headers=headers,
                timeout=self._config.api_timeout,
                verify=True,
                stream=False
            )
            
            # DEBUG: Mostra resposta do servidor
            print(f"\n[DEBUG] Bootstrap - Resposta do servidor:")
            print("=" * 60)
            print(f"    Status Code: {response.status_code}")
            print(f"    Status Text: {response.reason}")
            print(f"\n    Headers recebidos:")
            for key, value in response.headers.items():
                if 'token' in key.lower() or 'authorization' in key.lower():
                    print(f"      {key}: {value[:30]}... (ocultado)")
                else:
                    print(f"      {key}: {value}")
            print(f"\n    Body (primeiros 500 chars):")
            body_preview = response.text[:500] if response.text else "(vazio)"
            print(f"      {body_preview}")
            print("=" * 60)
            
            if response.status_code in [200, 201]:
                try:
                    data = response.json()
                    
                    # DEBUG: Mostra resposta completa para diagnóstico
                    print(f"\n[*] Resposta do servidor (status {response.status_code}):")
                    print(f"    Keys na resposta: {list(data.keys())}")
                    
                    # Servidor retorna session_token dentro de 'dados' ou no nível raiz
                    session_token = None
                    expires_at = None
                    expires_in = None
                    
                    # Tenta obter de 'dados' primeiro (estrutura atual do servidor)
                    if 'dados' in data and isinstance(data['dados'], dict):
                        session_token = data['dados'].get('session_token')
                        expires_at = data['dados'].get('expires_at')
                        expires_in = data['dados'].get('expires_in')
                        print(f"    [DEBUG] Procurando session_token em 'dados'...")
                    else:
                        # Tenta obter do nível raiz (estrutura alternativa)
                        session_token = data.get('session_token')
                        expires_at = data.get('expires_at')
                        expires_in = data.get('expires_in')
                        print(f"    [DEBUG] Procurando session_token no nível raiz...")
                    
                    if session_token:
                        print(f"    [OK] session_token recebido: {session_token[:30]}...")
                        return True, None, {
                            'session_token': session_token,
                            'expires_at': expires_at,
                            'expires_in': expires_in
                        }
                    else:
                        print(f"    [ERRO] session_token NÃO encontrado na resposta!")
                        print(f"    Estrutura da resposta: {data}")
                        if 'dados' in data:
                            print(f"    Keys em 'dados': {list(data['dados'].keys()) if isinstance(data['dados'], dict) else 'N/A'}")
                        return False, "Resposta de bootstrap não contém session_token", None
                except Exception as e:
                    print(f"    [ERRO] Erro ao processar resposta JSON: {e}")
                    print(f"    Resposta texto: {response.text[:200]}")
                    return False, f"Erro ao processar resposta de bootstrap: {e}", None
            elif response.status_code == 401:
                return False, "Token inicial (bootstrap) inválido ou rejeitado", None
            elif response.status_code == 403:
                return False, "Hash de integridade inválido - código modificado detectado", None
            else:
                error_msg = response.text[:200] if response.text else "Sem resposta"
                return False, f"Bootstrap falhou: status {response.status_code}: {error_msg}", None
                
        except requests.exceptions.Timeout:
            connect_timeout, read_timeout = self._config.api_timeout
            return False, f"Timeout ao conectar com a API durante bootstrap (timeout: {connect_timeout}s conexão, {read_timeout}s total)", None
        except requests.exceptions.ConnectionError as e:
            return False, f"Erro de conexao durante bootstrap: {str(e)[:150]}", None
        except requests.exceptions.SSLError as e:
            return False, f"Erro SSL/TLS durante bootstrap: {str(e)[:150]}", None
        except requests.exceptions.RequestException as e:
            return False, f"Erro na requisicao de bootstrap: {str(e)[:150]}", None
        except Exception as e:
            return False, f"Erro inesperado durante bootstrap: {str(e)[:150]}", None
    
    def update_headers_for_heartbeat(self, headers: dict):
        """Atualiza headers para heartbeat com token atual"""
        token, is_bootstrap = self._get_token()
        headers['X-Device-Token'] = token
        headers['X-Token-Type'] = 'bootstrap' if is_bootstrap else 'session'
        return headers
    
    def __del__(self):
        """Fecha a sessão ao destruir"""
        if hasattr(self, '_session'):
            self._session.close()
