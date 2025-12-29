-- ============================================================================
-- SILVER LAYER: stg_whatsapp_events (Databricks/Spark SQL)
-- Descrição: Processa logs de WhatsApp do provedor externo
--            - Timestamps já em BRT
--            - Extrai campaign_code da tag "[WA] - CODE - Variant"
-- Fonte: bronze_crm.raw_whatsapp_provider
-- ============================================================================

-- ============================================================================
-- Tabela Principal: Eventos válidos
-- ============================================================================
CREATE OR REPLACE TABLE silver_crm.stg_whatsapp_events
USING DELTA
COMMENT 'Eventos de WhatsApp com campaign_code extraído'
TBLPROPERTIES (
    'delta.autoOptimize.optimizeWrite' = 'true',
    'quality_check' = 'campaign_tag_parsed'
)
AS

WITH parsed_events AS (
    SELECT
        message_id AS event_id,
        
        -- Telefone já normalizado
        phone_clean AS phone_normalized,
        
        -- Timestamp já em BRT
        TO_TIMESTAMP(sent_at_brt, 'yyyy-MM-dd HH:mm:ss') AS event_datetime_brt,
        
        -- Status do WhatsApp
        LOWER(status) AS event_type,
        
        -- Campaign tag original
        campaign_tag AS campaign_tag_raw,
        
        -- Extrai campaign_code: "[WA] - BLK_FRIDAY_23 - Retargeting" → "BLK_FRIDAY_23"
        -- Usa split e pega o segundo elemento (índice 1)
        TRIM(SPLIT(campaign_tag, ' - ')[1]) AS campaign_code,
        
        -- Extrai variante
        TRIM(SPLIT(campaign_tag, ' - ')[2]) AS campaign_variant

    FROM bronze_crm.raw_whatsapp_provider
    WHERE message_id IS NOT NULL
),

-- Eventos válidos (exclui failed)
valid_events AS (
    SELECT *
    FROM parsed_events
    WHERE campaign_code IS NOT NULL
      AND TRIM(campaign_code) != ''
      AND event_type != 'failed'
)

SELECT
    event_id,
    phone_normalized,
    event_datetime_brt,
    
    -- Data para análise de atribuição
    DATE(event_datetime_brt) AS event_date,
    
    event_type,
    
    -- Canal fixo
    'whatsapp' AS channel,
    
    -- Dados da campanha
    campaign_code,
    campaign_variant,
    campaign_tag_raw,
    
    -- Peso para Weighted Last Touch
    -- WhatsApp Read = 1 (MAIOR prioridade)
    CASE event_type
        WHEN 'read' THEN 1
        WHEN 'delivered' THEN 98
        ELSE 100
    END AS attribution_weight,
    
    -- Gera atribuição direta?
    CASE 
        WHEN event_type = 'read' THEN TRUE
        ELSE FALSE
    END AS is_direct_attribution,
    
    -- Metadata
    current_timestamp() AS _loaded_at

FROM valid_events;

-- ============================================================================
-- Tabela de Quarentena: Eventos com falha ou tag inválida
-- ============================================================================
CREATE OR REPLACE TABLE silver_crm.stg_whatsapp_events_quarantine
USING DELTA
COMMENT 'Eventos de WhatsApp com falha ou campaign_tag inválida'
AS

SELECT
    message_id AS event_id,
    phone_clean AS phone_normalized,
    sent_at_brt,
    status AS event_type,
    campaign_tag AS campaign_tag_raw,
    CASE 
        WHEN status = 'failed' THEN 'DELIVERY_FAILED'
        WHEN TRIM(SPLIT(campaign_tag, ' - ')[1]) IS NULL THEN 'INVALID_CAMPAIGN_TAG'
        ELSE 'UNKNOWN'
    END AS quarantine_reason,
    current_timestamp() AS _quarantined_at

FROM bronze_crm.raw_whatsapp_provider
WHERE status = 'failed'
   OR TRIM(SPLIT(campaign_tag, ' - ')[1]) IS NULL
   OR TRIM(SPLIT(campaign_tag, ' - ')[1]) = '';

-- ============================================================================
-- OTIMIZAÇÃO
-- ============================================================================
OPTIMIZE silver_crm.stg_whatsapp_events ZORDER BY (phone_normalized, event_date);
