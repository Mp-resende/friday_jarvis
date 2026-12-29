"""Confirmação real para ações sensíveis (e-mail, edição de código, Piloto, casa e projetos).

O modelo só PREPARA a ação. Ela fica em `pending_actions` e só executa quando o usuário toca em
Confirmar no painel ou no Telegram — nenhuma ferramenta do modelo consegue aprovar.
"""
import json
import logging
import os
import re
import time

import requests

from tools.base import db_connect

logger = logging.getLogger("jarvis.confirm")
TTL = 600  # segundos


def _init():
    with db_connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS pending_actions (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                     "kind TEXT NOT NULL, summary TEXT NOT NULL, payload TEXT NOT NULL, "
                     "status TEXT NOT NULL DEFAULT 'pending', created REAL NOT NULL)")


_init()


def _run_email(p: dict) -> str:
    from tools.communication import _send_email_sync
    return _send_email_sync(p["to"], p["subject"], p["message"], p.get("cc"))


def _run_code(p: dict) -> str:
    from tools.ai_vision import apply_code_change
    return apply_code_change(p)


def _run_undo(p: dict) -> str:
    import action_log
    return action_log.undo(p["id"])


def _run_pilot(p: dict) -> str:
    import pilot
    return pilot.launch(p["goal"])


def _run_home(p: dict) -> str:
    from tools.home import execute
    return execute(p)


def _run_project(p: dict) -> str:
    from tools.projects import run_confirmed
    return run_confirmed(p)


# pilot_step só libera: quem executa é o Piloto, que está esperando a decisão
EXECUTORS = {"email": _run_email, "code": _run_code, "undo": _run_undo, "pilot": _run_pilot, "home": _run_home,
             "project": _run_project,
             "pilot_step": lambda p: "Passo liberado."}


def create(kind: str, summary: str, payload: dict) -> int:
    """Registra a ação e avisa o usuário. Retorna o número do pedido."""
    with db_connect() as conn:
        action_id = conn.execute("INSERT INTO pending_actions (kind, summary, payload, created) VALUES (?, ?, ?, ?)",
                                 (kind, summary, json.dumps(payload, ensure_ascii=False), time.time())).lastrowid
    _notify_telegram(action_id, summary)
    return action_id


def request(kind: str, summary: str, payload: dict) -> str:
    """Como create, mas retorna o texto que o modelo deve repassar."""
    create(kind, summary, payload)
    return ("AINDA NÃO EXECUTADO. Pedido registrado: peça ao usuário para tocar em Confirmar no painel ou no "
            f"Telegram (vale por {TTL // 60} minutos). Não diga que já foi feito.")


def _notify_telegram(action_id: int, summary: str):
    token, chat_id = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        return
    try:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=8, json={
            "chat_id": chat_id, "text": f"🔐 Confirmar ação?\n\n{summary[:3500]}",
            "reply_markup": {"inline_keyboard": [[
                {"text": "✅ Confirmar", "callback_data": f"ok:{action_id}"},
                {"text": "❌ Cancelar", "callback_data": f"no:{action_id}"}]]}})
    except requests.RequestException as e:
        logger.warning(f"Aviso no Telegram falhou ({type(e).__name__}); confirme pelo painel.")


def pending() -> list:
    with db_connect() as conn:
        rows = conn.execute("SELECT id, kind, summary FROM pending_actions WHERE status='pending' AND created>? ORDER BY id",
                            (time.time() - TTL,)).fetchall()
    return [{"id": r[0], "kind": r[1], "summary": r[2]} for r in rows]


_CONFIRM_APPS = {"electron.exe", "jarvis.exe", "j.a.r.v.i.s.exe", "telegram.exe"}
_CONFIRM_TITLES = re.compile(r"J\.A\.R\.V\.I\.S|telegram", re.I)
OWN_WINDOW = "Não posso clicar nem digitar no painel do Jarvis ou no Telegram: é ali que o usuário confirma ações."


def on_confirm_window(x: int | None = None, y: int | None = None) -> bool:
    """True se o ponto (ou, sem ponto, a janela em foco) é onde o usuário confirma. O modelo não pode agir ali."""
    import pilot
    desk = pilot.Desktop()
    title, app = desk.window_at(x, y) if x is not None and y is not None else desk._identify(desk.foreground())
    return app.lower() in _CONFIRM_APPS or bool(_CONFIRM_TITLES.search(title))


def decision(action_id: int) -> str:
    with db_connect() as conn:
        return conn.execute("SELECT status FROM pending_actions WHERE id=?", (action_id,)).fetchone()[0]


def resolve(action_id: int, approve: bool) -> str:
    """Decisão do usuário. O UPDATE condicional garante que a ação roda no máximo uma vez."""
    if approve:
        import pilot
        if pilot.is_acting():  # com o Piloto clicando, um "Confirmar" pode não ter vindo do usuário
            return "O Piloto está usando o mouse agora. Pare o Piloto ou espere ele terminar para confirmar."
    with db_connect() as conn:
        won = conn.execute("UPDATE pending_actions SET status=? WHERE id=? AND status='pending' AND created>?",
                           ("approved" if approve else "rejected", action_id, time.time() - TTL)).rowcount
        row = conn.execute("SELECT kind, payload FROM pending_actions WHERE id=?", (action_id,)).fetchone()
    if not won:
        return "Este pedido já foi resolvido ou expirou."
    if not approve:
        return "Ação cancelada."
    try:
        result = EXECUTORS[row[0]](json.loads(row[1]))
        if row[0] == "email":  # os demais se registram sozinhos
            import action_log
            p = json.loads(row[1])
            action_log.record("e-mail", f"Para {p.get('to')}: {p.get('subject')}", result)
        return result
    except Exception as e:
        logger.exception("Falha ao executar ação confirmada")
        return f"Falha ao executar: {e}"
