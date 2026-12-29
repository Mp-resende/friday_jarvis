"""
J.A.R.V.I.S — Launcher / supervisor.

    python launcher.py            → encerra instâncias antigas, inicia API + Telegram + agente de voz,
                                    abre a interface e mantém tudo rodando (reinicia o que cair).
    python launcher.py --stop     → encerra todo o Jarvis.
    python launcher.py --status   → mostra o que está rodando.

Os logs de cada componente ficam em KMS/logs/.
"""
import os
import sys
import json
import time
import subprocess
import webbrowser
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(ROOT, "KMS", "logs")
STATE_FILE = os.path.join(ROOT, "_launcher_state.json")
IS_WIN = os.name == "nt"

COMPONENTS = {
    "api": ["dashboard_server.py"],
    "telegram": ["telegram_agent.py"],
    "agent": ["agent.py", "start"],
}
LABELS = {"api": "API/Painel", "telegram": "Bot Telegram", "agent": "Agente de voz", "launcher": "Launcher"}

sys.path.insert(0, ROOT)


def _env_value(key: str, default: str = "") -> str:
    val = os.environ.get(key)
    if val:
        return val
    try:
        with open(os.path.join(ROOT, ".env"), "r", encoding="utf-8") as f:
            for line in f:
                if line.strip().startswith(key + "="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        pass
    return default


PORT = int(_env_value("PORT", "8002") or 8002)


def python_exe() -> str:
    venv = os.path.join(ROOT, "venv", "Scripts" if IS_WIN else "bin", "python.exe" if IS_WIN else "python")
    return venv if os.path.exists(venv) else sys.executable


def _own_family() -> set:
    """PIDs deste processo e dos seus pais. No Windows, o python.exe/pythonw.exe do venv é um
    "redirecionador" que abre o Python real como processo filho com a mesma linha de comando —
    sem excluir o pai, o launcher se achava duplicado e matava a si mesmo."""
    import psutil
    fam = {os.getpid()}
    try:
        for parent in psutil.Process().parents():
            fam.add(parent.pid)
    except Exception:
        pass
    return fam


def _runs_script(p, script: str) -> bool:
    """True se o processo executa o `script` DESTA pasta (outro projeto também pode ter um agent.py)."""
    target = os.path.normcase(os.path.realpath(os.path.join(ROOT, script)))
    cwd = None
    for arg in p.cmdline()[1:]:
        if os.path.basename(arg).lower() != script.lower():
            continue
        if not os.path.isabs(arg):
            cwd = cwd or p.cwd()
            arg = os.path.join(cwd, arg)
        if os.path.normcase(os.path.realpath(arg)) == target:
            return True
    return False


def find_pids(script: str) -> list:
    import psutil
    pids, skip = [], _own_family()
    for p in psutil.process_iter(["pid", "name"]):
        try:
            if p.pid in skip or not (p.info["name"] or "").lower().startswith("python"):
                continue
            if _runs_script(p, script):
                pids.append(p.pid)
        except Exception:
            continue
    return pids


def desired_state() -> dict:
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_state(st: dict):
    try:
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(st, f)
        os.replace(tmp, STATE_FILE)
    except OSError:
        pass


def set_desired(name: str, running: bool):
    st = desired_state()
    st[name] = running
    _save_state(st)


def _record_pid(name: str, pid):
    st = desired_state()
    st.setdefault("pids", {})[name] = pid
    _save_state(st)


def _pid_alive(name: str) -> bool:
    """Checagem barata: só olha o PID registrado (varrer todos os processos custa CPU no Windows)."""
    import psutil
    pid = desired_state().get("pids", {}).get(name)
    if not pid:
        return False
    try:
        p = psutil.Process(pid)
        return p.is_running() and p.status() != psutil.STATUS_ZOMBIE and _runs_script(p, COMPONENTS[name][0])
    except Exception:
        return False


_deep_cache: dict = {}


def is_running(name: str, deep: bool = True) -> bool:
    """deep=True varre os processos (achar instâncias abertas manualmente) — com cache de 15 s."""
    if _pid_alive(name):
        return True
    if not deep:
        return False
    hit = _deep_cache.get(name)
    if hit and time.time() - hit[0] < 15:
        return hit[1]
    pids = find_pids(COMPONENTS[name][0])
    if pids:
        _record_pid(name, pids[0])
    _deep_cache[name] = (time.time(), bool(pids))
    return bool(pids)


def start(name: str) -> bool:
    """Inicia um componente em segundo plano (sem janela). Retorna False se já estava rodando."""
    _deep_cache.pop(name, None)
    if is_running(name, deep=True):
        return False
    os.makedirs(LOG_DIR, exist_ok=True)
    log_path = os.path.join(LOG_DIR, f"{name}.out.log")
    if os.path.exists(log_path) and os.path.getsize(log_path) > 5 * 1024 * 1024:
        os.replace(log_path, log_path + ".old")
    log = open(log_path, "a", encoding="utf-8", errors="replace")
    log.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} iniciando {name} =====\n")
    log.flush()
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
    if name != "agent":
        env["JARVIS_QUIET"] = "1"
    else:
        # Se este launcher foi iniciado pelo painel, herdamos JARVIS_LIGHT_TOOLS=1.
        # O agente de voz precisa do @function_tool real (ver tools/_lk.py).
        env.pop("JARVIS_LIGHT_TOOLS", None)
    flags = 0
    if IS_WIN:
        flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    proc = subprocess.Popen([python_exe(), "-u", *COMPONENTS[name]], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, env=env, creationflags=flags, close_fds=True)
    _record_pid(name, proc.pid)
    _deep_cache.pop(name, None)
    return True


def stop(name: str) -> int:
    import psutil
    procs = []
    for pid in find_pids(COMPONENTS[name][0] if name in COMPONENTS else name):
        try:
            p = psutil.Process(pid)
            procs += p.children(recursive=True) + [p]
        except psutil.NoSuchProcess:
            pass
    for p in procs:
        try:
            p.terminate()
        except psutil.NoSuchProcess:
            pass
    _, alive = psutil.wait_procs(procs, timeout=4)
    for p in alive:
        try:
            p.kill()
        except psutil.NoSuchProcess:
            pass
    if name in COMPONENTS:
        _record_pid(name, None)
        _deep_cache.pop(name, None)
    return len(procs)


def stop_all(include_launcher: bool = True):
    for name in ("agent", "telegram", "api"):
        stop(name)
    if include_launcher:
        stop("launcher.py")


def api_alive(timeout: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/ping", timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def free_port():
    """Libera a porta da API se outro processo (instância antiga) estiver preso nela."""
    import psutil
    try:
        for c in psutil.net_connections(kind="tcp"):
            if c.laddr and c.laddr.port == PORT and c.status == psutil.CONN_LISTEN and c.pid and c.pid != os.getpid():
                proc = psutil.Process(c.pid)
                cmd = " ".join(proc.cmdline()).lower()
                if "dashboard_server.py" in cmd or "launch_api.py" in cmd:  # só derruba Jarvis antigo
                    proc.kill()
                else:
                    print(f"[!] A porta {PORT} está ocupada por outro programa ({proc.name()}). "
                          f"Mude PORT no .env.")
    except Exception:
        pass


def open_gui(mode: str):
    url = f"http://127.0.0.1:{PORT}"
    if mode == "none":
        return
    if mode == "electron":
        # 1. Executável oficial desktop compilado
        jarvis_exe = os.path.join(ROOT, "jarvis.exe")
        if os.path.exists(jarvis_exe):
            subprocess.Popen([jarvis_exe], cwd=ROOT)
            return
        # 2. Ambiente de desenvolvimento Electron (sem CREATE_NO_WINDOW para a janela ser visível)
        exe = os.path.join(ROOT, "jarvis-gui", "node_modules", "electron", "dist", "electron.exe" if IS_WIN else "electron")
        if os.path.exists(exe):
            subprocess.Popen([exe, "."], cwd=os.path.join(ROOT, "jarvis-gui"))
            return
        print("[!] Interface Electron não encontrada. Abrindo no navegador.")
    webbrowser.open(url)


def status():
    for name in COMPONENTS:
        print(f"  {LABELS[name]:<16} {'ONLINE' if is_running(name) else 'offline'}")


def supervise(cfg_system: dict):
    """Mantém os componentes desejados rodando; respeita pausas feitas pela interface."""
    crashes: dict = {n: [] for n in COMPONENTS}
    cooldown: dict = {n: 0.0 for n in COMPONENTS}
    while True:
        time.sleep(5)
        try:
            import settings
            cfg_system = settings.get("system", cfg_system)
        except Exception:
            pass
        if not cfg_system.get("auto_restart", True):
            continue
        want = desired_state()
        for name in COMPONENTS:
            if not want.get(name, False) or is_running(name, deep=False):
                continue
            now = time.time()
            if now < cooldown.get(name, 0.0):
                continue
            crashes[name] = [t for t in crashes[name] if now - t < 180] + [now]
            if len(crashes[name]) > 4:
                # Antes desistíamos (desired=False): a interface seguia dizendo
                # "online" com o componente morto. Agora só espaça as tentativas.
                cooldown[name] = now + 60
                crashes[name] = [now]
                print(f"[!] {LABELS[name]} caiu várias vezes seguidas — nova tentativa em 60s "
                      f"(veja KMS/logs/{name}.out.log)")
                continue
            print(f"[~] Reiniciando {LABELS[name]}...")
            start(name)


def main():
    if sys.stdout is None:  # pythonw (sem console): registra em arquivo
        os.makedirs(LOG_DIR, exist_ok=True)
        sys.stdout = sys.stderr = open(os.path.join(LOG_DIR, "launcher.log"), "a", encoding="utf-8", buffering=1)
    if "--stop" in sys.argv:
        stop_all(include_launcher=True)
        print("J.A.R.V.I.S encerrado.")
        return
    if "--status" in sys.argv:
        status()
        return

    print("=" * 52)
    print("   J.A.R.V.I.S  —  inicializando")
    print("=" * 52)
    try:
        import settings
        sys_cfg = settings.get("system", {})
    except Exception as e:
        print(f"[!] Configurações indisponíveis ({e}); usando padrões.")
        sys_cfg = {}

    # Uma única instância do launcher
    for pid in find_pids("launcher.py"):
        try:
            import psutil
            psutil.Process(pid).kill()
        except Exception:
            pass
    stop_all(include_launcher=False)
    free_port()
    time.sleep(0.5)

    # Os três componentes sobem em paralelo (o agente e o bot não dependem da API).
    has_tg = bool(_env_value("TELEGRAM_BOT_TOKEN")) and bool(_env_value("TELEGRAM_CHAT_ID"))
    want_tg = sys_cfg.get("autostart_telegram", True) and has_tg
    want_agent = sys_cfg.get("autostart_agent", True)
    print("[1/4] API e painel...")
    start("api")
    set_desired("api", True)
    print("[2/4] Bot do Telegram..." if want_tg else "[2/4] Bot do Telegram desativado (sem token ou desligado nas configurações).")
    if want_tg:
        start("telegram")
    set_desired("telegram", want_tg)
    print("[3/4] Agente de voz..." if want_agent else "[3/4] Agente de voz desativado nas configurações.")
    if want_agent:
        start("agent")
    set_desired("agent", want_agent)
    t0 = time.time()
    while time.time() - t0 < 30 and not api_alive(0.5):
        time.sleep(0.25)
    print(f"      API {'online' if api_alive() else 'AINDA SUBINDO — veja KMS/logs/api.out.log'} em http://127.0.0.1:{PORT} ({time.time() - t0:.1f}s)")

    print("[4/4] Abrindo interface...")
    open_gui(sys_cfg.get("open_gui", "electron"))
    print("\nJ.A.R.V.I.S online. Esta janela pode ser minimizada; use o botão de energia na interface para encerrar.")
    status()
    try:
        supervise(sys_cfg)
    except KeyboardInterrupt:
        print("\nEncerrando J.A.R.V.I.S...")
        stop_all(include_launcher=False)


if __name__ == "__main__":
    main()
