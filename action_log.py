"""Histórico do que o Jarvis fez, com opção de desfazer o que é reversível.

Registra ações com efeito (não consultas) da voz, do chat, do Telegram, do Piloto e das confirmações.
Dá para desfazer: edição de arquivo, memória, lembrete e perfil. Um arquivo só volta ao que era se
ninguém mexeu nele depois.
"""
import base64
import contextvars
import hashlib
import json
import logging
import os
import re
import time

from tools.base import db_connect, now_db
from validator import redact_secrets

logger = logging.getLogger("jarvis.actions")
KEEP_DAYS = 90
channel = contextvars.ContextVar("action_channel", default="")
default_channel = ""  # o agente de voz define "voz" ao iniciar

# Ferramentas que só consultam ou só conversam
_QUERY = re.compile(r"^(get|list|search|read|analyze|inspect|extract|summarize|query|show|find|diagnose|"
                    r"transfer_to|return_to|set_current_topic)")
# Estas se registram sozinhas (com desfazer) ou apenas pedem confirmação
_SELF_LOGGED = {"save_memory", "set_reminder", "set_user_profile", "modify_code_file", "add_function_to_file",
                "send_email", "start_pilot", "stop_pilot", "undo_last_action", "control_home_device"}
# O texto digitado ou copiado pode ser uma senha
_HIDE_ARGS = {"keyboard_control", "type_web_text", "clipboard_control"}


def _init():
    with db_connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS action_log (id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, "
                     "ts REAL NOT NULL, channel TEXT NOT NULL, tool TEXT NOT NULL, detail TEXT NOT NULL, "
                     "result TEXT NOT NULL, ok INTEGER NOT NULL, undo TEXT, undone_at TEXT)")


_init()


def _clip(text, size: int) -> str:
    text = redact_secrets(" ".join(str(text or "").split()))
    return text if len(text) <= size else text[:size - 1] + "…"


def record(tool: str, detail: str = "", result: str = "", ok: bool = True, undo: dict | None = None) -> int | None:
    """Registra uma ação. Nunca lança erro: o histórico não pode derrubar a ação em si."""
    try:
        with db_connect() as conn:
            conn.execute("DELETE FROM action_log WHERE ts<?", (time.time() - KEEP_DAYS * 86400,))
            return conn.execute(
                "INSERT INTO action_log (at, ts, channel, tool, detail, result, ok, undo) VALUES (?,?,?,?,?,?,?,?)",
                (now_db(), time.time(), channel.get() or default_channel, tool, _clip(detail, 400), _clip(result, 300),
                 int(ok), json.dumps(undo, ensure_ascii=False) if undo else None)).lastrowid
    except Exception as e:
        logger.warning(f"Ação não registrada: {type(e).__name__}: {e}")
        return None


def record_tool(name: str, args, result="", ok: bool = True) -> None:
    """Registra a execução de uma ferramenta do modelo, se ela tiver efeito."""
    if _QUERY.match(name) or name in _SELF_LOGGED:
        return
    if isinstance(args, str):
        try:
            args = json.loads(args or "{}")
        except ValueError:
            args = {}
    args = args or {}
    if name in _HIDE_ARGS:
        args = {k: v for k, v in args.items() if k == "action"}
    # "chave: valor" deixa o filtro de segredos reconhecer campos como senha
    record(name, ", ".join(f"{k}: {_clip(v, 120)}" for k, v in args.items() if v not in ("", None)), result, ok)


def recent(limit: int = 100) -> list[dict]:
    with db_connect() as conn:
        rows = conn.execute("SELECT id, at, channel, tool, detail, result, ok, undo IS NOT NULL, undone_at "
                            "FROM action_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [{"id": r[0], "at": r[1], "channel": r[2], "tool": r[3], "detail": r[4], "result": r[5], "ok": bool(r[6]),
             "can_undo": bool(r[7]) and not r[8], "undone": bool(r[8])} for r in rows]


def last_undoable() -> dict | None:
    return next((a for a in recent(200) if a["can_undo"]), None)


# ───────────────────────── desfazer ─────────────────────────
def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_undo(path: str, before: bytes) -> dict:
    """Dados para restaurar `path`, já gravado, ao conteúdo `before`."""
    with open(path, "rb") as f:
        return {"kind": "file", "path": path, "before": base64.b64encode(before).decode(), "after": _sha(f.read())}


def _undo_file(u: dict) -> str:
    from tools.ai_vision import _editable_path
    path, err = _editable_path(u["path"])  # as mesmas regras da edição valem para a volta
    if err:
        raise ValueError(err)
    with open(path, "rb") as f:
        if _sha(f.read()) != u["after"]:
            raise ValueError(f"{os.path.basename(path)} mudou depois dessa edição; desfazer apagaria essas mudanças.")
    tmp = path + ".desfazer"
    with open(tmp, "wb") as f:
        f.write(base64.b64decode(u["before"]))
    os.replace(tmp, path)
    return f"{os.path.basename(path)} voltou à versão anterior."


def _undo_memory(u: dict) -> str:
    from tools.base import delete_memory
    delete_memory(u["id"])
    return "Memória apagada."


def _undo_reminder(u: dict) -> str:
    with db_connect() as conn:
        if not conn.execute("DELETE FROM reminders WHERE id=? AND is_done=0", (u["id"],)).rowcount:
            raise ValueError("Esse lembrete já foi concluído ou excluído.")
    return "Lembrete cancelado."


def _undo_profile(u: dict) -> str:
    with db_connect() as conn:
        now = conn.execute("SELECT value FROM user_profile WHERE key=?", (u["key"],)).fetchone()
        if not now or now[0] != u["new"]:
            raise ValueError("Esse dado do perfil já mudou depois.")
        if u["old"] is None:
            conn.execute("DELETE FROM user_profile WHERE key=?", (u["key"],))
        else:
            conn.execute("UPDATE user_profile SET value=?, updated_at=? WHERE key=?", (u["old"], now_db(), u["key"]))
    return f"Perfil: '{u['key']}' voltou ao valor anterior."


_UNDO = {"file": _undo_file, "memory": _undo_memory, "reminder": _undo_reminder, "profile": _undo_profile}


def is_file_edit(action_id: int) -> bool:
    with db_connect() as conn:
        row = conn.execute("SELECT undo FROM action_log WHERE id=?", (action_id,)).fetchone()
    return bool(row and row[0] and json.loads(row[0])["kind"] == "file")


def undo(action_id: int) -> str:
    """Desfaz uma ação no máximo uma vez. Se não der, ela continua disponível."""
    with db_connect() as conn:
        won = conn.execute("UPDATE action_log SET undone_at=? WHERE id=? AND undo IS NOT NULL AND undone_at IS NULL",
                           (now_db(), action_id)).rowcount
        row = conn.execute("SELECT undo, detail FROM action_log WHERE id=?", (action_id,)).fetchone()
    if not won:
        return "Essa ação não pode ser desfeita ou já foi."
    try:
        data = json.loads(row[0])
        message = _UNDO[data["kind"]](data)
    except Exception as e:
        with db_connect() as conn:
            conn.execute("UPDATE action_log SET undone_at=NULL WHERE id=?", (action_id,))
        return f"Não desfiz: {e}"
    record("desfazer", row[1], message)
    return message
