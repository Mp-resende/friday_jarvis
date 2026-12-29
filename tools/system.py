import os
import re
import glob
import json
import shlex
import shutil
import time
import subprocess
import logging
from collections import deque
from typing import Optional
from tools._lk import function_tool, RunContext
from tools.base import off_loop
from tools.base import ANALISE_QUANT_PATH, resolve_path
from timezone_utils import get_now_brasilia

# Caminhos autorizados para automações
_BASE = os.path.dirname(os.path.dirname(__file__))
_USER_PROFILE = os.path.expanduser("~")
AUTOMATION_PATH = os.path.join(_USER_PROFILE, "Desktop", "atalhos de automação")
ALLOWED_SCRIPTS: dict = {}
CLIPBOARD_HISTORY_PATH = os.path.join(_BASE, "_clipboard_history.json")
CLIPBOARD_HISTORY_LIMIT = 50

def _load_allowed_scripts():
    """Carrega dinamicamente scripts autorizados."""
    ALLOWED_SCRIPTS.clear()
    for alias, rel_path in [
        ("jarvis", "run_jarvis.bat"),
        ("telegram", "telegram_agent.py"),
        ("wake_word", "wake_word.py"),
        ("test_spotify", "test_spotify.py"),
        ("fifa_bot", "iniciar_fifa_bot.bat"),
    ]:
        ALLOWED_SCRIPTS[alias] = os.path.join(_BASE, rel_path)

    if os.path.exists(AUTOMATION_PATH):
        for script in glob.glob(os.path.join(AUTOMATION_PATH, "*.bat")):
            alias = os.path.basename(script).replace(".bat", "").replace(" ", "_").lower()
            ALLOWED_SCRIPTS[alias] = script

_load_allowed_scripts()


def _load_clipboard_history() -> list[dict]:
    try:
        if os.path.exists(CLIPBOARD_HISTORY_PATH):
            with open(CLIPBOARD_HISTORY_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return data[-CLIPBOARD_HISTORY_LIMIT:]
    except Exception:
        pass
    return []


def _save_clipboard_history(history: list[dict]) -> None:
    try:
        with open(CLIPBOARD_HISTORY_PATH, "w", encoding="utf-8") as f:
            json.dump(history[-CLIPBOARD_HISTORY_LIMIT:], f, ensure_ascii=False, indent=2)
    except Exception as e:
        logging.warning(f"Could not persist clipboard history: {e}")


def _append_clipboard_history(action: str, text: str = "") -> None:
    history = _load_clipboard_history()
    history.append({
        "timestamp": get_now_brasilia().isoformat(timespec="seconds"),
        "action": action,
        "text": text[:500],
    })
    _save_clipboard_history(history)

_APP_NAME = re.compile(r"[\w .+\-()]{1,60}")


def launch_app_by_name(app_name: str) -> str:
    """
    Open a computer application by its name. Used by both the LiveKit agent and the REST API.
    Never goes through cmd: the name comes from the model, so '&' and paths must not reach a shell.
    """
    try:
        app_name = app_name.strip()
        app_name_lower = app_name.lower()
        if not _APP_NAME.fullmatch(app_name):
            return "I can only open applications by their plain name, sir."
        protocols = {
            "calculadora": "calc.exe",
            "calc": "calc.exe",
            "configurações": "ms-settings:",
            "whatsapp": "whatsapp:",
            "spotify": "spotify:",
            "discord": "discord:",
            "chrome": "chrome.exe",
            "edge": "msedge.exe",
            "notepad": "notepad.exe",
            "gerenciador de tarefas": "taskmgr",
            "painel de controle": "control",
            "code": "code",
            "vscode": "code",
            "notion": "notion:",
            "terminal": "cmd.exe",
            "fifa_bot": os.path.join(os.path.dirname(os.path.dirname(__file__)), "iniciar_fifa_bot.bat")
        }

        if app_name_lower in protocols:
            target = protocols[app_name_lower]
            os.startfile(shutil.which(target) or target)
            return f"Opening {app_name} right away, sir."

        search_paths = [
            os.path.join(os.environ.get("ProgramData", "C:\\ProgramData"), "Microsoft", "Windows", "Start Menu", "Programs"),
            os.path.join(os.environ.get("AppData", ""), "Microsoft", "Windows", "Start Menu", "Programs")
        ]
        
        for path in search_paths:
            if not os.path.exists(path):
                continue
            pattern = os.path.join(path, "**", f"*{app_name}*.lnk")
            shortcuts = glob.glob(pattern, recursive=True)
            if shortcuts:
                os.startfile(shortcuts[0])
                logging.info(f"App found via shortcut: {shortcuts[0]}")
                return f"I found and I'm opening {app_name} for you, sir."

        try:
            os.startfile(shutil.which(app_name) or app_name)
            return f"Opening {app_name}, sir."
        except OSError:
            return f"I couldn't find an application called {app_name}, sir."

    except Exception as e:
        logging.error(f"Error opening app {app_name}: {e}")
        return f"I couldn't open {app_name}, sir. Error: {str(e)}"

@function_tool()
@off_loop
async def open_app(
    context: RunContext, # type: ignore
    app_name: str) -> str:
    """
    Open a computer application by its name.
    """
    return launch_app_by_name(app_name)

_PROTECTED = {"explorer.exe", "csrss.exe", "winlogon.exe", "wininit.exe", "services.exe", "lsass.exe",
              "svchost.exe", "smss.exe", "dwm.exe", "system", "python.exe", "pythonw.exe"}


def close_process(name: str, force: bool = False) -> str:
    """Fecha o programa de nome EXATO. Sem force, pede para fechar e deixa o app oferecer 'salvar'."""
    import psutil
    exe = name.lower().strip()
    if not exe.endswith(".exe"):
        exe += ".exe"
    if exe in _PROTECTED:
        return f"{exe} is protected and cannot be closed by me, sir."

    def running():
        return [p for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == exe]

    if not running():
        return f"I couldn't find any running process called '{exe}', sir. It might already be closed."
    subprocess.run(["taskkill", *(["/F"] if force else []), "/IM", exe, "/T"], capture_output=True, timeout=8)
    for _ in range(12):
        if not running():
            return f"{exe} closed, sir."
        time.sleep(0.25)
    return (f"{exe} is still open: it may be asking to save something or running in the background, sir. "
            "I can force it if you want, but unsaved work would be lost.")


@function_tool()
@off_loop
async def close_app(
    context: RunContext, # type: ignore
    app_name: str,
    force: bool = False) -> str:
    """
    Close a running computer application by its name. Programs with unsaved work may ask to save first.
    Use force=True only if the user explicitly asks to force it (unsaved work is lost).
    """
    try:
        app_name_lower = app_name.lower()
        app_map = {
            "chrome": "chrome.exe",
            "google chrome": "chrome.exe",
            "vscode": "code.exe",
            "visual studio code": "code.exe",
            "bloco de notas": "notepad.exe",
            "notepad": "notepad.exe",
            "calculadora": "calculator.exe",
            "spotify": "spotify.exe",
            "discord": "discord.exe",
            "whatsapp": "whatsapp.exe",
            "word": "winword.exe",
            "excel": "excel.exe",
            "powerpoint": "powerpnt.exe",
            "telegram": "telegram.exe",
            "steam": "steam.exe",
            "epic games": "epicgameslauncher.exe",
            "obs": "obs64.exe"
        }
        
        target = app_map.get(app_name_lower, app_name_lower)
        return close_process(target, force)

    except Exception as e:
        logging.error(f"Error closing app {app_name}: {e}")
        return f"I encountered an error while trying to close {app_name}: {str(e)}"

@function_tool()
@off_loop
async def list_running_processes(
    context: RunContext, # type: ignore
    limit: int = 15) -> str:
    """
    List the top running processes on the computer, sorted by memory usage.
    """
    try:
        import psutil
        processes = []
        for proc in psutil.process_iter(['pid', 'name', 'memory_percent', 'cpu_percent']):
            try:
                if proc.info['name']:
                    processes.append(proc.info)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        sorted_proc = sorted(processes, key=lambda x: x['memory_percent'], reverse=True)
        top_list = sorted_proc[:limit]
        result = "Current Top Processes, sir:\n"
        result += f"{'PID':>7} | {'NAME':<25} | {'MEM%':>6} | {'CPU%':>6}\n"
        result += "-" * 55 + "\n"
        for p in top_list:
            name = p['name'][:25]
            mem = f"{p['memory_percent']:.1f}%"
            cpu = f"{p['cpu_percent']:.1f}%"
            result += f"{p['pid']:>7} | {name:<25} | {mem:>6} | {cpu:>6}\n"
        return result
    except Exception as e:
        logging.error(f"Error listing processes: {e}")
        return f"I couldn't retrieve the process list, sir. Error: {str(e)}"

@function_tool()
@off_loop
async def manage_window(
    context: RunContext, # type: ignore
    action: str,
    app_name: Optional[str] = None) -> str:
    """
    Manage open application windows. Actions: 'list', 'minimize', 'maximize', 'restore', 'close_window'.
    """
    try:
        import pygetwindow as gw
        if action == "list":
            windows = gw.getAllTitles()
            visible = [w for w in windows if w.strip()]
            if not visible:
                return "No open windows found, sir."
            return "Open windows:\n" + "\n".join(f"  - {w}" for w in visible[:20])

        if not app_name:
            return "Please provide an app_name for this action, sir."

        matched = gw.getWindowsWithTitle(app_name)
        if not matched:
            all_titles = gw.getAllTitles()
            matched = [gw.getWindowsWithTitle(t)[0] for t in all_titles
                       if app_name.lower() in t.lower() and t.strip()]
        if not matched:
            return f"No window matching '{app_name}' found, sir."

        win = matched[0]
        if action == "minimize":
            win.minimize()
            return f"Window '{win.title}' minimized, sir."
        elif action == "maximize":
            win.maximize()
            return f"Window '{win.title}' maximized, sir."
        elif action == "restore":
            win.restore()
            return f"Window '{win.title}' restored, sir."
        elif action == "close_window":
            win.close()
            return f"Window '{win.title}' closed, sir."
        return "Invalid action. Use: list, minimize, maximize, restore, close_window."
    except Exception as e:
        logging.error(f"Window management error: {e}")
        return f"Failed to manage window: {str(e)}"

def search_files(query: str, max_results: int = 10, max_depth: int = 5) -> list:
    """Busca arquivos por nome nas pastas do usuário (limita profundidade e quantidade)."""
    home = os.environ.get("USERPROFILE", os.path.expanduser("~"))
    roots = [os.path.join(home, d) for d in ("Desktop", "Documents", "Downloads")] + [os.path.dirname(_BASE), ANALISE_QUANT_PATH]
    skip = {"node_modules", "venv", ".venv", ".git", "__pycache__", "site-packages", "AppData"}
    q = query.lower()
    found, seen = [], set()
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        base_depth = root.rstrip(os.sep).count(os.sep)
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in skip and not d.startswith(".")]
            if dirpath.count(os.sep) - base_depth >= max_depth:
                dirnames[:] = []
            for name in filenames + dirnames:
                if q in name.lower():
                    full = os.path.join(dirpath, name)
                    if full not in seen:
                        seen.add(full)
                        found.append(full)
                        if len(found) >= max_results:
                            return found
    return found


@function_tool()
async def find_file(
    context: RunContext,  # type: ignore
    query: str,
    open_result: bool = False) -> str:
    """
    Search for files or folders by name in Desktop, Documents, Downloads and project folders.
    """
    try:
        import asyncio
        found = await asyncio.to_thread(search_files, query)
        if not found:
            return f"No files matching '{query}' found, sir."
        result = f"Found {len(found)} item(s) matching '{query}':\n" + "\n".join(f"  {i+1}. {p}" for i, p in enumerate(found))
        if open_result:
            os.startfile(found[0])
            result += f"\n\nOpened: {found[0]}"
        return result
    except Exception as e:
        logging.error(f"Error finding file: {e}")
        return f"File search failed: {str(e)}"


@function_tool()
async def list_allowed_scripts(context: RunContext) -> str: # type: ignore
    """
    List all scripts that Jarvis is authorized to execute via run_script.
    """
    _load_allowed_scripts()
    if not ALLOWED_SCRIPTS:
        return "No scripts are configured in the whitelist, sir."
    items = "\n".join(f"  - {alias}: {path}" for alias, path in ALLOWED_SCRIPTS.items())
    return f"Authorized scripts:\n{items}"

@function_tool()
@off_loop
async def run_script(
    context: RunContext, # type: ignore
    alias: str) -> str:
    """
    Execute an authorized script by its alias. whitelist: run_script.
    """
    try:
        _load_allowed_scripts()
        alias_normalized = alias.lower().replace(" ", "_").replace("-", "_")
        matched_alias = None
        if alias_normalized in ALLOWED_SCRIPTS:
            matched_alias = alias_normalized
        else:
            for key in ALLOWED_SCRIPTS:
                if alias_normalized in key or key in alias_normalized:
                    matched_alias = key
                    break

        if not matched_alias:
            return (f"'{alias}' não encontrado na lista de scripts autorizados, senhor. "
                    f"Disponíveis: {', '.join(ALLOWED_SCRIPTS.keys())}")

        path = ALLOWED_SCRIPTS[matched_alias]
        if not os.path.exists(path):
            return f"Arquivo não encontrado: {path}"
        if path.endswith(".bat"):
            os.startfile(path, cwd=os.path.dirname(path))
        else:
            python_path = os.path.join(_BASE, "venv", "Scripts", "python.exe")
            if not os.path.exists(python_path):
                python_path = "python"
            subprocess.Popen([python_path, path], creationflags=subprocess.CREATE_NEW_CONSOLE)
        logging.info(f"Script launched: {matched_alias} → {path}")
        return f"Executando '{matched_alias}', senhor."
    except Exception as e:
        logging.error(f"Error running script '{alias}': {e}")
        return f"Falha ao executar '{alias}': {str(e)}"


@function_tool()
@off_loop
async def run_terminal_command(
    context: RunContext,  # type: ignore
    command: str,
) -> str:
    """
    Run a limited terminal command safely (no shell operators, allowlisted executables only).
    """
    # Apenas comandos de leitura. Interpretadores (python/node) e gerenciadores de pacote
    # (pip/npm/npx) executam código arbitrário, então ficam fora da allowlist.
    allowed_executables = {"git", "whoami", "ipconfig", "tasklist", "where"}
    git_readonly = {"status", "log", "diff", "show", "branch", "remote"}
    git_list_flags = {"-a", "-r", "-v", "-vv", "--list", "--show-current"}
    try:
        if any(token in command for token in ["&", "|", ";", ">", "<"]):
            return "Command rejected: shell operators are not allowed, sir."

        parts = shlex.split(command, posix=False)
        if not parts:
            return "No command provided, sir."

        executable = os.path.basename(parts[0]).lower().replace(".exe", "")
        if executable not in allowed_executables:
            return f"Command rejected: '{executable}' is not allowed. Allowed: {', '.join(sorted(allowed_executables))}"

        if executable == "git":
            sub = parts[1].lower() if len(parts) > 1 else ""
            args = [a.lower() for a in parts[2:]]
            if sub not in git_readonly:
                return f"Command rejected: only read-only git commands are allowed ({', '.join(sorted(git_readonly))})."
            if any(a.startswith(("--output", "--ext-diff", "--textconv", "--exec")) for a in args):
                return "Command rejected: unsafe git option, sir."
            if sub in {"branch", "remote"} and any(a not in git_list_flags for a in args):
                return "Command rejected: branch/remote are read-only here, sir."

        result = subprocess.run(
            parts,
            cwd=_BASE,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            shell=False,
        )
        output = (result.stdout or "").strip()
        error_output = (result.stderr or "").strip()
        combined = "\n".join(part for part in [output, error_output] if part)
        if not combined:
            combined = f"Command finished with exit code {result.returncode}."
        return combined[:4000]
    except subprocess.TimeoutExpired:
        return "Command timed out after 20 seconds, sir."
    except Exception as e:
        logging.error(f"Error running terminal command '{command}': {e}")
        return f"Failed to run command: {str(e)}"

@function_tool()
@off_loop
async def clipboard_control(
    context: RunContext, # type: ignore
    action: str,
    text: Optional[str] = None) -> str:
    """
    Control the system clipboard. Actions: 'get', 'set', 'clear'.
    """
    try:
        import pyperclip
        if action == "get":
            content = pyperclip.paste()
            if not content:
                return "The clipboard is empty, sir."
            return f"Clipboard content:\n{content[:2000]}"
        elif action == "set":
            if not text:
                return "Please provide text to copy to the clipboard, sir."
            pyperclip.copy(text)
            _append_clipboard_history("set", text)
            return f"Copied to clipboard, sir: {text[:80]}{'...' if len(text) > 80 else ''}"
        elif action == "clear":
            pyperclip.copy("")
            _append_clipboard_history("clear", "")
            return "Clipboard cleared, sir."
        return "Invalid action. Use: get, set, clear."
    except Exception as e:
        logging.error(f"Clipboard error: {e}")
        return f"Clipboard operation failed: {str(e)}"


@function_tool()
async def get_clipboard_history(
    context: RunContext,  # type: ignore
    limit: int = 10,
) -> str:
    """
    Return the recent clipboard changes saved by Jarvis.
    """
    try:
        history = _load_clipboard_history()[-max(1, limit):]
        if not history:
            return "No clipboard history is available yet, sir."
        lines = ["Clipboard history:"]
        for item in reversed(history):
            preview = item.get("text", "")
            lines.append(f"- {item.get('timestamp', '?')} | {item.get('action', '?')} | {preview[:80]}")
        return "\n".join(lines)
    except Exception as e:
        logging.error(f"Clipboard history error: {e}")
        return f"Failed to read clipboard history: {str(e)}"


_WINDOW_CATEGORY_RULES = (
    ("code", ("code.exe", "cursor.exe", "pycharm", "idea", "devenv.exe", "windowsterminal", "powershell", "cmd.exe", "wt.exe", "sublime", "antigravity", "windsurf")),
    ("email", ("outlook", "thunderbird", "hxmail", "mail")),
    ("chat", ("whatsapp", "telegram", "discord", "slack", "teams", "signal")),
    ("notes", ("notion", "obsidian", "notepad", "winword", "onenote", "typora")),
    ("browser", ("chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe")),
)


def _classify_window_category(process_name: str, title: str) -> str:
    """Classifica o contexto da janela ativa para adaptação de tom e respostas."""
    haystack = f"{process_name} {title}".lower()
    if any(k in haystack for k in ("gmail", "outlook", "proton mail", "webmail")):
        return "email"
    if any(k in haystack for k in ("whatsapp", "telegram", "slack", "discord", "teams")):
        return "chat"
    if any(k in haystack for k in ("github", "gitlab", "localhost", "stack overflow", "visual studio code")):
        return "code"
    for category, tokens in _WINDOW_CATEGORY_RULES:
        if any(tok in process_name.lower() for tok in tokens):
            return category
    return "other"


def get_active_window_info() -> dict:
    """Retorna título, processo e categoria semântica da janela atualmente em foco no Windows."""
    title = ""
    process_name = ""
    pid = 0
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if hwnd:
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value.strip()
            pid_c = ctypes.c_ulong(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_c))
            pid = int(pid_c.value)
            if pid:
                import psutil
                process_name = psutil.Process(pid).name()
    except Exception:
        try:
            import pygetwindow as gw
            win = gw.getActiveWindow()
            if win:
                title = (win.title or "").strip()
        except Exception:
            pass

    return {
        "title": title,
        "process": process_name,
        "pid": pid,
        "category": _classify_window_category(process_name, title),
    }


@function_tool()
@off_loop
async def get_active_window(context: RunContext) -> str:  # type: ignore
    """
    Get the title, executable process name, and context category of the currently focused application window.
    """
    info = get_active_window_info()
    if not info["title"] and not info["process"]:
        return "No active foreground window detected, sir."
    return f"Active window: '{info['title']}' (process: {info['process'] or 'unknown'}, category: {info['category']})."
