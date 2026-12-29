"""
J.A.R.V.I.S — Agente de voz (LiveKit Agents + Gemini Live).

Modos:
  python agent.py start     → worker para o painel/Electron (recomendado, usado pelo launcher)
  python agent.py console   → conversa direto pelo microfone do PC, sem painel
  python agent.py dev       → modo desenvolvimento (recarrega ao salvar arquivos)

Todas as opções (voz, modelo, personalidade, ferramentas, sensibilidade) vêm de
jarvis_settings.json e podem ser editadas na aba Config da interface.
"""
import os
import math
import time
import asyncio
import logging
import threading
from typing import get_args

from dotenv import load_dotenv

_HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(_HERE, ".env"))
os.environ.setdefault("MEM0_TELEMETRY", "False")

# O painel (dashboard_server.py) e o bot do Telegram iniciam com JARVIS_LIGHT_TOOLS=1
# para não carregar o livekit.agents. Quando o agente de voz é iniciado POR ELES
# (botão "reiniciar" do painel), essa variável vem herdada no ambiente e o decorator
# @function_tool vira um no-op — o LiveKit então recusa as ferramentas com
# "Expected an instance of FunctionTool or RawFunctionTool, got a callable object".
# O agente de voz é justamente quem precisa do decorator real.
os.environ.pop("JARVIS_LIGHT_TOOLS", None)


from livekit import agents
from livekit.agents import AgentSession, Agent
from livekit.agents.voice import room_io
from livekit.plugins import google
from google.genai import types as genai_types

import settings
import action_log
import agent_state
import announcer
import cost_tracker
import memory_learner
from prompts import build_instructions
import specialists
from toolsets import select_tools

logger = logging.getLogger("jarvis.agent")
action_log.default_channel = "voz"

DEFAULT_REALTIME_MODEL = "gemini-2.5-flash-native-audio-latest"


def _realtime_model(v: dict) -> str:
    """Modelo escolhido, se o plugin instalado o conhecer (o 3.8 exige livekit-plugins-google novo)."""
    model = (os.getenv("GEMINI_REALTIME_MODEL") if v.get("model") == "env" else v.get("model")) or DEFAULT_REALTIME_MODEL
    if model.startswith("gemini-3"):
        from livekit.plugins.google.realtime.api_proto import LiveAPIModels
        if model not in get_args(LiveAPIModels):
            logger.error(f"{model} exige bibliotecas mais novas: rode atualizar_dependencias.bat. Usando {DEFAULT_REALTIME_MODEL}.")
            return DEFAULT_REALTIME_MODEL
    return model


def build_llm(cfg: dict):
    v = cfg["voice"]
    sens = float(v.get("vad_sensitivity", 0.5))
    detection = genai_types.AutomaticActivityDetection(
        start_of_speech_sensitivity=(genai_types.StartSensitivity.START_SENSITIVITY_HIGH if sens > 0.7
                                     else genai_types.StartSensitivity.START_SENSITIVITY_LOW),
        end_of_speech_sensitivity=(genai_types.EndSensitivity.END_SENSITIVITY_HIGH if sens > 0.7
                                   else genai_types.EndSensitivity.END_SENSITIVITY_LOW),
        prefix_padding_ms=40,
        silence_duration_ms=max(int(v.get("silence_ms", 600)), 500),
    )
    model = _realtime_model(v)
    # O 3.8 não aceita ajuste de raciocínio e já não bloqueia a fala durante as ferramentas
    extra = {} if model.startswith("gemini-3") else {"thinking_config": genai_types.ThinkingConfig(thinking_budget=0)}
    try:
        from api_manager import get_active_google_key
        api_key = get_active_google_key() or os.getenv("GOOGLE_API_KEY")
    except ImportError:
        api_key = os.getenv("GOOGLE_API_KEY")

    return google.realtime.RealtimeModel(
        model=model,
        api_key=api_key,
        voice=v.get("voice", "Charon"),
        temperature=float(v.get("temperature", 0.4)),
        modalities=["AUDIO"],
        realtime_input_config=genai_types.RealtimeInputConfig(automatic_activity_detection=detection),
        # Sessões longas: retoma a conexão que o Gemini derruba e comprime o contexto
        session_resumption=genai_types.SessionResumptionConfig(),
        context_window_compression=genai_types.ContextWindowCompressionConfig(
            trigger_tokens=20000, sliding_window=genai_types.SlidingWindow(target_tokens=10000)),
        **extra,
    )


class Assistant(Agent):
    def __init__(self, cfg: dict) -> None:
        super().__init__(
            instructions=build_instructions(cfg, "voice", include_memory=cfg["voice"].get("memory_context", True)),
            llm=build_llm(cfg),
            tools=select_tools(cfg),
        )


def _room_options(cfg: dict):
    audio_in = True
    if cfg["voice"].get("noise_cancellation", False):
        try:
            from livekit.plugins import noise_cancellation
            audio_in = room_io.AudioInputOptions(noise_cancellation=noise_cancellation.BVC())
        except Exception as e:
            logger.warning(f"Cancelamento de ruído indisponível: {e}")
    return room_io.RoomOptions(
        audio_input=audio_in,
        video_input=False,
        close_on_disconnect=False,
    )


_CURRENT_JOB_CTX: agents.JobContext | None = None


async def _close_when_idle(ctx: agents.JobContext, activity: dict, minutes: float):
    """Encerra a sala após `minutes` sem conversa: sessão aberta à toa segue consumindo o Gemini."""
    while time.monotonic() - activity["ts"] < minutes * 60:
        await asyncio.sleep(15)
    agent_state.push_event("system", f"Voz encerrada após {minutes:g} min sem conversa.")
    try:
        await ctx.delete_room()  # desconecta também o painel, que volta ao estado inicial
    except Exception as e:
        logger.warning(f"Não foi possível fechar a sala ociosa: {e}")
    ctx.shutdown("inatividade")


async def _speak_announcements(session: AgentSession):
    """Fala os avisos do Piloto e do Claude Code enquanto a voz está conectada."""
    while True:
        await asyncio.sleep(2)
        try:
            text = await asyncio.to_thread(announcer.claim)
            if text:
                await session.generate_reply(instructions=f"Dê este aviso ao usuário, em uma frase e sem acrescentar nada: {text}")
        except Exception as e:
            logger.warning(f"Aviso não falado: {type(e).__name__}")


async def _close_on_budget(ctx: agents.JobContext):
    """O limite mensal também vale para a voz, que é a parte mais cara."""
    while not await asyncio.to_thread(cost_tracker.blocked):
        await asyncio.sleep(15)
    agent_state.push_event("system", "💸 Voz encerrada: limite mensal de gasto com IA atingido (Config → Gastos de IA).")
    try:
        await ctx.delete_room()
    except Exception as e:
        logger.warning(f"Não foi possível fechar a sala: {e}")
    ctx.shutdown("limite de gasto")


def _wire_state(session: AgentSession, ctx: agents.JobContext | None, activity: dict):
    """Espelha estado e transcrição no _agent_state.json (lido pelo painel)."""
    @session.on("agent_state_changed")
    def _on_state(ev):
        agent_state.set_status(ev.new_state)

    @session.on("user_input_transcribed")
    def _on_user(ev):
        activity["ts"] = time.monotonic()
        if ev.is_final and ev.transcript.strip():
            agent_state.push_event("user", ev.transcript)
            turns.append(("user", ev.transcript))

    voice_model = _realtime_model(settings.load()["voice"])
    turns: list = []  # conversa desta sessão, para a memória automática
    latencies: list = []
    counters = {"responses": 0}

    @session.on("conversation_item_added")
    def _on_item(ev):
        activity["ts"] = time.monotonic()
        item = ev.item
        if getattr(item, "role", None) != "assistant":
            return
        text = getattr(item, "text_content", None)
        if text:
            agent_state.push_event("agent", text)
            turns.append(("assistant", text))
        # Latência real: do fim da sua fala até o Jarvis começar a responder
        counters["responses"] += 1
        _publish()

    def _publish():
        agent_state.set_metrics({
            "last_ttft_ms": round(latencies[-1] * 1000) if latencies else None,
            "avg_ttft_ms": round(sum(latencies) / len(latencies) * 1000) if latencies else None,
            "responses": counters["responses"],
            "tokens": counters.get("tokens", 0),
        })

    @session.on("metrics_collected")
    def _on_metrics(ev):
        # Gemini Live reporta o TTFT no evento de métricas do modelo realtime
        m = getattr(ev, "metrics", None)
        if getattr(m, "type", "") != "realtime_model_metrics":
            return
        if m.input_tokens or m.output_tokens:  # resposta interrompida também é cobrada
            cost_tracker.record(voice_model, m.input_tokens, m.output_tokens, m.input_token_details.audio_tokens,
                                m.output_token_details.audio_tokens, name="voz")
        if m.cancelled:
            return
        ttft = getattr(m, "ttft", 0) or 0
        counters["tokens"] = counters.get("tokens", 0) + (getattr(m, "total_tokens", 0) or 0)
        if ttft > 0:
            latencies.append(ttft)
            del latencies[:-20]
        _publish()

    @session.on("function_tools_executed")
    def _on_tools(ev):
        try:
            activity["ts"] = time.monotonic()
            agent_state.push_event("tool", ", ".join(c.name for c in ev.function_calls))
            from tools.base import log_activity, log_tool
            log_activity()
            for call, out in ev.zipped():
                ms = (out.created_at - call.created_at) * 1000 if out else 0
                ok = not (out and out.is_error)
                log_tool(call.name, max(ms, 0), ok)
                action_log.record_tool(call.name, call.arguments, out.output if out else "", ok)
        except Exception:
            pass

    @session.on("close")
    def _on_close(ev):
        global _CURRENT_JOB_CTX
        if ctx and _CURRENT_JOB_CTX == ctx:
            agent_state.set_current_room(None, None)
            _CURRENT_JOB_CTX = None
        if _CURRENT_JOB_CTX is None:
            # Numa troca de sala, a sessão antiga pode fechar depois que a nova já
            # começou: nesse caso o status pertence à nova.
            agent_state.set_status("offline")
        if turns:
            # Thread própria: o loop da sessão termina antes de a análise acabar
            threading.Thread(target=memory_learner.learn, args=(list(turns),), name="memory-learner").start()
            turns.clear()


async def request_fnc(req: agents.JobRequest) -> None:
    """Garante que o agente entre em apenas UMA sala por vez.
    Se já estiver em outra sala e receber pedido para uma nova, encerra a anterior.
    """
    global _CURRENT_JOB_CTX
    target_room = req.room.name
    cur = agent_state.get_current_room()
    active_room = cur.get("room")

    logger.info(f"[ROOM_MANAGER] JobRequest recebido para sala '{target_room}' (sala ativa atual: '{active_room}')")

    if _CURRENT_JOB_CTX and active_room and active_room != target_room:
        logger.info(f"[ROOM_MANAGER] Desconectando da sala anterior '{active_room}' para transferir para '{target_room}'...")
        try:
            prev = _CURRENT_JOB_CTX
            _CURRENT_JOB_CTX = None
            prev.shutdown("Transferindo presença para outra sala")
        except Exception as e:
            logger.warning(f"[ROOM_MANAGER] Falha ao encerrar job anterior: {e}")
        await asyncio.sleep(0.4)

    await req.accept()


async def entrypoint(ctx: agents.JobContext):
    global _CURRENT_JOB_CTX
    cfg = settings.load()

    # Garante que não haja job anterior concorrente
    if _CURRENT_JOB_CTX and _CURRENT_JOB_CTX != ctx:
        try:
            logger.info(f"[ROOM_MANAGER] Encerrando job remanescente na sala {_CURRENT_JOB_CTX.room.name}")
            _CURRENT_JOB_CTX.shutdown("Substituído por nova sala")
        except Exception:
            pass

    _CURRENT_JOB_CTX = ctx
    await ctx.connect()
    agent_state.set_status("initializing")

    import room_manager
    dev = room_manager.get_device_by_room(ctx.room.name) or room_manager.resolve_device(ctx.room.name)
    agent_state.set_current_room(ctx.room.name, dev["id"], dev["name"])
    logger.info(f"[ROOM_MANAGER] Agente conectado exclusivamente à sala '{ctx.room.name}' ({dev['name']}).")

    @ctx.room.on("disconnected")
    def _on_room_disconnected():
        global _CURRENT_JOB_CTX
        if _CURRENT_JOB_CTX == ctx:
            logger.info(f"[ROOM_MANAGER] Sala {ctx.room.name} desconectada.")
            agent_state.set_current_room(None, None)
            _CURRENT_JOB_CTX = None

    session = AgentSession(
        turn_handling={
            "interruption": {
                "enabled": True,
                "min_duration": 0.6,
                "resume_false_interruption": True,
                "false_interruption_timeout": 1.5,
                "discard_audio_if_uninterruptible": True,
            },
            "preemptive_generation": {
                "enabled": True,
                "preemptive_tts": False,
            },
        },
        aec_warmup_duration=2.0,
    )
    activity = {"ts": time.monotonic()}
    _wire_state(session, ctx, activity)

    multi_agent_enabled = cfg["voice"].get("multi_agent", True)
    try:
        if multi_agent_enabled:
            llm = build_llm(cfg)
            orchestrator = specialists.AgentOrchestrator(cfg, llm=llm)
            active_agent = orchestrator.initial_agent
            agent_state.set_active_agent("Jarvis")
            agent_state.set_metrics({"tools": len(active_agent.tools), "responses": 0,
                                     "last_ttft_ms": None, "avg_ttft_ms": None, "mode": "Multi-Agente"})
            await session.start(room=ctx.room, agent=active_agent, room_options=_room_options(cfg), record=False)
            agent_state.push_event("system", f"Sessão iniciada em {dev['name']} ({cfg['voice']['voice']} · {cfg['voice']['model']})")
        else:
            active_agent = Assistant(cfg)
            agent_state.set_active_agent("Jarvis")
            agent_state.set_metrics({"tools": len(select_tools(cfg)), "responses": 0,
                                     "last_ttft_ms": None, "avg_ttft_ms": None, "mode": "Monolítico"})
            await session.start(room=ctx.room, agent=active_agent, room_options=_room_options(cfg), record=False)
            agent_state.push_event("system", f"Sessão iniciada em {dev['name']} ({cfg['voice']['voice']} · {cfg['voice']['model']})")
    except Exception as e:
        from api_manager import is_quota_error, rotate_google_key
        if is_quota_error(e):
            rotate_google_key("Erro de cota 429 na inicialização da voz")
            agent_state.push_event("system", "⚠️ Cota do Gemini excedida na voz. Chave rotacionada automaticamente.")
        logger.error(f"Erro ao iniciar sessão do agente de voz: {e}")
        raise

    if cfg["voice"].get("greeting_enabled", True):
        try:
            # Aguarda o participante entrar na sala se ainda não estiver presente
            if not ctx.room.remote_participants:
                try:
                    await asyncio.wait_for(ctx.wait_for_participant(), timeout=10.0)
                except asyncio.TimeoutError:
                    logger.debug("Nenhum participante remoto entrou no tempo limite; prosseguindo com a saudação.")
            # Pequeno intervalo para estabilização de áudio / buffers WebRTC
            await asyncio.sleep(0.5)
            await asyncio.wait_for(
                session.generate_reply(
                    instructions=cfg["voice"].get("greeting_text") or "Cumprimente o usuário brevemente.",
                ),
                timeout=15,
            )
        except Exception as e:
            logger.warning(f"Saudação inicial não gerada: {type(e).__name__} {e}")

    background = [asyncio.create_task(_speak_announcements(session)), asyncio.create_task(_close_on_budget(ctx))]
    idle = float(cfg["voice"].get("idle_timeout_min", 10) or 0)
    if idle > 0:
        background.append(asyncio.create_task(_close_when_idle(ctx, activity, idle)))

    async def _stop_background():
        for t in background:
            t.cancel()
    ctx.add_shutdown_callback(_stop_background)


if __name__ == "__main__":
    # O worker subiu: deixa de herdar "listening"/"speaking" da sessão anterior.
    agent_state.reset_status("idle")
    agents.cli.run_app(agents.WorkerOptions(
        entrypoint_fnc=entrypoint,
        request_fnc=request_fnc,
        agent_name="jarvis",
        # Uso pessoal: o worker nunca deve recusar a sua conexão por "carga alta"
        load_threshold=math.inf,
        # Mantém 1 processo ocioso pré-carregado para resposta instantânea
        num_idle_processes=1,
    ))
