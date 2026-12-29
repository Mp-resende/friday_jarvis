"""
Logging unificado do J.A.R.V.I.S.
Cada processo grava no seu próprio arquivo em KMS/logs/<componente>.log
(no Windows, dois processos rotacionando o mesmo arquivo causam PermissionError).
"""
import os
import sys
import logging
from logging.handlers import RotatingFileHandler

LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "KMS", "logs")


def setup_logging(component: str = "jarvis", level: int = logging.INFO):
    os.makedirs(LOG_DIR, exist_ok=True)
    log_file = os.path.join(LOG_DIR, f"{component}.log")
    root = logging.getLogger()
    root.setLevel(level)
    fmt = logging.Formatter("%(asctime)s - %(levelname)s - %(name)s - %(message)s")

    if not any(getattr(h, "_jarvis", False) and isinstance(h, RotatingFileHandler) for h in root.handlers):
        fh = RotatingFileHandler(log_file, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8", delay=True)
        fh.setFormatter(fmt)
        fh._jarvis = True
        root.addHandler(fh)
    quiet = os.environ.get("JARVIS_QUIET") == "1"  # launcher já guarda a saída; evita log duplicado
    if not quiet and not any(getattr(h, "_jarvis", False) and not isinstance(h, RotatingFileHandler) for h in root.handlers):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(fmt)
        sh._jarvis = True
        root.addHandler(sh)

    for noisy in ("telegram", "httpx", "httpcore", "urllib3", "google_genai", "asyncio", "PIL", "spotipy"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    logging.info(f"Logging initialized. Writing to {log_file}")
    return root


if __name__ == "__main__":
    setup_logging()
    logging.info("Teste de logs unificados do J.A.R.V.I.S.")
