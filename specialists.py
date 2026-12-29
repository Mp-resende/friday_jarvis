"""
specialists.py — Especialistas de domínio e orquestração multiagente (LiveKit Agents).

1. JarvisCoreAgent    atendimento geral, multimídia, lembretes e triagem
2. DevAgent           código, terminal e automação do PC
3. TradingAgent       sinais, posições e banco do Analise-Quant
4. ProductivityAgent  Notion, agenda, e-mails, notas e Pomodoro

As ferramentas de cada um passam pelos grupos da aba Config (toolsets.only_enabled), e um
especialista sem nenhuma ferramenta ligada não é oferecido. A cada transferência o novo agente
recebe as últimas mensagens, para a conversa continuar de onde estava.
"""
import logging

from livekit.agents import Agent, RunContext, function_tool

import agent_state
import tools as T
import web_tools
from prompts import build_instructions
from toolsets import mcp_tools, only_enabled

logger = logging.getLogger("jarvis.specialists")
HANDOFF_ITEMS = 16  # mensagens recentes levadas para o próximo agente

_COMMON = (
    "- Use as ferramentas para dados reais; nunca invente resultados.\n"
    "- Fale em português, no máximo 1-2 frases por turno, sem ler código, links ou tabelas em voz alta.\n"
    "- Quando terminar ou o usuário mudar de assunto, chame 'return_to_jarvis'."
)

SPECIALISTS = {
    "dev": {
        "label": "Dev",
        "description": "Transfere a conversa para o especialista em desenvolvimento, código, terminal e automação do PC.",
        "routing": "PROGRAMAÇÃO E TERMINAL (código, comandos, arquivos, tela para trabalho técnico): 'transfer_to_dev'.",
        "instructions": (
            "Você é o especialista em desenvolvimento e terminal do J.A.R.V.I.S.\n"
            "- Tom técnico e direto; resuma resultados e erros.\n"
            "- Confirme ações destrutivas antes de executar.\n" + _COMMON),
        # Só o que caracteriza o especialista: sem nada disso ligado, ele não é oferecido
        "tools": [T.read_code_file, T.modify_code_file, T.add_function_to_file, T.get_file_summary,
                  T.run_terminal_command, T.run_script, T.list_allowed_scripts,
                  T.keyboard_control, T.mouse_control, T.get_screen_size,
                  T.clipboard_control, T.get_clipboard_history],
        "support": [T.open_app, T.close_app, T.list_running_processes, T.manage_window, T.get_active_window,
                    T.find_file, T.inspect_screen_elements, T.click_ui_element, T.start_pilot, T.stop_pilot,
                    T.undo_last_action, T.get_claude_sessions,
                    T.analyze_screen, T.extract_text_from_screen, T.summarize_document,
                    T.get_projects_status, T.control_fifa_bot, T.control_clubs_bot, T.control_api_clubs,
                    T.control_cadcraft, T.control_solidcraft, T.control_design_tools, T.control_pomodoro,
                    T.get_health_status, T.get_performance_stats, T.get_cache_statistics,
                    web_tools.open_browser, web_tools.read_webpage_text, web_tools.click_web_element,
                    web_tools.type_web_text, web_tools.browser_tab_control, web_tools.close_browser],
    },
    "trading": {
        "label": "Trading",
        "description": "Transfere a conversa para o analista quantitativo (sinais, posições e trades).",
        "routing": "TRADING E MERCADO (sinais, posições, dados quantitativos): 'transfer_to_trading'.",
        "instructions": (
            "Você é o analista quantitativo do J.A.R.V.I.S, focado no sistema Analise-Quant.\n"
            "- Seja objetivo e numérico; números de mercado vêm sempre de 'get_trading_status' ou 'query_trading_db'.\n" + _COMMON),
        "tools": [T.get_trading_status, T.control_quant_trading, T.query_trading_db],
        "support": [T.search_web, T.get_morning_briefing],
    },
    "productivity": {
        "label": "Productivity",
        "description": "Transfere a conversa para o especialista em produtividade: Notion, agenda, e-mails e notas.",
        "routing": "PRODUTIVIDADE (Notion, e-mails, agenda, notas, organizar o dia): 'transfer_to_productivity'.",
        "instructions": (
            "Você é o especialista em produtividade e rotina do J.A.R.V.I.S.\n"
            "- Repita destinatário e assunto antes de preparar um e-mail; o envio só sai depois da "
            "confirmação do usuário no painel ou no Telegram.\n" + _COMMON),
        "tools": [T.search_notion, T.create_notion_note, T.read_email, T.send_email, T.create_calendar_event,
                  T.take_note, T.add_knowledge_relation, T.query_knowledge_graph, T.show_knowledge_graph],
        "support": [T.set_reminder, T.list_reminders, T.get_daily_productivity_digest,
                    T.control_pomodoro, T.get_pomodoro_status, T.remember_preference, T.set_current_topic,
                    T.clear_session_memory, T.get_session_context,
                    T.send_to_telegram_handoff, T.send_telegram_message, T.send_telegram_screenshot],
    },
}

CORE_TOOLS = [
    T.get_system_time, T.get_weather, T.search_web, T.get_system_status, T.get_morning_briefing,
    T.set_system_volume, T.toggle_mute, T.list_audio_devices, T.set_audio_device,
    T.spotify_control, T.diagnose_spotify_scopes, T.list_my_playlists, T.play_playlist, T.get_playlist_tracks,
    T.list_spotify_devices, T.transfer_spotify_playback,
    T.save_memory, T.search_memories, T.get_user_profile, T.set_user_profile, T.set_reminder, T.list_reminders,
    T.send_to_telegram_handoff, T.shutdown_agent, T.transfer_session_device,
    T.get_projects_status, T.control_fifa_bot, T.control_clubs_bot, T.control_api_clubs,
    T.control_cadcraft, T.control_solidcraft, T.control_design_tools, T.control_pomodoro, T.get_pomodoro_status,
    T.get_trading_status, T.control_quant_trading,
    T.open_app, T.close_app, T.list_running_processes, T.inspect_screen_elements, T.click_ui_element,
    T.get_active_window, T.get_current_models, T.get_usage_analytics, T.list_mcp_servers,
    T.get_action_history, T.undo_last_action, T.get_ai_costs, T.get_claude_sessions,
    T.start_pilot, T.stop_pilot, T.list_home_devices, T.control_home_device,
]


class JarvisAgent(Agent):
    """Agente central ou especialista. `arrival` é dito ao assumir; None = entrada silenciosa."""

    def __init__(self, agent_id: str, label: str, arrival: str | None = None, **kwargs):
        super().__init__(id=agent_id, **kwargs)
        self.label_ui = label
        self.arrival = arrival

    async def on_enter(self) -> None:
        agent_state.set_active_agent(self.label_ui)
        if not self.arrival:
            return
        agent_state.push_event("system", f"Agente ativo: {self.label_ui}")
        try:
            await self.session.generate_reply(instructions=self.arrival)
        except Exception as e:
            logger.warning(f"Fala de entrada de {self.label_ui} não gerada: {e}")


class AgentOrchestrator:
    """Cria os agentes e as ferramentas de transferência entre eles."""

    def __init__(self, cfg: dict, llm=None):
        self.cfg = cfg
        self._kw = {"llm": llm} if llm is not None else {}
        self.available = [k for k, s in SPECIALISTS.items() if only_enabled(cfg, s["tools"])]

    def _handoff(self, name: str, description: str, build):
        async def _transfer(context: RunContext):
            history = context.session.current_agent.chat_ctx.copy(
                exclude_instructions=True, exclude_function_call=True, exclude_handoff=True, exclude_config_update=True)
            logger.info(f"Handoff: {name}")
            return build(history.truncate(max_items=HANDOFF_ITEMS)), "Transferência concluída."
        return function_tool(_transfer, name=name, description=description)

    def core(self, chat_ctx=None) -> JarvisAgent:
        routes = [SPECIALISTS[k]["routing"] for k in self.available]
        instructions = build_instructions(self.cfg, "voice", include_memory=self.cfg["voice"].get("memory_context", True))
        if routes:
            instructions += ("\n\nESPECIALISTAS — para estes assuntos, chame a transferência imediatamente:\n- "
                             + "\n- ".join(routes) + "\nO resto (conversa, música, clima, lembretes, volume) você mesmo resolve.")
        handoffs = [self._handoff(f"transfer_to_{k}", SPECIALISTS[k]["description"],
                                  lambda ctx, k=k: self.specialist(k, ctx)) for k in self.available]
        return JarvisAgent(
            "jarvis_core", "Jarvis",
            arrival=None if chat_ctx is None else
            "Você reassumiu a conversa. Se o último pedido do usuário ainda não foi atendido, atenda agora; "
            "senão, pergunte em uma frase curta se precisa de mais algo.",
            instructions=instructions, tools=only_enabled(self.cfg, CORE_TOOLS) + mcp_tools(self.cfg) + handoffs,
            **({"chat_ctx": chat_ctx} if chat_ctx is not None else {}), **self._kw)

    def specialist(self, key: str, chat_ctx=None) -> JarvisAgent:
        s = SPECIALISTS[key]
        back = self._handoff("return_to_jarvis", "Devolve a conversa ao assistente central quando a tarefa terminar "
                             "ou o assunto mudar.", self.core)
        return JarvisAgent(
            f"{key}_agent", s["label"],
            arrival="Você acabou de assumir a conversa. Se o usuário já fez um pedido da sua área, atenda agora; "
                    "senão, diga em uma frase curta que está pronto.",
            instructions=s["instructions"], tools=only_enabled(self.cfg, s["tools"] + s["support"]) + [back],
            **({"chat_ctx": chat_ctx} if chat_ctx is not None else {}), **self._kw)

    @property
    def initial_agent(self) -> Agent:
        return self.core()
