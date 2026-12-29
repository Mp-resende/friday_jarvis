"""Histórico e desfazer, gasto de IA, avisos e Claude Code."""
import asyncio
import json
import os
import subprocess
import sys
import time
from types import SimpleNamespace as NS

import pytest

import action_log
import announcer
import chat_executor
import claude_hook
import claude_watch
import confirmations
import cost_tracker
import pilot  # noqa: F401  (cria a tabela limpa abaixo)
import settings
import tools as T
from tools import ai_vision, base
from tools.assistant import undo_last


@pytest.fixture(autouse=True)
def limpo(monkeypatch):
    with base.db_connect() as conn:
        for table in ("action_log", "ai_usage", "ai_budget_alerts", "announcements", "claude_sessions", "pilot_runs",
                      "pending_actions"):
            conn.execute(f"DELETE FROM {table}")
    monkeypatch.setattr(base, "_embed", lambda text: None)
    cost_tracker._check["ts"] = 0


def config(monkeypatch, **values):
    real = settings.get
    monkeypatch.setattr(settings, "get", lambda path, default=None: values.get(path.replace(".", "_"), real(path, default)))
    cost_tracker._check["ts"] = 0


def editar(tmp_path, monkeypatch, conteudo=b"a = 1\n"):
    f = tmp_path / "x.py"
    f.write_bytes(conteudo)
    monkeypatch.setattr(base, "PROJECT_ROOT", str(tmp_path))
    asyncio.run(ai_vision.modify_code_file(None, "x.py", "a = 1", "a = 2"))
    confirmations.resolve(confirmations.pending()[-1]["id"], True)
    assert b"a = 2" in f.read_bytes()
    return f


# ── histórico e desfazer ──
def test_desfazer_edicao_espera_confirmar_e_restaura_os_bytes(tmp_path, monkeypatch):
    original = "a = 1\n# ação\n".encode()
    f = editar(tmp_path, monkeypatch, original)
    assert "AINDA NÃO" in undo_last() and b"a = 2" in f.read_bytes()
    assert "versão anterior" in confirmations.resolve(confirmations.pending()[-1]["id"], True)
    assert f.read_bytes() == original


def test_nao_desfaz_arquivo_que_mudou_depois(tmp_path, monkeypatch):
    f = editar(tmp_path, monkeypatch)
    f.write_text("a = 3  # trabalho novo\n", encoding="utf-8")
    action = action_log.last_undoable()
    assert "mudou depois" in action_log.undo(action["id"])
    assert "trabalho novo" in f.read_text(encoding="utf-8")
    assert action_log.last_undoable()["id"] == action["id"]  # continua disponível


def test_desfaz_memoria_e_lembrete_uma_vez_so():
    mem = base.add_memory("gosta de café")
    action = action_log.last_undoable()["id"]
    assert "apagada" in action_log.undo(action) and "já foi" in action_log.undo(action)
    with base.db_connect() as conn:
        assert not conn.execute("SELECT 1 FROM memories WHERE id=?", (mem,)).fetchone()
    chat_executor.set_reminder("dentista", 30)
    assert "cancelado" in undo_last()
    with base.db_connect() as conn:
        assert not conn.execute("SELECT 1 FROM reminders WHERE description='dentista'").fetchone()


def test_perfil_volta_ao_valor_anterior():
    asyncio.run(T.set_user_profile(None, "cor", "azul"))
    asyncio.run(T.set_user_profile(None, "cor", "verde"))
    undo_last()
    assert base.user_profile()["cor"] == "azul"
    undo_last()
    assert "cor" not in base.user_profile()


def test_consulta_nao_entra_e_segredo_nao_e_gravado():
    action_log.record_tool("get_weather", {"city": "Recife"})
    action_log.record_tool("keyboard_control", '{"action": "type", "text": "hunter2"}')
    action_log.record_tool("mcp_x_login", {"senha": "abc12345"})
    items = action_log.recent()
    assert [i["tool"] for i in items] == ["mcp_x_login", "keyboard_control"]
    assert "hunter2" not in json.dumps(items) and "abc12345" not in json.dumps(items)


def test_acao_do_chat_registra_o_canal():
    token = action_log.channel.set("telegram")
    try:
        def abrir(nome):
            return "ok"
        chat_executor._tracked(abrir, [])(nome="spotify")
    finally:
        action_log.channel.reset(token)
    assert (action_log.recent()[0]["channel"], action_log.recent()[0]["detail"]) == ("telegram", "nome: spotify")


# ── gasto ──
def test_preco_usa_o_modelo_real_a_data_e_o_audio():
    assert cost_tracker.usd("gemini-3.5-flash-lite", 1_000_000, 1_000_000) == pytest.approx(2.8)
    assert cost_tracker.usd("gemini-3.8-flash", 1_000_000, 0, day="2026-12-31") == pytest.approx(0.75)
    assert cost_tracker.usd("gemini-3.8-flash", 1_000_000, 0, day="2027-01-01") == pytest.approx(1.5)
    assert cost_tracker.usd("gemini-2.5-flash-native-audio-latest", 1_000_000, 0, audio_in=1_000_000) == pytest.approx(3.0)
    assert cost_tracker.usd("groq/openai/gpt-oss-120b", 10**6, 10**6) == 0


def fake_client(calls):
    def generate(**kw):
        calls.append(kw["model"])
        return NS(model_version="gemini-3.5-flash-lite", usage_metadata=NS(
            prompt_token_count=1000, tool_use_prompt_token_count=None, candidates_token_count=100,
            thoughts_token_count=50, prompt_tokens_details=None))
    return cost_tracker.meter(NS(models=NS(_generate_content=generate, embed_content=lambda **kw: None)))


def test_cada_chamada_e_atribuida_a_tarefa():
    client = fake_client([])
    with cost_tracker.task("piloto"):
        client.models._generate_content(model="gemini-2.5-flash")
        client.models._generate_content(model="gemini-2.5-flash")
    r = cost_tracker.report()
    assert r["by_task"][0]["name"] == "piloto" and r["by_task"][0]["calls"] == 2 and r["by_task"][0]["tokens"] == 2300
    assert r["by_model"][0]["name"] == "gemini-3.5-flash-lite"


def test_ferramentas_automaticas_contam_todas_as_chamadas():
    """O SDK real chama o modelo de novo a cada ferramenta; todas precisam entrar na conta."""
    from google import genai
    from google.genai import types as gt
    client = genai.Client(api_key="teste")
    usage = gt.GenerateContentResponseUsageMetadata(prompt_token_count=10, candidates_token_count=1)
    parts = [gt.Part(function_call=gt.FunctionCall(name="hora", args={})), gt.Part(text="pronto")]
    client.models._generate_content = lambda **kw: gt.GenerateContentResponse(
        candidates=[gt.Candidate(content=gt.Content(role="model", parts=[parts.pop(0)]))],
        usage_metadata=usage, model_version="gemini-3.5-flash-lite")
    cost_tracker.meter(client)

    def hora() -> str:
        """Hora."""
        return "10h"
    assert client.models.generate_content(model="m", contents="oi", config=gt.GenerateContentConfig(tools=[hora])).text == "pronto"
    assert cost_tracker.report()["by_task"][0]["calls"] == 2


def test_limite_avisa_uma_vez_e_bloqueia(monkeypatch):
    sent, calls = [], []
    monkeypatch.setattr(base, "tg_send", lambda text, md=True: sent.append(text))
    config(monkeypatch, budget_limit_usd=1.0, budget_block=True)
    cost_tracker.record("gemini-3.5-flash-lite", 3_000_000, 0)
    cost_tracker.record("gemini-3.5-flash-lite", 100_000, 0)
    cost_tracker.record("gemini-3.5-flash-lite", 1_000_000, 0)
    time.sleep(0.2)
    assert len(sent) == 2 and "(80%)" in sent[0] and "(100%)" in sent[1]
    cost_tracker._check["ts"] = 0
    with pytest.raises(cost_tracker.BudgetExceeded) as e:
        fake_client(calls).models._generate_content(model="x")
    from api_manager import is_quota_error
    assert calls == [] and not is_quota_error(e.value)  # não pode trocar de chave por causa do limite do usuário


def test_sem_limite_ou_sem_bloqueio_segue(monkeypatch):
    cost_tracker.record("gemini-3.5-flash-lite", 10**9, 0)
    assert not cost_tracker.blocked()
    config(monkeypatch, budget_limit_usd=1.0, budget_block=False)
    assert not cost_tracker.blocked()


# ── avisos e Claude Code ──
def test_aviso_e_falado_uma_vez_e_expira(monkeypatch):
    announcer.say("oi")
    assert announcer.claim(min_age=5) is None  # a sessão de voz tem preferência
    assert announcer.claim() == "oi" and announcer.claim() is None
    announcer.say("velho")
    monkeypatch.setattr(announcer, "EXPIRES", -1)
    assert announcer.claim() is None


def ev(name, **kw):
    return claude_watch.event({"event": name, "session_id": "s1", "project": "loja", **kw})


def test_claude_avisa_so_o_que_importa():
    ev("UserPromptSubmit")
    assert ev("Stop") is None  # resposta rápida
    ev("UserPromptSubmit")
    with base.db_connect() as conn:
        conn.execute("UPDATE claude_sessions SET turn_start=turn_start-300")
    assert ev("Notification", type="idle_prompt") is None
    assert "precisa de você" in ev("Notification", type="permission_prompt")
    assert ev("Notification", type="permission_prompt") is None  # não repete
    assert ev("Stop", background=True) is None
    assert "terminou no projeto loja" in ev("Stop")
    assert claude_watch.sessions()[0]["state"] == "finished"
    ev("SessionEnd")
    assert claude_watch.sessions() == []


def test_hook_nao_leva_o_texto_da_conversa():
    sent = claude_hook.slim({"hook_event_name": "Stop", "session_id": "s", "cwd": r"C:\Users\x\loja", "prompt": "segredo",
                             "last_assistant_message": "segredo", "background_tasks": [{"command": "segredo"}]})
    assert "segredo" not in json.dumps(sent) and sent["project"] == "loja" and sent["background"] is True


def test_hook_e_silencioso_com_jarvis_desligado_ou_entrada_ruim():
    env = {**os.environ, "PORT": "9"}
    for data in (b"lixo", b'{"hook_event_name": "Stop", "session_id": "s", "cwd": "C:/x"}'):
        p = subprocess.run([sys.executable, claude_hook.__file__], input=data, capture_output=True, env=env, timeout=20)
        assert (p.returncode, p.stdout, p.stderr) == (0, b"", b"")


def test_instalar_e_remover_preserva_as_configuracoes(tmp_path):
    path = tmp_path / "settings.json"
    mine = {"model": "opus", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "meu.exe"}]}]}}
    path.write_text(json.dumps(mine), encoding="utf-8")
    claude_hook.configure(True, str(path))
    claude_hook.configure(True, str(path))  # repetir não duplica
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["model"] == "opus" and len(data["hooks"]["Stop"]) == 2 and set(claude_hook.EVENTS) == set(data["hooks"])
    assert claude_hook.installed(str(path))
    claude_hook.configure(False, str(path))
    assert json.loads(path.read_text(encoding="utf-8")) == mine and not claude_hook.installed(str(path))
    path.write_text("{quebrado", encoding="utf-8")
    with pytest.raises(ValueError):
        claude_hook.configure(True, str(path))
    assert path.read_text(encoding="utf-8") == "{quebrado"
