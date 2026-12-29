"""
Process Supervisor — Gerenciador de Ciclo de Vida dos Projetos em Desenvolvimento.
Controla inicialização, parada e monitoramento de saúde de portas de forma não-bloqueante.
"""

import json
import logging
import os
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, Any, Tuple, Optional

logger = logging.getLogger("ProcessSupervisor")

_MANIFEST_PATH = Path(__file__).resolve().parent.parent / "projects_manifest.json"


def _expand_manifest_paths(data: Dict[str, Any]) -> Dict[str, Any]:
    for proj in data.values():
        if isinstance(proj, dict):
            for key in ("dir", "db_path", "cli_path", "start_cmd", "pipe", "log"):
                val = proj.get(key)
                if isinstance(val, str) and val:
                    proj[key] = os.path.expandvars(os.path.expanduser(val))
    return data


def load_manifest() -> Dict[str, Any]:
    """Carrega o manifesto de projetos cadastrados."""
    if not _MANIFEST_PATH.exists():
        logger.warning(f"Manifesto não encontrado em {_MANIFEST_PATH}")
        return {}
    try:
        with open(_MANIFEST_PATH, "r", encoding="utf-8") as f:
            return _expand_manifest_paths(json.load(f))
    except Exception as e:
        logger.error(f"Erro ao ler projects_manifest.json: {e}")
        return {}


def is_mutex_active(name: str) -> bool:
    """Verifica se um Named Mutex do Windows existe (indica processo ativo)."""
    if os.name != "nt" or not name:
        return False
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        SYNCHRONIZE = 0x00100000
        h = kernel32.OpenMutexW(SYNCHRONIZE, False, name)
        if h:
            kernel32.CloseHandle(h)
            return True
    except Exception:
        pass
    return False


def is_pipe_open(name: str) -> bool:
    """O programa está aberto se o canal dele existe. Só lista: conectar traria a janela para a frente."""
    try:
        return bool(name) and name in os.listdir("\\\\.\\pipe\\")
    except OSError:
        return False


def _close_by_pipe(proj: Dict[str, Any], wait: float = 8.0) -> Tuple[bool, str]:
    """Pede para a janela fechar, sem forçar, para o programa terminar o que está fazendo."""
    import psutil
    name, pipe = proj.get("name"), proj["pipe"]
    if not is_pipe_open(pipe):
        return True, f"{name} já está fechado."
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        if (p.info["name"] or "").lower().startswith("python") and proj["args"] in " ".join(p.info["cmdline"] or []):
            subprocess.run(["taskkill", "/PID", str(p.info["pid"])], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.time() + wait
    while time.time() < end:
        if not is_pipe_open(pipe):
            return True, f"{name} foi encerrado."
        time.sleep(0.3)
    return False, f"Pedi para o {name} fechar, mas ele ainda está aberto. Pode estar terminando um pedido."


def window_processes(name: str) -> list:
    """Processos do programa que têm janela. Com --cli ele é só o motor que uma IA usa (MCP): não conta e não se fecha."""
    import psutil
    out = []
    for p in psutil.process_iter(["name"]) if name else ():
        if (p.info["name"] or "").lower() != name.lower():
            continue
        try:
            if "--cli" in p.cmdline():
                continue
        except psutil.AccessDenied:
            pass  # sem acesso à linha de comando: na dúvida, está aberto
        except psutil.Error:
            continue
        out.append(p)
    return out


def _close_windows(name: str) -> Tuple[int, int]:
    """Encerra os processos com janela. Devolve quantos havia e quantos não fecharam."""
    procs = window_processes(name)
    failed = sum(subprocess.run(["taskkill", "/F", "/PID", str(p.pid)], stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL).returncode != 0 for p in procs)
    return len(procs), failed


def is_port_open(port: int, host: str = "127.0.0.1", timeout: float = 0.15) -> bool:
    """Verifica se a porta local está respondendo (ultrarrápido, < 2ms)."""
    if not port or port <= 0:
        return False
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        try:
            return s.connect_ex((host, port)) == 0
        except Exception:
            return False


def get_pids_on_port(port: int) -> set[int]:
    """Obtém PIDs de processos escutando na porta via netstat."""
    pids = set()
    try:
        cmd = f'netstat -ano -p tcp | findstr ":{port} "'
        out = subprocess.check_output(cmd, shell=True, text=True, errors="ignore")
        for line in out.splitlines():
            parts = line.strip().split()
            if len(parts) >= 5 and "LISTENING" in line.upper():
                pid = parts[-1]
                if pid.isdigit() and int(pid) > 0:
                    pids.add(int(pid))
    except Exception:
        pass
    return pids


def kill_port(port: int) -> bool:
    """Mata todos os processos escutando em uma porta local."""
    pids = get_pids_on_port(port)
    if not pids:
        return False
    killed = False
    for pid in pids:
        try:
            res = subprocess.run(f"taskkill /F /T /PID {pid}", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if res.returncode == 0:
                killed = True
                logger.info(f"Processo PID {pid} na porta {port} encerrado.")
        except Exception as e:
            logger.error(f"Erro ao matar PID {pid}: {e}")
    return killed or not is_port_open(port)


def start_project(project_key: str) -> Tuple[bool, str]:
    """
    Inicia o projeto garantindo que a interface gráfica/janela abra visível na tela do usuário.
    Usa ShellExecute do Windows com SW_SHOWNORMAL para integração natural com o desktop interativo.
    """
    manifest = load_manifest()
    proj = manifest.get(project_key)
    if not proj:
        return False, f"Projeto '{project_key}' não encontrado no manifesto."

    port = proj.get("port")
    mutex_gui = proj.get("mutex_gui")
    mutex_bot = proj.get("mutex_bot")

    if port and is_port_open(port):
        return True, f"O {proj.get('name', project_key)} já está rodando (porta {port} ativa)."
    if (mutex_gui and is_mutex_active(mutex_gui)) or (mutex_bot and is_mutex_active(mutex_bot)):
        return True, f"O {proj.get('name', project_key)} já está com a interface aberta na tela."

    if is_pipe_open(proj.get("pipe")):
        return True, f"O {proj.get('name', project_key)} já está aberto."

    root_dir = proj.get("dir")
    start_cmd = proj.get("start_cmd")

    if not root_dir or not os.path.exists(root_dir):
        return False, f"Diretório do projeto não existe: {root_dir}"

    cmd_path = os.path.join(root_dir, start_cmd) if not os.path.isabs(start_cmd) else start_cmd

    try:
        # No Windows, usamos ShellExecuteW com SW_SHOWNORMAL (1) para garantir
        # que a interface gráfica/janela do projeto abra visível na tela do usuário.
        if os.name == "nt":
            import ctypes
            ret = ctypes.windll.shell32.ShellExecuteW(None, "open", cmd_path, proj.get("args"), root_dir, 1)
            if ret > 32:
                logger.info(f"Interface de {proj.get('name')} iniciada visível via ShellExecute: {cmd_path}")
                return True, f"{proj.get('name')} foi iniciado com a interface visível."

        # Fallback usando 'start' nativo sem suprimir janelas
        subprocess.Popen(
            f'start "" "{cmd_path}"',
            cwd=root_dir,
            shell=True
        )
        logger.info(f"Interface de {proj.get('name')} iniciada via start: {cmd_path}")
        return True, f"{proj.get('name')} foi iniciado com a interface visível."
    except Exception as e:
        logger.error(f"Erro ao iniciar {project_key}: {e}")
        return False, f"Falha ao iniciar {project_key}: {str(e)}"


def mark_stop_requested(project_key: str) -> None:
    """Anota que o fechamento foi pedido, para o Telegram não avisar que o projeto fechou sozinho."""
    try:
        from tools.base import db_connect
        with db_connect() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS project_stop_requested (project TEXT PRIMARY KEY, ts REAL NOT NULL)")
            conn.execute("INSERT OR REPLACE INTO project_stop_requested (project, ts) VALUES (?,?)", (project_key, time.time()))
    except Exception as e:
        logger.warning(f"Pedido de fechamento de {project_key} não anotado: {type(e).__name__}: {e}")


def stop_requested_at(project_key: str) -> float:
    from tools.base import db_connect
    with db_connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS project_stop_requested (project TEXT PRIMARY KEY, ts REAL NOT NULL)")
        row = conn.execute("SELECT ts FROM project_stop_requested WHERE project=?", (project_key,)).fetchone()
    return row[0] if row else 0.0


def stop_project(project_key: str) -> Tuple[bool, str]:
    """Encerra a execução do projeto (por porta ou por encerramento de processos da pasta)."""
    manifest = load_manifest()
    proj = manifest.get(project_key)
    if not proj:
        return False, f"Projeto '{project_key}' não encontrado no manifesto."
    mark_stop_requested(project_key)

    if proj.get("pipe"):
        return _close_by_pipe(proj)

    port = proj.get("port")
    proc_name = proj.get("process_name")

    if port:
        if not is_port_open(port):
            # Se a porta estiver fechada mas o processo estiver rodando (ex: antes de bind ou sem server)
            found, failed = _close_windows(proc_name)
            if failed:
                return False, f"Não foi possível encerrar {proj.get('name')}."
            if found:
                return True, f"{proj.get('name')} foi encerrado com sucesso."
            return True, f"O {proj.get('name', project_key)} já está fechado."
        killed = kill_port(port)
        _close_windows(proc_name)
        if killed:
            return True, f"{proj.get('name')} foi encerrado com sucesso."
        return False, f"Não foi possível encerrar {proj.get('name')} na porta {port}."

    if proc_name:
        found, failed = _close_windows(proc_name)
        if failed:
            return False, f"Não foi possível encerrar {proj.get('name')}."
        return True, f"{proj.get('name')} foi encerrado com sucesso." if found else f"O {proj.get('name')} já está fechado."

    # Se não tiver porta (ex: bot_clubs desktop), encerra os processos pelo diretório
    if project_key == "bot_clubs":
        try:
            from tools.clubs_adapter import stop_clubs
            return stop_clubs()
        except Exception as e:
            return False, f"Erro ao parar bot_clubs: {e}"

    return False, f"Método de encerramento não definido para {project_key}."


def get_all_projects_status() -> Dict[str, Any]:
    """Verifica a saúde de todos os projetos do manifesto."""
    manifest = load_manifest()
    status_report = {}
    # Porta fechada demora a responder no Windows: testa todas ao mesmo tempo
    ports = {proj["port"] for proj in manifest.values() if proj.get("port")}
    with ThreadPoolExecutor(max_workers=max(1, len(ports))) as pool:
        port_open = dict(zip(ports, pool.map(is_port_open, ports)))
    for key, proj in manifest.items():
        port = proj.get("port", 0)
        mutex_gui = proj.get("mutex_gui")
        mutex_bot = proj.get("mutex_bot")

        if port:
            running = port_open[port]
        elif mutex_gui or mutex_bot:
            running = is_mutex_active(mutex_gui) or is_mutex_active(mutex_bot)
        elif proj.get("pipe"):
            running = is_pipe_open(proj["pipe"])
        else:
            running = False
        if not running and proj.get("process_name"):
            running = bool(window_processes(proj["process_name"]))  # aberto por fora do Jarvis, sem a porta de controle

        status_report[key] = {
            "name": proj.get("name", key),
            "running": running,
            "port": port,
            "type": proj.get("type"),
        }
    return status_report
