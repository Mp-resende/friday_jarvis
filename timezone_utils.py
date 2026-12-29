"""
Utilitários de fuso horário para Brasília (UTC-3).
Centraliza todas as operações de data/hora no fuso correto.
"""

from datetime import datetime, timedelta, timezone
import pytz

# Fuso horário de Brasília
BRASILIA_TZ = pytz.timezone('America/Sao_Paulo')


def get_now_brasilia():
    """
    Retorna a data/hora atual em Brasília (UTC-3).
    
    Returns:
        datetime com timezone de Brasília
    """
    return datetime.now(BRASILIA_TZ)


def get_now_brasilia_iso():
    """
    Retorna a data/hora atual em Brasília como string ISO.
    
    Returns:
        str no formato ISO 8601 com timezone
    """
    return get_now_brasilia().isoformat()


def get_now_brasilia_str(fmt: str = "%d/%m/%Y %H:%M:%S"):
    """
    Retorna data/hora formatada em Brasília.
    
    Args:
        fmt: formato desejado (default: DD/MM/YYYY HH:MM:SS)
    
    Returns:
        str formatada
    """
    return get_now_brasilia().strftime(fmt)


def to_brasilia_tz(dt: datetime) -> datetime:
    """
    Converte datetime para timezone de Brasília.
    
    Args:
        dt: datetime a converter (pode ser naive ou com tz)
    
    Returns:
        datetime em timezone de Brasília
    """
    if dt.tzinfo is None:
        # Assume UTC se naive
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(BRASILIA_TZ)


def get_brasilia_offset_seconds() -> int:
    """Retorna o offset em segundos do fuso de Brasília."""
    return int(get_now_brasilia().utcoffset().total_seconds())


if __name__ == "__main__":
    print("=== Teste de Timezone Brasília ===")
    print(f"Hora de Brasília: {get_now_brasilia_str()}")
    print(f"ISO: {get_now_brasilia_iso()}")
    print(f"Offset: {get_brasilia_offset_seconds()}s")
