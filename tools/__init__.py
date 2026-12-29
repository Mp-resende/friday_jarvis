# Fachada principal do pacote de ferramentas (Tools) do Jarvis
# Mantém retrocompatibilidade completa com a estrutura legada.

from tools.base import (
    session_memory,
    resolve_path,
    get_current_models,
    _get_llm_model_with_fallback,
    _get_embedding_model_with_fallback,
    _get_genai_client,
    _get_mem0,
    _get_notion
)

from tools.integrations import (
    get_weather,
    search_web,
    get_morning_briefing,
    get_trading_status,
    control_quant_trading,
    control_fifa_bot,
    control_clubs_bot,
    control_api_clubs,
    control_cadcraft,
    control_solidcraft,
    control_design_tools,
    get_projects_status,
    shutdown_agent,
    transfer_session_device,
    query_trading_db
)

from tools.system import (
    open_app,
    close_app,
    list_running_processes,
    manage_window,
    find_file,
    run_script,
    list_allowed_scripts,
    clipboard_control
)

from tools.hardware import (
    get_system_status,
    get_system_time,
    set_system_volume,
    toggle_mute,
    keyboard_control,
    mouse_control,
    get_screen_size,
    list_audio_devices,
    set_audio_device
)

from tools.media import (
    spotify_control,
    diagnose_spotify_scopes,
    list_my_playlists,
    play_playlist,
    get_playlist_tracks,
    list_spotify_devices,
    transfer_spotify_playback,
    available_devices
)

from tools.communication import (
    send_email,
    read_email,
    search_notion,
    create_notion_note,
    create_calendar_event,
    send_telegram_message,
    send_telegram_screenshot,
    send_to_telegram_handoff
)

from tools.ai_vision import (
    analyze_screen,
    extract_text_from_screen,
    inspect_screen_elements,
    click_ui_element,
    summarize_document,
    read_code_file,
    modify_code_file,
    add_function_to_file,
    get_file_summary
)

from tools.memory import (
    save_memory,
    search_memories,
    get_session_context,
    remember_preference,
    set_current_topic,
    clear_session_memory,
    set_user_profile,
    get_user_profile,
    get_all_user_profile,
    get_all_memories,
    take_note,
    set_reminder,
    list_reminders,
    add_knowledge_relation,
    query_knowledge_graph,
    show_knowledge_graph,
    get_daily_productivity_digest,
    backup_database
)

from tools.pomodoro import (
    control_pomodoro,
    get_pomodoro_status
)

from tools.infrastructure import (
    get_health_status,
    get_performance_stats,
    get_usage_analytics,
    get_cache_statistics,
    list_mcp_servers
)

from tools.home import list_home_devices, control_home_device
from tools.assistant import (
    start_pilot,
    stop_pilot,
    get_action_history,
    undo_last_action,
    get_ai_costs,
    get_claude_sessions
)

from tools.system import run_terminal_command, get_clipboard_history, get_active_window, get_active_window_info

__all__ = [
    "session_memory",
    "resolve_path",
    "get_current_models",
    "_get_llm_model_with_fallback",
    "_get_embedding_model_with_fallback",
    "_get_genai_client",
    "_get_mem0",
    "_get_notion",
    "get_weather",
    "search_web",
    "get_morning_briefing",
    "get_trading_status",
    "control_quant_trading",
    "control_fifa_bot",
    "control_clubs_bot",
    "control_api_clubs",
    "control_cadcraft",
    "control_solidcraft",
    "control_design_tools",
    "get_projects_status",
    "query_trading_db",
    "shutdown_agent",
    "transfer_session_device",
    "open_app",
    "close_app",
    "list_running_processes",
    "manage_window",
    "find_file",
    "run_script",
    "list_allowed_scripts",
    "clipboard_control",
    "get_system_status",
    "get_system_time",
    "set_system_volume",
    "toggle_mute",
    "keyboard_control",
    "mouse_control",
    "get_screen_size",
    "list_audio_devices",
    "set_audio_device",
    "spotify_control",
    "diagnose_spotify_scopes",
    "list_my_playlists",
    "play_playlist",
    "get_playlist_tracks",
    "list_spotify_devices",
    "transfer_spotify_playback",
    "available_devices",
    "send_email",
    "read_email",
    "search_notion",
    "create_notion_note",
    "create_calendar_event",
    "send_telegram_message",
    "send_telegram_screenshot",
    "send_to_telegram_handoff",
    "analyze_screen",
    "extract_text_from_screen",
    "inspect_screen_elements",
    "click_ui_element",
    "summarize_document",
    "read_code_file",
    "modify_code_file",
    "add_function_to_file",
    "get_file_summary",
    "save_memory",
    "search_memories",
    "get_session_context",
    "remember_preference",
    "set_current_topic",
    "clear_session_memory",
    "set_user_profile",
    "get_user_profile",
    "get_all_user_profile",
    "get_all_memories",
    "take_note",
    "set_reminder",
    "list_reminders",
    "add_knowledge_relation",
    "query_knowledge_graph",
    "show_knowledge_graph",
    "get_daily_productivity_digest",
    "backup_database",
    "control_pomodoro",
    "get_pomodoro_status",
    "get_health_status",
    "get_performance_stats",
    "get_usage_analytics",
    "get_cache_statistics",
    "list_mcp_servers",
    "run_terminal_command",
    "get_clipboard_history",
    "get_active_window",
    "get_active_window_info",
    "list_home_devices",
    "control_home_device",
    "start_pilot",
    "stop_pilot",
    "get_action_history",
    "undo_last_action",
    "get_ai_costs",
    "get_claude_sessions"
]
