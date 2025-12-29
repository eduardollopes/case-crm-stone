-- ============================================================================
-- SILVER LAYER: stg_email_events (Databricks/Spark SQL)
-- Descrição: Processa logs de Email do SFMC
--            - Converte timestamps UTC → America/Sao_Paulo
--            - Extrai campos do JSON message_details
--            - Normaliza email para JOIN com stg_users
-- Fonte: bronze_crm.raw_sfmc_email_logs
-- ============================================================================

-- ============================================================================
-- Tabela Principal: Eventos válidos
-- ============================================================================
CREATE OR REPLACE TABLE silver_crm.stg_email_events
USING DELTA
COMMENT 'Eventos de email limpos com JSON parseado e timezone BRT'
TBLPROPERTIES (
    'delta.autoOptimize.optimizeWrite' = 'true',
    'quality_check' = 'json_validated'
)
AS

WITH parsed_events AS (
    SELECT
        event_id,
        
        -- Normalização do Email
        LOWER(TRIM(user_email)) AS email_normalized,
        user_email AS email_original,
        
        -- Conversão de Timezone: UTC → America/Sao_Paulo (BRT/BRST)
        FROM_UTC_TIMESTAMP(
            TO_TIMESTAMP(event_timestamp, "yyyy-MM-dd'T'HH:mm:ss'Z'"),
            'America/Sao_Paulo'
        ) AS event_datetime_brt,
        
        -- Timestamp original UTC
        TO_TIMESTAMP(event_timestamp, "yyyy-MM-dd'T'HH:mm:ss'Z'") AS event_timestamp_utc,
        
        -- Tipo de evento
        LOWER(event_type) AS event_type,
        
        -- JSON original
        message_details AS message_details_raw,
        
        -- Parse do JSON usando get_json_object (Spark SQL)
        -- Usa TRY para evitar erros em JSONs malformados
        get_json_object(message_details, '$.campaign_code') AS campaign_code,
        get_json_object(message_details, '$.journey_id') AS journey_id,
        get_json_object(message_details, '$.template') AS template_version,
        
        -- Flag para JSONs quebrados
        CASE 
            WHEN get_json_object(message_details, '$.campaign_code') IS NULL 
                 AND message_details IS NOT NULL 
                 AND TRIM(message_details) != ''
            THEN TRUE 
            ELSE FALSE 
        END AS is_json_malformed

    FROM bronze_crm.raw_sfmc_email_logs
    WHERE event_id IS NOT NULL
),

-- Filtra eventos válidos
valid_events AS (
    SELECT *
    FROM parsed_events
    WHERE is_json_malformed = FALSE
      AND campaign_code IS NOT NULL
      AND campaign_code != 'BROKEN_JSON'
)

SELECT
    event_id,
    email_normalized,
    email_original,
    event_datetime_brt,
    event_timestamp_utc,
    
    -- Data para análise de atribuição
    DATE(event_datetime_brt) AS event_date,
    
    event_type,
    
    -- Canal fixo
    'email' AS channel,
    
    -- Dados da campanha
    campaign_code,
    journey_id,
    template_version,
    
    -- Peso para Weighted Last Touch
    -- Email Click = 2, Email Open = 3 (WhatsApp Read = 1)
    CASE event_type
        WHEN 'click' THEN 2
        WHEN 'open' THEN 3
        WHEN 'sent' THEN 99
        ELSE 100
    END AS attribution_weight,
    
    -- Gera atribuição direta?
    CASE 
        WHEN event_type IN ('click', 'open') THEN TRUE
        ELSE FALSE
    END AS is_direct_attribution,
    
    -- Metadata
    current_timestamp() AS _loaded_at

FROM valid_events;

-- ============================================================================
-- Tabela de Quarentena: JSONs malformados
-- ============================================================================
CREATE OR REPLACE TABLE silver_crm.stg_email_events_quarantine
USING DELTA
COMMENT 'Eventos de email com JSON malformado - para análise'
AS

SELECT
    event_id,
    user_email,
    event_timestamp,
    event_type,
    message_details AS message_details_raw,
    'JSON_MALFORMED' AS quarantine_reason,
    current_timestamp() AS _quarantined_at

FROM bronze_crm.raw_sfmc_email_logs
WHERE (
    get_json_object(message_details, '$.campaign_code') IS NULL
    AND message_details IS NOT NULL
    AND TRIM(message_details) != ''
) OR get_json_object(message_details, '$.campaign_code') = 'BROKEN_JSON';

-- ============================================================================
-- OTIMIZAÇÃO
-- ============================================================================
OPTIMIZE silver_crm.stg_email_events ZORDER BY (email_normalized, event_date);
