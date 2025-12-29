-- ============================================================================
-- BRONZE LAYER: Raw Tables (Databricks/Delta Lake)
-- Descrição: Schema das tabelas brutas - dados como chegam das fontes
-- ============================================================================

-- Criar database/schema Bronze
CREATE DATABASE IF NOT EXISTS bronze_crm;

-- ============================================================================
-- Tabela: crm_user_base
-- Fonte: CSV importado do sistema de CRM
-- ============================================================================
CREATE TABLE IF NOT EXISTS bronze_crm.crm_user_base (
    user_id STRING,
    email STRING,
    phone STRING,
    conversion_at STRING,
    
    -- Metadata de ingestão
    _ingested_at TIMESTAMP DEFAULT current_timestamp(),
    _source_file STRING
)
USING DELTA
COMMENT 'Base de usuários do CRM com dados de conversão'
TBLPROPERTIES (
    'delta.autoOptimize.optimizeWrite' = 'true',
    'delta.autoOptimize.autoCompact' = 'true'
);

-- ============================================================================
-- Tabela: raw_sfmc_email_logs
-- Fonte: API do Salesforce Marketing Cloud
-- Nota: Timestamps em UTC, JSON em message_details
-- ============================================================================
CREATE TABLE IF NOT EXISTS bronze_crm.raw_sfmc_email_logs (
    event_id STRING,
    user_email STRING,
    event_timestamp STRING,  -- UTC: "2023-09-05T19:40:02Z"
    event_type STRING,
    message_details STRING,  -- JSON com campaign_code, journey_id, template
    
    -- Metadata de ingestão
    _ingested_at TIMESTAMP DEFAULT current_timestamp(),
    _source_file STRING
)
USING DELTA
COMMENT 'Logs de eventos de Email do SFMC - dados brutos UTC'
TBLPROPERTIES (
    'delta.autoOptimize.optimizeWrite' = 'true',
    'delta.autoOptimize.autoCompact' = 'true'
);

-- ============================================================================
-- Tabela: raw_whatsapp_provider
-- Fonte: API do provedor de WhatsApp
-- Nota: Timestamps já em BRT, campaign em tag texto
-- ============================================================================
CREATE TABLE IF NOT EXISTS bronze_crm.raw_whatsapp_provider (
    message_id STRING,
    phone_clean STRING,
    sent_at_brt STRING,  -- BRT: "2023-04-28 06:37:25"
    status STRING,
    campaign_tag STRING,  -- "[WA] - BLK_FRIDAY_23 - Retargeting"
    
    -- Metadata de ingestão
    _ingested_at TIMESTAMP DEFAULT current_timestamp(),
    _source_file STRING
)
USING DELTA
COMMENT 'Logs de WhatsApp do provedor - dados brutos BRT'
TBLPROPERTIES (
    'delta.autoOptimize.optimizeWrite' = 'true',
    'delta.autoOptimize.autoCompact' = 'true'
);

-- ============================================================================
-- LOAD INICIAL: Carregar CSVs para Bronze (executar uma vez)
-- ============================================================================

-- COPY INTO bronze_crm.crm_user_base
-- FROM '/mnt/data/crm_user_base.csv'
-- FILEFORMAT = CSV
-- FORMAT_OPTIONS ('header' = 'true', 'inferSchema' = 'true');

-- COPY INTO bronze_crm.raw_sfmc_email_logs
-- FROM '/mnt/data/raw_sfmc_email_logs.csv'
-- FILEFORMAT = CSV
-- FORMAT_OPTIONS ('header' = 'true', 'inferSchema' = 'true');

-- COPY INTO bronze_crm.raw_whatsapp_provider
-- FROM '/mnt/data/raw_whatsapp_provider.csv'
-- FILEFORMAT = CSV
-- FORMAT_OPTIONS ('header' = 'true', 'inferSchema' = 'true');
