"""Estado compartilhado: o que o painel grava não pode esconder nem apagar o que o agente gravou."""
import json
import os
import subprocess
import sys

import pytest

import agent_state

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(autouse=True)
def state_file(tmp_path, monkeypatch):
    path = str(tmp_path / "estado.json")
    monkeypatch.setattr(agent_state, "STATE_FILE", path)
    return path


def _run_other_process(path, code):
    return subprocess.Popen([sys.executable, "-c",
                             f"import sys; sys.path.insert(0, {ROOT!r}); import agent_state as a; "
                             f"a.STATE_FILE = {path!r}\n{code}"])


def test_evento_do_painel_nao_esconde_o_status_do_agente(state_file):
    agent_state.set_current_room("jarvis-desktop", "desktop", "Computador")
    agent_state.push_event("system", "Jarvis transferido")
    assert _run_other_process(state_file, "a.set_status('listening'); a.set_metrics({'tools': 53})").wait(30) == 0
    assert agent_state.get_state()["status"] == "listening"
    agent_state.push_event("system", "outro evento do painel")
    st = agent_state.get_state()
    assert st["status"] == "listening" and st["metrics"] == {"tools": 53}
    assert st["current_room"] == "jarvis-desktop" and len(st["transcript"]) == 2


def test_dois_processos_gravando_nao_perdem_eventos(state_file):
    procs = [_run_other_process(state_file, f"for i in range(20): a.push_event('p{n}', str(i))") for n in range(2)]
    assert [p.wait(50) for p in procs] == [0, 0]
    with open(state_file, encoding="utf-8") as f:
        assert len(json.load(f)["transcript"]) == 40


def test_arquivo_corrompido_vira_estado_padrao(state_file):
    with open(state_file, "w") as f:
        f.write("{")
    assert agent_state.get_state()["status"] == "offline"


@pytest.mark.parametrize("no_ar, gravado, esperado", [
    (True, "listening", "listening"), (True, "offline", "idle"), (False, "listening", "offline")])
def test_api_status(monkeypatch, no_ar, gravado, esperado):
    import dashboard_server
    import launcher
    monkeypatch.setattr(launcher, "is_running", lambda name: no_ar)
    agent_state.set_status(gravado)
    assert dashboard_server.get_agent_status({})["status"] == esperado
