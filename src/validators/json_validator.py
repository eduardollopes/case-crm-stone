"""
Validador de JSON para o campo message_details dos logs de email.
Implementa o Quality Gate do pipeline de ingestão.
"""

import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple
from ..utils.logger import PipelineLogger, get_logger


@dataclass
class ValidationResult:
    """Resultado da validação de um registro."""
    is_valid: bool
    parsed_data: Optional[Dict[str, Any]] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None


class JSONValidator:
    """
    Quality Gate para validação do campo message_details.
    
    Regras de validação:
    1. JSON deve ser parseable
    2. Deve conter o campo 'campaign_code'
    3. campaign_code não pode ser 'BROKEN_JSON' (valor de teste/erro)
    4. campaign_code não pode ser vazio ou nulo
    
    Attributes:
        logger: Instância do logger para registrar erros
        required_fields: Campos obrigatórios no JSON
        invalid_values: Valores considerados inválidos para campaign_code
    """
    
    REQUIRED_FIELDS = ['campaign_code']
    INVALID_CAMPAIGN_CODES = ['BROKEN_JSON', '', None]
    
    def __init__(self, logger: Optional[PipelineLogger] = None):
        self.logger = logger or get_logger("json_validator")
        self._validation_stats = {
            'total': 0,
            'valid': 0,
            'invalid': 0,
            'errors': {}
        }
    
    @property
    def stats(self) -> Dict[str, Any]:
        """Retorna estatísticas de validação."""
        return self._validation_stats.copy()
    
    def reset_stats(self) -> None:
        """Reseta as estatísticas de validação."""
        self._validation_stats = {
            'total': 0,
            'valid': 0,
            'invalid': 0,
            'errors': {}
        }
    
    def _clean_json_string(self, raw_json: str) -> str:
        """
        Limpa a string JSON para parsing.
        Trata casos de aspas escapadas do CSV.
        """
        if not raw_json:
            return ""
        
        clean = raw_json.strip()
        
        # Remove aspas externas se existirem
        if clean.startswith('"') and clean.endswith('"'):
            clean = clean[1:-1]
        
        # Substitui aspas duplas escapadas
        clean = clean.replace('""', '"')
        
        return clean
    
    def _increment_error(self, error_code: str) -> None:
        """Incrementa contador de um tipo de erro."""
        if error_code not in self._validation_stats['errors']:
            self._validation_stats['errors'][error_code] = 0
        self._validation_stats['errors'][error_code] += 1
    
    def validate(self, raw_json: str, event_id: str = "UNKNOWN") -> ValidationResult:
        """
        Valida o JSON do campo message_details.
        
        Args:
            raw_json: String contendo o JSON a ser validado
            event_id: ID do evento para logging
            
        Returns:
            ValidationResult com status e dados parseados ou erro
        """
        self._validation_stats['total'] += 1
        
        # Check 1: String não vazia
        if not raw_json or raw_json.strip() == '':
            self._validation_stats['invalid'] += 1
            self._increment_error('EMPTY_JSON')
            return ValidationResult(
                is_valid=False,
                error_code='EMPTY_JSON',
                error_message='JSON vazio ou nulo'
            )
        
        # Check 2: Parsear JSON
        clean_json = self._clean_json_string(raw_json)
        
        try:
            parsed = json.loads(clean_json)
        except json.JSONDecodeError as e:
            self._validation_stats['invalid'] += 1
            self._increment_error('MALFORMED_JSON')
            self.logger.debug(f"[{event_id}] JSON malformado: {str(e)[:100]}")
            return ValidationResult(
                is_valid=False,
                error_code='MALFORMED_JSON',
                error_message=f'JSON malformado: {str(e)}'
            )
        
        # Check 3: Campos obrigatórios
        for field in self.REQUIRED_FIELDS:
            if field not in parsed:
                self._validation_stats['invalid'] += 1
                self._increment_error('MISSING_FIELD')
                return ValidationResult(
                    is_valid=False,
                    error_code='MISSING_FIELD',
                    error_message=f'Campo obrigatório ausente: {field}'
                )
        
        # Check 4: Valor válido de campaign_code
        campaign_code = parsed.get('campaign_code')
        if campaign_code in self.INVALID_CAMPAIGN_CODES:
            self._validation_stats['invalid'] += 1
            self._increment_error('INVALID_CAMPAIGN_CODE')
            return ValidationResult(
                is_valid=False,
                error_code='INVALID_CAMPAIGN_CODE',
                error_message=f'campaign_code inválido: {campaign_code}'
            )
        
        # Sucesso!
        self._validation_stats['valid'] += 1
        return ValidationResult(
            is_valid=True,
            parsed_data=parsed
        )
    
    def validate_batch(
        self, 
        records: List[Dict[str, Any]], 
        json_field: str = 'message_details',
        id_field: str = 'event_id'
    ) -> Tuple[List[Dict], List[Dict]]:
        """
        Valida um lote de registros.
        
        Args:
            records: Lista de dicionários a validar
            json_field: Nome do campo que contém o JSON
            id_field: Nome do campo de ID para logging
            
        Returns:
            Tuple[valid_records, invalid_records]
        """
        valid = []
        invalid = []
        
        for record in records:
            result = self.validate(
                record.get(json_field, ''),
                record.get(id_field, 'UNKNOWN')
            )
            
            if result.is_valid:
                record['_parsed_json'] = result.parsed_data
                record['_campaign_code'] = result.parsed_data.get('campaign_code')
                record['_journey_id'] = result.parsed_data.get('journey_id')
                record['_template'] = result.parsed_data.get('template')
                valid.append(record)
            else:
                record['_validation_error_code'] = result.error_code
                record['_validation_error_message'] = result.error_message
                invalid.append(record)
        
        return valid, invalid
    
    def log_summary(self) -> None:
        """Loga um resumo das validações realizadas."""
        stats = self._validation_stats
        self.logger.log_separator()
        self.logger.info("VALIDATION SUMMARY")
        self.logger.log_separator()
        self.logger.info(f"Total records:   {stats['total']}")
        self.logger.info(f"Valid records:   {stats['valid']}")
        self.logger.info(f"Invalid records: {stats['invalid']}")
        
        if stats['total'] > 0:
            success_rate = (stats['valid'] / stats['total']) * 100
            self.logger.info(f"Success rate:    {success_rate:.2f}%")
        
        if stats['errors']:
            self.logger.info("Errors by type:")
            for error_code, count in stats['errors'].items():
                self.logger.info(f"  {error_code}: {count}")
