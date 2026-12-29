"""Uma ação já executada nunca é repetida quando um modelo falha no meio."""
from types import SimpleNamespace

import pytest
from google.genai import types as gt

import chat_executor as chat
import tools.base as base


@pytest.fixture
def fake(monkeypatch):
    def install(steps):
        calls = []

        def generate_content(model, contents, config):
            step = steps[min(len(calls), len(steps) - 1)]
            calls.append(SimpleNamespace(tools=config.tools, text=contents[-1].parts[0].text))
            return step({t.__name__: t for t in config.tools or []})
        client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
        monkeypatch.setattr(base, "_get_genai_client", lambda: client)
        monkeypatch.setattr(chat, "log_tool", lambda *a: None)
        return calls
    return install


def reminders(text):
    with base.db_connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM reminders WHERE description=?", (text,)).fetchone()[0]


def ok(tools):
    return SimpleNamespace(text="pronto")


def test_falha_depois_da_acao_nao_duplica(fake):
    def fail(tools):
        tools["set_reminder"]("agua", 10)
        raise RuntimeError("503")
    calls = fake([fail, ok])
    assert chat.run_chat("me lembra")["reply"] == "pronto"
    assert reminders("agua") == 1
    assert calls[1].tools is None and "JÁ foram executadas" in calls[1].text


def test_resposta_vazia_depois_da_acao_nao_duplica(fake):
    def empty(tools):
        tools["set_reminder"]("cafe", 10)
        return SimpleNamespace(text="")
    fake([empty, ok])
    chat.run_chat("me lembra")
    assert reminders("cafe") == 1


def test_falha_sem_acao_mantem_ferramentas(fake):
    def fail(tools):
        tools["get_system_time"]()
        raise RuntimeError("503")
    calls = fake([fail, ok])
    chat.run_chat("que horas são")
    assert calls[1].tools


def test_todos_os_modelos_caem_depois_da_acao(fake):
    def fail(tools):
        if tools:
            tools["set_reminder"]("remedio", 10)
        raise RuntimeError("503")
    fake([fail])
    assert "remedio" in chat.run_chat("me lembra")["reply"]
    assert reminders("remedio") == 1


def test_sdk_entende_as_ferramentas_envolvidas():
    for t in chat.CHAT_TOOLS:
        d = gt.FunctionDeclaration.from_callable_with_api_option(callable=chat._tracked(t, []), api_option="GEMINI_API")
        assert d.name == t.__name__ and d.description
