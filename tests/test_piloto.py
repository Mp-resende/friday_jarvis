"""Piloto com tela e modelo de mentira: nada aqui mexe no mouse de verdade."""
import threading
import time

import pytest

import confirmations
import pilot
from tools import base
from tools.assistant import request_pilot


class Desk:
    def __init__(self, app="chrome.exe", title="Loja", elements=()):
        self.app, self.title, self.elements = app, title, list(elements)
        self.done, self.pos, self.hwnd, self.password, self.at = [], (500, 500), 7, False, None

    def look(self):
        return pilot.Scene(self.hwnd, self.title, self.app, (0, 0, 1000, 1000), list(self.elements), None, ["Loja"])

    def foreground(self): return self.hwnd
    def window_at(self, x, y): return self.at or (self.title, self.app)
    def name_at(self, x, y): return ""
    def focus_is_password(self): return self.password
    def mouse(self): return self.pos
    def focus(self, hwnd): return True
    def switch_window(self, title): self.done.append(("switch", title)); return True
    def open_app(self, name): self.done.append(("open", name)); return "abrindo"
    def click(self, x, y, kind="click"): self.done.append((kind, x, y)); self.pos = (x, y)
    def type(self, text): self.done.append(("type", text))
    def key(self, combo): self.done.append(("key", combo))
    def scroll(self, scene, d): self.done.append(("scroll", d))


def el(name, kind="Button", password=False):
    return pilot.Element(name, kind, (100, 100, 200, 140), password)


@pytest.fixture(autouse=True)
def rapido(monkeypatch):
    with base.db_connect() as conn:
        conn.execute("DELETE FROM pilot_runs")
        conn.execute("DELETE FROM pending_actions")
    real = time.sleep
    monkeypatch.setattr(pilot.time, "sleep", lambda s: real(min(s, 0.01)))
    monkeypatch.setattr(base, "tg_send", lambda *a, **k: (True, "ok"))
    yield
    with base.db_connect() as conn:
        conn.execute("DELETE FROM pilot_runs")  # um Piloto "em uso" bloquearia as confirmações dos outros testes


def rodar(monkeypatch, desk, steps, answer=None):
    """Executa o Piloto com os passos dados; `answer` responde às confirmações."""
    steps = iter(steps)
    seen = []
    monkeypatch.setattr(pilot, "_ask_model", lambda goal, scene, history: (seen.append(list(history)), next(steps))[1])
    monkeypatch.setattr(pilot.threading, "Thread", lambda **kw: type("T", (), {"start": lambda self: None})())
    pilot.launch("teste")
    run_id = pilot.status()["id"]
    asked, stop = [], threading.Event()

    def user():
        while not stop.is_set():
            for c in confirmations.pending():
                if pilot.status()["status"] == "waiting":
                    asked.append(c["summary"])
                    confirmations.resolve(c["id"], answer)
            stop.wait(0.01)
    t = REAL_THREAD(target=user)
    t.start()
    try:
        pilot._run(run_id, "teste", desk, countdown=0)
    finally:
        stop.set()
        t.join()
    return pilot.status(), asked, seen


REAL_THREAD = threading.Thread
DONE = {"action": "done", "result": "pronto"}


def test_cumpre_o_objetivo(monkeypatch):
    desk = Desk(elements=[el("Pesquisar", "Edit")])
    s, asked, _ = rodar(monkeypatch, desk, [{"action": "type", "element": 1, "text": "café"}, {"action": "key", "key": "enter"}, DONE])
    assert desk.done == [("click", 150, 120), ("type", "café"), ("key", "enter")]
    assert s["status"] == "done" and s["last"] == "pronto" and asked == []


@pytest.mark.parametrize("name", ["Enviar", "Comprar agora", "Excluir conversa", "Send", "Pay now", "Confirmar pedido", "Instalar"])
def test_passo_sensivel_so_com_permissao(monkeypatch, name):
    step = {"action": "click", "element": 1, "target": "botão inofensivo", "risk": False}  # o modelo diz que é seguro
    desk = Desk(elements=[el(name)])
    s, asked, _ = rodar(monkeypatch, desk, [step, DONE], answer=False)
    assert desk.done == [] and s["status"] == "stopped" and name in asked[0]
    desk = Desk(elements=[el(name)])
    s, asked, _ = rodar(monkeypatch, desk, [step, DONE], answer=True)
    assert desk.done == [("click", 150, 120)] and s["status"] == "done"


def test_permissao_nao_vale_se_a_tela_mudar(monkeypatch):
    desk = Desk(elements=[el("Enviar")])
    desk.focus = lambda hwnd: setattr(desk, "title", "Outra página") or True
    _, _, seen = rodar(monkeypatch, desk, [{"action": "click", "element": 1}, DONE], answer=True)
    assert desk.done == [] and "a tela mudou" in seen[-1][-1]


@pytest.mark.parametrize("app,title", [("electron.exe", "J.A.R.V.I.S"), ("chrome.exe", "J.A.R.V.I.S - Google Chrome"),
                                       ("Telegram.exe", "Bot"), ("chrome.exe", "Telegram Web"), ("cmd.exe", "x"),
                                       ("Code.exe", "x"), ("claude.exe", "x"), ("KeePassXC.exe", "x"), ("", "sem identificação")])
def test_janelas_proibidas(monkeypatch, app, title):
    desk = Desk(app, title, [el("OK")])
    rodar(monkeypatch, desk, [{"action": "click", "element": 1}, {"action": "key", "key": "tab"}, DONE])
    assert desk.done == []


def test_janela_proibida_por_cima_nao_recebe_o_clique(monkeypatch):
    desk = Desk(elements=[el("OK")])
    desk.at = ("J.A.R.V.I.S", "electron.exe")
    rodar(monkeypatch, desk, [{"action": "click", "element": 1}, DONE])
    assert desk.done == []


@pytest.mark.parametrize("step", [
    {"action": "open_app", "text": "cmd"}, {"action": "open_app", "text": "Windows PowerShell"},
    {"action": "key", "key": "win+r"}, {"action": "key", "key": "alt+f4"}, {"action": "click", "element": 9},
    {"action": "click", "x": 5000, "y": 1}, {"action": "apagar_tudo"}])
def test_acoes_recusadas(monkeypatch, step):
    desk = Desk(elements=[el("OK")])
    s, _, seen = rodar(monkeypatch, desk, [step, DONE])
    assert desk.done == [] and "NÃO FEITO" in seen[-1][-1] and s["status"] == "done"


def test_nunca_digita_senha(monkeypatch):
    desk = Desk(elements=[el("Senha", "Edit", password=True), el("Campo", "Edit")])
    desk.password = True  # o segundo campo só se revela senha depois de receber o foco
    rodar(monkeypatch, desk, [{"action": "type", "element": 1, "text": "a"}, {"action": "type", "element": 2, "text": "b"}, DONE])
    assert not any(a[0] == "type" for a in desk.done)


def test_nao_digita_no_explorer(monkeypatch):
    desk = Desk("explorer.exe", "Documentos", [el("Endereço", "Edit")])
    rodar(monkeypatch, desk, [{"action": "type", "element": 1, "text": "powershell -c x"}, DONE])
    assert desk.done == []


def test_enter_em_conversa_pede_permissao(monkeypatch):
    desk = Desk(title="WhatsApp")
    s, asked, _ = rodar(monkeypatch, desk, [{"action": "key", "key": "enter"}, DONE], answer=False)
    assert asked and desk.done == []


def test_usuario_assume_o_mouse(monkeypatch):
    desk = Desk(elements=[el("OK")])
    positions = iter([(500, 500), (500, 500)])
    desk.mouse = lambda: next(positions, (900, 900))
    s, _, _ = rodar(monkeypatch, desk, [{"action": "click", "element": 1}, DONE])
    assert desk.done == [] and "mexeu no mouse" in s["last"]


def test_parar_e_repeticao(monkeypatch):
    desk = Desk(elements=[el("OK")])

    def steps():
        yield {"action": "click", "element": 1}
        pilot.stop()
        yield {"action": "click", "element": 1}
    s, _, _ = rodar(monkeypatch, desk, steps())
    assert len(desk.done) == 1 and "seu pedido" in s["last"]
    desk = Desk(elements=[el("OK")])
    s, _, _ = rodar(monkeypatch, desk, [{"action": "click", "element": 1}] * 10)
    assert "repetindo" in s["last"] and len(desk.done) == 3


def test_so_comeca_apos_confirmar_e_um_por_vez(monkeypatch):
    started = []
    monkeypatch.setattr(pilot, "_run", lambda *a: started.append(a[1]))
    assert "AINDA NÃO" in request_pilot("abrir a calculadora") and started == []
    confirmations.resolve(confirmations.pending()[-1]["id"], True)
    time.sleep(0.1)
    assert started == ["abrir a calculadora"]
    assert "já está em uso" in pilot.launch("outro")


def test_nada_e_aprovado_enquanto_o_piloto_clica(monkeypatch):
    sent = []
    monkeypatch.setitem(confirmations.EXECUTORS, "email", lambda p: sent.append(1) or "ok")
    monkeypatch.setattr(pilot, "_run", lambda *a: None)
    action = confirmations.create("email", "x", {"to": "a", "subject": "b"})
    pilot.launch("clicar")
    assert "usando o mouse" in confirmations.resolve(action, True) and sent == []
    with base.db_connect() as conn:
        conn.execute("UPDATE pilot_runs SET status='done'")
    assert confirmations.resolve(action, True) == "ok"


def test_processo_morto_nao_trava_o_piloto(monkeypatch):
    monkeypatch.setattr(pilot, "_run", lambda *a: None)
    pilot.launch("a")
    with base.db_connect() as conn:
        conn.execute("UPDATE pilot_runs SET pid=99999999")
    assert not pilot.status()["active"] and "iniciado" in pilot.launch("b")
