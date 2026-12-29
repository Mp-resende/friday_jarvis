"""
cadcraft_adapter.py - Adaptador de Controle para o CADCraft 2D

Permite ao Jarvis:
  1. Controlar e desenhar AO VIVO na interface gráfica aberta do CADCraft 2D
     via canal TCP JSON-lines na porta 7979 (`cmdline.input`, `cmdline.script`,
     `engine.execute`, `drawing.inspect`, `app.open`, `app.save`, etc.).
  2. Executar operações headless via `cadcraft-cli.exe` (`info`, `convert`,
     `sample`, `commands`) e gerenciar o ciclo de vida (`start`, `stop`, `status`).
"""

import json
import logging
import os
import socket
import subprocess
import time
from typing import Dict, Any, Optional, List

from tools.process_supervisor import (
    is_port_open,
    start_project,
    stop_project,
    load_manifest,
    window_processes,
)

logger = logging.getLogger(__name__)

DEFAULT_CLI_PATH = r"C:\Program Files\CADCraft\cadcraft-cli.exe"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 7979
PROCESS_NAME = "cadcraft.exe"
_MAX_RPC_BYTES = 4 * 1024 * 1024


def _get_cli_path() -> str:
    """Obtém o caminho do executável do cadcraft-cli do manifesto ou fallback."""
    manifest = load_manifest().get("cadcraft") or {}
    path = manifest.get("cli_path", DEFAULT_CLI_PATH)
    if os.path.exists(path):
        return path
    return DEFAULT_CLI_PATH


def _is_cadcraft_process_running() -> bool:
    """Verifica se a janela do CADCraft está aberta."""
    return bool(window_processes(PROCESS_NAME))


def _is_cadcraft_running() -> bool:
    """Verifica se o processo cadcraft.exe ou a porta 7979 estão ativos."""
    return is_port_open(DEFAULT_PORT, DEFAULT_HOST) or _is_cadcraft_process_running()


def get_cadcraft_status() -> Dict[str, Any]:
    """Retorna o status do CADCraft 2D (servidor RPC porta 7979 e processo GUI)."""
    port_active = is_port_open(DEFAULT_PORT, DEFAULT_HOST)
    proc_running = _is_cadcraft_process_running()
    cli_exists = os.path.exists(_get_cli_path())
    return {
        "running": port_active or proc_running,
        "port_7979_active": port_active,
        "live_control_ready": port_active,
        "process_running": proc_running,
        "cli_available": cli_exists,
        "cli_path": _get_cli_path() if cli_exists else None,
    }


def send_cadcraft_rpc(
    method: str,
    params: Optional[Dict[str, Any]] = None,
    timeout: float = 5.0,
) -> Dict[str, Any]:
    """Envia uma requisição JSON-lines para o canal de controle ao vivo do CADCraft (porta 7979)."""
    if not is_port_open(DEFAULT_PORT, DEFAULT_HOST):
        if _is_cadcraft_process_running():
            return {
                "status": "error",
                "message": (
                    f"O CADCraft está aberto, mas sem o canal de controle na porta {DEFAULT_PORT}. "
                    "Use action='start' com restart=true para reabri-lo com --control 7979."
                ),
            }
        return {
            "status": "error",
            "message": (
                f"Canal de controle do CADCraft offline (porta {DEFAULT_PORT} fechada). "
                "Use action='start' para abrir a interface com controle ao vivo."
            ),
        }

    payload = {"id": 1, "method": method, "params": params or {}}
    raw_msg = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")

    try:
        with socket.create_connection((DEFAULT_HOST, DEFAULT_PORT), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(raw_msg)
            buf = bytearray()
            while len(buf) < _MAX_RPC_BYTES:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                buf.extend(chunk)
                if b"\n" in chunk:
                    break

        if not buf:
            return {"status": "error", "message": "Nenhuma resposta recebida do CADCraft."}

        line = buf.decode("utf-8", errors="replace").splitlines()[0].strip()
        resp = json.loads(line)
        if resp.get("ok") is True:
            return {"status": "ok", "method": method, "result": resp.get("result")}
        return {
            "status": "error",
            "method": method,
            "message": str(resp.get("error") or "Comando recusado pelo CADCraft."),
            "state": resp.get("state"),
        }
    except Exception as e:
        logger.warning(f"Erro na comunicação TCP com CADCraft (porta {DEFAULT_PORT}): {e}")
        return {"status": "error", "method": method, "message": f"Falha no canal ao vivo CADCraft: {e}"}


def cadcraft_start(wait_rpc: bool = True, restart_if_no_rpc: bool = False) -> Dict[str, Any]:
    """Inicia a interface gráfica do CADCraft com canal de controle na porta 7979."""
    if is_port_open(DEFAULT_PORT, DEFAULT_HOST):
        return {
            "status": "ok",
            "live_control_ready": True,
            "message": f"CADCraft 2D já está aberto e pronto para desenho ao vivo (porta {DEFAULT_PORT} ativa).",
        }

    if _is_cadcraft_process_running():
        if not restart_if_no_rpc:
            return {
                "status": "warning",
                "live_control_ready": False,
                "message": (
                    f"O CADCraft já está aberto, mas a porta {DEFAULT_PORT} não está ativa. "
                    "Chame action='start' com {\"restart\": true} para reiniciar com controle ao vivo."
                ),
            }
        stop_project("cadcraft")
        time.sleep(0.8)

    ok, msg = start_project("cadcraft")
    if not ok:
        return {"status": "error", "live_control_ready": False, "message": msg}

    if wait_rpc:
        deadline = time.time() + 8.0
        while time.time() < deadline:
            if is_port_open(DEFAULT_PORT, DEFAULT_HOST):
                return {
                    "status": "ok",
                    "live_control_ready": True,
                    "message": f"CADCraft 2D iniciado com controle ao vivo ativo na porta {DEFAULT_PORT}.",
                }
            time.sleep(0.25)

    return {
        "status": "ok",
        "live_control_ready": is_port_open(DEFAULT_PORT, DEFAULT_HOST),
        "message": msg,
    }


def cadcraft_command_line(text: str) -> Dict[str, Any]:
    """Executa uma linha na barra de comando ao vivo do CADCraft (sintaxe AutoCAD)."""
    return send_cadcraft_rpc("cmdline.input", {"text": text})


def cadcraft_script(text: str) -> Dict[str, Any]:
    """Executa um script multi-linha ao vivo na tela aberta do CADCraft."""
    return send_cadcraft_rpc("cmdline.script", {"text": text}, timeout=10.0)


def cadcraft_execute(command: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Executa um comando estruturado JSON diretamente no motor da janela aberta."""
    return send_cadcraft_rpc("engine.execute", {"command": command, "params": params or {}})


def cadcraft_inspect_live(entities: bool = False, limit: int = 50) -> Dict[str, Any]:
    """Inspeciona o desenho atualmente aberto na tela do CADCraft."""
    return send_cadcraft_rpc("drawing.inspect", {"entities": bool(entities), "limit": int(limit)})


def cadcraft_new_drawing(metric: bool = True) -> Dict[str, Any]:
    """Cria um novo desenho na janela aberta do CADCraft."""
    return cadcraft_execute("new", {"metric": bool(metric)})


def cadcraft_open_live(path: str) -> Dict[str, Any]:
    """Abre um arquivo DXF/DWG na janela aberta do CADCraft."""
    if not os.path.exists(path):
        return {"status": "error", "message": f"Arquivo não encontrado: {path}"}
    return send_cadcraft_rpc("app.open", {"path": os.path.abspath(path)}, timeout=10.0)


def cadcraft_save_live(path: Optional[str] = None) -> Dict[str, Any]:
    """Salva ou exporta o desenho aberto na tela do CADCraft."""
    params = {"path": os.path.abspath(path)} if path else {}
    return send_cadcraft_rpc("app.save", params, timeout=10.0)


def cadcraft_cancel() -> Dict[str, Any]:
    """Envia Escape para cancelar o comando ativo ou limpar a seleção na tela."""
    return send_cadcraft_rpc("cmdline.key", {"key": "escape"})


def cadcraft_info(file_path: str) -> Dict[str, Any]:
    """Inspeciona um arquivo DXF e extrai entidades, layers e extents estruturados (CLI)."""
    cli = _get_cli_path()
    if not os.path.exists(cli):
        return {"status": "error", "message": f"CLI não encontrado: {cli}"}
    if not os.path.exists(file_path):
        return {"status": "error", "message": f"Arquivo não encontrado: {file_path}"}

    try:
        cmd = [cli, "info", os.path.abspath(file_path)]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
        if res.returncode == 0:
            data = json.loads(res.stdout)
            return {
                "status": "ok",
                "file": file_path,
                "entityCount": data.get("entityCount", 0),
                "counts": data.get("counts", {}),
                "layers": [l.get("name") for l in data.get("layers", [])],
                "extents": data.get("extents"),
                "space": data.get("space"),
            }
        return {"status": "error", "message": res.stderr.strip()}
    except Exception as e:
        return {"status": "error", "message": str(e)}


def cadcraft_convert(in_path: str, out_path: str) -> Dict[str, Any]:
    """Converte um arquivo de desenho (.dxf para .dwg, .svg, .png ou .pdf)."""
    cli = _get_cli_path()
    if not os.path.exists(cli):
        return {"status": "error", "message": f"CLI não encontrado: {cli}"}
    if not os.path.exists(in_path):
        return {"status": "error", "message": f"Arquivo de entrada não encontrado: {in_path}"}

    try:
        cmd = [cli, "convert", os.path.abspath(in_path), os.path.abspath(out_path)]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10)
        if res.returncode == 0:
            return {
                "status": "ok",
                "message": res.stdout.strip(),
                "output_file": out_path,
                "size_bytes": os.path.getsize(out_path) if os.path.exists(out_path) else 0,
            }
        return {"status": "error", "message": res.stderr.strip()}
    except Exception as e:
        return {"status": "error", "message": str(e)}


def cadcraft_sample(kind: str = "bracket", out_path: Optional[str] = None) -> Dict[str, Any]:
    """Gera um desenho paramétrico de exemplo (bracket ou floorplan)."""
    cli = _get_cli_path()
    if not os.path.exists(cli):
        return {"status": "error", "message": f"CLI não encontrado: {cli}"}

    k = kind.lower().strip()
    if k not in ("bracket", "floorplan"):
        k = "bracket"

    if not out_path:
        temp_dir = os.environ.get("TEMP", r"C:\Windows\Temp")
        out_path = os.path.join(temp_dir, f"sample_{k}.dxf")

    try:
        cmd = [cli, "sample", k, os.path.abspath(out_path)]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
        if res.returncode == 0:
            return {
                "status": "ok",
                "kind": k,
                "message": res.stdout.strip(),
                "file": out_path,
            }
        return {"status": "error", "message": res.stderr.strip()}
    except Exception as e:
        return {"status": "error", "message": str(e)}


def cadcraft_commands(filter_term: Optional[str] = None) -> List[Dict[str, Any]]:
    """Lista comandos disponíveis do CADCraft, com filtro opcional."""
    if is_port_open(DEFAULT_PORT, DEFAULT_HOST):
        rpc = send_cadcraft_rpc("engine.commands", {})
        if rpc.get("status") == "ok" and isinstance(rpc.get("result"), list):
            items = rpc["result"]
            if filter_term:
                f = filter_term.strip().lower()
                items = [
                    it for it in items
                    if f in str(it.get("id", "")).lower()
                    or f in str(it.get("label", "")).lower()
                    or any(f in str(a).lower() for a in (it.get("aliases") or []))
                ]
            return [
                {"id": it.get("id"), "label": it.get("label"), "params": it.get("params", "")}
                for it in items[:20]
            ]

    cli = _get_cli_path()
    if not os.path.exists(cli):
        return []

    try:
        cmd = [cli, "commands"]
        if filter_term:
            cmd.append(filter_term)
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
        if res.returncode == 0:
            items = json.loads(res.stdout)
            return [
                {"id": it.get("id"), "label": it.get("label"), "params": it.get("params", "")}
                for it in items[:15]
            ]
        return []
    except Exception as e:
        logger.warning(f"Erro ao obter comandos cadcraft: {e}")
        return []


def execute_cadcraft_action(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Ponto de entrada unificado para controle do CADCraft 2D (ao vivo na porta 7979 e CLI).
    Ações ao vivo:
      - 'command_line' / 'cmdline': envia comando estilo AutoCAD (`{"text": "line 0,0 10,0"}`)
      - 'script': executa script multi-linha ao vivo (`{"text": "..."}`)
      - 'execute': executa comando JSON estruturado (`{"command": "circle", "params": {"center": [0,0], "radius": 5}}`)
      - 'rpc': envia qualquer método RPC bruto (`{"method": "...", "params": {...}}`)
      - 'inspect': inspeciona o desenho ativo na tela (`{"entities": true, "limit": 50}`)
      - 'new': cria novo desenho limpo na tela (`{"metric": true}`)
      - 'open': abre um arquivo na tela (`{"path": "..."}`)
      - 'save': salva/exporta o desenho da tela (`{"path": "..."}`)
      - 'cancel': cancela comando ativo na tela (Escape)
      - 'ping': testa conexão ao vivo na porta 7979
    Ações de ciclo de vida e CLI:
      - 'status', 'start', 'stop', 'info', 'convert', 'sample', 'commands'
    """
    params = params or {}
    act = (action or "").strip().lower()

    if act == "status":
        return get_cadcraft_status()

    elif act in ("command_line", "cmdline", "draw"):
        text = params.get("text") or params.get("command") or params.get("raw")
        if not text:
            return {"status": "error", "message": "Parâmetro 'text' obrigatório para command_line."}
        return cadcraft_command_line(str(text))

    elif act == "script":
        text = params.get("text") or params.get("script") or params.get("raw")
        if not text:
            return {"status": "error", "message": "Parâmetro 'text' obrigatório para script."}
        return cadcraft_script(str(text))

    elif act == "execute":
        command = params.get("command") or params.get("id")
        if not command:
            return {"status": "error", "message": "Parâmetro 'command' obrigatório para execute."}
        cmd_params = params.get("params") if isinstance(params.get("params"), dict) else {}
        return cadcraft_execute(str(command), cmd_params)

    elif act == "rpc":
        method = params.get("method")
        if not method:
            return {"status": "error", "message": "Parâmetro 'method' obrigatório para rpc."}
        rpc_params = params.get("params") if isinstance(params.get("params"), dict) else {}
        return send_cadcraft_rpc(str(method), rpc_params)

    elif act == "inspect":
        return cadcraft_inspect_live(
            entities=bool(params.get("entities", False)),
            limit=int(params.get("limit", 50)),
        )

    elif act == "new":
        return cadcraft_new_drawing(metric=bool(params.get("metric", True)))

    elif act == "open":
        path = params.get("path") or params.get("file")
        if not path:
            return {"status": "error", "message": "Parâmetro 'path' obrigatório para open."}
        return cadcraft_open_live(str(path))

    elif act == "save":
        path = params.get("path") or params.get("file")
        return cadcraft_save_live(str(path) if path else None)

    elif act == "cancel":
        return cadcraft_cancel()

    elif act == "ping":
        return send_cadcraft_rpc("ping", {})

    elif act == "info":
        file_path = params.get("file") or params.get("path")
        if not file_path:
            return {"status": "error", "message": "Parâmetro 'file' obrigatório."}
        return cadcraft_info(file_path)

    elif act == "convert":
        in_p = params.get("in_file") or params.get("input") or params.get("in")
        out_p = params.get("out_file") or params.get("output") or params.get("out")
        if not in_p or not out_p:
            return {"status": "error", "message": "Parâmetros 'in_file' e 'out_file' são obrigatórios."}
        return cadcraft_convert(in_p, out_p)

    elif act == "sample":
        kind = params.get("kind", "bracket")
        out_p = params.get("out_file")
        return cadcraft_sample(kind, out_p)

    elif act in ("commands", "comandos"):
        f = params.get("filter")
        cmds = cadcraft_commands(f)
        return {"status": "ok", "count": len(cmds), "commands": cmds}

    elif act == "start":
        return cadcraft_start(
            wait_rpc=bool(params.get("wait", True)),
            restart_if_no_rpc=bool(params.get("restart", False)),
        )

    elif act == "stop":
        ok, msg = stop_project("cadcraft")
        return {"status": "ok" if ok else "error", "message": msg}

    else:
        return {
            "status": "error",
            "message": (
                f"Ação desconhecida '{action}'. Use status, start, stop, command_line, "
                "script, execute, inspect, new, open, save, cancel, ping, info, convert, sample ou commands."
            ),
        }
