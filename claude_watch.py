"""Acompanha as sessões do Claude Code neste PC e avisa quando uma termina ou precisa de você.

Os eventos chegam pelos hooks do Claude Code (claude_hook.py). Só passam o nome da pasta do projeto e o
estado: o texto das conversas não sai do Claude Code.
"""
import time

import announcer
import settings
from tools.base import db_connect

FORGET = 24 * 3600
_NEEDS_USER = {"permission_prompt", "elicitation_dialog", "elicitation_url_dialog", "agent_needs_input"}
_LABEL = {"working": "trabalhando", "waiting": "esperando você", "finished": "terminou", "error": "parou com erro",
          "background": "aguardando tarefa em segundo plano"}


def _init():
    with db_connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS claude_sessions (session_id TEXT PRIMARY KEY, project TEXT NOT NULL, "
                     "state TEXT NOT NULL, turn_start REAL, updated REAL NOT NULL)")


_init()


def event(p: dict) -> str | None:
    """Processa um evento. Retorna o aviso gerado, se houver."""
    session, name = str(p.get("session_id") or "")[:80], p.get("event")
    project = " ".join(str(p.get("project") or "projeto").split())[:60]
    if not session:
        return None
    now = time.time()
    with db_connect() as conn:
        conn.execute("DELETE FROM claude_sessions WHERE updated<?", (now - FORGET,))
        row = conn.execute("SELECT state, turn_start FROM claude_sessions WHERE session_id=?", (session,)).fetchone()
        if name == "SessionEnd":
            conn.execute("DELETE FROM claude_sessions WHERE session_id=?", (session,))
            return None
        before, start = row or (None, None)
        if name == "UserPromptSubmit":
            state, start = "working", now
        elif name == "Notification" and p.get("type") in _NEEDS_USER:
            state = "waiting"
        elif name == "Stop":
            state = "background" if p.get("background") else "finished"
        elif name == "StopFailure":
            state = "error"
        else:
            return None
        conn.execute("INSERT OR REPLACE INTO claude_sessions VALUES (?,?,?,?,?)", (session, project, state, start, now))
    # Respostas rápidas não merecem aviso: você ainda está na frente do PC
    long_enough = start is not None and now - start >= float(settings.get("claude.min_seconds", 60))
    text = None
    if state == "waiting" and before != "waiting":
        text = f"O Claude Code precisa de você no projeto {project}."
    elif state == "finished" and before != "finished" and long_enough:
        text = f"O Claude Code terminou no projeto {project}."
    elif state == "error":
        text = f"O Claude Code parou com erro no projeto {project}."
    if text and settings.get("claude.enabled", True):
        announcer.say(text)
        if settings.get("claude.telegram", False):
            from tools.base import tg_send
            tg_send("🤖 " + text, markdown=False)
        return text
    return None


def sessions() -> list[dict]:
    with db_connect() as conn:
        rows = conn.execute("SELECT project, state, updated FROM claude_sessions WHERE updated>? ORDER BY updated DESC",
                            (time.time() - FORGET,)).fetchall()
    return [{"project": r[0], "state": r[1], "label": _LABEL.get(r[1], r[1]),
             "minutes": int((time.time() - r[2]) // 60)} for r in rows]


def summary() -> str:
    items = sessions()
    if not items:
        return ("Nenhuma sessão do Claude Code registrada. Se os avisos ainda não foram ativados, rode "
                "'python claude_hook.py --install'.")
    return "\n".join(f"- {s['project']}: {s['label']} (há {s['minutes']} min)" for s in items)
