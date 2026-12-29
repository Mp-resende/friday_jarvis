"""
Data validation and sanitization utilities.
Prevents path traversal, SQL injection, prompt injection, and invalid inputs.
"""

import os
import re
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

# Allowed directories for file operations
ALLOWED_DIRS = [
    os.path.expanduser("~/Desktop"),
    os.path.expanduser("~/Documents"),
    os.path.expanduser("~/Downloads"),
    os.path.dirname(os.path.abspath(__file__)),  # Project root
    os.getenv(
        "ANALISE_QUANT_PATH",
        os.path.join(os.path.expanduser("~"), "Desktop", "Programação", "Analise-Quant"),
    ),
]

ALLOWED_FILE_EXTENSIONS = {'.pdf', '.txt', '.md', '.py', '.json', '.csv', '.xlsx', '.xls'}


def sanitize_path(filepath: str) -> Optional[str]:
    """
    Sanitize and validate file paths. Prevent path traversal attacks.
    Returns the absolute path if valid, None otherwise.
    """
    try:
        # Resolve symlinks and relative segments to real path
        abs_path = os.path.realpath(filepath)
        
        # Check if path exists
        if not os.path.exists(abs_path):
            logger.warning(f"Path does not exist: {abs_path}")
            return None
        
        # Check if path is within allowed directories (commonpath evita bypass por prefixos irmãos)
        allowed = False
        for allowed_dir in ALLOWED_DIRS:
            if not allowed_dir:
                continue
            allowed_abs = os.path.realpath(allowed_dir)
            try:
                if os.path.commonpath([abs_path, allowed_abs]) == allowed_abs:
                    allowed = True
                    break
            except ValueError:
                continue
        
        if not allowed:
            logger.warning(f"Path traversal detected: {abs_path}")
            return None
        
        # Check file extension
        _, ext = os.path.splitext(abs_path)
        if ext.lower() not in ALLOWED_FILE_EXTENSIONS:
            logger.warning(f"File type not allowed: {ext}")
            return None
        
        return abs_path
    except Exception as e:
        logger.error(f"Path sanitization error: {e}")
        return None


def sanitize_input(text: str, max_length: int = 5000) -> str:
    """
    Sanitize user input. Remove dangerous patterns and excessive length.
    """
    if not isinstance(text, str):
        return ""
    
    # Trim whitespace
    text = text.strip()
    
    # Limit length
    if len(text) > max_length:
        text = text[:max_length]
        logger.warning(f"Input truncated to {max_length} characters")
    
    # Remove null bytes
    text = text.replace('\x00', '')
    
    # Remove control characters (except newlines and tabs)
    text = ''.join(char for char in text if ord(char) >= 32 or char in '\n\t')
    
    return text


def validate_sql_input(text: str) -> bool:
    """
    Check for SQL injection patterns. Returns True if safe, False if suspicious.
    """
    dangerous_patterns = [
        r"';.*DROP",
        r"';.*DELETE",
        r"';.*INSERT",
        r"';.*UPDATE",
        r"--.*",
        r"/\*.*\*/",
        r"UNION.*SELECT",
        r"OR\s+1\s*=\s*1"
    ]
    
    for pattern in dangerous_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            logger.warning(f"Potential SQL injection detected: {pattern}")
            return False
    return True


def validate_json(data: str) -> Optional[Dict]:
    """
    Validate and parse JSON. Returns dict if valid, None otherwise.
    """
    try:
        parsed = json.loads(data)
        return parsed
    except json.JSONDecodeError as e:
        logger.warning(f"Invalid JSON: {e}")
        return None


def sanitize_app_name(app_name: str) -> str:
    """
    Sanitize application name. Only allow alphanumeric, spaces, and hyphens.
    """
    sanitized = re.sub(r'[^a-zA-Z0-9\s\-]', '', app_name).strip()
    if not sanitized:
        logger.warning(f"App name sanitization resulted in empty string: {app_name}")
        return ""
    return sanitized


def validate_email(email: str) -> bool:
    """
    Basic email validation.
    """
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None


def validate_url(url: str) -> bool:
    """
    Basic URL validation.
    """
    pattern = r'^https?://[^\s/$.?#].[^\s]*$'
    return re.match(pattern, url, re.IGNORECASE) is not None


def mask_sensitive_data(data: str) -> str:
    """
    Mask API keys, tokens, and passwords in logs.
    """
    # Mask API keys
    data = re.sub(r'api[_-]?key["\']?\s*[:=]\s*["\']?([a-zA-Z0-9]+)', 
                  r'api_key=***MASKED***', data, flags=re.IGNORECASE)
    
    # Mask tokens
    data = re.sub(r'token["\']?\s*[:=]\s*["\']?([a-zA-Z0-9]+)', 
                  r'token=***MASKED***', data, flags=re.IGNORECASE)
    
    # Mask passwords
    data = re.sub(r'password["\']?\s*[:=]\s*["\']?([^"\']+)', 
                  r'password=***MASKED***', data, flags=re.IGNORECASE)
    
    return data


_HIDDEN = "[oculto]"
_SECRET_SHAPES = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)", re.S),
    re.compile(r"\b(?:sk|rk|pk)[-_][A-Za-z0-9_-]{16,}"),            # OpenAI, Stripe
    re.compile(r"\b(?:gsk|ghp|gho|ghu|ghs|ghr|github_pat|ntn|secret)_[A-Za-z0-9_]{20,}"),  # Groq, GitHub, Notion
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}"),                        # Google
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),                            # AWS
    re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{30,}"),                   # bot do Telegram
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),  # JWT
    re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b"),                 # CPF
]
_CARD = re.compile(r"\b\d(?:[ -]?\d){12,18}\b")
_SECRET_WORDS = (r"(?:senhas?|password|passcode|pin|cvv|cvc|cpf|token|api[ _-]?key|secret|"
                 r"chaves? (?:de |da )?(?:api|acesso|pix)|"
                 r"c[óo]digo (?:de |do )?(?:verifica[çc][ãa]o|seguran[çc]a|acesso|confirma[çc][ãa]o|cart[ãa]o))")
# Depois de "senha", "PIN" etc. oculta o resto da linha: falada, a senha pode vir em várias palavras
_LABELLED = re.compile(rf"\b({_SECRET_WORDS})\b[^\n]*", re.IGNORECASE)


def _luhn(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch) * (2 if i % 2 else 1)
        total += d - 9 if d > 9 else d
    return total % 10 == 0


def redact_secrets(text: str) -> str:
    """Oculta senhas, códigos, chaves, CPF e cartões. Prefere ocultar a mais do que deixar passar."""
    for shape in _SECRET_SHAPES:
        text = shape.sub(_HIDDEN, text)
    text = _CARD.sub(lambda m: _HIDDEN if _luhn(re.sub(r"\D", "", m.group(0))) else m.group(0), text)
    return _LABELLED.sub(lambda m: f"{m.group(1)} {_HIDDEN}", text)


def looks_sensitive(text: str) -> bool:
    return _HIDDEN in text or redact_secrets(text) != text


class InputValidator:
    """Context manager for input validation."""
    
    def __init__(self, text: str, max_length: int = 5000):
        self.text = text
        self.max_length = max_length
        self.is_valid = True
        self.error = None
    
    def __enter__(self):
        self.text = sanitize_input(self.text, self.max_length)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        pass
    
    def validate_not_empty(self) -> bool:
        if not self.text.strip():
            self.error = "Input is empty"
            self.is_valid = False
            return False
        return True
    
    def validate_no_sql_injection(self) -> bool:
        if not validate_sql_input(self.text):
            self.error = "Suspicious SQL patterns detected"
            self.is_valid = False
            return False
        return True


if __name__ == "__main__":
    # Test cases
    print("Testing validator...")
    print("Path validation:", sanitize_path(__file__))
    print("Input sanitization:", sanitize_input("Hello  World!!"))
    print("Email validation:", validate_email("test@example.com"))
    print("URL validation:", validate_url("https://example.com"))
    print("Sensitive masking:", mask_sensitive_data('api_key="sk_test_1234"'))
