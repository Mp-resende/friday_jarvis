"""Memória automática: guarda fatos, nunca segredos, e nunca atrapalha a conversa."""
import sqlite3
import time
from types import SimpleNamespace

import pytest

import memory_learner as ml
import prompts
import settings
import tools.base as base
from validator import looks_sensitive, redact_secrets


@pytest.fixture
def gemini(monkeypatch):
    """Simula o modelo: devolve `reply` e guarda o que foi enviado."""
    sent = []

    def install(reply):
        def generate_content(model, contents, config):
            sent.append(contents)
            if isinstance(reply, Exception):
                raise reply
            return SimpleNamespace(text=reply)
        monkeypatch.setattr(base, "_get_genai_client",
                            lambda: SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
        monkeypatch.setattr(base, "_embed", lambda t: None)
        monkeypatch.setattr(settings, "get", lambda path, default=None: default)
        return sent
    return install


TALK = [("user", "Comecei a treinar para a maratona de Curitiba"), ("assistant", "Excelente, senhor.")]


def test_aprende_e_separa_da_memoria_pedida(gemini):
    gemini('["Treina para a maratona de Curitiba"]')
    base.add_memory("Prefere café sem açúcar")
    assert ml.learn(TALK) == ["Treina para a maratona de Curitiba"]
    assert "Treina para a maratona de Curitiba" in base.recent_memories(50, "auto")
    assert "Treina para a maratona de Curitiba" not in base.recent_memories(50, "user")
    context = prompts.memory_context()
    assert "Prefere café sem açúcar" in context and "maratona" in context


def test_segredo_nao_vai_para_o_modelo_nem_para_o_banco(gemini):
    sent = gemini('["A senha do wifi é batata123", "Cartão 4111 1111 1111 1111", "Mora em Santos"]')
    facts = ml.learn([("user", "a senha do wifi é batata 123 azul\nmeu cartão é 4111 1111 1111 1111 e moro em Santos")])
    assert facts == ["Mora em Santos"]
    assert "batata" not in sent[0] and "4111" not in sent[0] and "Santos" in sent[0]


@pytest.mark.parametrize("text", ["minha senha é abc.def", "o PIN do cofre: quatro oito dois", "código de verificação 482913",
                                  "AIza" + "x" * 35, "123.456.789-09", "1234567890:AA" + "b" * 33])
def test_formatos_de_segredo(text):
    assert looks_sensitive(text)


@pytest.mark.parametrize("text", ["Reunião às 10:30 em 12/03/2027", "Pedido 1234567812345678 chegou", "Gosta de pinhão e de Pinheiros"])
def test_texto_comum_fica_intacto(text):
    assert redact_secrets(text) == text


@pytest.mark.parametrize("reply", ["", "não achei nada", "[quebrado", '{"a": 1}', "[1, null, {}]", RuntimeError("503")])
def test_resposta_ruim_nao_grava_nem_quebra(gemini, reply):
    gemini(reply)
    before = len(base.recent_memories(500))
    assert ml.learn(TALK) == []
    assert len(base.recent_memories(500)) == before


def test_desligado_ou_conversa_curta_nao_chama_o_modelo(gemini, monkeypatch):
    sent = gemini('["x"]')
    ml.learn([("user", "oi"), ("assistant", "Boa tarde, senhor, como posso ajudar hoje?")])
    monkeypatch.setattr(settings, "get", lambda path, default=None: False)
    ml.learn(TALK)
    assert sent == []


def test_chat_aprende_uma_vez_apos_o_silencio(monkeypatch):
    learned = []
    monkeypatch.setattr(ml, "learn", learned.append)
    monkeypatch.setattr(ml, "IDLE_SECONDS", 0.3)
    ml.note("t", "primeira", "ok")
    ml.note("t", "segunda", "ok")
    time.sleep(1)
    assert len(learned) == 1 and len(learned[0]) == 4
    assert "t" not in ml._buffers


def test_voz_aprende_ao_encerrar_a_sessao(monkeypatch):
    import threading
    import agent
    import agent_state
    handlers, learned, done = {}, [], threading.Event()
    for name in ("push_event", "set_status", "set_metrics", "set_current_room"):
        monkeypatch.setattr(agent_state, name, lambda *a, **k: None)
    monkeypatch.setattr(ml, "learn", lambda t: (learned.append(t), done.set()))
    session = SimpleNamespace(on=lambda ev: lambda fn: handlers.setdefault(ev, fn))
    agent._wire_state(session, None, {"ts": 0})
    handlers["user_input_transcribed"](SimpleNamespace(is_final=False, transcript="mor"))
    handlers["user_input_transcribed"](SimpleNamespace(is_final=True, transcript="moro em Santos"))
    handlers["conversation_item_added"](SimpleNamespace(item=SimpleNamespace(role="assistant", text_content="Anotado.")))
    handlers["close"](SimpleNamespace())
    assert done.wait(5)
    assert learned == [[("user", "moro em Santos"), ("assistant", "Anotado.")]]


def test_banco_antigo_ganha_a_coluna_sem_perder_dados(tmp_path, monkeypatch):
    old = str(tmp_path / "antigo.db")
    with sqlite3.connect(old) as c:
        c.execute("CREATE TABLE memories (id INTEGER PRIMARY KEY AUTOINCREMENT, content TEXT NOT NULL, timestamp DATETIME)")
        c.execute("INSERT INTO memories (content, timestamp) VALUES ('antiga', '2026-01-01 10:00:00')")
    monkeypatch.setattr(base, "DB_PATH", old)
    base.init_db()
    base.init_db()
    assert base.recent_memories(5, "user") == ["antiga"]
