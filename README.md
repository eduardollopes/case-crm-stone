# 📊 Case Técnico: Analytics Engineer - CRM Data

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![Databricks](https://img.shields.io/badge/Databricks-Delta%20Lake-orange.svg)](https://databricks.com/)
[![Spark SQL](https://img.shields.io/badge/Spark-SQL-yellow.svg)](https://spark.apache.org/)

## 📋 Sumário

- [Visão Geral](#visão-geral)
- [Estrutura do Projeto](#estrutura-do-projeto)
- [Arquitetura Medallion](#arquitetura-medallion)
- [Pilar A: Engenharia e Limpeza](#pilar-a-engenharia-e-limpeza)
- [Pilar B: Modelagem e Atribuição](#pilar-b-modelagem-e-atribuição)
- [Pilar C: Pipeline Python](#pilar-c-pipeline-python)
- [Pilar D: Arquitetura e Governança](#pilar-d-arquitetura-e-governança)
- [Como Executar](#como-executar)
- [Testes](#testes)
- [Decisões Técnicas](#decisões-técnicas)

---

## Visão Geral

Pipeline de dados para unificar e atribuir conversões de CRM, consolidando dados de **Email (Salesforce Marketing Cloud)** e **WhatsApp** em uma visão única do cliente.

### 🎯 Objetivo
Responder: **"Qual campanha gerou esta conversão?"** usando a regra **Weighted Last Touch**.

### 🛠️ Stack Tecnológica
- **Processamento**: Databricks / Apache Spark
- **Storage**: Delta Lake (Medallion Architecture)
- **Linguagens**: Python 3.10+, Spark SQL
- **Testes**: pytest
- **Orquestração**: Compatível com Airflow/Databricks Workflows

---

## Estrutura do Projeto

```
case_crm/
│
├── 📁 data/                          # Dados de entrada (CSVs)
│   ├── crm_user_base.csv
│   ├── raw_sfmc_email_logs.csv
│   └── raw_whatsapp_provider.csv
│
├── 📁 sql/                           # Transformações SQL (Spark SQL)
│   ├── 📁 bronze/                    # Camada Raw
│   │   └── create_bronze_tables.sql
│   ├── 📁 silver/                    # Camada Staging (limpo)
│   │   ├── stg_users.sql
│   │   ├── stg_email_events.sql
│   │   └── stg_whatsapp_events.sql
│   └── 📁 gold/                      # Camada Business (marts)
│       ├── fct_engagements.sql
│       └── fct_attribution.sql
│
├── 📁 src/                           # Pacote Python
│   ├── __init__.py
│   ├── 📁 validators/                # Quality Gates
│   │   ├── __init__.py
│   │   └── json_validator.py
│   ├── 📁 transformers/              # Funções de transformação
│   │   ├── __init__.py
│   │   └── normalize.py
│   └── 📁 utils/                     # Utilitários
│       ├── __init__.py
│       └── logger.py
│
├── 📁 notebooks/                     # Databricks Notebooks
│   └── 01_ingest_email_logs.py
│
├── 📁 tests/                         # Testes unitários
│   ├── __init__.py
│   ├── test_json_validator.py
│   └── test_normalize.py
│
├── 📁 docs/                          # Documentação adicional
│
├── 📄 requirements.txt               # Dependências Python
├── 📄 pytest.ini                     # Configuração pytest
├── 📄 .gitignore
└── 📄 README.md
```

---

## Arquitetura Medallion

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         DATABRICKS - DELTA LAKE                              │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   ┌─────────────┐      ┌─────────────┐      ┌─────────────┐                │
│   │   BRONZE    │      │   SILVER    │      │    GOLD     │                │
│   │   (Raw)     │  ──► │  (Staging)  │  ──► │   (Marts)   │                │
│   └─────────────┘      └─────────────┘      └─────────────┘                │
│                                                                              │
│   • Dados brutos       • Dados limpos       • Modelos de negócio           │
│   • Schema original    • Chaves normalizadas• fct_engagements              │
│   • Append-only        • Timezone BRT       • fct_attribution              │
│   • Particionado       • JSON parseado      • Views analíticas             │
│     por ingestão       • Quarentena         • Particionado por             │
│                          separada             data de conversão            │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Tabelas por Camada

| Camada | Database | Tabelas |
|--------|----------|---------|
| **Bronze** | `bronze_crm` | `crm_user_base`, `raw_sfmc_email_logs`, `raw_whatsapp_provider` |
| **Silver** | `silver_crm` | `stg_users`, `stg_email_events`, `stg_whatsapp_events`, `*_quarantine` |
| **Gold** | `gold_crm` | `fct_engagements`, `fct_attribution`, `fct_attribution_unattributed` |

---

## Pilar A: Engenharia e Limpeza

### 1. Tratamento de Chaves

```sql
-- Email: Normalização para lowercase
LOWER(TRIM(email)) AS email_normalized
-- "JULIA.SILVA@OUTLOOK.COM" → "julia.silva@outlook.com"

-- Telefone: Remove caracteres não numéricos
REGEXP_REPLACE(phone, '[^0-9]', '') AS phone_normalized
-- "+55 (40) 93452-3917" → "5540934523917"
```

### 2. Harmonização Temporal

| Fonte | Original | Conversão (Spark SQL) |
|-------|----------|----------------------|
| Email (SFMC) | UTC | `FROM_UTC_TIMESTAMP(ts, 'America/Sao_Paulo')` |
| WhatsApp | BRT | `TO_TIMESTAMP(sent_at_brt, 'yyyy-MM-dd HH:mm:ss')` |

### 3. Parsing de Dados

```sql
-- Email: Extração de JSON
get_json_object(message_details, '$.campaign_code') AS campaign_code
get_json_object(message_details, '$.journey_id') AS journey_id

-- WhatsApp: Extração de tag
-- "[WA] - BLK_FRIDAY_23 - Retargeting" → "BLK_FRIDAY_23"
TRIM(SPLIT(campaign_tag, ' - ')[1]) AS campaign_code
```

---

## Pilar B: Modelagem e Atribuição

### Regra de Negócio: Weighted Last Touch

```
┌───────────────────────────────────────────────────────────────┐
│                    REGRA DE ATRIBUIÇÃO                        │
├───────────────────────────────────────────────────────────────┤
│                                                               │
│  1. JANELA: 7 dias anteriores à conversão                    │
│                                                               │
│  2. HIERARQUIA DE PESO (mesmo dia, peso vence horário!):     │
│     ┌───────────────────────────────────────────────────┐    │
│     │  🥇 Peso 1: WhatsApp READ    (maior prioridade)   │    │
│     │  🥈 Peso 2: Email CLICK                           │    │
│     │  🥉 Peso 3: Email OPEN       (menor prioridade)   │    │
│     └───────────────────────────────────────────────────┘    │
│                                                               │
│  3. sent/delivered só contam se forem ÚNICOS no período      │
│                                                               │
│  4. LAST TOUCH: dia mais próximo da conversão vence          │
│                                                               │
└───────────────────────────────────────────────────────────────┘
```

### ⚠️ A "Pegadinha" do Case

> **Cenário:** Usuário abriu Email às 20:00 e leu WhatsApp às 09:00 do **mesmo dia**

```
❌ ERRADO: Email vence (horário mais recente)
✅ CORRETO: WhatsApp vence (peso 1 < peso 3)
```

O **peso** tem prioridade sobre o **horário** quando há conflito no mesmo dia!

---

## Pilar C: Pipeline Python

### Módulos Implementados

| Módulo | Descrição |
|--------|-----------|
| `src/validators/json_validator.py` | Quality Gate para validação de JSON |
| `src/transformers/normalize.py` | Normalização de email, phone, timestamps |
| `src/utils/logger.py` | Logger configurável para pipelines |
| `notebooks/01_ingest_email_logs.py` | Notebook Databricks de ingestão |

### Quality Gate

```python
class JSONValidator:
    """
    Regras de validação:
    1. JSON deve ser parseable
    2. Deve conter 'campaign_code'
    3. campaign_code não pode ser 'BROKEN_JSON' ou vazio
    """
```

### Hierarquia de Pesos

```python
class AttributionWeightCalculator:
    WEIGHTS = {
        ('whatsapp', 'read'): 1,      # Maior prioridade
        ('email', 'click'): 2,
        ('email', 'open'): 3,
        ('email', 'sent'): 99,        # Baixa prioridade
        ('whatsapp', 'delivered'): 98,
    }
```

---

## Pilar D: Arquitetura e Governança

### Estratégia de Backfill

```sql
-- 1. Tabelas particionadas por data de conversão
CREATE TABLE gold_crm.fct_attribution
PARTITIONED BY (conversion_date)

-- 2. Para backfill: deletar partições afetadas
DELETE FROM gold_crm.fct_attribution
WHERE conversion_date BETWEEN '2024-01-01' AND '2024-01-31';

-- 3. Reprocessar apenas o período
INSERT INTO gold_crm.fct_attribution
SELECT ... WHERE converted_at BETWEEN '2024-01-01' AND '2024-01-31';
```

### Controle de Idempotência

- Cada execução usa `CREATE OR REPLACE TABLE`
- Coluna `_loaded_at` para auditoria
- Delta Lake permite Time Travel para rollback

### Orquestração (Airflow/Databricks Workflows)

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│     Ingest      │ ──► │     Silver      │ ──► │      Gold       │
│    (Python)     │     │     (SQL)       │     │     (SQL)       │
└─────────────────┘     └─────────────────┘     └─────────────────┘
        │                       │                       │
        ▼                       ▼                       ▼
   Quality Gate           Normalize &             Attribution
   (JSON valid)           Parse data               Rules
```

---

## Como Executar

### Pré-requisitos
- Python 3.10+
- Databricks workspace (ou Spark local)

### 1. Instalação

```bash
# Clone o repositório
git clone <repo-url>
cd case_crm

# Criar ambiente virtual
python -m venv venv
source venv/bin/activate  # Linux/Mac
# ou
.\venv\Scripts\activate   # Windows

# Instalar dependências
pip install -r requirements.txt
```

### 2. Executar Testes

```bash
# Todos os testes
pytest

# Com cobertura
pytest --cov=src --cov-report=html

# Testes específicos
pytest tests/test_json_validator.py -v
```

### 3. Executar SQL no Databricks

```sql
-- Ordem de execução:
-- 1. Bronze (uma vez)
%run ./sql/bronze/create_bronze_tables

-- 2. Silver
%run ./sql/silver/stg_users
%run ./sql/silver/stg_email_events
%run ./sql/silver/stg_whatsapp_events

-- 3. Gold
%run ./sql/gold/fct_engagements
%run ./sql/gold/fct_attribution
```

---

## Testes

### Cobertura de Testes

| Módulo | Testes | Cobertura |
|--------|--------|-----------|
| `json_validator.py` | 15 | 95%+ |
| `normalize.py` | 25 | 95%+ |

### Casos de Teste Importantes

```python
# Testa a hierarquia de pesos (regra de negócio)
def test_weight_hierarchy():
    wa_read = get_weight('whatsapp', 'read')      # 1
    email_click = get_weight('email', 'click')    # 2
    email_open = get_weight('email', 'open')      # 3
    
    assert wa_read < email_click < email_open
```

---

## Decisões Técnicas

| Decisão | Justificativa |
|---------|---------------|
| **Delta Lake** | ACID transactions, Time Travel, otimização automática |
| **Medallion Architecture** | Padrão de mercado, separação clara de responsabilidades |
| **Quarentena separada** | Dados ruins não são perdidos, podem ser analisados |
| **Weight numérico** | Facilita ordenação (menor = melhor) |
| **Z-ORDER** | Otimiza queries por user_id e event_date |
| **Módulos Python** | Código testável, reutilizável, manutenível |

---

## Suposições Assumidas

1. Um `user_id` representa um cliente único
2. Email e telefone são únicos por usuário na base
3. Eventos `failed` do WhatsApp não são considerados
4. Janela de 7 dias é contada a partir da conversão (inclusive)
5. Timezone do servidor de conversão é BRT

---

## 📧 Contato

Desenvolvido como case técnico para vaga de **Analytics Engineer - CRM Data**.

---

*Última atualização: Dezembro 2024*
