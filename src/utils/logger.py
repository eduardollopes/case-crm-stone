"""
Módulo de logging configurável para o pipeline de dados.
"""

import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional


class PipelineLogger:
    """
    Logger configurável para pipelines de dados.
    Suporta output para console e arquivo simultaneamente.
    """
    
    def __init__(
        self,
        name: str = "crm_pipeline",
        log_dir: str = "logs",
        level: int = logging.INFO
    ):
        self.name = name
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(exist_ok=True)
        self.logger = self._setup_logger(level)
    
    def _setup_logger(self, level: int) -> logging.Logger:
        """Configura o logger com handlers para console e arquivo."""
        
        logger = logging.getLogger(self.name)
        logger.setLevel(logging.DEBUG)
        
        # Evita duplicação de handlers
        if logger.handlers:
            return logger
        
        # Formato
        formatter = logging.Formatter(
            '%(asctime)s | %(levelname)-8s | %(name)s | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        
        # Console Handler
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)
        
        # File Handler
        log_file = self.log_dir / f"{self.name}_{datetime.now().strftime('%Y%m%d')}.log"
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
        
        return logger
    
    def info(self, message: str) -> None:
        self.logger.info(message)
    
    def debug(self, message: str) -> None:
        self.logger.debug(message)
    
    def warning(self, message: str) -> None:
        self.logger.warning(message)
    
    def error(self, message: str) -> None:
        self.logger.error(message)
    
    def exception(self, message: str) -> None:
        self.logger.exception(message)
    
    def log_separator(self, char: str = "=", length: int = 60) -> None:
        """Loga uma linha separadora para melhor visualização."""
        self.logger.info(char * length)
    
    def log_step(self, step_name: str) -> None:
        """Loga o início de uma etapa do pipeline."""
        self.log_separator()
        self.logger.info(f"STEP: {step_name}")
        self.log_separator()
    
    def log_metrics(self, metrics: dict) -> None:
        """Loga métricas em formato estruturado."""
        self.logger.info("METRICS:")
        for key, value in metrics.items():
            self.logger.info(f"  {key}: {value}")


def get_logger(name: str = "crm_pipeline") -> PipelineLogger:
    """Factory function para obter uma instância do logger."""
    return PipelineLogger(name=name)
