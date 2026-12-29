"""Abrir programas, encerrar processos e ações que exigem confirmação."""
import asyncio
import os
import subprocess
import sys
import time

import pytest

import confirmations
import launcher
import tools as T
from tools import system


def call(tool, *args, **kw):
    return asyncio.run(tool(None, *args, **kw))


@pytest.mark.parametrize("name", ["x&calc", "a|b", "calc > x", r"\\host\share\x.exe", r"C:\x.exe", "a%PATH%", "", "../x"])
def test_nome_de_app_com_comando_e_recusado(monkeypatch, name):
    opened = []
    monkeypatch.setattr(os, "startfile", lambda *a, **k: opened.append(a), raising=False)
    system.launch_app_by_name(name)
    assert opened == []


def test_app_conhecido_abre(monkeypatch):
    opened = []
    monkeypatch.setattr(os, "startfile", lambda *a, **k: opened.append(a[0]), raising=False)
    system.launch_app_by_name("spotify")
    assert opened == ["spotify:"]


def test_processo_do_sistema_protegido():
    assert "protected" in system.close_process("explorer", force=True)


def test_outro_projeto_com_mesmo_nome_nao_e_nosso(tmp_path):
    (tmp_path / "agent.py").write_text("import time; time.sleep(30)")
    p = subprocess.Popen([sys.executable, "agent.py"], cwd=tmp_path)
    try:
        time.sleep(0.5)
        assert p.pid not in launcher.find_pids("agent.py")
    finally:
        p.kill()


def test_nosso_script_e_encontrado(tmp_path, monkeypatch):
    (tmp_path / "agent.py").write_text("import time; time.sleep(30)")
    monkeypatch.setattr(launcher, "ROOT", str(tmp_path))
    p = subprocess.Popen([sys.executable, "agent.py", "start"], cwd=tmp_path)
    try:
        time.sleep(0.5)
        assert p.pid in launcher.find_pids("agent.py")
    finally:
        p.kill()


def test_email_so_sai_apos_confirmar_e_uma_vez(monkeypatch):
    sent = []
    monkeypatch.setitem(confirmations.EXECUTORS, "email", lambda p: sent.append(p["to"]) or "ok")
    assert "AINDA NÃO" in call(T.send_email, "a@b.com", "oi", "texto")
    assert sent == []
    action = confirmations.pending()[-1]["id"]
    assert confirmations.resolve(action, True) == "ok"
    assert "já foi resolvido" in confirmations.resolve(action, True)
    assert sent == ["a@b.com"]


def test_cancelar_e_expirar(monkeypatch):
    sent = []
    monkeypatch.setitem(confirmations.EXECUTORS, "email", lambda p: sent.append(1) or "ok")
    call(T.send_email, "a@b.com", "oi", "x")
    confirmations.resolve(confirmations.pending()[-1]["id"], False)
    call(T.send_email, "a@b.com", "oi", "y")
    action = confirmations.pending()[-1]["id"]
    monkeypatch.setattr(confirmations, "TTL", -1)
    confirmations.resolve(action, True)
    assert sent == []


def test_edicao_de_codigo_espera_confirmacao(tmp_path, monkeypatch):
    from tools import ai_vision, base
    f = tmp_path / "x.py"
    f.write_text("a = 1\n")
    monkeypatch.setattr(base, "PROJECT_ROOT", str(tmp_path))
    call(ai_vision.modify_code_file, "x.py", "a = 1", "a = 2")
    assert f.read_text() == "a = 1\n"
    confirmations.resolve(confirmations.pending()[-1]["id"], True)
    assert f.read_text() == "a = 2\n" and (tmp_path / "x.py.bak").exists()


def test_env_nao_pode_ser_lido(tmp_path, monkeypatch):
    from tools import ai_vision, base
    (tmp_path / ".env").write_text("SEGREDO=123")
    monkeypatch.setattr(base, "PROJECT_ROOT", str(tmp_path))
    assert "123" not in call(ai_vision.read_code_file, ".env")


@pytest.mark.parametrize("title,app,allowed", [("J.A.R.V.I.S", "electron.exe", False), ("Telegram Web - Chrome", "chrome.exe", False),
                                               ("Calculadora", "ApplicationFrameHost.exe", True)])
def test_modelo_nao_clica_nem_digita_onde_o_usuario_confirma(monkeypatch, title, app, allowed):
    import pilot
    import pyautogui
    done = []
    monkeypatch.setattr(pilot.Desktop, "window_at", lambda self, x, y: (title, app))
    monkeypatch.setattr(pilot.Desktop, "_identify", lambda self, hwnd: (title, app))
    for name in ("click", "doubleClick", "press", "write", "hotkey"):
        monkeypatch.setattr(pyautogui, name, lambda *a, **k: done.append(a))
    call(T.mouse_control, "click", 10, 10)
    call(T.mouse_control, "double_click")
    call(T.keyboard_control, "press", key="enter")
    assert len(done) == (3 if allowed else 0)


def test_click_ui_element_nao_confirma_pelo_usuario(monkeypatch):
    import contextlib
    from types import SimpleNamespace as NS
    import pyautogui
    import uiautomation as auto
    from tools import ai_vision
    done = []
    rect = NS(left=0, top=0, right=20, bottom=20, width=lambda: 20, height=lambda: 20)
    button = NS(Name="Confirmar", ControlTypeName="ButtonControl", BoundingRectangle=rect, GetChildren=lambda: [])
    monkeypatch.setattr(auto, "UIAutomationInitializerInThread", contextlib.nullcontext)
    monkeypatch.setattr(ai_vision, "_find_uia_window", lambda *a: button)
    monkeypatch.setattr(pyautogui, "click", lambda *a: done.append(a))
    monkeypatch.setattr(confirmations, "on_confirm_window", lambda *a: True)
    assert ai_vision._click_ui_sync("Confirmar", "", "") == confirmations.OWN_WINDOW and done == []
