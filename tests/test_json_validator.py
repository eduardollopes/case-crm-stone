"""
Testes unitários para o validador de JSON.
"""

import pytest
from src.validators.json_validator import JSONValidator, ValidationResult


class TestJSONValidator:
    """Testes para a classe JSONValidator."""
    
    @pytest.fixture
    def validator(self):
        """Fixture que retorna uma instância limpa do validador."""
        return JSONValidator()
    
    # =========================================================================
    # Testes de JSON Válido
    # =========================================================================
    
    def test_valid_json_complete(self, validator):
        """Testa JSON válido com todos os campos."""
        raw_json = '{"campaign_code": "BLK_FRIDAY_23", "journey_id": "j_123", "template": "v1"}'
        
        result = validator.validate(raw_json, "evt_001")
        
        assert result.is_valid is True
        assert result.parsed_data['campaign_code'] == "BLK_FRIDAY_23"
        assert result.parsed_data['journey_id'] == "j_123"
        assert result.error_code is None
    
    def test_valid_json_only_required_fields(self, validator):
        """Testa JSON válido apenas com campos obrigatórios."""
        raw_json = '{"campaign_code": "WELCOME_JOURNEY"}'
        
        result = validator.validate(raw_json, "evt_002")
        
        assert result.is_valid is True
        assert result.parsed_data['campaign_code'] == "WELCOME_JOURNEY"
    
    def test_valid_json_with_escaped_quotes(self, validator):
        """Testa JSON com aspas escapadas (formato CSV)."""
        # Como vem do CSV: aspas duplas escapadas
        raw_json = '"{""campaign_code"": ""CASHBACK_OFFER"", ""journey_id"": ""j_466""}"'
        
        result = validator.validate(raw_json, "evt_003")
        
        assert result.is_valid is True
        assert result.parsed_data['campaign_code'] == "CASHBACK_OFFER"
    
    # =========================================================================
    # Testes de JSON Inválido
    # =========================================================================
    
    def test_invalid_json_empty(self, validator):
        """Testa string vazia."""
        result = validator.validate("", "evt_004")
        
        assert result.is_valid is False
        assert result.error_code == "EMPTY_JSON"
    
    def test_invalid_json_none(self, validator):
        """Testa valor None."""
        result = validator.validate(None, "evt_005")
        
        assert result.is_valid is False
        assert result.error_code == "EMPTY_JSON"
    
    def test_invalid_json_malformed(self, validator):
        """Testa JSON malformado (truncado)."""
        # Simula o JSON quebrado do arquivo de dados
        raw_json = '{"campaign_code": "BROKEN_JSON", "oops": '
        
        result = validator.validate(raw_json, "evt_006")
        
        assert result.is_valid is False
        assert result.error_code == "MALFORMED_JSON"
    
    def test_invalid_json_missing_campaign_code(self, validator):
        """Testa JSON sem campaign_code."""
        raw_json = '{"journey_id": "j_123", "template": "v1"}'
        
        result = validator.validate(raw_json, "evt_007")
        
        assert result.is_valid is False
        assert result.error_code == "MISSING_FIELD"
        assert "campaign_code" in result.error_message
    
    def test_invalid_json_broken_campaign_code(self, validator):
        """Testa JSON com campaign_code = BROKEN_JSON."""
        raw_json = '{"campaign_code": "BROKEN_JSON", "journey_id": "j_123"}'
        
        result = validator.validate(raw_json, "evt_008")
        
        assert result.is_valid is False
        assert result.error_code == "INVALID_CAMPAIGN_CODE"
    
    def test_invalid_json_empty_campaign_code(self, validator):
        """Testa JSON com campaign_code vazio."""
        raw_json = '{"campaign_code": "", "journey_id": "j_123"}'
        
        result = validator.validate(raw_json, "evt_009")
        
        assert result.is_valid is False
        assert result.error_code == "INVALID_CAMPAIGN_CODE"
    
    # =========================================================================
    # Testes de Batch
    # =========================================================================
    
    def test_validate_batch_mixed(self, validator):
        """Testa validação em batch com registros válidos e inválidos."""
        records = [
            {'event_id': 'evt_001', 'message_details': '{"campaign_code": "VALID"}'},
            {'event_id': 'evt_002', 'message_details': '{"campaign_code": "BROKEN_JSON"}'},
            {'event_id': 'evt_003', 'message_details': '{"campaign_code": "ALSO_VALID"}'},
            {'event_id': 'evt_004', 'message_details': ''},
        ]
        
        valid, invalid = validator.validate_batch(records)
        
        assert len(valid) == 2
        assert len(invalid) == 2
        assert valid[0]['_campaign_code'] == "VALID"
        assert valid[1]['_campaign_code'] == "ALSO_VALID"
    
    # =========================================================================
    # Testes de Estatísticas
    # =========================================================================
    
    def test_stats_tracking(self, validator):
        """Testa se estatísticas são rastreadas corretamente."""
        validator.validate('{"campaign_code": "VALID"}', "evt_001")
        validator.validate('{"campaign_code": "VALID2"}', "evt_002")
        validator.validate('', "evt_003")
        validator.validate('{"bad": "json"', "evt_004")
        
        stats = validator.stats
        
        assert stats['total'] == 4
        assert stats['valid'] == 2
        assert stats['invalid'] == 2
        assert 'EMPTY_JSON' in stats['errors']
        assert 'MALFORMED_JSON' in stats['errors']
    
    def test_reset_stats(self, validator):
        """Testa reset de estatísticas."""
        validator.validate('{"campaign_code": "TEST"}', "evt_001")
        assert validator.stats['total'] == 1
        
        validator.reset_stats()
        
        assert validator.stats['total'] == 0
        assert validator.stats['valid'] == 0
