"""Avisos falados (Claude Code e Piloto).

Com a voz conectada, quem fala é o próprio Jarvis (agent.py pega o aviso). Sem voz, a API usa a voz
do Windows, que é local. Cada aviso é falado uma única vez.
"""
import logging
import time

import settings
from tools.base import db_connect

logger = logging.getLogger("jarvis.announcer")
EXPIRES = 120       # aviso velho não é mais falado
AGENT_HEAD_START = 6  # segundos de preferência para a sessão de voz ativa


def _init():
    with db_connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS announcements (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                     "text TEXT NOT NULL, ts REAL NOT NULL, spoken INTEGER NOT NULL DEFAULT 0)")


_init()


def say(text: str) -> None:
    if not settings.get("voice.announcements", True):
        return
    with db_connect() as conn:
        conn.execute("DELETE FROM announcements WHERE ts<?", (time.time() - 86400,))
        conn.execute("INSERT INTO announcements (text, ts) VALUES (?, ?)", (text, time.time()))


def claim(min_age: float = 0) -> str | None:
    """Pega o próximo aviso ainda não falado. O UPDATE condicional impede dois processos de falarem o mesmo."""
    now = time.time()
    with db_connect() as conn:
        for row_id, text in conn.execute("SELECT id, text FROM announcements WHERE spoken=0 AND ts>? AND ts<=? ORDER BY id",
                                         (now - EXPIRES, now - min_age)).fetchall():
            if conn.execute("UPDATE announcements SET spoken=1 WHERE id=? AND spoken=0", (row_id,)).rowcount:
                return text
    return None


def _voice_is_live() -> bool:
    import agent_state
    state = agent_state._read_file()  # o arquivo é escrito pelo processo do agente de voz
    return bool(state.get("current_room")) and state.get("status") not in ("offline", "idle", None)


def _windows_voice():
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    voice = win32com.client.Dispatch("SAPI.SpVoice")
    ptbr = voice.GetVoices("Language=416")
    if ptbr.Count:
        voice.Voice = ptbr.Item(0)
    return voice


def loop() -> None:
    """Thread da API: fala o que a sessão de voz não falou."""
    voice = None
    while True:
        time.sleep(2)
        try:
            text = claim(AGENT_HEAD_START if _voice_is_live() else 0)
            if text:
                voice = voice or _windows_voice()
                voice.Speak(text)
        except Exception as e:
            logger.warning(f"Aviso não falado: {type(e).__name__}: {e}")
            voice = None
