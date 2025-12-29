-- ============================================================================
-- SILVER LAYER: stg_users (Databricks/Spark SQL)
-- Descrição: Normaliza a base de usuários para permitir JOINs consistentes
-- Fonte: bronze_crm.crm_user_base
-- ============================================================================

CREATE DATABASE IF NOT EXISTS silver_crm;

-- ============================================================================
-- Tabela: stg_users
-- ============================================================================
CREATE OR REPLACE TABLE silver_crm.stg_users
USING DELTA
COMMENT 'Usuários com email e telefone normalizados para JOIN'
TBLPROPERTIES (
    'delta.autoOptimize.optimizeWrite' = 'true',
    'quality_check' = 'email_phone_normalized'
)
AS

WITH cleaned_users AS (
    SELECT
        user_id,
        
        -- Normalização do Email: lowercase para match case-insensitive
        LOWER(TRIM(email)) AS email_normalized,
        
        -- Email original para auditoria
        email AS email_original,
        
        -- Normalização do Telefone: remove todos caracteres não numéricos
        -- Converte "+55 (40) 93452-3917" para "5540934523917"
        REGEXP_REPLACE(phone, '[^0-9]', '') AS phone_normalized,
        
        -- Telefone original para auditoria
        phone AS phone_original,
        
        -- Flag de conversão
        CASE 
            WHEN conversion_at IS NOT NULL AND TRIM(conversion_at) != '' 
            THEN TRUE 
            ELSE FALSE 
        END AS is_converted,
        
        -- Data de conversão parseada
        CASE 
            WHEN conversion_at IS NOT NULL AND TRIM(conversion_at) != ''
            THEN TO_TIMESTAMP(conversion_at, 'yyyy-MM-dd HH:mm:ss')
            ELSE NULL
        END AS converted_at,
        
        -- Metadata
        current_timestamp() AS _loaded_at

    FROM bronze_crm.crm_user_base
    WHERE user_id IS NOT NULL
)

SELECT
    user_id,
    email_normalized,
    email_original,
    phone_normalized,
    phone_original,
    is_converted,
    converted_at,
    _loaded_at,
    
    -- Detecta possíveis duplicatas de email (para análise de qualidade)
    COUNT(*) OVER (PARTITION BY email_normalized) AS email_duplicate_count

FROM cleaned_users;

-- ============================================================================
-- OTIMIZAÇÃO: Z-ORDER para queries de JOIN
-- ============================================================================
OPTIMIZE silver_crm.stg_users ZORDER BY (email_normalized, phone_normalized);

-- ============================================================================
-- VALIDAÇÕES DE QUALIDADE (executar após carga)
-- ============================================================================

-- Verifica emails duplicados
-- SELECT email_normalized, COUNT(DISTINCT user_id) as user_count
-- FROM silver_crm.stg_users
-- WHERE email_duplicate_count > 1
-- GROUP BY email_normalized
-- HAVING COUNT(DISTINCT user_id) > 1;

-- Verifica telefones inválidos (menos de 10 dígitos)
-- SELECT * FROM silver_crm.stg_users WHERE LENGTH(phone_normalized) < 10;
