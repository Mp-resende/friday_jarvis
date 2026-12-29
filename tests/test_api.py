"""Sobe a API de verdade numa porta livre e confere token, sinais, confirmação e QR do celular."""
import json
import threading
import urllib.error
import urllib.request

import pytest

import confirmations
import dashboard_server as api


@pytest.fixture(scope="module")
def url():
    srv = api.Server(("127.0.0.1", 0), api.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def call(url, path, body=None, token=True):
    req = urllib.request.Request(url + path, data=None if body is None else json.dumps(body).encode(),
                                 headers={"X-Jarvis-Token": api.API_TOKEN} if token else {})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def test_sem_token_e_bloqueado(url):
    for path in ("/api/config", "/api/signals"):
        with pytest.raises(urllib.error.HTTPError) as e:
            call(url, path, token=False)
        assert e.value.code == 403


def test_confirmacao_pelo_painel(url, monkeypatch):
    done = []
    monkeypatch.setitem(confirmations.EXECUTORS, "email", lambda p: done.append(1) or "enviado")
    confirmations.request("email", "resumo", {})
    item = call(url, "/api/signals")["confirmations"][-1]
    assert item["summary"] == "resumo"
    assert call(url, "/api/confirmations", {"id": item["id"], "approve": True})["message"] == "enviado"
    assert done == [1]


def test_wake_word_chega_na_interface(url):
    assert call(url, "/api/signals")["wake"] == 0
    call(url, "/api/voice/wake", {})
    assert call(url, "/api/signals")["wake"] > 0


def test_qr_nao_aparece_se_o_celular_nao_alcanca(url):
    r = call(url, "/api/connect-mobile")
    assert r["reachable"] is False and "qr_svg" not in r


def test_evento_do_claude_code_chega_pelo_hook(url):
    import os
    import subprocess
    import sys
    import claude_hook
    import claude_watch
    event = {"hook_event_name": "UserPromptSubmit", "session_id": "h1", "cwd": "C:/projetos/loja", "prompt": "segredo"}
    subprocess.run([sys.executable, claude_hook.__file__], input=json.dumps(event).encode(), timeout=30,
                   env={**os.environ, "PORT": url.rsplit(":", 1)[1]})
    assert ("loja", "working") in [(s["project"], s["state"]) for s in claude_watch.sessions()]


def test_atividade_e_piloto_exigem_token(url):
    data = call(url, "/api/activity-center")
    assert {"pilot", "actions", "costs", "claude"} <= set(data) and call(url, "/api/signals")["pilot"]["active"] is False
    for path, body in (("/api/activity-center", None), ("/api/pilot/start", {"goal": "x"}), ("/api/claude/event", {})):
        with pytest.raises(urllib.error.HTTPError) as e:
            call(url, path, body, token=False)
        assert e.value.code == 403


def test_projetos_pela_api(url, monkeypatch):
    from tools import projects
    monkeypatch.setattr(projects, "overview", lambda: {"projects": [{"id": "pomodoro"}], "alerts": []})
    monkeypatch.setattr(projects, "panel_action", lambda p, a: (a == "open", f"{p} {a}"))
    assert call(url, "/api/projects")["projects"] == [{"id": "pomodoro"}]
    assert call(url, "/api/projects", {"project": "pomodoro", "action": "open"})["message"] == "pomodoro open"
    with pytest.raises(urllib.error.HTTPError) as e:
        call(url, "/api/projects", {"project": "pomodoro", "action": "close"})
    assert "pomodoro close" in json.loads(e.value.read())["error"]
    with pytest.raises(urllib.error.HTTPError) as e:
        call(url, "/api/projects", {"project": "pomodoro", "action": "open"}, token=False)
    assert e.value.code == 403


def test_registro_do_projeto(url):
    assert isinstance(call(url, "/api/projects/log?id=pomodoro")["lines"], list)
    for path, token, code in (("/api/projects/log?id=../.env", True, 404), ("/api/projects/log?id=fifa_bot", False, 403)):
        with pytest.raises(urllib.error.HTTPError) as e:
            call(url, path, token=token)
        assert e.value.code == code
