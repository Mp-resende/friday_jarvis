"""
Pomodoro Adapter — Controle do Pomodoro Dev Tracker (Flutter / Notion) para o Jarvis.
Comunicação local HTTP REST com autenticação por token e gestão de ciclo de vida (porta 8082).
"""

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Optional
import requests

from tools._lk import function_tool, RunContext
from tools.process_supervisor import is_port_open, start_project, stop_project

logger = logging.getLogger("PomodoroAdapter")

POMODORO_PORT = 8082
POMODORO_API_URL = f"http://127.0.0.1:{POMODORO_PORT}/api"

_TOKEN_PATHS = [
    Path(r"C:\Users\Usuario\Desktop\Programação\App_Pomodoro_Notion\releases\windows\api_token.json"),
    Path(os.path.expandvars(r"%APPDATA%\PomodoroNotion\api_token.json")),
]


def _get_pomodoro_token() -> str:
    """Recupera o token de pareamento configurado no app Flutter."""
    token = os.getenv("POMODORO_TOKEN")
    if token and len(token) >= 16:
        return token

    for p in _TOKEN_PATHS:
        if p.exists():
            try:
                with open(p, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                    tok = data.get("token")
                    if tok and len(tok) >= 16:
                        return str(tok)
            except Exception:
                pass
    return ""


def _auth_headers() -> dict:
    token = _get_pomodoro_token()
    headers = {"Content-Type": "application/json"}
    if token:
        headers["x-pomodoro-token"] = token
    return headers


@function_tool()
async def control_pomodoro(
    context: RunContext,  # type: ignore
    action: str,
    task_name: Optional[str] = None,
    category: Optional[str] = None
) -> str:
    """
    Controla o aplicativo Pomodoro Dev Tracker.
    Ações disponíveis:
    - 'start': Inicia o timer de foco de 25 min com a tarefa informada.
    - 'pause': Pausa ou retoma a contagem de tempo.
    - 'reset': Cancela/zera o timer atual.
    - 'finish': Conclui a sessão imediatamente e salva os dados no Notion.
    - 'open' | 'iniciar': Abre o aplicativo Pomodoro no Windows.
    - 'shutdown' | 'fechar': Encerra o processo do Pomodoro.
    """
    action = action.lower().strip()

    # Gerenciamento de ciclo de vida
    if action in ("open", "iniciar", "launch"):
        started, msg = start_project("pomodoro")
        return "Abrindo o Pomodoro Dev Tracker em segundo plano, senhor."

    if action in ("shutdown", "close", "fechar", "sair"):
        stopped, msg = stop_project("pomodoro")
        return "Pomodoro Dev Tracker encerrado com sucesso, senhor." if stopped else f"Não consegui fechar o Pomodoro: {msg}"

    if action not in ["start", "pause", "reset", "finish", "complete"]:
        return "Ação do Pomodoro inválida, senhor. Escolha entre: 'start', 'pause', 'reset', 'finish', 'open' ou 'close'."

    if action == "complete":
        action = "finish"

    # Se a porta estiver fechada, sobe o executável automaticamente
    if not is_port_open(POMODORO_PORT):
        start_project("pomodoro")
        if action == "start":
            return f"O Pomodoro estava fechado. Iniciei o aplicativo em segundo plano; por favor, repita o início da tarefa '{task_name or 'foco'}' em instantes."
        return "O Pomodoro Dev Tracker estava fechado. Iniciei o aplicativo em segundo plano, senhor."

    url = f"{POMODORO_API_URL}/{action}"
    payload = {}
    if action == "start":
        if task_name:
            payload["tarefa"] = task_name
        if category:
            payload["categoria"] = category

    try:
        loop = asyncio.get_running_loop()

        def do_post():
            return requests.post(url, json=payload, headers=_auth_headers(), timeout=2.5)

        response = await loop.run_in_executor(None, do_post)

        if response.status_code == 200:
            if action == "start":
                msg = f"Timer do Pomodoro iniciado para a tarefa '{task_name or 'Foco'}'"
                if category:
                    msg += f" na categoria '{category}'"
                return f"{msg}, senhor."
            elif action == "pause":
                return "Sinal de pausar/retomar enviado para o Pomodoro."
            elif action == "reset":
                return "O timer do Pomodoro foi zerado com sucesso."
            elif action == "finish":
                return "Sessão concluída e registrada no Notion com sucesso, senhor!"
        elif response.status_code == 401:
            return "Erro de autenticação de token com o Pomodoro Dev Tracker."
        else:
            return f"O aplicativo Pomodoro respondeu com status {response.status_code}."

    except requests.exceptions.ConnectionError:
        return "Não consegui conexão local com o Pomodoro na porta 8082."
    except Exception as e:
        logger.error(f"Erro ao controlar Pomodoro: {e}")
        return f"Erro ao enviar comando para o Pomodoro: {str(e)}"


@function_tool()
async def get_pomodoro_status(context: RunContext) -> str:  # type: ignore
    """
    Retorna o status atual do Pomodoro Dev Tracker: se está rodando, tarefa atual, tempo restante e total de ciclos hoje.
    """
    if not is_port_open(POMODORO_PORT):
        return "O Pomodoro Dev Tracker está fechado no momento, senhor. Posso abri-lo se desejar."

    url = f"{POMODORO_API_URL}/status"
    try:
        loop = asyncio.get_running_loop()

        def do_get():
            return requests.get(url, headers=_auth_headers(), timeout=2.0)

        response = await loop.run_in_executor(None, do_get)

        if response.status_code == 200:
            data = response.json()
            rodando = data.get("rodando", False)
            pausado = data.get("pausado", False)
            modo_descanso = data.get("modo_descanso", False)
            tempo_fmt = data.get("tempo_restante_fmt", "25:00")
            tarefa = data.get("tarefa_atual", "")
            categoria = data.get("categoria_atual", "")
            pomodoros_hoje = data.get("pomodoros_hoje", 0)

            if not rodando:
                return f"O Pomodoro está parado no momento, senhor. Você completou {pomodoros_hoje} ciclos hoje."

            estado = "em descanso" if modo_descanso else ("pausado" if pausado else "ativo em foco")
            detalhe = f" na tarefa '{tarefa}' ({categoria})" if (tarefa and not modo_descanso) else ""

            return (
                f"Pomodoro {estado}{detalhe}. "
                f"Tempo restante: {tempo_fmt}. "
                f"Total de {pomodoros_hoje} ciclos concluídos hoje."
            )
        elif response.status_code == 401:
            return "Erro de autenticação com o servidor local do Pomodoro."
        else:
            return f"Erro ao consultar o status do Pomodoro (código {response.status_code})."

    except requests.exceptions.ConnectionError:
        return "O aplicativo Pomodoro não está respondendo na porta 8082."
    except Exception as e:
        logger.error(f"Erro ao consultar status do Pomodoro: {e}")
        return f"Erro ao consultar status do Pomodoro: {str(e)}"
