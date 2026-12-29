"""
FIFA Adapter — Adaptador de controle total do FIFA Web Bot v3.5 para o Jarvis.
Comunicação local ultrarrápida via Socket TCP (porta 8765) com sanitização de saída para voz.
"""

import asyncio
import hmac
import json
import logging
import os
from pathlib import Path
from typing import Dict, Any, Optional

from tools.process_supervisor import is_port_open, start_project, stop_project

logger = logging.getLogger("FifaAdapter")

FIFA_DIR = Path(os.getenv("FIFA_BOT_PATH", str(Path.home() / "Desktop" / "Programação" / "FIFA_UT_BOT")))
PORT = 8765
HOST = "127.0.0.1"


def _get_token() -> str:
    """Carrega o token de controle configurado no .env do FIFA_UT_BOT ou nas variáveis do sistema."""
    token = os.getenv("TK_CONTROL_TOKEN")
    if token and token != "seu_token_seguro_aqui":
        return token

    env_path = FIFA_DIR / ".env"
    if env_path.exists():
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("TK_CONTROL_TOKEN="):
                        val = line.split("=", 1)[1].strip().strip("'").strip('"')
                        if val:
                            return val
        except Exception:
            pass
    return "seu_token_seguro_aqui"


async def send_fifa_socket_command(command: dict, timeout: float = 3.0) -> dict:
    """Envia um comando JSON autenticado ao socket TCP do bot."""
    token = _get_token()
    payload = {"token": token, "command": command}
    data = (json.dumps(payload) + "\n").encode("utf-8")

    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(HOST, PORT),
            timeout=timeout
        )
        writer.write(data)
        await writer.drain()
        response_line = await asyncio.wait_for(
            reader.readline(),
            timeout=timeout
        )
        writer.close()
        await writer.wait_closed()
        if not response_line:
            return {"status": "error", "reason": "empty_response"}
        return json.loads(response_line.decode("utf-8"))
    except asyncio.TimeoutError:
        return {"status": "error", "reason": "timeout"}
    except ConnectionRefusedError:
        return {"status": "error", "reason": "offline"}
    except Exception as e:
        return {"status": "error", "reason": str(e)}


async def execute_fifa_action(
    action: str,
    params: Optional[dict] = None,
    auto_start: bool = True
) -> str:
    """
    Executa qualquer ação no FIFA Bot com tratamento de ciclo de vida e resposta concisa para voz.
    """
    params = params or {}
    command = {"action": action}
    command.update(params)

    # Normalização de nomes de parâmetros para o protocolo exato do tk_server.py
    if action == "open_packages":
        qtd = params.get("quantity") or params.get("qtd") or 5
        modo = params.get("modo") or params.get("mode") or ("api" if params.get("api_mode", True) else "visual")
        api_mode = True if modo == "api" else False
        command["quantity"] = int(qtd)
        command["api_mode"] = api_mode

    elif action == "add_dme":
        nome = params.get("name") or params.get("dme_nome") or params.get("nome") or ""
        qtd = params.get("quantity") or params.get("qtd") or 1
        command["name"] = str(nome)
        command["quantity"] = int(qtd)

    elif action in ("run_dme_queue", "run_daily_dmes"):
        recycle = params.get("recycle", True)
        command["recycle"] = bool(recycle)

    elif action == "galeria_simular":
        set_id = params.get("set_id", 90)
        alvo = params.get("alvo", "S")
        command["set_id"] = int(set_id)
        command["alvo"] = str(alvo).upper()

    elif action == "galeria_comprar":
        set_id = int(params.get("set_id", 90))
        alvo = str(params.get("alvo", "S"))[:1].upper()
        teto = int(params.get("teto", 18000))
        confirmado = bool(params.get("confirmado") or params.get("confirm"))
        if not confirmado:
            return f"Atenção, senhor: a compra de cartas para o conjunto {set_id} (nota {alvo}) pode consumir até {teto:,} moedas. Por favor, confirme se autoriza a compra."
        command["set_id"] = set_id
        command["alvo"] = alvo
        command["teto"] = teto
        command["confirmado"] = True

    elif action == "galeria_revender":
        set_id = int(params.get("set_id", 0))
        liquidar = bool(params.get("liquidar") or params.get("prejuizo", False))
        confirmado = bool(params.get("confirmado") or params.get("confirm"))
        if not confirmado:
            modo = "aceitando prejuízo" if liquidar else "sem prejuízo"
            return f"Atenção, senhor: deseja listar as cartas para revenda no mercado ({modo})? Por favor, confirme se autoriza a revenda."
        command["set_id"] = set_id
        command["liquidar"] = liquidar
        command["confirmado"] = True

    elif action == "update_settings":
        if "speed" in params:
            command["speed"] = float(params["speed"])
        if "randomness" in params:
            command["randomness"] = float(params["randomness"])
        if "pause" in params:
            command["pause"] = float(params["pause"])

    # Verifica se o bot está rodando
    if not is_port_open(PORT):
        if action in ("start", "open", "iniciar", "start_browser"):
            started, msg = start_project("fifa_bot")
            if not started:
                return f"Falha ao iniciar o FIFA Bot: {msg}"
            # Aguarda a porta do socket abrir para disparar o navegador Chrome
            for _ in range(12):
                await asyncio.sleep(0.5)
                if is_port_open(PORT):
                    break
            if is_port_open(PORT):
                await send_fifa_socket_command({"action": "start_browser"})
                return "FIFA Bot e navegador do Web App iniciados com sucesso, senhor."
            return "Iniciando o FIFA Bot em segundo plano. O Web App deve abrir em instantes."
        elif auto_start:
            # Tenta subir automaticamente antes de falhar
            start_project("fifa_bot")
            return "O FIFA Bot estava fechado. Inicializei o serviço em segundo plano; aguarde o carregamento do Web App."
        else:
            return "O FIFA Bot está fechado no momento, senhor. Posso iniciá-lo se desejar."

    # Ações de Ciclo de Vida gerenciadas diretamente
    if action in ("start", "iniciar", "open", "abrir"):
        # Garante que o navegador seja aberto se o processo já estiver online
        await send_fifa_socket_command({"action": "start_browser"})
        return "O FIFA Bot já está em execução. O navegador do Web App foi acionado, senhor."

    if action in ("shutdown", "fechar", "sair"):
        stopped, msg = stop_project("fifa_bot")
        return "FIFA Bot encerrado com sucesso, senhor." if stopped else f"Falha ao fechar: {msg}"

    # Ações enviadas ao Socket TCP
    res = await send_fifa_socket_command(command)
    status = res.get("status")

    if status == "ok":
        # Se for consulta de status, retorna o relatório de voz sintetizado
        if action == "get_status":
            data = res.get("data", {})
            return data.get("voice_report", "FIFA Bot online e operacional.")

        # Respostas personalizadas e amigáveis para ações específicas
        if action == "open_packages":
            qtd = params.get("qtd", 5)
            modo = params.get("modo", "api")
            return f"Iniciando a abertura de {qtd} pacotes no modo {modo}, senhor."

        if action == "run_dme_queue":
            return "Fila de DMEs iniciada com sucesso. O bot começará a resolução."

        if action == "run_daily_dmes":
            return "Execução de DMEs diários iniciada."

        if action == "stop_task":
            return "Automação do FIFA Bot interrompida imediatamente."

        if action == "clear_dme_queue":
            return "Fila de DMEs limpa com sucesso."

        if action == "add_dme":
            dme_nome = params.get("dme_nome", "DME")
            qtd = params.get("qtd", 1)
            return f"{qtd}x '{dme_nome}' adicionado à fila de DMEs."

        if action == "inspect":
            return "Sincronização de DMEs favoritos concluída no Web App."

        if action == "go_to_favorites":
            return "Navegando até a aba de DMEs Favoritos."

        if action == "start_browser":
            return "Comando enviado para iniciar o navegador Chrome com o Web App da EA."

        if action == "close_browser":
            return "Comando enviado para fechar o navegador do FIFA."

        if action == "take_screenshot":
            return "Captura de tela do Web App gerada com sucesso."

        if action == "diagnostico":
            return "Diagnóstico de conexão executado com sucesso."

        if action == "galeria_comprar":
            return f"Compra autorizada. O bot está comprando as cartas para o conjunto {command.get('set_id')} até o teto de {command.get('teto'):,} moedas."

        if action == "galeria_revender":
            return "Revenda autorizada. O bot está listando as cartas no mercado de transferências."

        if action.startswith("galeria_"):
            return f"Ação de Galeria '{action.replace('galeria_', '')}' disparada com sucesso."

        return f"Comando '{action}' executado com sucesso pelo FIFA Bot."

    else:
        reason = res.get("reason", "erro desconhecido")
        if reason == "offline":
            return "O FIFA Bot não respondeu na porta local. Ele pode ter sido encerrado."
        elif reason == "auth_failed":
            return "Erro de autenticação de token com o FIFA Bot. Verifique o TK_CONTROL_TOKEN."
        return f"O FIFA Bot relatou um problema: {reason}."
