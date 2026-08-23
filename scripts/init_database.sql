-- Script de inicialização do banco de dados MySQL para configurações RFID
-- Execute este script no MySQL para criar o banco e a tabela necessários

CREATE DATABASE IF NOT EXISTS rfid_config CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

USE rfid_config;

-- Tabela de configurações da aplicação
CREATE TABLE IF NOT EXISTS app_config (
    id INT AUTO_INCREMENT PRIMARY KEY,
    config_key VARCHAR(100) UNIQUE NOT NULL,
    config_value TEXT NOT NULL,
    description VARCHAR(255),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_key (config_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Inserção de configurações padrão (apenas se não existirem)
-- Você pode modificar estes valores conforme necessário

-- IMPORTANTE: Dados sensíveis (token, endpoint) devem ser inseridos via script Python
-- ou manualmente via SQL após configuração das variáveis de ambiente.
-- Execute: python scripts/init_db_sqlite.py (ou equivalente para MySQL)
--
-- Exemplo de inserção manual (SUBSTITUA os valores):
-- INSERT INTO app_config (config_key, config_value, description)
-- VALUES 
--     ('api_endpoint', 'https://seu-endpoint.com/api/...', 'Endpoint da API RFID'),
--     ('api_token', 'SEU_TOKEN_AQUI', 'Token de autenticação da API'),
--     ('antenna_id', 'ANTENA_01', 'Identificador da antena/dispositivo'),
--     ('serial_baudrate', '115200', 'Baudrate da comunicação serial (Invelion RS232)'),
--     ('serial_timeout', '1.0', 'Timeout da comunicação serial em segundos'),
--     ('buffer_timeout', '0.5', 'Timeout do buffer em segundos'),
--     ('heartbeat_interval', '30', 'Intervalo de envio de heartbeat em segundos')
-- ON DUPLICATE KEY UPDATE 
--     config_value = VALUES(config_value),
--     updated_at = CURRENT_TIMESTAMP;

-- Consulta para verificar as configurações inseridas
SELECT config_key, config_value, description, updated_at 
FROM app_config 
ORDER BY config_key;
