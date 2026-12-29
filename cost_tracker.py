"""Gasto de IA: tokens e custo estimado por tarefa, com limite mensal opcional.

O custo usa os preços pagos do Google (model_config.json → "prices") e o modelo que de fato respondeu.
Quem está na camada gratuita não paga nada: ali o valor serve só de referência.
Ao atingir o limite, as chamadas ao Gemini param; o chat segue pela Groq (gratuita), se configurada.
"""
import contextvars
import logging
import threading
import time
from contextlib import contextmanager

import settings
from timezone_utils import get_now_brasilia
from tools.base import _load_model_config, db_connect

logger = logging.getLogger("jarvis.cost")
_task = contextvars.ContextVar("ai_task", default="outros")
_FALLBACK = {"in": 2.0, "out": 12.0}  # modelo sem preço cadastrado: estima por cima
_check = {"ts": 0.0, "blocked": False}


class BudgetExceeded(RuntimeError):
    """Limite do usuário, não do Google: o texto não pode parecer erro de cota (trocaria de chave à toa)."""


def _init():
    with db_connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS ai_usage (id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL, "
                     "task TEXT NOT NULL, model TEXT NOT NULL, tokens_in INTEGER NOT NULL, tokens_out INTEGER NOT NULL, "
                     "usd REAL NOT NULL)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_ai_usage_day ON ai_usage(day)")
        conn.execute("CREATE TABLE IF NOT EXISTS ai_budget_alerts (month TEXT, cap REAL, level INTEGER, "
                     "PRIMARY KEY (month, cap, level))")


_init()


@contextmanager
def task(name: str):
    """Atribui a esta tarefa as chamadas de IA feitas dentro do bloco."""
    token = _task.set(name)
    try:
        yield
    finally:
        _task.reset(token)


def _price(model: str, day: str) -> dict:
    prices = (_load_model_config() or {}).get("prices", {}).get("models", {})
    model = model.removeprefix("models/")
    if model.startswith(("groq/", "openai/")):
        return {"in": 0.0, "out": 0.0}
    match = max((p for p in prices if model.startswith(p)), key=len, default=None)
    if not match:
        logger.warning(f"Sem preço para {model} em model_config.json; estimando por cima.")
        return _FALLBACK
    price = prices[match]
    later = price.get("next") or {}
    return {**price, **later} if later and day >= later["from"] else price


def usd(model: str, tokens_in: int, tokens_out: int, audio_in: int = 0, audio_out: int = 0, day: str = "") -> float:
    p = _price(model, day or get_now_brasilia().strftime("%Y-%m-%d"))
    return ((tokens_in - audio_in) * p["in"] + audio_in * p.get("audio_in", p["in"])
            + (tokens_out - audio_out) * p["out"] + audio_out * p.get("audio_out", p["out"])) / 1e6


def record(model: str, tokens_in: int, tokens_out: int, audio_in: int = 0, audio_out: int = 0,
           name: str | None = None) -> None:
    """Grava o uso de uma chamada. Nunca lança erro."""
    try:
        now = get_now_brasilia()
        cost = usd(model, tokens_in, tokens_out, audio_in, audio_out)
        with db_connect() as conn:
            conn.execute("INSERT INTO ai_usage (day, task, model, tokens_in, tokens_out, usd) VALUES (?,?,?,?,?,?)",
                         (now.strftime("%Y-%m-%d"), name or _task.get(), model.removeprefix("models/"),
                          tokens_in, tokens_out, cost))
        _alert(now.strftime("%Y-%m"))
    except Exception as e:
        logger.warning(f"Uso de IA não registrado: {type(e).__name__}: {e}")


def month_total(month: str | None = None) -> float:
    month = month or get_now_brasilia().strftime("%Y-%m")
    with db_connect() as conn:
        return conn.execute("SELECT COALESCE(SUM(usd), 0) FROM ai_usage WHERE day LIKE ?", (month + "%",)).fetchone()[0]


def _alert(month: str) -> None:
    cap = float(settings.get("budget.limit_usd", 0) or 0)
    if cap <= 0:
        return
    total = month_total(month)
    level = 100 if total >= cap else 80 if total >= cap * 0.8 else 0
    if not level:
        return
    with db_connect() as conn:
        new = conn.execute("INSERT OR IGNORE INTO ai_budget_alerts VALUES (?,?,?)", (month, cap, level)).rowcount
    if new:
        from tools.base import tg_send
        end = ("O Gemini foi pausado até o mês virar ou você aumentar o limite."
               if level == 100 and settings.get("budget.block", True) else "")
        text = f"💸 Gasto estimado de IA no mês: US$ {total:.2f} de US$ {cap:.2f} ({level}%). {end}".strip()
        threading.Thread(target=tg_send, args=(text, False), daemon=True).start()


def blocked() -> bool:
    """True se o limite do mês foi atingido e o bloqueio está ligado (consulta o banco a cada 5 s)."""
    if time.time() - _check["ts"] > 5:
        try:
            cap = float(settings.get("budget.limit_usd", 0) or 0)
            _check["blocked"] = cap > 0 and settings.get("budget.block", True) and month_total() >= cap
        except Exception as e:
            logger.warning(f"Limite de gasto não verificado: {e}")
        _check["ts"] = time.time()
    return _check["blocked"]


def ensure_allowed() -> None:
    if blocked():
        raise BudgetExceeded("O limite mensal de gasto com IA foi atingido. Ajuste em Config → Gastos de IA.")


def _audio(details) -> int:
    return sum(d.token_count or 0 for d in details or [] if "AUDIO" in str(d.modality))


def meter(client):
    """Mede e limita um cliente do Gemini. Envolve o método interno porque, com ferramentas,
    generate_content faz várias chamadas pagas e só devolve o uso da última."""
    models = client.models
    generate, embed = models._generate_content, models.embed_content

    def _generate(*args, **kw):
        ensure_allowed()
        resp = generate(*args, **kw)
        u = getattr(resp, "usage_metadata", None)
        if u:
            record(resp.model_version or kw.get("model") or "?",
                   (u.prompt_token_count or 0) + (u.tool_use_prompt_token_count or 0),
                   (u.candidates_token_count or 0) + (u.thoughts_token_count or 0),
                   _audio(u.prompt_tokens_details))
        return resp

    def _embed(*args, **kw):
        ensure_allowed()
        resp = embed(*args, **kw)
        record(kw.get("model") or "?", len(str(kw.get("contents", ""))) // 4, 0, name="memória")  # a API não informa tokens
        return resp

    models._generate_content, models.embed_content = _generate, _embed
    return client


def report() -> dict:
    now = get_now_brasilia()
    month, today = now.strftime("%Y-%m"), now.strftime("%Y-%m-%d")

    def _group(col):
        with db_connect() as conn:
            rows = conn.execute(f"SELECT {col}, COUNT(*), SUM(tokens_in + tokens_out), SUM(usd) FROM ai_usage "
                                f"WHERE day LIKE ? GROUP BY {col} ORDER BY SUM(usd) DESC", (month + "%",)).fetchall()
        return [{"name": r[0], "calls": r[1], "tokens": r[2], "usd": round(r[3], 4)} for r in rows]

    with db_connect() as conn:
        day = conn.execute("SELECT COALESCE(SUM(usd), 0) FROM ai_usage WHERE day=?", (today,)).fetchone()[0]
    return {"month_usd": round(month_total(month), 4), "today_usd": round(day, 4),
            "limit_usd": float(settings.get("budget.limit_usd", 0) or 0), "blocked": blocked(),
            "by_task": _group("task"), "by_model": _group("model")}


def summary() -> str:
    r = report()
    cap = f" de US$ {r['limit_usd']:.2f}" if r["limit_usd"] else " (sem limite definido)"
    lines = [f"Gasto estimado de IA no mês: US$ {r['month_usd']:.2f}{cap}. Hoje: US$ {r['today_usd']:.2f}."]
    lines += [f"- {t['name']}: US$ {t['usd']:.3f} em {t['calls']} chamada(s)" for t in r["by_task"][:6]]
    lines.append("Valores pela tabela paga do Google; na camada gratuita não há cobrança.")
    return "\n".join(lines)
