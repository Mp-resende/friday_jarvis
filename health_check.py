"""
Diagnóstico de saúde dos serviços do J.A.R.V.I.S.

Cada verificação é rápida (timeouts curtos) e roda em thread. Serviços opcionais
(Spotify, Notion, Telegram, agente de voz) ficam "degraded" quando ausentes —
apenas falhas reais de serviços essenciais marcam o sistema como "unhealthy".
"""
import asyncio
import os
import sqlite3
import time
import logging
from typing import Dict, List

from timezone_utils import get_now_brasilia_iso

logger = logging.getLogger(__name__)
_ROOT = os.path.dirname(os.path.abspath(__file__))

HEALTHY, DEGRADED, UNHEALTHY, UNKNOWN = "healthy", "degraded", "unhealthy", "unknown"
ESSENTIAL = {"sqlite_db", "gemini_api"}

LABELS = {
    "sqlite_db": "Banco de dados local",
    "gemini_api": "Google Gemini",
    "semantic_memory": "Memória semântica",
    "voice_agent": "Agente de voz (LiveKit)",
    "telegram_api": "Bot do Telegram",
    "spotify_api": "Spotify",
    "notion_api": "Notion",
}


def _proc_running(script: str) -> bool:
    try:
        import launcher
        name = {"agent.py": "agent", "telegram_agent.py": "telegram"}[script]
        return launcher.is_running(name)
    except Exception:
        return False


def _check_sqlite():
    with sqlite3.connect(os.path.join(_ROOT, "jarvis_memory.db"), timeout=5) as conn:
        n = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
    return HEALTHY, f"{n} memórias"


def _check_gemini():
    try:
        from api_manager import get_active_google_key
        key = get_active_google_key() or os.getenv("GOOGLE_API_KEY")
    except ImportError:
        key = os.getenv("GOOGLE_API_KEY")
    if not key:
        return UNHEALTHY, "Nenhuma chave Google Gemini configurada no .env"
    from tools.base import _get_genai_client, chat_model_candidates
    import settings
    models, error = chat_model_candidates(settings.get("chat.model")), None
    for name in models:
        try:
            _get_genai_client().models.get(model=name)
        except Exception as e:
            error = e
            if getattr(e, "code", None) != 404:  # rede/chave: testar outro modelo não ajuda
                raise
            continue
        return (HEALTHY, "API respondendo") if name == models[0] else (
            DEGRADED, f"{models[0]} não está mais disponível; usando {name}. Troque em Config → Chat.")
    raise error


def _check_semantic():
    with sqlite3.connect(os.path.join(_ROOT, "jarvis_memory.db"), timeout=5) as conn:
        total = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
        try:
            vec = conn.execute("SELECT COUNT(*) FROM memory_vectors").fetchone()[0]
        except sqlite3.OperationalError:
            vec = 0
    if total and vec < total:
        return DEGRADED, f"{vec}/{total} memórias indexadas (o restante é indexado na próxima busca)"
    return HEALTHY, f"{vec} memórias indexadas"


def _check_voice():
    if not all(os.getenv(k) for k in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET")):
        return UNHEALTHY, "Credenciais LiveKit ausentes no .env"
    if not _proc_running("agent.py"):
        return DEGRADED, "Processo agent.py não está rodando"
    return HEALTHY, "Worker ativo"


def _check_telegram():
    import requests
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        return DEGRADED, "TELEGRAM_BOT_TOKEN não configurado"
    r = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=6)
    if r.status_code != 200:
        return UNHEALTHY, f"Token rejeitado ({r.status_code})"
    if not _proc_running("telegram_agent.py"):
        return DEGRADED, "Token OK, mas telegram_agent.py não está rodando"
    return HEALTHY, "@" + r.json().get("result", {}).get("username", "bot")


def _check_spotify():
    from tools.media import auth_status
    s = auth_status()
    if not s["configured"]:
        return DEGRADED, "Credenciais não configuradas"
    if not s["authorized"]:
        return DEGRADED, "Não autorizado — use Config → Integrações"
    return HEALTHY, "Autorizado"


def _check_notion():
    if not os.getenv("NOTION_API_KEY"):
        return DEGRADED, "NOTION_API_KEY não configurada"
    from tools.base import _get_notion
    _get_notion().users.me()
    return HEALTHY, "Conectado"


CHECKS = {
    "sqlite_db": _check_sqlite,
    "gemini_api": _check_gemini,
    "semantic_memory": _check_semantic,
    "voice_agent": _check_voice,
    "telegram_api": _check_telegram,
    "spotify_api": _check_spotify,
    "notion_api": _check_notion,
}


class HealthMonitor:
    def __init__(self):
        self.services: Dict[str, dict] = {
            name: {"name": name, "label": LABELS[name], "status": UNKNOWN, "detail": "",
                   "error": None, "response_time_ms": 0, "last_check": None, "consecutive_failures": 0}
            for name in CHECKS
        }
        self.last_full_check = None
        self._last_run = 0.0

    def _run_one(self, name: str):
        svc = self.services[name]
        start = time.time()
        try:
            status, detail = CHECKS[name]()
            svc.update(status=status, detail=detail, error=None if status == HEALTHY else detail)
        except Exception as e:
            svc.update(status=UNHEALTHY if name in ESSENTIAL else DEGRADED, detail=str(e)[:200], error=str(e)[:200])
        svc["response_time_ms"] = round((time.time() - start) * 1000)
        svc["last_check"] = get_now_brasilia_iso()
        svc["consecutive_failures"] = 0 if svc["status"] == HEALTHY else svc["consecutive_failures"] + 1

    async def run_full_health_check(self, max_age: float = 0) -> Dict:
        if max_age and time.time() - self._last_run < max_age:
            return self.get_status_report()
        await asyncio.gather(*(asyncio.to_thread(self._run_one, n) for n in CHECKS))
        self._last_run = time.time()
        self.last_full_check = get_now_brasilia_iso()
        return self.get_status_report()

    def overall(self) -> str:
        statuses = {n: s["status"] for n, s in self.services.items()}
        if any(statuses[n] == UNHEALTHY for n in ESSENTIAL) or list(statuses.values()).count(UNHEALTHY) >= 2:
            return UNHEALTHY
        if all(v == HEALTHY for v in statuses.values()):
            return HEALTHY
        if all(v == UNKNOWN for v in statuses.values()):
            return UNKNOWN
        return DEGRADED

    def alerts(self) -> List[str]:
        return [f"{s['label']}: {s['detail']}" for s in self.services.values() if s["status"] == UNHEALTHY]

    def get_status_report(self) -> Dict:
        return {
            "timestamp": get_now_brasilia_iso(),
            "overall_status": self.overall(),
            "last_full_check": self.last_full_check,
            "services": self.services,
            "alerts": self.alerts(),
        }


_health_monitor = HealthMonitor()


async def run_health_check(max_age: float = 0) -> Dict:
    """Executa o diagnóstico completo (ou devolve o último se tiver menos de `max_age` s)."""
    return await _health_monitor.run_full_health_check(max_age)


def get_health_status() -> Dict:
    return _health_monitor.get_status_report()


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(_ROOT, ".env"))
    report = asyncio.run(run_health_check())
    print(f"Status geral: {report['overall_status'].upper()}")
    for s in report["services"].values():
        print(f"  [{s['status']:>9}] {s['label']}: {s['detail']}  ({s['response_time_ms']} ms)")
