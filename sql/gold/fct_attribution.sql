-- ============================================================================
-- GOLD LAYER: fct_attribution (Databricks/Spark SQL)
-- Descrição: Tabela final de atribuição - Weighted Last Touch
-- 
-- REGRA DE NEGÓCIO:
-- 1. Janela: 7 dias anteriores à conversão
-- 2. Prioridade por PESO (não por horário) no mesmo dia:
--    - Peso 1: WhatsApp Read
--    - Peso 2: Email Click
--    - Peso 3: Email Open
-- 3. sent/delivered só contam se forem ÚNICOS
-- 
-- Dependências: gold_crm.fct_engagements
-- ============================================================================

-- ============================================================================
-- Tabela Principal: fct_attribution
-- ============================================================================
CREATE OR REPLACE TABLE gold_crm.fct_attribution
USING DELTA
COMMENT 'Atribuição de conversões usando Weighted Last Touch (7 dias)'
PARTITIONED BY (conversion_date)
TBLPROPERTIES (
    'delta.autoOptimize.optimizeWrite' = 'true',
    'business_rule' = 'weighted_last_touch_7d'
)
AS

WITH 
-- ============================================================================
-- PASSO 1: Filtrar usuários convertidos com interações na janela
-- ============================================================================
eligible_interactions AS (
    SELECT
        user_id,
        event_id,
        event_datetime_brt,
        event_date,
        event_type,
        channel,
        campaign_code,
        campaign_detail,
        attribution_weight,
        is_direct_attribution,
        converted_at,
        days_to_conversion
        
    FROM gold_crm.fct_engagements
    WHERE is_converted = TRUE
      AND is_in_attribution_window = TRUE
),

-- ============================================================================
-- PASSO 2: Melhor evento por usuário por dia (PESO vence, não horário!)
-- ============================================================================
ranked_daily AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY user_id, event_date 
            ORDER BY attribution_weight ASC, event_datetime_brt DESC
        ) AS daily_rank
    FROM eligible_interactions
),

daily_best AS (
    SELECT * 
    FROM ranked_daily 
    WHERE daily_rank = 1
),

-- ============================================================================
-- PASSO 3: Verificar se há interações "diretas"
-- ============================================================================
user_has_direct AS (
    SELECT 
        user_id,
        MAX(CASE WHEN is_direct_attribution THEN 1 ELSE 0 END) AS has_direct
    FROM daily_best
    GROUP BY user_id
),

-- Filtra: se tem direto, só considera diretos
filtered_interactions AS (
    SELECT d.*
    FROM daily_best d
    INNER JOIN user_has_direct u ON d.user_id = u.user_id
    WHERE 
        (u.has_direct = 1 AND d.is_direct_attribution = TRUE)
        OR (u.has_direct = 0)
),

-- ============================================================================
-- PASSO 4: Last Touch - dia mais recente (mais próximo da conversão)
-- ============================================================================
ranked_touches AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY user_id 
            ORDER BY days_to_conversion ASC, attribution_weight ASC
        ) AS touch_rank
    FROM filtered_interactions
),

winning_touch AS (
    SELECT * FROM ranked_touches WHERE touch_rank = 1
)

-- ============================================================================
-- RESULTADO FINAL
-- ============================================================================
SELECT
    -- Chaves
    wt.user_id,
    wt.event_id AS attributed_event_id,
    
    -- Detalhes da atribuição
    wt.channel AS attributed_channel,
    wt.event_type AS attributed_event_type,
    wt.campaign_code AS attributed_campaign,
    wt.campaign_detail AS attributed_campaign_detail,
    
    -- Temporal
    wt.event_datetime_brt AS attributed_interaction_at,
    wt.event_date AS attributed_interaction_date,
    wt.converted_at,
    DATE(wt.converted_at) AS conversion_date,
    wt.days_to_conversion,
    
    -- Peso
    wt.attribution_weight,
    
    -- Contexto do usuário
    u.email_normalized,
    u.phone_normalized,
    
    -- Metadata
    current_timestamp() AS _attributed_at

FROM winning_touch wt
INNER JOIN silver_crm.stg_users u ON wt.user_id = u.user_id;

-- ============================================================================
-- Tabela Auxiliar: Conversões sem atribuição
-- ============================================================================
CREATE OR REPLACE TABLE gold_crm.fct_attribution_unattributed
USING DELTA
COMMENT 'Usuários convertidos sem interação na janela de 7 dias'
AS

SELECT
    u.user_id,
    u.email_normalized,
    u.phone_normalized,
    u.converted_at,
    'NO_INTERACTION_IN_WINDOW' AS reason,
    current_timestamp() AS _processed_at

FROM silver_crm.stg_users u
WHERE u.is_converted = TRUE
  AND u.user_id NOT IN (SELECT user_id FROM gold_crm.fct_attribution);

-- ============================================================================
-- VIEWS ANALÍTICAS
-- ============================================================================

-- View: Resumo por campanha
CREATE OR REPLACE VIEW gold_crm.v_attribution_by_campaign AS
SELECT
    attributed_campaign,
    attributed_channel,
    COUNT(DISTINCT user_id) AS conversions,
    ROUND(AVG(days_to_conversion), 1) AS avg_days_to_conversion,
    SUM(CASE WHEN attributed_event_type = 'read' THEN 1 ELSE 0 END) AS wa_read,
    SUM(CASE WHEN attributed_event_type = 'click' THEN 1 ELSE 0 END) AS email_click,
    SUM(CASE WHEN attributed_event_type = 'open' THEN 1 ELSE 0 END) AS email_open
FROM gold_crm.fct_attribution
GROUP BY attributed_campaign, attributed_channel
ORDER BY conversions DESC;

-- View: Resumo por canal
CREATE OR REPLACE VIEW gold_crm.v_attribution_by_channel AS
SELECT
    attributed_channel,
    COUNT(DISTINCT user_id) AS conversions,
    ROUND(COUNT(DISTINCT user_id) * 100.0 / SUM(COUNT(DISTINCT user_id)) OVER (), 1) AS pct,
    ROUND(AVG(days_to_conversion), 1) AS avg_days_to_conversion
FROM gold_crm.fct_attribution
GROUP BY attributed_channel;

-- ============================================================================
-- OTIMIZAÇÃO
-- ============================================================================
OPTIMIZE gold_crm.fct_attribution ZORDER BY (user_id, attributed_campaign);
