"""
API Manager — Gerenciamento de chaves de API, rotação automática do Google Gemini
e suporte a múltiplos provedores (Google AI Studio + Groq).
"""
import os
import logging
from typing import List, Optional, Callable

logger = logging.getLogger("jarvis.api_manager")

_active_google_key_index = 0
_on_key_rotated_callbacks: List[Callable[[str], None]] = []
_known_google_keys: List[str] = []


def get_google_api_keys() -> List[str]:
    """Retorna a lista de todas as chaves Google configuradas (principal e backups)."""
    global _known_google_keys

    # Suporte a lista separada por vírgula em GOOGLE_API_KEYS
    raw_keys = os.getenv("GOOGLE_API_KEYS", "")
    if raw_keys:
        for k in raw_keys.split(","):
            k = k.strip()
            if k and k not in _known_google_keys:
                _known_google_keys.append(k)

    # Chave principal e backups nomeados
    for env_var in ("GOOGLE_API_KEY", "GOOGLE_API_KEY_BACKUP", "GOOGLE_API_KEY_BACKUP_2"):
        val = os.getenv(env_var, "").strip()
        if val and val not in _known_google_keys:
            _known_google_keys.append(val)

    return list(_known_google_keys)


def get_active_google_key() -> Optional[str]:
    """Retorna a chave Google Gemini atualmente ativa."""
    keys = get_google_api_keys()
    if not keys:
        return None
    global _active_google_key_index
    _active_google_key_index = _active_google_key_index % len(keys)
    return keys[_active_google_key_index]


def register_key_rotated_callback(cb: Callable[[str], None]):
    """Registra uma função para ser chamada quando a chave for rotacionada."""
    if cb not in _on_key_rotated_callbacks:
        _on_key_rotated_callbacks.append(cb)


def rotate_google_key(reason: str = "") -> bool:
    """Alterna para a próxima chave Google disponível.
    Retorna True se conseguiu alternar para uma chave diferente, ou False se não há outras chaves."""
    global _active_google_key_index
    keys = get_google_api_keys()
    if len(keys) <= 1:
        logger.warning("[API_MANAGER] Apenas uma ou nenhuma chave Google configurada; rotação não é possível.")
        return False

    old_index = _active_google_key_index
    _active_google_key_index = (old_index + 1) % len(keys)
    new_key = keys[_active_google_key_index]

    # Atualiza o ambiente para bibliotecas que leem os.environ diretamente (LiveKit, SDKs)
    os.environ["GOOGLE_API_KEY"] = new_key

    masked_old = keys[old_index][:6] + "..." + keys[old_index][-4:] if len(keys[old_index]) > 10 else "***"
    masked_new = new_key[:6] + "..." + new_key[-4:] if len(new_key) > 10 else "***"

    logger.warning(
        f"[API_MANAGER] Rotação de chave Gemini ativada ({reason or 'limite atingido'}). "
        f"De {masked_old} para {masked_new} (chave {_active_google_key_index + 1}/{len(keys)})."
    )

    for cb in _on_key_rotated_callbacks:
        try:
            cb(new_key)
        except Exception as e:
            logger.error(f"[API_MANAGER] Erro no callback de rotação de chave: {e}")

    return True


def is_quota_error(exc: Exception) -> bool:
    """Verifica se a exceção é decorrente de esgotamento de quota ou rate limit (429)."""
    if exc is None:
        return False

    # Checa atributos comuns de exceções HTTP ou gRPC
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if status == 429:
        return True

    msg = str(exc).lower()
    keywords = [
        "resource_exhausted",
        "resourceexhausted",
        "quota exceeded",
        "quota_exceeded",
        "rate limit",
        "ratelimit",
        "429",
        "too many requests",
        "exhausted",
    ]
    return any(k in msg for k in keywords)


def get_groq_api_key() -> Optional[str]:
    """Retorna a chave da API Groq configurada no ambiente."""
    val = os.getenv("GROQ_API_KEY", "").strip()
    return val if val else None
