"""
agent_state.py — Estado compartilhado entre agent.py e dashboard_server.py via arquivo JSON.

O arquivo _agent_state.json é a única fonte da verdade: os dois processos escrevem
nele (o agente, o status; o painel, as transferências de sala). Por isso nada fica
guardado em memória: cada alteração relê o disco, muda só os seus campos e regrava.
"""
import json
import logging
import os
import threading
import time
from contextlib import contextmanager
from datetime import datetime
try:
    from timezone_utils import get_now_brasilia
except ImportError:
    def get_now_brasilia():
        return datetime.now()
try:
    import msvcrt
except ImportError:  # fora do Windows
    msvcrt = None

logger = logging.getLogger("jarvis.agent_state")

_lock = threading.Lock()
STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_agent_state.json")
MAX_TRANSCRIPT = 60
_LOCK_WAIT = 0.5  # segundos; o agente chama isto no loop de áudio, então nunca espera muito

_DEFAULT: dict = {
    "status": "offline",
    "active_agent": "Jarvis",
    "transcript": [],
    "last_updated": None,
    "metrics": {},
    "current_room": None,
    "current_device": None,
    "device_name": None,
}


def _retry(fn):
    """No Windows, abrir ou substituir o arquivo falha por instantes se o outro processo o está usando."""
    for _ in range(20):
        try:
            return fn()
        except PermissionError:
            time.sleep(0.005)
    return fn()


@contextmanager
def _process_lock():
    """Trava entre processos. O sistema a solta sozinho se o dono morrer."""
    if msvcrt is None:
        yield
        return
    with open(STATE_FILE + ".lock", "a+b") as f:
        deadline = time.monotonic() + _LOCK_WAIT
        locked = False
        while not locked:
            try:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                locked = True
            except OSError:
                if time.monotonic() > deadline:
                    logger.warning("Trava do estado ocupada; gravando sem ela.")
                    break
                time.sleep(0.005)
        try:
            yield
        finally:
            if locked:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def _load() -> dict:
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def _read_file() -> dict:
    """Lê o estado do disco, com todos os campos presentes."""
    try:
        data = _retry(_load)
    except (OSError, ValueError):
        data = {}
    state = {**_DEFAULT, **(data if isinstance(data, dict) else {})}
    state["transcript"] = list(state["transcript"] or [])
    state["metrics"] = dict(state["metrics"] or {})
    state["active_agent"] = state["active_agent"] or "Jarvis"
    return state


def _write(state: dict) -> None:
    """Grava num temporário e substitui: quem lê nunca encontra o arquivo pela metade."""
    tmp = f"{STATE_FILE}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)
    _retry(lambda: os.replace(tmp, STATE_FILE))


def _update(change) -> None:
    """Aplica change(state) sobre o que está em disco. change devolve False para não gravar."""
    try:
        with _lock, _process_lock():
            state = _read_file()
            if change(state) is False:
                return
            state["last_updated"] = get_now_brasilia().isoformat()
            _write(state)
    except OSError as e:
        logger.warning("Falha ao gravar o estado do agente: %s", e)


def set_status(status: str) -> None:
    _update(lambda st: st.update(status=status))


def set_active_agent(agent_name: str) -> None:
    """Define o especialista ativo na orquestração multiagente."""
    _update(lambda st: st.update(active_agent=str(agent_name)))


def reset_status(status: str = "idle") -> None:
    """Marca o estado do worker preservando o resto do que está em disco.

    Chamado quando o agente (re)inicia: sem isso o painel continuava mostrando
    "Ouvindo" herdado da sessão anterior mesmo sem nenhuma sessão ativa.
    """
    set_status(status)


def set_current_room(room_name: str | None, device_id: str | None = None, device_name: str | None = None) -> None:
    """Registra a sala e dispositivo atualmente ocupados pelo agente (apenas uma sala por vez)."""
    def change(st):
        st["current_room"] = room_name
        st["current_device"] = device_id
        if device_name:
            st["device_name"] = device_name
        elif not room_name:
            st["device_name"] = None
    _update(change)


def get_current_room() -> dict:
    """Retorna os dados da sala e dispositivo atualmente ativos."""
    data = _read_file()
    return {
        "room": data["current_room"],
        "device": data["current_device"],
        "device_name": data["device_name"],
        "last_updated": data["last_updated"],
    }


def push_event(role: str, text: str) -> None:
    """Adiciona uma linha ao transcript. role deve ser 'user' ou 'agent'."""
    text = str(text).strip()
    if not text:
        return

    def change(st):
        lines = st["transcript"]
        if lines and lines[-1].get("role") == role and lines[-1].get("text") == text:
            return False
        lines.append({"role": role, "text": text, "ts": get_now_brasilia().strftime("%H:%M:%S")})
        del lines[:-MAX_TRANSCRIPT]
    _update(change)


def set_metrics(values: dict) -> None:
    """Métricas da sessão de voz (latência, tokens, nº de ferramentas) para a aba Saúde."""
    _update(lambda st: st["metrics"].update(values))


def get_state() -> dict:
    """Retorna o estado atual, sempre do disco."""
    return _read_file()
