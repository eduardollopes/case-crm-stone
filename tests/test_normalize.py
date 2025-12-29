"""
Testes unitários para os transformadores de dados.
"""

import pytest
from datetime import datetime
from zoneinfo import ZoneInfo
from src.transformers.normalize import DataNormalizer, AttributionWeightCalculator


class TestDataNormalizer:
    """Testes para a classe DataNormalizer."""
    
    # =========================================================================
    # Testes de Normalização de Email
    # =========================================================================
    
    def test_normalize_email_lowercase(self):
        """Testa conversão para lowercase."""
        result = DataNormalizer.normalize_email("JULIA.SILVA@OUTLOOK.COM")
        assert result == "julia.silva@outlook.com"
    
    def test_normalize_email_trim(self):
        """Testa remoção de espaços."""
        result = DataNormalizer.normalize_email("  ana.souza@gmail.com  ")
        assert result == "ana.souza@gmail.com"
    
    def test_normalize_email_none(self):
        """Testa valor None."""
        result = DataNormalizer.normalize_email(None)
        assert result is None
    
    def test_normalize_email_empty(self):
        """Testa string vazia."""
        result = DataNormalizer.normalize_email("")
        assert result is None
    
    def test_normalize_email_invalid_no_at(self):
        """Testa email sem @."""
        result = DataNormalizer.normalize_email("invalid_email.com")
        assert result is None
    
    def test_normalize_email_invalid_no_dot(self):
        """Testa email sem ponto."""
        result = DataNormalizer.normalize_email("invalid@email")
        assert result is None
    
    # =========================================================================
    # Testes de Normalização de Telefone
    # =========================================================================
    
    def test_normalize_phone_brazilian_format(self):
        """Testa telefone brasileiro formatado."""
        result = DataNormalizer.normalize_phone("+55 (40) 93452-3917")
        assert result == "5540934523917"
    
    def test_normalize_phone_clean(self):
        """Testa telefone já limpo."""
        result = DataNormalizer.normalize_phone("5523937224932")
        assert result == "5523937224932"
    
    def test_normalize_phone_none(self):
        """Testa valor None."""
        result = DataNormalizer.normalize_phone(None)
        assert result is None
    
    def test_normalize_phone_too_short(self):
        """Testa telefone muito curto (menos de 10 dígitos)."""
        result = DataNormalizer.normalize_phone("123456789")
        assert result is None
    
    def test_normalize_phone_with_letters(self):
        """Testa telefone com letras (remove)."""
        result = DataNormalizer.normalize_phone("55abc11999887766")
        assert result == "5511999887766"
    
    # =========================================================================
    # Testes de Parsing de Timestamps
    # =========================================================================
    
    def test_parse_utc_timestamp_valid(self):
        """Testa parsing de timestamp UTC válido."""
        result = DataNormalizer.parse_utc_timestamp("2023-09-05T19:40:02Z")
        
        assert result is not None
        assert result.year == 2023
        assert result.month == 9
        assert result.day == 5
        assert result.hour == 19
        assert result.minute == 40
        assert result.tzinfo == ZoneInfo("UTC")
    
    def test_parse_utc_timestamp_none(self):
        """Testa valor None."""
        result = DataNormalizer.parse_utc_timestamp(None)
        assert result is None
    
    def test_parse_utc_timestamp_invalid(self):
        """Testa formato inválido."""
        result = DataNormalizer.parse_utc_timestamp("2023-09-05 19:40:02")
        assert result is None
    
    def test_parse_brt_timestamp_valid(self):
        """Testa parsing de timestamp BRT válido."""
        result = DataNormalizer.parse_brt_timestamp("2023-04-28 06:37:25")
        
        assert result is not None
        assert result.year == 2023
        assert result.month == 4
        assert result.day == 28
        assert result.hour == 6
        assert result.tzinfo == ZoneInfo("America/Sao_Paulo")
    
    # =========================================================================
    # Testes de Conversão UTC → BRT
    # =========================================================================
    
    def test_utc_to_brt_conversion(self):
        """Testa conversão de UTC para BRT."""
        utc_dt = datetime(2023, 9, 5, 19, 40, 2, tzinfo=ZoneInfo("UTC"))
        
        result = DataNormalizer.utc_to_brt(utc_dt)
        
        # BRT = UTC - 3 (ou UTC - 2 em horário de verão)
        assert result is not None
        assert result.tzinfo == ZoneInfo("America/Sao_Paulo")
        # Em setembro não tem horário de verão, então -3h
        assert result.hour == 16  # 19 - 3 = 16
    
    def test_utc_to_brt_none(self):
        """Testa valor None."""
        result = DataNormalizer.utc_to_brt(None)
        assert result is None
    
    # =========================================================================
    # Testes de Extração de Campaign Tag
    # =========================================================================
    
    def test_extract_campaign_from_tag_valid(self):
        """Testa extração de campaign_code de tag válida."""
        result = DataNormalizer.extract_campaign_from_tag("[WA] - BLK_FRIDAY_23 - Retargeting")
        assert result == "BLK_FRIDAY_23"
    
    def test_extract_campaign_from_tag_different_variant(self):
        """Testa com variante diferente."""
        result = DataNormalizer.extract_campaign_from_tag("[WA] - CREDIT_LIMIT_UP - V1")
        assert result == "CREDIT_LIMIT_UP"
    
    def test_extract_campaign_from_tag_none(self):
        """Testa valor None."""
        result = DataNormalizer.extract_campaign_from_tag(None)
        assert result is None
    
    def test_extract_campaign_from_tag_invalid_format(self):
        """Testa formato inválido (sem separadores)."""
        result = DataNormalizer.extract_campaign_from_tag("invalid_tag")
        assert result is None
    
    def test_extract_variant_from_tag_valid(self):
        """Testa extração de variante."""
        result = DataNormalizer.extract_variant_from_tag("[WA] - BLK_FRIDAY_23 - Retargeting")
        assert result == "Retargeting"
    
    def test_extract_variant_from_tag_batch_a(self):
        """Testa extração de variante Batch A."""
        result = DataNormalizer.extract_variant_from_tag("[WA] - LOAN_OFFER - Batch A")
        assert result == "Batch A"


class TestAttributionWeightCalculator:
    """Testes para a classe AttributionWeightCalculator."""
    
    # =========================================================================
    # Testes de Pesos
    # =========================================================================
    
    def test_weight_whatsapp_read(self):
        """WhatsApp read deve ter peso 1 (maior prioridade)."""
        result = AttributionWeightCalculator.get_weight('whatsapp', 'read')
        assert result == 1
    
    def test_weight_email_click(self):
        """Email click deve ter peso 2."""
        result = AttributionWeightCalculator.get_weight('email', 'click')
        assert result == 2
    
    def test_weight_email_open(self):
        """Email open deve ter peso 3."""
        result = AttributionWeightCalculator.get_weight('email', 'open')
        assert result == 3
    
    def test_weight_email_sent(self):
        """Email sent deve ter peso alto (99)."""
        result = AttributionWeightCalculator.get_weight('email', 'sent')
        assert result == 99
    
    def test_weight_whatsapp_delivered(self):
        """WhatsApp delivered deve ter peso alto (98)."""
        result = AttributionWeightCalculator.get_weight('whatsapp', 'delivered')
        assert result == 98
    
    def test_weight_whatsapp_failed(self):
        """WhatsApp failed deve ter peso muito alto (999)."""
        result = AttributionWeightCalculator.get_weight('whatsapp', 'failed')
        assert result == 999
    
    def test_weight_unknown_event(self):
        """Evento desconhecido deve ter peso default (100)."""
        result = AttributionWeightCalculator.get_weight('email', 'unknown')
        assert result == 100
    
    def test_weight_case_insensitive(self):
        """Deve funcionar com diferentes cases."""
        result1 = AttributionWeightCalculator.get_weight('WHATSAPP', 'READ')
        result2 = AttributionWeightCalculator.get_weight('WhatsApp', 'Read')
        
        assert result1 == 1
        assert result2 == 1
    
    # =========================================================================
    # Testes de Atribuição Direta
    # =========================================================================
    
    def test_is_direct_attribution_click(self):
        """Click deve ser atribuição direta."""
        result = AttributionWeightCalculator.is_direct_attribution('email', 'click')
        assert result is True
    
    def test_is_direct_attribution_open(self):
        """Open deve ser atribuição direta."""
        result = AttributionWeightCalculator.is_direct_attribution('email', 'open')
        assert result is True
    
    def test_is_direct_attribution_read(self):
        """Read deve ser atribuição direta."""
        result = AttributionWeightCalculator.is_direct_attribution('whatsapp', 'read')
        assert result is True
    
    def test_is_direct_attribution_sent(self):
        """Sent NÃO deve ser atribuição direta."""
        result = AttributionWeightCalculator.is_direct_attribution('email', 'sent')
        assert result is False
    
    def test_is_direct_attribution_delivered(self):
        """Delivered NÃO deve ser atribuição direta."""
        result = AttributionWeightCalculator.is_direct_attribution('whatsapp', 'delivered')
        assert result is False
    
    # =========================================================================
    # Testes de Hierarquia (regra de negócio)
    # =========================================================================
    
    def test_weight_hierarchy(self):
        """
        Testa hierarquia completa de pesos.
        WhatsApp Read < Email Click < Email Open < Others
        """
        wa_read = AttributionWeightCalculator.get_weight('whatsapp', 'read')
        email_click = AttributionWeightCalculator.get_weight('email', 'click')
        email_open = AttributionWeightCalculator.get_weight('email', 'open')
        email_sent = AttributionWeightCalculator.get_weight('email', 'sent')
        
        # Menor peso = maior prioridade
        assert wa_read < email_click < email_open < email_sent
