"""
settings.py — Configurações editáveis do J.A.R.V.I.S (fonte única de verdade).

Persistidas em jarvis_settings.json. Lidas pelo agente de voz, pela API do
dashboard, pelo chat e pelo bot do Telegram. Editáveis pela interface (aba Config).
"""
import copy
import json
import os
import threading

_HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(_HERE, "jarvis_settings.json")
_lock = threading.Lock()

# Grupos de ferramentas que o agente de voz pode usar (ligáveis na interface)
TOOL_GROUPS = {
    "core": "Hora, clima, busca web e status do PC",
    "audio": "Volume, mudo e dispositivos de áudio",
    "spotify": "Controle do Spotify e playlists",
    "memory": "Memória permanente, perfil e lembretes",
    "apps": "Abrir/fechar programas, janelas e arquivos",
    "comms": "Telegram, e-mail, Notion e agenda",
    "vision": "Análise de tela e documentos (Gemini Vision)",
    "trading": "Sistema de trading Analise-Quant",
    "dev": "Ler e editar código, terminal somente leitura (especialista Dev)",
    "automation": "Teclado, mouse, área de transferência e scripts",
    "extras": "Grafo de conhecimento, notas rápidas, contexto da sessão, modelos em uso",
    "pilot": "Modo Piloto: usar mouse e teclado por você, com confirmação",
    "home": "Casa inteligente (Home Assistant)",
    "mcp": "Servidores MCP externos (Model Context Protocol em mcp_servers.json)",
}

VOICES = ["Charon", "Puck", "Kore", "Fenrir", "Aoede", "Leda", "Orus", "Zephyr"]

REALTIME_MODELS = [
    "gemini-2.5-flash-native-audio-latest",
    "gemini-3.8-live",  # exige atualizar_dependencias.bat
]

CHAT_MODELS = ["gemini-2.5-flash", "gemini-flash-latest", "gemini-flash-lite-latest", "gemini-2.5-pro"]

PILOT_MODELS = ["gemini-flash-lite-latest", "gemini-3.8-flash", "gemini-3.1-pro-preview"]

DEFAULTS = {
    "assistant": {
        "name": "J.A.R.V.I.S",
        "user_name": "Marcos",
        "user_title": "senhor",
        "language": "pt-BR",
        "personality": "mordomo britânico elegante, perspicaz e espirituoso",
        "response_style": "conciso",          # conciso | equilibrado | detalhado
        "extra_instructions": "",
        "city": "São Paulo",
        "active_window_context": True,   # informa ao Jarvis qual aplicativo está em foco
        "auto_memory": True,             # aprende fatos duradouros ao fim das conversas (memory_learner.py)
        "custom_vocabulary": "",         # termos próprios, siglas e nomes (linha ou vírgula)
    },
    "dictation": {
        "enabled": True,
        "hotkey": "CommandOrControl+Shift+D",
        "region_hotkey": "CommandOrControl+Shift+S",
        "auto_paste": True,
        "adapt_tone": True,
        "remove_fillers": True,
        "language": "pt-BR",
    },
    "voice": {
        "model": "gemini-2.5-flash-native-audio-latest",
        "voice": "Charon",
        "temperature": 0.4,
        "greeting_enabled": True,
        "greeting_text": "Cumprimente o usuário pelo nome em uma frase curta e diga que está online.",
        "vad_sensitivity": 0.5,          # 0.1 (menos sensível) .. 0.9 (mais sensível)
        "silence_ms": 600,               # pausa até considerar fim da fala
        "noise_cancellation": False,     # filtro BVC: só funciona se habilitado no projeto LiveKit Cloud
        "idle_timeout_min": 10,          # encerra a voz após N min sem conversa (0 = nunca)
        "wake_engine": "local",          # local ("Hey Jarvis", offline) | google (online, envia o áudio)
        "wake_threshold": 0.5,           # certeza mínima da ativação local (maior = menos disparos falsos)
        "announcements": True,           # fala avisos do Piloto e do Claude Code
        "memory_context": True,          # injeta perfil + memórias no início da sessão
        "multi_agent": True,             # orquestração multiagente com especialistas e handoffs
        "tool_groups": {**{k: k not in ("vision", "automation", "extras") for k in TOOL_GROUPS}, "mcp": True},
    },
    "chat": {
        "model": "gemini-2.5-flash",
        "temperature": 0.3,
        "max_output_tokens": 1024,
        "history_turns": 10,
    },
    "budget": {
        "limit_usd": 0,                  # limite mensal estimado (0 = sem limite)
        "block": True,                   # ao atingir, pausa o Gemini (o chat segue pela Groq)
    },
    "pilot": {
        "model": "gemini-flash-lite-latest",
        "max_steps": 20,
    },
    "claude": {
        "enabled": True,                 # avisos do Claude Code (exige claude_hook.py --install)
        "min_seconds": 60,               # só avisa que terminou se a tarefa durou isso
        "telegram": False,
    },
    "telegram": {
        "reminders": True,
        "trading_signals": True,
        "daily_report": True,
        "daily_report_hour": 9,
        "health_alerts": True,
        "project_alerts": True,          # avisa quando um bot ou servidor fecha sozinho
    },
    "system": {
        "autostart_agent": True,         # inicia o worker de voz junto com o Jarvis
        "autostart_telegram": True,      # inicia o bot do Telegram junto com o Jarvis
        "auto_restart": True,            # reinicia componentes que travarem
        "open_gui": "electron",          # electron | browser | none
        "shutdown_on_gui_close": False,  # fechar a janela encerra todo o Jarvis
        "auto_connect_voice": False,     # conecta a voz automaticamente ao abrir a interface
    },
    "ui": {
        "theme": "oled",                 # arc | oled | cyberpunk | matrix | blood | gold | void | stark | vibranium | ultron | aurora | mono | custom
        "avatar_style": "mascot",        # mascot (Mascote expressivo) | orb (Orbe sci-fi)
        "pure_black": True,              # modo dark preto absoluto (#000000 OLED) com cores que destacam
        "contrast": "vivid",             # soft | medium | vivid (destaque das bordas e linhas luminosas)
        "accent": "#00f2fe",
        "accent2": "#9b51e0",
        "bg": "#000000",                 # cor de fundo personalizada
        "background": "nebula",          # nebula | grid | deep | solid
        "glass_blur": 18,
        "glass_opacity": 0.65,
        "radius": 16,
        "scale": 100,                    # % de zoom da interface
        "density": "comfortable",        # compact | comfortable | spacious
        "font": "Sora",
        "performance_mode": "auto",      # auto | off (visual completo) | on (leve)
        "animations": True,
        "particles": True,
        "scanlines": False,
        "sounds": True,
        "boot_animation": True,
        "show_captions": True,
        "refresh_seconds": 5,
        "start_panel": "core",
        "quick_actions": ["voice", "chat", "spotify_toggle", "mute", "screenshot", "briefing"],
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load() -> dict:
    """Retorna as configurações atuais (defaults + arquivo)."""
    with _lock:
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {}
    return _deep_merge(DEFAULTS, data)


def save(partial: dict) -> dict:
    """Mescla `partial` nas configurações atuais e grava em disco (escrita atômica)."""
    merged = _deep_merge(load(), partial or {})
    with _lock:
        tmp = SETTINGS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(merged, f, ensure_ascii=False, indent=2)
        os.replace(tmp, SETTINGS_FILE)
    return merged


def reset(section: str | None = None) -> dict:
    """Volta aos padrões (tudo ou só uma seção)."""
    if section:
        current = load()
        current[section] = copy.deepcopy(DEFAULTS.get(section, {}))
        with _lock:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump(current, f, ensure_ascii=False, indent=2)
        return current
    with _lock:
        try:
            os.remove(SETTINGS_FILE)
        except OSError:
            pass
    return load()


def get(path: str, default=None):
    """Acesso por caminho pontilhado: get('voice.voice')."""
    node = load()
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node


def parse_custom_vocabulary(raw) -> list[str]:
    """Normaliza vocabulário customizado (string separada por vírgula/linhas ou lista)."""
    if not raw:
        return []
    if isinstance(raw, (list, tuple)):
        items = [str(x).strip() for x in raw]
    else:
        import re
        items = [x.strip() for x in re.split(r"[,;\n]+", str(raw))]
    seen, out = set(), []
    for item in items:
        if item and item.lower() not in seen:
            seen.add(item.lower())
            out.append(item)
    return out


def meta() -> dict:
    """Opções disponíveis para a interface montar os seletores."""
    return {
        "tool_groups": TOOL_GROUPS,
        "voices": VOICES,
        "realtime_models": REALTIME_MODELS,
        "chat_models": CHAT_MODELS,
        "pilot_models": PILOT_MODELS,
    }
