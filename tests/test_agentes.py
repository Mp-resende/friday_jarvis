"""Grupos da aba Config, contexto nas transferências e escolha do modelo de voz."""
import asyncio
import copy
from types import SimpleNamespace

import pytest
from livekit.agents import llm

import agent
import settings
import specialists
from toolsets import TOOLSETS, select_tools


def cfg(**groups):
    c = copy.deepcopy(settings.DEFAULTS)
    c["voice"]["tool_groups"].update(mcp=False, **groups)
    c["voice"]["memory_context"] = False
    return c


def names(tools):
    return [t.info.name for t in tools]


ALL_OFF = {g: False for g in TOOLSETS if g != "mcp"}


def test_tudo_desligado_nao_deixa_ferramentas():
    c = cfg(**ALL_OFF)
    assert names(specialists.AgentOrchestrator(c).core().tools) == []
    assert select_tools(c) == []


def test_visao_desligada_vale_para_o_dev():
    off = names(specialists.AgentOrchestrator(cfg(vision=False)).specialist("dev").tools)
    on = names(specialists.AgentOrchestrator(cfg(vision=True)).specialist("dev").tools)
    assert "analyze_screen" not in off and "analyze_screen" in on


def test_especialista_sem_ferramentas_nao_e_oferecido():
    core = names(specialists.AgentOrchestrator(cfg(trading=False)).core().tools)
    assert "transfer_to_trading" not in core and "transfer_to_dev" in core


def test_central_tem_lembretes_e_nada_repetido():
    core = names(specialists.AgentOrchestrator(cfg()).core().tools)
    assert {"set_reminder", "list_reminders", "set_user_profile", "send_to_telegram_handoff"} <= set(core)
    assert len(core) == len(set(core))


def test_toda_ferramenta_ligavel_chega_a_algum_agente():
    orch = specialists.AgentOrchestrator(cfg(**{g: True for g in TOOLSETS if g != "mcp"}))
    reach = set(names(orch.core().tools))
    for key in specialists.SPECIALISTS:
        reach |= set(names(orch.specialist(key).tools))
    assert {t.info.name for g, items in TOOLSETS.items() if g != "mcp" for t in items} <= reach


def test_transferencia_leva_a_conversa_na_ida_e_na_volta():
    orch = specialists.AgentOrchestrator(cfg())
    history = llm.ChatContext.empty()
    history.add_message(role="user", content="analise o arquivo agent.py")

    def handoff(current, tool):
        ctx = SimpleNamespace(session=SimpleNamespace(current_agent=current))
        t = next(t for t in current.tools if t.info.name == tool)
        return asyncio.run(t(ctx))[0]

    dev = handoff(orch.core(history), "transfer_to_dev")
    assert "analise o arquivo agent.py" in dev.chat_ctx.items[-1].text_content
    back = handoff(dev, "return_to_jarvis")
    assert back.id == "jarvis_core" and "analise o arquivo agent.py" in back.chat_ctx.items[-1].text_content


@pytest.mark.parametrize("model", settings.REALTIME_MODELS)
def test_modelos_de_voz_da_lista_montam(model):
    c = cfg()
    c["voice"]["model"] = model
    assert agent.build_llm(c) is not None
