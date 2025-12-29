-- ============================================================================
-- GOLD LAYER: fct_engagements (Databricks/Spark SQL)
-- Descrição: Tabela unificada de engajamentos (Email + WhatsApp)
--            com user_id resolvido via JOIN
-- Dependências: silver_crm.stg_users, stg_email_events, stg_whatsapp_events
-- ============================================================================

CREATE DATABASE IF NOT EXISTS gold_crm;

-- ============================================================================
-- Tabela: fct_engagements
-- ============================================================================
CREATE OR REPLACE TABLE gold_crm.fct_engagements
USING DELTA
COMMENT 'Todos os engajamentos unificados (Email + WhatsApp) com user_id'
PARTITIONED BY (event_date)
TBLPROPERTIES (
    'delta.autoOptimize.optimizeWrite' = 'true',
    'delta.autoOptimize.autoCompact' = 'true'
)
AS

-- ============================================================================
-- PARTE 1: Eventos de Email (JOIN por email_normalized)
-- ============================================================================
WITH email_with_user AS (
    SELECT
        e.event_id,
        u.user_id,
        e.email_normalized AS contact_key,
        'email' AS contact_type,
        e.event_datetime_brt,
        e.event_date,
        e.event_type,
        e.channel,
        e.campaign_code,
        e.journey_id AS campaign_detail,
        e.attribution_weight,
        e.is_direct_attribution,
        u.is_converted,
        u.converted_at,
        e._loaded_at
        
    FROM silver_crm.stg_email_events e
    INNER JOIN silver_crm.stg_users u
        ON e.email_normalized = u.email_normalized
),

-- ============================================================================
-- PARTE 2: Eventos de WhatsApp (JOIN por phone_normalized)
-- ============================================================================
whatsapp_with_user AS (
    SELECT
        w.event_id,
        u.user_id,
        w.phone_normalized AS contact_key,
        'phone' AS contact_type,
        w.event_datetime_brt,
        w.event_date,
        w.event_type,
        w.channel,
        w.campaign_code,
        w.campaign_variant AS campaign_detail,
        w.attribution_weight,
        w.is_direct_attribution,
        u.is_converted,
        u.converted_at,
        w._loaded_at
        
    FROM silver_crm.stg_whatsapp_events w
    INNER JOIN silver_crm.stg_users u
        ON w.phone_normalized = u.phone_normalized
),

-- ============================================================================
-- PARTE 3: União
-- ============================================================================
all_engagements AS (
    SELECT * FROM email_with_user
    UNION ALL
    SELECT * FROM whatsapp_with_user
)

SELECT
    -- Chave única
    event_id,
    
    -- Identificação do usuário
    user_id,
    contact_key,
    contact_type,
    
    -- Temporal
    event_datetime_brt,
    event_date,
    
    -- Evento
    event_type,
    channel,
    
    -- Campanha
    campaign_code,
    campaign_detail,
    
    -- Atribuição
    attribution_weight,
    is_direct_attribution,
    
    -- Conversão
    is_converted,
    converted_at,
    
    -- Dias entre interação e conversão
    CASE 
        WHEN converted_at IS NOT NULL 
        THEN DATEDIFF(DATE(converted_at), event_date)
        ELSE NULL 
    END AS days_to_conversion,
    
    -- Flag: dentro da janela de 7 dias?
    CASE 
        WHEN converted_at IS NOT NULL 
             AND event_date BETWEEN DATE_SUB(DATE(converted_at), 7) AND DATE(converted_at)
        THEN TRUE
        ELSE FALSE
    END AS is_in_attribution_window,
    
    -- Metadata
    _loaded_at,
    current_timestamp() AS _processed_at

FROM all_engagements;

-- ============================================================================
-- OTIMIZAÇÃO
-- ============================================================================
OPTIMIZE gold_crm.fct_engagements ZORDER BY (user_id, event_date);
