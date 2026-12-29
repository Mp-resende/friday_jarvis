"""Projetos pelo chat e Telegram: o que gasta ou perde trabalho só roda depois do Confirmar. Sinais vêm da última varredura."""
import asyncio
import json
from types import SimpleNamespace

import pytest

import chat_executor as chat
import confirmations
import telegram_agent as tg
from timezone_utils import get_now_brasilia
from tools import fifa_adapter, integrations, process_supervisor, project_info, projects, quant_adapter


@pytest.fixture
def ran(monkeypatch):
    calls = []
    monkeypatch.setattr(projects, "execute", lambda project, action, p: calls.append((project, action, p)) or "feito")
    return calls


def test_acao_comum_roda_direto(ran):
    assert chat.control_project("Pomodoro", "start", '{"tarefa": "Jarvis"}') == "feito"
    assert ran == [("pomodoro", "start", {"tarefa": "Jarvis"})]


def test_compra_no_fifa_espera_o_usuario(ran):
    out = projects.control("fifa_bot", "galeria_comprar", '{"set_id": 90, "alvo": "s", "teto": 18000, "confirmado": true}')
    assert "AINDA NÃO EXECUTADO" in out and not ran
    p = confirmations.pending()[-1]
    assert "18.000 moedas" in p["summary"]
    assert confirmations.resolve(p["id"], True) == "feito"
    assert ran == [("fifa_bot", "galeria_comprar", {"set_id": 90, "alvo": "S", "teto": 18000, "confirmado": True})]


def test_compra_sem_teto_e_recusada(ran):
    before = len(confirmations.pending())
    assert "teto" in projects.control("fifa_bot", "galeria_comprar", '{"set_id": 90}')
    assert not ran and len(confirmations.pending()) == before


@pytest.mark.parametrize("project, action, extra", [("cadcraft", "stop", ""), ("solidcraft", "STOP ", ""),
                                                    ("cadcraft", "start", '{"restart": true}')])
def test_fechar_cad_pede_confirmacao(ran, project, action, extra):
    assert "AINDA NÃO EXECUTADO" in projects.control(project, action, extra)
    assert not ran


def test_acao_fora_da_lista_e_json_invalido_nao_rodam(ran):
    assert "não disponível" in projects.control("fifa_bot", "piloto_ciclo")
    assert "inválido" in projects.control("pomodoro", "start", "{tarefa")
    assert "inválido" in projects.control("pomodoro", "start", "[1]")
    assert not ran


def test_confirmado_chega_ao_adaptador(monkeypatch):
    sent = []

    async def send(command, timeout=3.0):
        sent.append(command)
        return {"status": "ok"}
    monkeypatch.setattr(fifa_adapter, "is_port_open", lambda *a: True)
    monkeypatch.setattr(fifa_adapter, "send_fifa_socket_command", send)
    projects.run_confirmed({"project": "fifa_bot", "action": "galeria_comprar",
                            "params": {"set_id": 7, "alvo": "A", "teto": 5000}})
    assert sent[0]["teto"] == 5000 and sent[0]["confirmado"] is True


def test_consulta_nao_conta_como_acao():
    assert not chat._has_effect("control_project", {"project": "bot_clubs", "action": "status"})
    assert chat._has_effect("control_project", {"project": "bot_clubs", "action": "stop"})


def test_descricao_cabe_no_limite_da_groq():
    import inspect
    assert len(inspect.getdoc(chat.control_project)) <= 1024


def test_botoes_do_telegram(monkeypatch):
    report = {"bot_clubs": {"name": "Clubs", "running": True}, "cadcraft": {"name": "CAD", "running": True},
              "pomodoro": {"name": "Pomodoro", "running": False}}
    monkeypatch.setattr(process_supervisor, "get_all_projects_status", lambda: report)
    monkeypatch.setattr(projects, "get_all_projects_status", lambda: report)
    text, markup = tg._projects_view()
    assert "🟢 Clubs" in text and "⚪ Pomodoro" in text
    assert [r[0].callback_data for r in markup.inline_keyboard] == ["proj:stop:bot_clubs", "proj:start:pomodoro"]


def test_botao_de_outra_pessoa_nao_roda(monkeypatch):
    monkeypatch.setattr(tg, "CHAT_ID", "1")
    monkeypatch.setattr(process_supervisor, "start_project", lambda k: pytest.fail("não podia rodar"))

    async def answer(*a):
        pass
    update = SimpleNamespace(effective_user=SimpleNamespace(id=2),
                             callback_query=SimpleNamespace(answer=answer, data="proj:start:pomodoro"))
    asyncio.run(tg.on_project_button(update, None))


def scan(folder, day, tickers):
    (folder / "sinais").mkdir(exist_ok=True)
    (folder / "sinais" / f"sinais_{day}.json").write_text(
        json.dumps({"data_geracao": day, "sinais": [{"ticker": t} for t in tickers]}), encoding="utf-8")


def briefing(monkeypatch):
    monkeypatch.setattr(integrations, "fetch_weather", lambda c: "sol")
    monkeypatch.setattr(integrations, "_ddg_search", lambda *a: "nada")
    return asyncio.run(integrations.get_morning_briefing(None, "Goiânia"))


def test_relatorio_usa_a_varredura_mais_recente(monkeypatch, tmp_path):
    monkeypatch.setattr(quant_adapter, "QUANT_DIR", tmp_path)
    assert quant_adapter.latest_signals() == (None, {})
    scan(tmp_path, "2026-08-22", ["VALE3"])
    assert "sem varredura recente (a última foi em 22/08/2026)" in briefing(monkeypatch)
    scan(tmp_path, get_now_brasilia().strftime("%Y-%m-%d"), ["PETR4"])
    text = briefing(monkeypatch)
    assert "PETR4" in text and "VALE3" not in text


def test_aviso_so_para_varredura_nova(monkeypatch, tmp_path):
    monkeypatch.setattr(quant_adapter, "QUANT_DIR", tmp_path)
    monkeypatch.setattr(tg.settings, "get", lambda *a: True)
    scan(tmp_path, "2026-08-21", ["VALE3"])
    sent, rounds = [], []

    async def send(bot, text):
        sent.append(text)

    async def sleep(_):
        rounds.append(1)
        if len(rounds) == 1:
            scan(tmp_path, "2026-08-22", ["PETR4"])
        if len(rounds) == 3:
            raise asyncio.CancelledError
    monkeypatch.setattr(tg, "safe_send", send)
    monkeypatch.setattr(tg.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(tg.trading_signals_loop(SimpleNamespace(bot=None)))
    assert len(sent) == 1 and "PETR4" in sent[0]


# ───────────────────────── aba Projetos ─────────────────────────
@pytest.fixture
def panel(monkeypatch):
    """Dois projetos de mentira; `on` guarda quais estão abertos."""
    on = {"pomodoro"}
    names = ("pomodoro", "cadcraft")
    monkeypatch.setattr(projects, "load_manifest", lambda: {k: {"name": k, "description": "d"} for k in names})
    monkeypatch.setattr(projects, "get_all_projects_status", lambda: {k: {"name": k, "running": k in on} for k in names})
    monkeypatch.setattr(project_info, "FACTS", {})
    monkeypatch.setattr(project_info, "code_status", lambda m: {})
    monkeypatch.setattr(project_info, "started_at", lambda m, on: {})
    monkeypatch.setattr(projects, "_starts", {})
    monkeypatch.setattr(projects, "start_project", lambda k: (True, "abrindo"))
    monkeypatch.setattr(projects, "stop_project", lambda k: (on.discard(k), (True, "fechado"))[1])
    return on


def state(key):
    return next(p["state"] for p in projects.overview()["projects"] if p["id"] == key)


def test_estado_do_projeto_que_nao_abre(panel, monkeypatch):
    assert state("pomodoro") == "running" and state("cadcraft") == "stopped"
    projects.panel_action("cadcraft", "open")
    assert state("cadcraft") == "starting"
    now = projects.time.time()
    monkeypatch.setattr(projects.time, "time", lambda: now + 61)
    assert state("cadcraft") == "failed" and projects.overview()["projects"][0]["id"] == "cadcraft"
    panel.add("cadcraft")
    assert state("cadcraft") == "running"
    panel.discard("cadcraft")
    assert state("cadcraft") == "stopped"


def test_atalhos_so_com_o_projeto_aberto(panel, ran):
    assert [a["id"] for p in projects.overview()["projects"] if p["id"] == "pomodoro" for a in p["actions"]] == ["start", "pause"]
    assert projects.panel_action("pomodoro", "pause") == (True, "feito")
    projects.panel_action("pomodoro", "close")
    assert not any(p["actions"] for p in projects.overview()["projects"])


@pytest.mark.parametrize("project, action", [("pomodoro", "galeria_comprar"), ("fifa_bot", "galeria_comprar"), ("x", "open")])
def test_painel_so_aceita_o_que_mostra(panel, ran, project, action):
    with pytest.raises(ValueError):
        projects.panel_action(project, action)
    assert not ran


def test_erro_ao_ler_um_projeto_nao_derruba_a_aba(panel, monkeypatch):
    monkeypatch.setattr(project_info, "FACTS", {"pomodoro": lambda running: 1 / 0})
    monkeypatch.setattr(project_info, "last_error", lambda proj: 1 / 0)
    card = next(p for p in projects.overview()["projects"] if p["id"] == "pomodoro")
    assert "Não consegui ler" in card["facts"][0][1] and card["error"] is None


def test_reiniciar_espera_fechar_e_nao_vale_para_o_cad(panel, monkeypatch):
    steps = []
    monkeypatch.setattr(projects, "stop_project", lambda k: (steps.append("fechou"), panel.discard(k), (True, ""))[2])
    monkeypatch.setattr(projects, "start_project", lambda k: (steps.append("abriu"), (True, "ok"))[1])
    assert projects.panel_action("pomodoro", "restart")[0] and steps == ["fechou", "abriu"]
    with pytest.raises(ValueError):
        projects.panel_action("cadcraft", "restart")


# ───────────────────────── gerador solar e Copiloto ─────────────────────────
def test_copiloto_e_visto_pelo_canal(monkeypatch):
    monkeypatch.setenv("USERNAME", "Marcos")
    monkeypatch.setattr(process_supervisor, "is_port_open", lambda *a, **k: False)
    real = process_supervisor.os.path.expandvars
    monkeypatch.setattr(process_supervisor.os.path, "expandvars", lambda v: real(v).replace("%USERNAME%", "Marcos"))
    monkeypatch.setattr(process_supervisor, "is_pipe_open", lambda n: n == "cadcraft-copiloto-Marcos")
    report = process_supervisor.get_all_projects_status()
    assert report["copiloto"]["running"] and not report["gerador_solar"]["running"]


def test_fechar_copiloto_nao_forca(monkeypatch):
    import psutil
    pipes, ran_cmds = [True], []
    proj = {"name": "Copiloto", "pipe": "x", "args": "-m copiloto"}
    procs = [SimpleNamespace(info={"pid": 1, "name": "pythonw.exe", "cmdline": ["pythonw.exe", "-m", "copiloto"]}),
             SimpleNamespace(info={"pid": 2, "name": "python.exe", "cmdline": ["python.exe", "agent.py"]})]
    monkeypatch.setattr(process_supervisor, "is_pipe_open", lambda n: pipes[0])
    monkeypatch.setattr(psutil, "process_iter", lambda a: procs)
    monkeypatch.setattr(process_supervisor.subprocess, "run", lambda c, **k: (ran_cmds.append(c), pipes.__setitem__(0, False)))
    assert process_supervisor._close_by_pipe(proj)[0]
    assert ran_cmds == [["taskkill", "/PID", "1"]]


def test_motor_da_ia_nao_conta_como_cad_aberto_nem_e_fechado(monkeypatch):
    import psutil

    def proc(pid, *args):
        return SimpleNamespace(pid=pid, info={"name": "solidcraft.exe"}, cmdline=lambda: ["solidcraft.exe", *args])
    procs, killed = [proc(1, "--cli", "mcp")], []
    monkeypatch.setattr(psutil, "process_iter", lambda a: list(procs))
    monkeypatch.setattr(process_supervisor, "is_port_open", lambda *a, **k: False)
    monkeypatch.setattr(process_supervisor.subprocess, "run",
                        lambda c, **k: killed.append(c) or SimpleNamespace(returncode=0))
    assert not process_supervisor.get_all_projects_status()["solidcraft"]["running"]
    assert "já está fechado" in process_supervisor.stop_project("solidcraft")[1] and not killed
    procs.append(proc(2, "--sample"))
    assert process_supervisor.get_all_projects_status()["solidcraft"]["running"]
    assert "encerrado" in process_supervisor.stop_project("solidcraft")[1]
    assert killed == [["taskkill", "/F", "/PID", "2"]]


def test_gerador_e_copiloto_por_texto(monkeypatch):
    monkeypatch.setattr(projects, "start_project", lambda k: (True, f"abriu {k}"))
    assert chat.control_project("gerador_solar", "start") == "abriu gerador_solar"
    assert "não disponível" in chat.control_project("copiloto", "desenhar")


def test_ultimo_projeto_solar(monkeypatch, tmp_path):
    monkeypatch.setattr(project_info, "load_manifest", lambda: {"gerador_solar": {"dir": str(tmp_path)}})
    assert project_info.facts("gerador_solar", False) == []
    (tmp_path / "projetos_gerados" / "Casa Teste").mkdir(parents=True)
    assert "Casa Teste" in project_info.facts("gerador_solar", False)[0][1]


# ───────────────────────── erros, código e alertas ─────────────────────────
def log_file(tmp_path, *lines):
    path = tmp_path / "x.log"
    path.write_text("\n".join(lines).replace("AGORA", get_now_brasilia().strftime("%Y-%m-%d %H:%M:%S")), encoding="utf-8")
    return {"log": str(path)}


def test_ultimo_erro_nos_formatos_dos_projetos(tmp_path):
    def err(*lines, **extra):
        return project_info.last_error({**log_file(tmp_path, *lines), **extra})
    assert err("AGORA,123 - ClubsBot - ERROR - Sem imagem", "AGORA,200 - ClubsBot - INFO - PARTIDA | ERROS: 0")["text"] == "Sem imagem"
    assert err("AGORA.359 | ERROR    | ", "Traceback (most recent call last):", "TimeoutError: pagina")["text"] == "TimeoutError: pagina"
    assert err("AGORA ValueError", log_only_errors=True)["text"] == "ValueError"
    assert err("AGORA,1 INFO x: consulta ERROR", "2020-01-01 10:00:00,1 ERROR velho", "10:46:18.216 | ERROR | sem data") is None
    assert project_info.last_error({}) is None


def test_registro_sai_sem_segredos(tmp_path):
    proj = log_file(tmp_path, "AGORA | ERROR | senha: abc123xyz")
    assert "abc123xyz" not in project_info.last_error(proj)["text"] + "".join(project_info.log_lines(proj))


def git(folder, *args):
    import subprocess
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(folder), *args], check=True, capture_output=True)


def test_situacao_do_codigo(tmp_path):
    repo, remote = tmp_path / "repo", tmp_path / "remoto.git"
    repo.mkdir()
    remote.mkdir()
    (repo / "VERSION").write_text("1.2.3")
    proj = {"dir": str(repo), "version_file": "VERSION"}
    assert project_info.read_code(proj) == {"git": False, "version": "1.2.3", "unversioned": True}
    assert "controle de versão" in project_info.code_risk(project_info.read_code(proj))
    assert project_info.code_risk(project_info.read_code({"dir": str(tmp_path / "nao_existe")})) == ""
    for args in (("init", "-b", "main"), ("add", "."), ("commit", "-m", "um | dois")):
        git(repo, *args)
    code = project_info.read_code(proj)
    assert code["commit"] == "um | dois" and "só existe neste PC" in project_info.code_risk(code)
    git(remote, "init", "--bare")
    git(repo, "remote", "add", "origin", str(remote))
    assert "nunca foi enviada" in project_info.code_risk(project_info.read_code(proj))
    git(repo, "push", "-u", "origin", "main")
    (repo / "VERSION").write_text("1.2.4")
    git(repo, "commit", "-am", "tres")
    (repo / "novo.txt").write_text("x")
    code = project_info.read_code(proj)
    assert (code["ahead"], code["changed"], code["version"]) == (1, 1, "1.2.4") and project_info.code_risk(code) == ""


def test_alertas_erro_antes_de_codigo(panel, monkeypatch):
    monkeypatch.setattr(project_info, "last_error",
                        lambda proj: {"at": "2026-12-24 10:00:00", "text": "caiu"} if proj["name"] == "pomodoro" else None)
    monkeypatch.setattr(project_info, "code_status",
                        lambda m: {"jarvis": {"git": True, "remote": False, "tracked": False, "branch": "v5"}})
    assert [(a["level"], a["project"]) for a in projects.overview()["alerts"]] == [("bad", "pomodoro"), ("warn", "Jarvis")]


def test_erro_visto_some_ate_aparecer_outro(panel, monkeypatch):
    error = {"at": "2026-12-24 10:00:00", "text": "caiu"}
    monkeypatch.setattr(project_info, "last_error", lambda proj: dict(error) if proj["name"] == "pomodoro" else None)
    assert projects.overview()["alerts"][0]["id"] == "pomodoro"
    projects.mark_seen("pomodoro", "2026-12-24 10:00:00")
    projects.mark_seen("pomodoro", "2026-12-24 09:00:00")  # clique atrasado de outra tela não traz o erro de volta
    view = projects.overview()
    assert not view["alerts"] and all(p["error"] is None for p in view["projects"])
    error["at"] = "2026-12-24 10:00:01"
    assert projects.overview()["alerts"][0]["at"] == error["at"]
    for project, at in (("x", error["at"]), ("pomodoro", ""), ("pomodoro", "9999")):
        with pytest.raises(ValueError):
            projects.mark_seen(project, at)


def test_projetos_com_pagina_tem_endereco():
    pages = {k: p["url"] for k, p in process_supervisor.load_manifest().items() if p.get("web_page")}
    assert set(pages) == {"fifa_bot", "analise_quant", "api_clubs", "gerador_solar"}
    assert all(url.startswith("http://127.0.0.1:") for url in pages.values())


def test_pagina_abre_so_onde_existe(panel, monkeypatch):
    opened = []
    monkeypatch.setattr(projects.os, "startfile", opened.append, raising=False)
    monkeypatch.setattr(projects, "load_manifest", lambda: {
        "pomodoro": {"name": "p", "url": "http://127.0.0.1:1", "web_page": True}, "cadcraft": {"name": "c", "url": "calc.exe", "web_page": True}})
    assert [p["has_page"] for p in projects.overview()["projects"]] == [True, False]
    assert projects.panel_action("pomodoro", "browse")[0] and opened == ["http://127.0.0.1:1"]
    with pytest.raises(ValueError):
        projects.panel_action("cadcraft", "browse")
    assert len(opened) == 1


def test_projeto_parado_tem_uma_linha_de_resumo(panel, monkeypatch):
    monkeypatch.setattr(projects, "_BRIEF", {"cadcraft": "Último"})
    monkeypatch.setattr(project_info, "FACTS", {"cadcraft": lambda running: [("Outro", "x"), ("Último", "peça")]})
    assert {p["id"]: p["brief"] for p in projects.overview()["projects"]} == {"pomodoro": "d", "cadcraft": "Último: peça"}


@pytest.mark.parametrize("raw, simple", [
    ("yfinance: ['PRIO3.SA']: possibly delisted; no price data found  (period=5d)", "Sem preço de PRIO3 nos últimos 5 dias"),
    ("yfinance: $PRIO3.SA: possibly delisted; no price data found  (period=1y)", "Sem preço de PRIO3 no último ano"),
    ("🛑 DME 'Ouro Diária' interrompido por segurança: leitura dos DMEs (status sem_resposta)",
     "DME 'Ouro Diária' interrompido: a EA não respondeu"),
    ('❌ Erro EA 404 | {"code":404,"reason":""}', "A EA recusou um pedido (erro 404)"),
    ("❌ Conexão com o navegador perdida: Page.evaluate: Target page, context or browser has been closed",
     "O navegador do bot fechou no meio da tarefa"),
    ("❌ Algo novo aconteceu", "Algo novo aconteceu"), ("❌", "❌")])
def test_erro_em_linguagem_simples(raw, simple):
    assert project_info.simple_error(raw) == simple


@pytest.mark.parametrize("answer, shown", [({"status": "ok", "data": {"automation_active": False}}, False),
                                           ({"status": "ok", "data": {"automation_active": True}}, True),
                                           ({"status": "error", "reason": "timeout"}, True)])
def test_parar_tarefa_so_com_tarefa_rodando(monkeypatch, answer, shown):
    async def send(command, timeout=3.0):
        return answer
    monkeypatch.setattr(fifa_adapter, "send_fifa_socket_command", send)
    monkeypatch.setattr(projects, "load_manifest", lambda: {"fifa_bot": {"name": "FIFA Bot"}})
    monkeypatch.setattr(projects, "get_all_projects_status", lambda: {"fifa_bot": {"name": "FIFA Bot", "running": True}})
    for name, value in (("FACTS", {}), ("code_status", lambda m: {}), ("started_at", lambda m, on: {})):
        monkeypatch.setattr(project_info, name, value)
    actions = [a["id"] for a in projects.overview()["projects"][0]["actions"]]
    assert actions == ["run_daily_dmes"] + (["stop_task"] if shown else [])


# ───────────────────────── aviso de projeto que fechou sozinho ─────────────────────────
@pytest.fixture
def watched(monkeypatch):
    on, clock = {"quant", "cad"}, [projects.time.time()]
    monkeypatch.setattr(projects, "load_manifest", lambda: {"quant": {"name": "Quant", "notify_closed": True}, "cad": {"name": "CAD"}})
    monkeypatch.setattr(projects, "get_all_projects_status", lambda: {k: {"name": k, "running": k in on} for k in ("quant", "cad")})
    monkeypatch.setattr(projects.time, "time", lambda: clock[0])
    monkeypatch.setattr(projects, "stop_requested_at", lambda k: 0.0)
    watch = projects.ClosedWatch()

    def check():
        clock[0] += 20
        return [k for k, _ in watch.check()]
    return SimpleNamespace(on=on, check=check, watch=watch, clock=clock)


def test_avisa_uma_vez_quando_fecha_sozinho(watched):
    assert watched.check() == []
    watched.on.clear()
    assert watched.check() == []           # pode ser só um reinício
    assert watched.check() == ["quant"]    # o CAD não avisa: fechar a janela é uso normal
    assert watched.check() == ["quant"]    # o envio falhou: tenta de novo
    watched.watch.done("quant")
    assert watched.check() == []


def test_nao_avisa_reinicio_nem_o_que_ja_estava_fechado(watched):
    watched.on.clear()
    assert watched.check() == watched.check() == watched.check() == []
    watched.on.add("quant")
    watched.check()
    watched.on.clear()
    watched.check()
    watched.on.add("quant")
    assert watched.check() == []


def test_nao_avisa_quando_o_usuario_mandou_fechar(watched, monkeypatch):
    watched.check()
    stop = watched.clock[0] - 5
    monkeypatch.setattr(projects, "stop_requested_at", lambda k: stop)
    watched.on.clear()
    assert watched.check() == watched.check() == watched.check() == []


def test_fechar_pelo_jarvis_fica_anotado(monkeypatch):
    monkeypatch.setattr(process_supervisor, "is_port_open", lambda *a, **k: False)
    before = projects.time.time()
    process_supervisor.stop_project("gerador_solar")
    assert process_supervisor.stop_requested_at("gerador_solar") >= before
    assert process_supervisor.stop_requested_at("api_clubs") == 0.0


def test_aviso_so_cita_erro_de_perto(monkeypatch):
    now = get_now_brasilia()
    error = {"at": now.strftime("%Y-%m-%d %H:%M:%S"), "text": "❌ Caiu"}
    monkeypatch.setattr(project_info, "last_error", lambda proj: error)
    assert "Último erro: Caiu" in projects.ClosedWatch._text("Quant", {}, now.timestamp())
    error["at"] = "2020-01-01 10:00:00"
    assert "erro" not in projects.ClosedWatch._text("Quant", {}, now.timestamp())


@pytest.mark.parametrize("enabled, fails", [(True, 0), (True, 1), (False, 0)])
def test_telegram_envia_com_botao_e_insiste_se_falhar(monkeypatch, enabled, fails):
    sent, done, rounds, left = [], [], [], [fails]

    class Watch:
        def check(self):
            return [] if done else [("fifa_bot", "fechou")]

        def done(self, key):
            done.append(key)

    async def send_message(**kw):
        if left[0]:
            left[0] -= 1
            raise OSError("sem internet")
        sent.append(kw["reply_markup"].inline_keyboard[0][0].callback_data)

    async def sleep(_):
        rounds.append(1)
        if len(rounds) == 3:
            raise asyncio.CancelledError
    monkeypatch.setattr(projects, "ClosedWatch", Watch)
    monkeypatch.setattr(tg.settings, "get", lambda *a: enabled)
    monkeypatch.setattr(tg.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(tg.project_closed_loop(SimpleNamespace(bot=SimpleNamespace(send_message=send_message))))
    assert sent == (["proj:start:fifa_bot"] if enabled else []) and done == ["fifa_bot"]
