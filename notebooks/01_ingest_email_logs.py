# Databricks notebook source
# MAGIC %md
# MAGIC # 📧 Ingestão de Email Logs (SFMC)
# MAGIC 
# MAGIC **Pipeline de ingestão** do arquivo `raw_sfmc_email_logs.csv` com:
# MAGIC - Validação de JSON (Quality Gate)
# MAGIC - Separação de registros válidos e quarentena
# MAGIC - Carga para camada Bronze do Delta Lake

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Setup e Imports

# COMMAND ----------

import sys
sys.path.append('/Workspace/Repos/case_crm/src')

from datetime import datetime
from pathlib import Path
import csv
from typing import Dict, List, Tuple, Any, Optional
from dataclasses import dataclass, field

# Imports locais
from validators import JSONValidator, ValidationResult
from transformers import DataNormalizer
from utils import get_logger

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Configurações

# COMMAND ----------

# Configurações do pipeline
CONFIG = {
    'input_path': '/mnt/data/raw_sfmc_email_logs.csv',
    'bronze_table': 'bronze_crm.raw_sfmc_email_logs',
    'quarantine_table': 'bronze_crm.email_logs_quarantine',
    'min_success_rate': 95.0,  # Quality Gate threshold
}

# Logger
logger = get_logger("ingest_email")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Data Classes

# COMMAND ----------

@dataclass
class EmailEvent:
    """Representa um evento de email válido."""
    event_id: str
    user_email: str
    email_normalized: str
    event_timestamp: str
    event_type: str
    campaign_code: Optional[str] = None
    journey_id: Optional[str] = None
    template: Optional[str] = None
    message_details_raw: str = ""


@dataclass
class QuarantineRecord:
    """Registro em quarentena."""
    event_id: str
    user_email: str
    event_timestamp: str
    event_type: str
    message_details_raw: str
    error_code: str
    error_message: str
    quarantined_at: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class IngestResult:
    """Resultado consolidado."""
    total_records: int = 0
    valid_records: int = 0
    invalid_records: int = 0
    valid_events: List[EmailEvent] = field(default_factory=list)
    quarantine_records: List[QuarantineRecord] = field(default_factory=list)
    
    @property
    def success_rate(self) -> float:
        if self.total_records == 0:
            return 0.0
        return (self.valid_records / self.total_records) * 100

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Classe de Ingestão

# COMMAND ----------

class EmailLogsIngestor:
    """Pipeline de ingestão de logs de email."""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.logger = get_logger("email_ingest")
        self.validator = JSONValidator(self.logger)
        self.normalizer = DataNormalizer()
        self.result = IngestResult()
    
    def read_csv(self, file_path: str) -> List[Dict]:
        """Lê CSV e retorna lista de dicionários."""
        self.logger.info(f"Lendo arquivo: {file_path}")
        
        records = []
        
        # Para Databricks, usar dbutils ou spark.read
        # Aqui simulamos leitura local para demonstração
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    records.append(dict(row))
        except FileNotFoundError:
            # Em Databricks, usar spark.read.csv
            self.logger.warning(f"Arquivo local não encontrado. Use spark.read em Databricks.")
            return []
        
        self.logger.info(f"Total de registros lidos: {len(records)}")
        return records
    
    def process_record(self, record: Dict) -> Tuple[Optional[EmailEvent], Optional[QuarantineRecord]]:
        """Processa um registro individual."""
        event_id = record.get('event_id', 'UNKNOWN')
        raw_json = record.get('message_details', '')
        
        # Validar JSON
        result = self.validator.validate(raw_json, event_id)
        
        if result.is_valid:
            event = EmailEvent(
                event_id=event_id,
                user_email=record.get('user_email', ''),
                email_normalized=self.normalizer.normalize_email(record.get('user_email', '')) or '',
                event_timestamp=record.get('event_timestamp', ''),
                event_type=record.get('event_type', ''),
                campaign_code=result.parsed_data.get('campaign_code'),
                journey_id=result.parsed_data.get('journey_id'),
                template=result.parsed_data.get('template'),
                message_details_raw=raw_json[:500]
            )
            return event, None
        else:
            quarantine = QuarantineRecord(
                event_id=event_id,
                user_email=record.get('user_email', ''),
                event_timestamp=record.get('event_timestamp', ''),
                event_type=record.get('event_type', ''),
                message_details_raw=raw_json[:500],
                error_code=result.error_code or 'UNKNOWN',
                error_message=result.error_message or 'Unknown error'
            )
            return None, quarantine
    
    def ingest(self, file_path: str) -> IngestResult:
        """Executa pipeline completo."""
        self.logger.log_step("INGESTÃO EMAIL LOGS - SFMC")
        
        start_time = datetime.now()
        
        # Ler dados
        records = self.read_csv(file_path)
        self.result.total_records = len(records)
        
        if not records:
            self.logger.warning("Nenhum registro para processar!")
            return self.result
        
        # Processar
        self.logger.info("Processando registros...")
        
        for i, record in enumerate(records):
            event, quarantine = self.process_record(record)
            
            if event:
                self.result.valid_records += 1
                self.result.valid_events.append(event)
            else:
                self.result.invalid_records += 1
                self.result.quarantine_records.append(quarantine)
                self.logger.warning(
                    f"[QUARENTENA] {quarantine.event_id}: {quarantine.error_code}"
                )
            
            if (i + 1) % 500 == 0:
                self.logger.info(f"Processados {i + 1}/{len(records)}")
        
        # Métricas
        elapsed = (datetime.now() - start_time).total_seconds()
        
        self.logger.log_metrics({
            'total_records': self.result.total_records,
            'valid_records': self.result.valid_records,
            'invalid_records': self.result.invalid_records,
            'success_rate': f"{self.result.success_rate:.2f}%",
            'elapsed_seconds': f"{elapsed:.2f}"
        })
        
        return self.result
    
    def check_quality_gate(self) -> bool:
        """Verifica se passou no Quality Gate."""
        min_rate = self.config.get('min_success_rate', 95.0)
        passed = self.result.success_rate >= min_rate
        
        if passed:
            self.logger.info(f"✅ QUALITY GATE PASSED ({self.result.success_rate:.2f}% >= {min_rate}%)")
        else:
            self.logger.error(f"❌ QUALITY GATE FAILED ({self.result.success_rate:.2f}% < {min_rate}%)")
        
        return passed

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Execução do Pipeline

# COMMAND ----------

# Criar ingestor
ingestor = EmailLogsIngestor(CONFIG)

# Executar ingestão
# Em Databricks real, usar: CONFIG['input_path']
result = ingestor.ingest("../data/raw_sfmc_email_logs.csv")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 6. Quality Gate Check

# COMMAND ----------

# Verificar Quality Gate
quality_ok = ingestor.check_quality_gate()

if not quality_ok:
    # Em produção, isso poderia falhar a DAG
    dbutils.notebook.exit("QUALITY_GATE_FAILED")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 7. Carregar para Delta Lake

# COMMAND ----------

# Converter para DataFrame Spark
if result.valid_events:
    valid_data = [
        {
            'event_id': e.event_id,
            'user_email': e.user_email,
            'email_normalized': e.email_normalized,
            'event_timestamp': e.event_timestamp,
            'event_type': e.event_type,
            'campaign_code': e.campaign_code,
            'journey_id': e.journey_id,
            'template': e.template,
            '_ingested_at': datetime.now().isoformat(),
            '_source_file': CONFIG['input_path']
        }
        for e in result.valid_events
    ]
    
    df_valid = spark.createDataFrame(valid_data)
    
    # Escrever em Delta
    # df_valid.write.format("delta").mode("append").saveAsTable(CONFIG['bronze_table'])
    
    print(f"✅ {len(valid_data)} registros prontos para carga em {CONFIG['bronze_table']}")
    display(df_valid.limit(10))

# COMMAND ----------

# Carregar quarentena
if result.quarantine_records:
    quarantine_data = [
        {
            'event_id': q.event_id,
            'user_email': q.user_email,
            'event_timestamp': q.event_timestamp,
            'event_type': q.event_type,
            'message_details_raw': q.message_details_raw,
            'error_code': q.error_code,
            'error_message': q.error_message,
            'quarantined_at': q.quarantined_at
        }
        for q in result.quarantine_records
    ]
    
    df_quarantine = spark.createDataFrame(quarantine_data)
    
    # Escrever quarentena
    # df_quarantine.write.format("delta").mode("append").saveAsTable(CONFIG['quarantine_table'])
    
    print(f"⚠️ {len(quarantine_data)} registros em quarentena")
    display(df_quarantine)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 8. Sumário Final

# COMMAND ----------

print("=" * 60)
print("PIPELINE CONCLUÍDO")
print("=" * 60)
print(f"Total processado:  {result.total_records}")
print(f"Válidos:           {result.valid_records}")
print(f"Quarentena:        {result.invalid_records}")
print(f"Taxa de sucesso:   {result.success_rate:.2f}%")
print(f"Quality Gate:      {'✅ PASSED' if quality_ok else '❌ FAILED'}")
print("=" * 60)
