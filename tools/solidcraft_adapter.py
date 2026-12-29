"""
solidcraft_adapter.py - Adaptador de Controle para o SolidCraft 3D

Permite ao Jarvis monitorar o estado do modelador CAD 3D, controlar o ciclo de vida
(iniciar/parar) e se comunicar com o canal de controle TCP JSON-RPC (porta padrão 27878).
Opera de maneira leve e assíncrona, sem sobrecarregar a visão computacional.
"""

import json
import logging
import os
import socket
from typing import Dict, Any, Optional

from tools.process_supervisor import (
    is_port_open,
    start_project,
    stop_project,
    window_processes,
)

logger = logging.getLogger(__name__)

DEFAULT_PORT = 27878
PROCESS_NAME = "solidcraft.exe"


def _is_solidcraft_running() -> bool:
    """Verifica se a janela do SolidCraft ou a porta do canal de controle estão ativos."""
    if is_port_open(DEFAULT_PORT):
        return True
    return bool(window_processes(PROCESS_NAME))


def get_solidcraft_status() -> Dict[str, Any]:
    """Retorna o status do SolidCraft 3D e conectividade do canal de controle."""
    port_open = is_port_open(DEFAULT_PORT)
    proc_running = _is_solidcraft_running()
    return {
        "running": proc_running or port_open,
        "control_port": DEFAULT_PORT,
        "control_channel_active": port_open,
        "process_name": PROCESS_NAME
    }


def send_solidcraft_rpc(method: str, params: Optional[Dict[str, Any]] = None, timeout: float = 1.5) -> Dict[str, Any]:
    """
    Envia uma mensagem JSON-RPC para o canal de controle do SolidCraft via TCP socket.
    Latência média: < 10ms.
    """
    if not is_port_open(DEFAULT_PORT):
        return {
            "status": "error",
            "message": f"Canal de controle do SolidCraft fechado (porta {DEFAULT_PORT} offline)."
        }

    payload = {
        "id": 1,
        "method": method,
        "params": params or {}
    }

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(("127.0.0.1", DEFAULT_PORT))
            raw_msg = json.dumps(payload) + "\n"
            s.sendall(raw_msg.encode("utf-8"))
            
            data = s.recv(4096)
            if data:
                res = json.loads(data.decode("utf-8").strip())
                return {"status": "ok", "response": res}
            return {"status": "error", "message": "Nenhuma resposta recebida do SolidCraft."}
    except Exception as e:
        logger.warning(f"Erro na comunicação com SolidCraft: {e}")
        return {"status": "error", "message": f"Falha no canal de controle SolidCraft: {e}"}


def execute_solidcraft_action(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Ponto de entrada unificado para controle do SolidCraft 3D.
    Ações suportadas:
      - 'status': status do processo e do canal de controle (porta 27878)
      - 'rpc': executa um comando remoto (engine.execute, ui.screenshot, etc)
      - 'start': inicia o SolidCraft
      - 'stop': encerra o processo do SolidCraft
    """
    params = params or {}
    act = (action or "").strip().lower()

    if act == "status":
        return get_solidcraft_status()

    elif act in ("rpc", "execute", "command"):
        method = params.get("method", "engine.execute")
        rpc_params = params.get("params", {})
        return send_solidcraft_rpc(method, rpc_params)

    elif act == "start":
        ok, msg = start_project("solidcraft")
        return {"status": "ok" if ok else "error", "message": msg}

    elif act == "stop":
        ok, msg = stop_project("solidcraft")
        return {"status": "ok" if ok else "error", "message": msg}

    else:
        return {
            "status": "error",
            "message": f"Ação desconhecida '{action}'. Use status, rpc, start ou stop."
        }
