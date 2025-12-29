"""
Transformadores de dados para normalização de campos.
Implementa funções de limpeza para email, telefone e timestamps.
"""

import re
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo


class DataNormalizer:
    """
    Classe com métodos estáticos para normalização de dados.
    Usada para padronizar chaves de JOIN entre tabelas.
    """
    
    # Timezone padrão para conversões
    DEFAULT_TIMEZONE = ZoneInfo("America/Sao_Paulo")
    UTC_TIMEZONE = ZoneInfo("UTC")
    
    @staticmethod
    def normalize_email(email: Optional[str]) -> Optional[str]:
        """
        Normaliza email para lowercase e remove espaços.
        
        Args:
            email: Email original (pode ter case variado)
            
        Returns:
            Email normalizado ou None se inválido
            
        Example:
            >>> DataNormalizer.normalize_email("JULIA.SILVA@OUTLOOK.COM")
            'julia.silva@outlook.com'
        """
        if not email:
            return None
        
        normalized = email.strip().lower()
        
        # Validação básica de formato
        if '@' not in normalized or '.' not in normalized:
            return None
        
        return normalized
    
    @staticmethod
    def normalize_phone(phone: Optional[str]) -> Optional[str]:
        """
        Normaliza telefone removendo todos caracteres não numéricos.
        
        Args:
            phone: Telefone original (pode ter formatação brasileira)
            
        Returns:
            Telefone apenas com dígitos ou None se inválido
            
        Example:
            >>> DataNormalizer.normalize_phone("+55 (40) 93452-3917")
            '5540934523917'
        """
        if not phone:
            return None
        
        # Remove tudo que não é dígito
        normalized = re.sub(r'[^0-9]', '', phone)
        
        # Validação: telefone brasileiro deve ter pelo menos 10 dígitos
        if len(normalized) < 10:
            return None
        
        return normalized
    
    @staticmethod
    def parse_utc_timestamp(
        timestamp_str: Optional[str], 
        format_str: str = "%Y-%m-%dT%H:%M:%SZ"
    ) -> Optional[datetime]:
        """
        Parseia timestamp string em UTC.
        
        Args:
            timestamp_str: String do timestamp (ex: "2023-09-05T19:40:02Z")
            format_str: Formato do timestamp
            
        Returns:
            Datetime com timezone UTC ou None se inválido
        """
        if not timestamp_str:
            return None
        
        try:
            dt = datetime.strptime(timestamp_str.strip(), format_str)
            return dt.replace(tzinfo=DataNormalizer.UTC_TIMEZONE)
        except ValueError:
            return None
    
    @staticmethod
    def parse_brt_timestamp(
        timestamp_str: Optional[str],
        format_str: str = "%Y-%m-%d %H:%M:%S"
    ) -> Optional[datetime]:
        """
        Parseia timestamp string já em BRT.
        
        Args:
            timestamp_str: String do timestamp (ex: "2023-04-28 06:37:25")
            format_str: Formato do timestamp
            
        Returns:
            Datetime com timezone BRT ou None se inválido
        """
        if not timestamp_str:
            return None
        
        try:
            dt = datetime.strptime(timestamp_str.strip(), format_str)
            return dt.replace(tzinfo=DataNormalizer.DEFAULT_TIMEZONE)
        except ValueError:
            return None
    
    @staticmethod
    def utc_to_brt(utc_datetime: Optional[datetime]) -> Optional[datetime]:
        """
        Converte datetime de UTC para BRT (America/Sao_Paulo).
        
        Args:
            utc_datetime: Datetime em UTC
            
        Returns:
            Datetime em BRT
        """
        if not utc_datetime:
            return None
        
        # Garante que tem timezone
        if utc_datetime.tzinfo is None:
            utc_datetime = utc_datetime.replace(tzinfo=DataNormalizer.UTC_TIMEZONE)
        
        return utc_datetime.astimezone(DataNormalizer.DEFAULT_TIMEZONE)
    
    @staticmethod
    def extract_campaign_from_tag(campaign_tag: Optional[str]) -> Optional[str]:
        """
        Extrai campaign_code de uma tag de WhatsApp.
        
        Args:
            campaign_tag: Tag no formato "[WA] - CODE - Variant"
            
        Returns:
            Código da campanha extraído ou None
            
        Example:
            >>> DataNormalizer.extract_campaign_from_tag("[WA] - BLK_FRIDAY_23 - Retargeting")
            'BLK_FRIDAY_23'
        """
        if not campaign_tag:
            return None
        
        parts = campaign_tag.split(' - ')
        
        if len(parts) >= 2:
            return parts[1].strip()
        
        return None
    
    @staticmethod
    def extract_variant_from_tag(campaign_tag: Optional[str]) -> Optional[str]:
        """
        Extrai variante de uma tag de WhatsApp.
        
        Args:
            campaign_tag: Tag no formato "[WA] - CODE - Variant"
            
        Returns:
            Variante extraída ou None
            
        Example:
            >>> DataNormalizer.extract_variant_from_tag("[WA] - BLK_FRIDAY_23 - Retargeting")
            'Retargeting'
        """
        if not campaign_tag:
            return None
        
        parts = campaign_tag.split(' - ')
        
        if len(parts) >= 3:
            return parts[2].strip()
        
        return None


class AttributionWeightCalculator:
    """
    Calcula pesos de atribuição para eventos de CRM.
    
    Hierarquia de pesos (menor = maior prioridade):
    - Peso 1: WhatsApp Read
    - Peso 2: Email Click
    - Peso 3: Email Open
    - Peso 98-99: sent/delivered (baixa prioridade)
    - Peso 100+: outros
    """
    
    WEIGHTS = {
        # WhatsApp
        ('whatsapp', 'read'): 1,
        ('whatsapp', 'delivered'): 98,
        ('whatsapp', 'failed'): 999,
        
        # Email
        ('email', 'click'): 2,
        ('email', 'open'): 3,
        ('email', 'sent'): 99,
    }
    
    DEFAULT_WEIGHT = 100
    
    @classmethod
    def get_weight(cls, channel: str, event_type: str) -> int:
        """
        Retorna o peso de atribuição para um evento.
        
        Args:
            channel: 'email' ou 'whatsapp'
            event_type: Tipo do evento (click, open, read, etc)
            
        Returns:
            Peso numérico (menor = maior prioridade)
        """
        key = (channel.lower(), event_type.lower())
        return cls.WEIGHTS.get(key, cls.DEFAULT_WEIGHT)
    
    @classmethod
    def is_direct_attribution(cls, channel: str, event_type: str) -> bool:
        """
        Verifica se o evento gera atribuição direta.
        
        Atribuição direta: click, open, read
        Atribuição indireta: sent, delivered (só conta se for único)
        """
        event_lower = event_type.lower()
        return event_lower in ('click', 'open', 'read')
