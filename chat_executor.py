"""
Chat Executor — ferramentas reais do chat escrito (dashboard) via Automatic Function Calling do Gemini.
As funções reutilizam os mesmos módulos do agente de voz, então o comportamento é idêntico.
"""
import os
import time
import psutil
import logging
import functools

import action_log
import cost_tracker
from timezone_utils import get_now_brasilia
from tools.base import add_memory, search_memory, tg_send, user_profile, log_tool
from tools.hardware import set_volume_level, toggle_system_mute
from tools.integrations import fetch_weather, _ddg_search
from tools.memory import create_reminder
from tools.system import launch_app_by_name, search_files, get_active_window_info
from tools import media

logger = logging.getLogger(__name__)


def get_system_time() -> str:
    """Retorna data e hora atuais no horário de Brasília."""
    now = get_now_brasilia()
    return now.strftime("%d/%m/%Y %H:%M:%S (Brasília)")


def get_system_status() -> str:
    """Retorna uso de CPU, memória RAM, disco e bateria do computador."""
    cpu = psutil.cpu_percent(interval=0.2)
    ram = psutil.virtual_memory()
    disk = psutil.disk_usage(os.path.abspath(os.sep))
    batt = psutil.sensors_battery()
    bat = f"{batt.percent}%{' (carregando)' if batt.power_plugged else ''}" if batt else "desktop"
    return (f"CPU {cpu}%, RAM {ram.percent}% ({ram.used / 2**30:.1f}/{ram.total / 2**30:.1f} GB), "
            f"disco {disk.percent}%, bateria {bat}.")


def get_weather(city: str = "") -> str:
    """Consulta o clima atual de uma cidade (padrão: cidade configurada)."""
    if not city:
        import settings
        city = settings.get("assistant.city", "São Paulo")
    return fetch_weather(city) or f"Não consegui obter o clima de {city} agora."


def search_web(query: str) -> str:
    """Pesquisa na internet (DuckDuckGo) e retorna os principais resultados com links."""
    return _ddg_search(query)


def set_system_volume(level: int) -> str:
    """Define o volume do Windows de 0 a 100."""
    return f"Volume definido para {set_volume_level(level)}%."


def toggle_mute() -> str:
    """Silencia ou restaura o áudio do Windows."""
    muted = toggle_system_mute()
    return "Áudio alternado." if muted is None else ("Áudio silenciado." if muted else "Áudio restaurado.")


def spotify_control(action: str, query: str = "", value: int = -1) -> str:
    """Controla o Spotify. action: play, pause, next, previous, now_playing, volume (value 0-100),
    play_track (query = música/artista), play_playlist (query = nome da playlist)."""
    return media.command(action, query, None if value < 0 else value)


def set_reminder(description: str, minutes: int = 0, at_time: str = "") -> str:
    """Cria um lembrete. Use minutes (daqui a N minutos) OU at_time ('HH:MM' ou 'AAAA-MM-DD HH:MM')."""
    when = create_reminder(description, minutes, at_time)
    return f"Lembrete agendado para {when}: {description}"


def list_reminders() -> str:
    """Lista os lembretes pendentes."""
    from tools.base import db_connect
    with db_connect() as conn:
        rows = conn.execute("SELECT description, remind_at FROM reminders WHERE is_done=0 ORDER BY remind_at LIMIT 15").fetchall()
    return "\n".join(f"- {r[1]}: {r[0]}" for r in rows) if rows else "Nenhum lembrete pendente."


def save_memory(info: str) -> str:
    """Salva permanentemente um fato, preferência ou informação que o usuário pediu para lembrar."""
    add_memory(info)
    return f"Memorizado: {info}"


def search_memories(query: str) -> str:
    """Busca nas memórias permanentes do usuário por significado."""
    res = search_memory(query, 6)
    return "\n".join(f"- {r['content']}" for r in res) if res else "Nenhuma memória relacionada."


def open_app(app_name: str) -> str:
    """Abre um aplicativo do Windows (ex.: chrome, spotify, vscode, calculadora, notepad)."""
    return launch_app_by_name(app_name)


def find_file(query: str) -> str:
    """Procura arquivos/pastas pelo nome no Desktop, Documentos, Downloads e projetos."""
    found = search_files(query)
    return "\n".join(found) if found else "Nenhum arquivo encontrado."


def send_telegram_message(message: str) -> str:
    """Envia uma mensagem para o Telegram do usuário."""
    ok, detail = tg_send(message)
    return "Mensagem enviada ao Telegram." if ok else f"Falha ao enviar: {detail}"


def get_user_profile() -> str:
    """Retorna os dados de perfil permanentes do usuário."""
    prof = user_profile()
    return "\n".join(f"{k}: {v}" for k, v in prof.items()) if prof else "Perfil vazio."


CHAT_TOOLS = [
    get_system_time, get_system_status, get_weather, search_web,
    set_system_volume, toggle_mute, spotify_control,
    set_reminder, list_reminders, save_memory, search_memories, get_user_profile,
    open_app, find_file, send_telegram_message,
]


def send_screenshot_to_telegram() -> str:
    """Tira um print da tela do computador e envia ao Telegram do usuário."""
    from tools.base import take_screenshot_to_telegram
    ok, detail = take_screenshot_to_telegram()
    return "Print enviado ao Telegram." if ok else f"Falha: {detail}"


def get_trading_status() -> str:
    """Status do sistema de trading Analise-Quant (sinais recentes e operações)."""
    import asyncio
    from tools.integrations import get_trading_status as _t
    return asyncio.run(_t(None))


def list_running_processes() -> str:
    """Lista os programas que mais consomem memória no computador."""
    procs = sorted(
        (p.info for p in psutil.process_iter(["name", "memory_percent"]) if p.info.get("name")),
        key=lambda x: x.get("memory_percent") or 0, reverse=True)[:12]
    return "\n".join(f"- {p['name']}: {p['memory_percent']:.1f}% RAM" for p in procs)


def get_active_window() -> str:
    """Retorna o aplicativo e o título da janela atualmente em foco no Windows."""
    info = get_active_window_info()
    if not info.get("title") and not info.get("process"):
        return "Nenhuma janela ativa detectada."
    return f"Janela em foco: '{info.get('title')}' (processo: {info.get('process') or 'desconhecido'}, categoria: {info.get('category')})."


def start_pilot(goal: str) -> str:
    """Modo Piloto: usa mouse e teclado, passo a passo, para cumprir um objetivo em programas ou sites. Só quando o
    usuário pedir o piloto ou uma tarefa na tela sem ferramenta própria. Começa após o usuário confirmar."""
    from tools.assistant import request_pilot
    return request_pilot(goal)


def stop_pilot() -> str:
    """Para o Piloto imediatamente."""
    import pilot
    return pilot.stop()


def get_action_history(limit: int = 10) -> str:
    """Lista as últimas ações que o Jarvis executou."""
    from tools.assistant import history_text
    return history_text(limit)


def undo_last_action() -> str:
    """Desfaz a última ação reversível (memória, lembrete, perfil ou edição de arquivo)."""
    from tools.assistant import undo_last
    return undo_last()


def get_ai_costs() -> str:
    """Gasto estimado de IA no mês, por tarefa, e o limite definido."""
    return cost_tracker.summary()


def get_claude_sessions() -> str:
    """Mostra o que as sessões do Claude Code neste PC estão fazendo."""
    import claude_watch
    return claude_watch.summary()


def list_home_devices(query: str = "") -> str:
    """Lista dispositivos da casa inteligente e seus estados (Home Assistant). query filtra pelo nome."""
    from tools.home import list_devices
    return list_devices(query)


def control_home_device(device: str, action: str, value: str = "") -> str:
    """Controla um dispositivo da casa pelo nome ('todas as luzes' também vale). action: ligar, desligar, alternar,
    abrir, fechar, parar, trancar, destrancar, tocar, pausar, brilho, temperatura, volume, posicao, cor (com value).
    Fechaduras, portões, alarmes e scripts só rodam após o usuário confirmar."""
    from tools.home import control
    return control(device, action, value)


def get_projects_status() -> str:
    """Lista os projetos do usuário e mostra quais estão abertos (🟢) ou parados (⚪)."""
    from tools.projects import status_text
    return status_text()


def control_project(project: str, action: str, extra_data: str = "") -> str:
    """Controla um projeto do usuário. extra_data: objeto JSON em texto. project e actions:
    fifa_bot: start, shutdown, get_status, open_packages {"qtd":5}, run_dme_queue, run_daily_dmes, stop_task,
    clear_dme_queue, add_dme {"dme_nome":"","qtd":1}, inspect, diagnostico, galeria_clube, galeria_ranking,
    galeria_simular {"set_id":90,"alvo":"S"}, galeria_comprar {"set_id":90,"alvo":"S","teto":18000}, galeria_revender.
    bot_clubs: status, start, stop, stats. api_clubs: status, start, stop, sync, artilharia, ultimas_partidas {"limit":5}.
    pomodoro: status, open, start {"tarefa":"","categoria":""}, pause, reset, finish, shutdown.
    analise_quant: status, start, shutdown, run_screener, analisar {"ticker":"PETR4"}, carteira, scheduler_status.
    cadcraft: status, start, stop, command_line {"text":"line 0,0 100,0"}, save {"path":""}. solidcraft, gerador_solar (projetos solares), copiloto (CADCraft): status, start, stop."""
    from tools.projects import control
    return control(project, action, extra_data)


_GROUPED = {"apps": [get_projects_status, control_project], "pilot": [start_pilot, stop_pilot], "home": [list_home_devices, control_home_device]}

CHAT_TOOLS += [send_screenshot_to_telegram, get_trading_status, list_running_processes, get_active_window,
               get_action_history, undo_last_action, get_ai_costs, get_claude_sessions]


# Só leitura: podem rodar de novo se um modelo falhar no meio. Todo o resto (inclusive MCP) tem efeito.
_READ_ONLY = {"get_system_time", "get_system_status", "get_weather", "search_web", "list_reminders", "search_memories",
              "get_user_profile", "find_file", "get_trading_status", "list_running_processes", "get_active_window",
              "get_action_history", "get_ai_costs", "get_claude_sessions", "list_home_devices", "get_projects_status"}


def _has_effect(name: str, kwargs: dict) -> bool:
    if name == "control_project":
        from tools.projects import is_read_only
        return not is_read_only(kwargs.get("project", ""), kwargs.get("action", ""))
    return name not in _READ_ONLY


def _tracked(fn, effects: list):
    """Envolve a ferramenta para medir o uso e lembrar as ações com efeito já executadas neste pedido."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        start, ok, result = time.time(), False, "falhou"
        try:
            result = fn(*args, **kwargs)
            ok = True
            return result
        except Exception as e:
            result = f"falhou: {e}"
            raise
        finally:
            if _has_effect(fn.__name__, kwargs):
                effects.append(f"{fn.__name__}: {result}")
                action_log.record_tool(fn.__name__, kwargs, result, ok)
            log_tool(fn.__name__, (time.time() - start) * 1000, ok)
    return wrapper


def _with_done(message: str, effects: list) -> str:
    """Na nova tentativa o modelo só relata o que já foi feito; repetir duplicaria lembretes e mensagens."""
    if not effects:
        return message
    return (f"{message}\n\n[Sistema: estas ações JÁ foram executadas para este pedido; apenas informe o resultado, "
            "e diga o que tiver ficado faltando]\n- " + "\n- ".join(effects))


def run_chat(message: str, history: list | None = None, channel: str = "chat") -> dict:
    """Responde uma mensagem (chat do painel ou Telegram) com fallback entre modelos.
    history: [{'role': 'user'|'assistant', 'content': str}, ...]. Retorna {'reply', 'model'}."""
    token = action_log.channel.set(channel)
    try:
        with cost_tracker.task(channel):
            return _run_chat(message, history, channel)
    finally:
        action_log.channel.reset(token)


def _run_chat(message: str, history: list | None, channel: str) -> dict:
    import settings
    from google.genai import types as gt
    from prompts import build_instructions
    from tools.base import _get_genai_client, chat_model_candidates, log_activity
    from api_manager import is_quota_error, rotate_google_key, get_groq_api_key
    from groq_client import call_groq_chat

    cfg = settings.load()
    c = cfg["chat"]
    contents = []
    raw_history = (history or [])[-int(c.get("history_turns", 10)) * 2:]
    for msg in raw_history:
        text = str(msg.get("content", "")).strip()
        if text:
            contents.append(gt.Content(role="user" if msg.get("role") == "user" else "model",
                                       parts=[gt.Part.from_text(text=text)]))

    instructions = build_instructions(cfg, channel)
    groups = cfg.get("voice", {}).get("tool_groups", {})
    active_tools = CHAT_TOOLS + [t for g, items in _GROUPED.items() if groups.get(g, True) for t in items]
    if cfg.get("voice", {}).get("tool_groups", {}).get("mcp", True):
        try:
            import mcp_client
            active_tools.extend(mcp_client.get_chat_mcp_tools())
        except Exception as e:
            logger.warning(f"[MCP] Falha ao carregar ferramentas MCP no chat: {e}")

    effects: list = []
    active_tools = [_tracked(t, effects) for t in active_tools]
    config = gt.GenerateContentConfig(
        system_instruction=instructions,
        temperature=float(c.get("temperature", 0.3)),
        max_output_tokens=int(c.get("max_output_tokens", 1024)),
        tools=active_tools,
        automatic_function_calling=gt.AutomaticFunctionCallingConfig(maximum_remote_calls=6),
    )
    client = _get_genai_client()
    last_err = None

    # 1. Tentativas com Gemini (com rotação de chaves se houver erro de cota 429)
    for model in chat_model_candidates(c.get("model")):
        for attempt in range(2):
            try:
                cfg_model = config.model_copy(update={"tools": None}) if effects else config
                turn = gt.Content(role="user", parts=[gt.Part.from_text(text=_with_done(message, effects))])
                if model.startswith("gemini-2.5-flash"):
                    cfg_model = cfg_model.model_copy(update={"thinking_config": gt.ThinkingConfig(thinking_budget=0)})
                resp = client.models.generate_content(model=model, contents=contents + [turn], config=cfg_model)
                text = (resp.text or "").strip()
                if text:
                    log_activity()
                    return {"reply": text, "model": model}
                last_err = RuntimeError("resposta vazia")
            except Exception as e:
                logger.warning(f"[CHAT] Modelo {model} (tentativa {attempt + 1}) falhou: {e}")
                last_err = e
                if attempt == 0 and is_quota_error(e) and rotate_google_key(f"chat quota em {model}"):
                    client = _get_genai_client()
                    continue
                break

    # 2. Se o Gemini esgotou (ou falhou em todos os modelos e chaves), tenta Groq
    if get_groq_api_key():
        logger.warning("[CHAT] Modelos Gemini esgotados ou indisponíveis. Acionando fallback gratuito para Groq (GPT-OSS)...")
        try:
            messages_for_groq = list(raw_history) + [{"role": "user", "content": _with_done(message, effects)}]
            groq_res = call_groq_chat(
                messages=messages_for_groq,
                system_instruction=instructions,
                tools=None if effects else active_tools,
                temperature=float(c.get("temperature", 0.3)),
                max_tokens=int(c.get("max_output_tokens", 1024)),
            )
            log_activity()
            return groq_res
        except Exception as groq_err:
            logger.error(f"[CHAT] Fallback da Groq também falhou: {groq_err}")
            last_err = groq_err

    if effects:
        return {"reply": "Não consegui redigir a resposta completa. O que foi executado:\n- " + "\n- ".join(effects), "model": "local"}
    raise RuntimeError(f"Todos os modelos (Gemini e Groq) falharam: {last_err}")
