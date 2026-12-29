# Friday Jarvis — Agent Instructions

**Friday Jarvis** is a voice-activated personal AI assistant built on [LiveKit Agents](https://livekit.io/agents) + Google Gemini. It exposes function tools from `tools/` and `web_tools.py`, plus the chat tools in `chat_executor.py`, across voice, Telegram, a web dashboard, and an Electron GUI.

## Architecture

| Layer | Location | Notes |
|-------|----------|-------|
| Voice Agent | [`agent.py`](agent.py) | Main entry point: session, model and idle shutdown |
| Tool Groups | [`toolsets.py`](toolsets.py) | Groups toggled in Config; the only place that maps tools to groups |
| Confirmations | [`confirmations.py`](confirmations.py) | E-mail and code edits run only after the user taps Confirm |
| Specialists | [`specialists.py`](specialists.py) | Multi-agent orchestrator (core + `dev`, `trading`, `productivity`; handoffs carry the recent chat) |
| Tool Modules | [`tools/`](tools/) | Core modules + 6 project adapters + `process_supervisor.py` (see below) |
| Action History | [`action_log.py`](action_log.py) | Log of actions with effects, and undo (files, memories, reminders, profile) |
| AI Costs | [`cost_tracker.py`](cost_tracker.py) | Meters every Gemini/Groq call by task; monthly limit. Prices in `model_config.json` |
| Pilot | [`pilot.py`](pilot.py) | Screen control loop. Safety rules live in code, not in the prompt; keep the protected-window list |
| Announcements | [`announcer.py`](announcer.py) | Spoken once: by the live voice session or by the local Windows voice |
| Claude Code | [`claude_hook.py`](claude_hook.py), [`claude_watch.py`](claude_watch.py) | Hooks → session states; never forwards conversation text |
| Auto Memory | [`memory_learner.py`](memory_learner.py) | Learns lasting facts after each conversation; secrets are redacted first |
| Wake Word | [`wake_word.py`](wake_word.py) | Local "Hey Jarvis" (openWakeWord); never falls back to cloud recognition on its own |
| Web Automation | [`web_tools.py`](web_tools.py) | Playwright browser automation tools |
| Chat Executor | [`chat_executor.py`](chat_executor.py) | Text-chat tools with Gemini + Groq fallback |
| Telegram Bot | [`telegram_agent.py`](telegram_agent.py) | Parallel interface via Telegram |
| Dashboard API | [`dashboard_server.py`](dashboard_server.py) | HTTP/HTTPS REST on `PORT` (`8002`) and `HTTPS_PORT` (`8003`) |
| Electron GUI | [`jarvis-gui/`](jarvis-gui/) | Desktop app wrapping the dashboard |
| Web Dashboard | [`dashboard/`](dashboard/) | Static HTML/CSS/JS front-end |

### Tool Modules (`tools/`)

| Module | Responsibility |
|--------|---------------|
| `base.py` | Shared clients: Gemini, Notion, Spotify, SQLite semantic memory, model config |
| `system.py` | App/process management, clipboard & history, file search, terminal |
| `hardware.py` | CPU/RAM/battery, audio volume/devices, keyboard/mouse |
| `media.py` | Spotify playback, OAuth diagnostics, and playlist control |
| `communication.py` | Email, Notion, Google Calendar, Telegram |
| `ai_vision.py` | Screen capture, OCR, UI element inspection, code analysis/editing |
| `memory.py` | Persistent & session memory, reminders, Knowledge Graph, daily digest |
| `pomodoro.py` | Pomodoro timer integration |
| `infrastructure.py` | Health monitoring, performance stats, analytics, cache stats, MCP listing |
| `integrations.py` | Web search, weather, trading system, FIFA/Clubs/CADCraft/SolidCraft tools |
| `home.py` | Home Assistant over REST; locks, gates, alarms and scripts need confirmation |
| `assistant.py` | Voice tools for Pilot, history/undo, AI costs and Claude Code |
| `project_info.py` | Read-only data for the Projects tab: activity, last error, uptime and Git state (Git runs in the background) |
| `projects.py` | Project control for chat and Telegram (`control_project`): action allowlist and confirmations. Voice uses the `control_*` tools |
| `process_supervisor.py` & `*_adapter.py` | Lifecycle & adapters (`fifa`, `clubs`, `api_clubs`, `quant`, `cadcraft`, `solidcraft`) |

## Running the Project

```bat
# Full stack (recommended)
run_jarvis.bat

# Console-only (no Electron/LiveKit)
jarvis_console.bat

# Wake-word listener only
iniciar_ouvinte.bat

# Dashboard API only (porta definida por PORT no .env, hoje 8002)
start_api.bat
```

Python virtual environment is at `venv/`. Activate with:
```powershell
.\venv\Scripts\Activate.ps1
```

## Key Conventions

- **Timezone**: Always use São Paulo timezone via [`timezone_utils.py`](timezone_utils.py). Never use `datetime.now()` directly.
- **Environment variables**: All secrets in `.env` (loaded via `python-dotenv`). Never hardcode credentials.
- **Tool registration**: export new tools in `tools/__init__.py`, add them to a group in `toolsets.py` and to an agent in `specialists.py`. If a chat tool has no side effects, list it in `_READ_ONLY` (`chat_executor.py`).
- **Sensitive actions**: go through `confirmations.request`; never execute directly from a tool.
- **AI calls**: use `tools.base` clients and wrap them in `cost_tracker.task("name")`.
- **Undo**: when an action can be reversed, log it with `action_log.record(..., undo=...)`.
- **Shell**: never pass model text to `cmd`; use `os.startfile` or argument lists.
- **Tests**: `python -m pytest tests` before committing.
- **Error handling**: log with `logging`; diagnostics live in [`health_check.py`](health_check.py).
- **Caching**: Use [`cache_utils.py`](cache_utils.py) for expensive API calls.

## Important Documentation

- [FUNCIONALIDADES.md](FUNCIONALIDADES.md) — Complete feature list (37+ functionalities)
- [SPOTIFY_SETUP_GUIDE.md](SPOTIFY_SETUP_GUIDE.md) — Spotify OAuth setup
- [docs/historico/](docs/historico/) — old reports, kept only as history

## Common Pitfalls

- Spotify OAuth requires a running redirect server on `http://127.0.0.1:8080/callback` — see [`SPOTIFY_SETUP_GUIDE.md`](SPOTIFY_SETUP_GUIDE.md).
- The `model_config.json` controls LLM fallback order; edit it to change model priority without touching code.
- `launch_api.py` patches `sys.path` at startup to inject venv site-packages — do not run `dashboard_server.py` directly in production.
