"""Ponte entre o Claude Code e o Jarvis (só biblioteca padrão: roda a cada evento e precisa ser leve).

    python claude_hook.py --install     ativa os avisos em ~/.claude/settings.json (guarda uma cópia antes)
    python claude_hook.py --uninstall   retira só o que foi colocado aqui
    python claude_hook.py --status      mostra se está ativo

Sem argumentos, lê o evento do Claude Code pela entrada padrão. Nunca imprime nada nem falha, para não
atrapalhar o Claude: com o Jarvis desligado, o evento é simplesmente descartado.
"""
import json
import os
import shutil
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
EVENTS = ("UserPromptSubmit", "Notification", "Stop", "StopFailure", "SessionEnd")
SETTINGS = os.path.join(os.path.expanduser("~"), ".claude", "settings.json")


def slim(event: dict) -> dict:
    """Só o necessário: nada de prompts, respostas ou caminhos completos."""
    return {"event": event.get("hook_event_name"), "session_id": event.get("session_id"),
            "project": os.path.basename(os.path.normpath(event.get("cwd") or "")) or "projeto",
            "type": event.get("notification_type"), "background": bool(event.get("background_tasks"))}


def forward() -> None:
    try:
        event = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        with open(os.path.join(HERE, ".dashboard_token"), encoding="utf-8") as f:
            token = f.read().strip()
        sys.path.insert(0, HERE)
        from launcher import PORT
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}/api/claude/event", data=json.dumps(slim(event)).encode(),
                                     headers={"Content-Type": "application/json", "X-Jarvis-Token": token})
        urllib.request.urlopen(req, timeout=2).close()
    except Exception:
        pass


def _ours(handler: dict) -> bool:
    return any(os.path.basename(str(a)) == "claude_hook.py" for a in handler.get("args") or [])


def _without_ours(hooks: dict) -> dict:
    out = {}
    for event, groups in hooks.items():
        kept = []
        for group in groups:
            handlers = [h for h in group.get("hooks", []) if not _ours(h)]
            if handlers or not group.get("hooks"):
                kept.append({**group, "hooks": handlers} if "hooks" in group else group)
        if kept:
            out[event] = kept
    return out


def configure(install: bool, path: str = SETTINGS) -> str:
    data = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)  # arquivo inválido: melhor falhar do que sobrescrever
        if not isinstance(data, dict):
            raise ValueError(f"{path} não contém um objeto JSON.")
        shutil.copy2(path, path + ".antes-do-jarvis.bak")
    hooks = _without_ours(data.get("hooks") or {})
    if install:
        python = os.path.join(HERE, "venv", "Scripts", "python.exe")
        handler = {"type": "command", "command": python if os.path.exists(python) else sys.executable,
                   "args": [os.path.join(HERE, "claude_hook.py")], "async": True, "timeout": 10}
        for event in EVENTS:
            hooks.setdefault(event, []).append({"hooks": [dict(handler)]})
    if hooks:
        data["hooks"] = hooks
    else:
        data.pop("hooks", None)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
    return "Avisos do Claude Code ativados. Valem para as próximas sessões." if install else "Avisos do Claude Code removidos."


def installed(path: str = SETTINGS) -> bool:
    try:
        with open(path, encoding="utf-8-sig") as f:
            hooks = json.load(f).get("hooks") or {}
        return any(_ours(h) for groups in hooks.values() for g in groups for h in g.get("hooks", []))
    except (OSError, ValueError, AttributeError):
        return False


if __name__ == "__main__":
    if "--install" in sys.argv or "--uninstall" in sys.argv:
        print(configure("--install" in sys.argv))
    elif "--status" in sys.argv:
        print("Ativo" if installed() else "Inativo")
    else:
        forward()
