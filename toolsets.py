"""Grupos de ferramentas da voz — fonte única usada pelo modo monolítico e pelos especialistas.

Uma ferramenta fica disponível se ao menos um grupo que a contém estiver ligado na aba Config.
"""
import logging

import tools as T
import web_tools

logger = logging.getLogger("jarvis.toolsets")

TOOLSETS = {
    "core": [T.get_system_time, T.get_weather, T.search_web, T.get_system_status,
             T.get_morning_briefing, T.shutdown_agent, T.transfer_session_device,
             T.get_action_history, T.undo_last_action, T.get_ai_costs, T.get_claude_sessions],
    "audio": [T.set_system_volume, T.toggle_mute, T.list_audio_devices, T.set_audio_device],
    "spotify": [T.spotify_control, T.diagnose_spotify_scopes, T.list_my_playlists, T.play_playlist, T.get_playlist_tracks,
                T.list_spotify_devices, T.transfer_spotify_playback],
    "memory": [T.save_memory, T.search_memories, T.set_user_profile, T.get_user_profile,
               T.set_reminder, T.list_reminders, T.get_daily_productivity_digest],
    "apps": [T.open_app, T.close_app, T.list_running_processes, T.manage_window, T.get_active_window, T.find_file,
             T.inspect_screen_elements, T.click_ui_element,
             web_tools.open_browser, web_tools.read_webpage_text, web_tools.click_web_element,
             web_tools.type_web_text, web_tools.browser_tab_control, web_tools.close_browser,
             T.control_fifa_bot, T.control_clubs_bot, T.control_api_clubs,
             T.control_cadcraft, T.control_solidcraft, T.control_design_tools, T.control_pomodoro, T.get_pomodoro_status, T.get_projects_status],
    "comms": [T.send_to_telegram_handoff, T.send_telegram_message, T.send_telegram_screenshot,
              T.read_email, T.send_email, T.search_notion, T.create_notion_note, T.create_calendar_event],
    "vision": [T.analyze_screen, T.extract_text_from_screen, T.inspect_screen_elements, T.summarize_document],
    "trading": [T.get_trading_status, T.control_quant_trading, T.query_trading_db],
    "dev": [T.read_code_file, T.modify_code_file, T.add_function_to_file, T.get_file_summary, T.run_terminal_command],
    "automation": [T.keyboard_control, T.mouse_control, T.get_screen_size, T.click_ui_element,
                   T.clipboard_control, T.get_clipboard_history, T.run_script,
                   T.list_allowed_scripts, T.control_pomodoro, T.control_fifa_bot],
    # Raramente usados por voz: ficam fora por padrão (menos ferramentas = setup mais leve)
    "extras": [T.take_note, T.add_knowledge_relation, T.query_knowledge_graph, T.show_knowledge_graph,
               T.get_session_context, T.remember_preference, T.set_current_topic, T.clear_session_memory,
               T.get_current_models, T.get_health_status, T.get_performance_stats,
               T.get_usage_analytics, T.get_cache_statistics],
    "pilot": [T.start_pilot, T.stop_pilot],
    "home": [T.list_home_devices, T.control_home_device],
    "mcp": [T.list_mcp_servers],
}


def _enabled_ids(cfg: dict) -> set:
    groups = cfg["voice"].get("tool_groups", {})
    return {id(t) for g, items in TOOLSETS.items() if groups.get(g, True) for t in items}


def only_enabled(cfg: dict, tool_list: list) -> list:
    """Mantém de `tool_list` só o que está em algum grupo ligado (sem repetir)."""
    allowed, out = _enabled_ids(cfg), []
    for t in tool_list:
        if id(t) in allowed:
            allowed.discard(id(t))
            out.append(t)
    return out


def mcp_tools(cfg: dict) -> list:
    if not cfg["voice"].get("tool_groups", {}).get("mcp", True):
        return []
    try:
        import mcp_client
        return mcp_client.get_livekit_mcp_tools()
    except Exception as e:
        logger.warning(f"[MCP] Falha ao carregar ferramentas MCP: {e}")
        return []


def select_tools(cfg: dict) -> list:
    """Todas as ferramentas ligadas (modo monolítico)."""
    return only_enabled(cfg, [t for items in TOOLSETS.values() for t in items]) + mcp_tools(cfg)
