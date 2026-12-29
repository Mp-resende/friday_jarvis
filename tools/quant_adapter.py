"""
QuantTrack Adapter — Adaptador de controle do sistema de análise quantitativa e trading para o Jarvis.
Comunicação local HTTP REST autenticada (porta 8001) e fallback para SQLite quanttrack.db.
"""

import asyncio
import json
import logging
import os
import sqlite3
from pathlib import Path
from typing import Dict, Any, Optional
import requests

from tools.process_supervisor import is_port_open, start_project, stop_project

logger = logging.getLogger("QuantAdapter")

QUANT_DIR = Path(os.getenv("ANALISE_QUANT_PATH", str(Path.home() / "Desktop" / "Programação" / "Analise-Quant")))
QUANT_PORT = 8001
QUANT_API_URL = f"http://127.0.0.1:{QUANT_PORT}"
QUANT_DB_PATH = QUANT_DIR / "quanttrack.db"


def latest_signals() -> tuple[Path | None, dict]:
    """Varredura mais recente (sinais/sinais_AAAA-MM-DD.json) e o arquivo de onde veio; (None, {}) se não houver."""
    path = max((QUANT_DIR / "sinais").glob("sinais_????-??-??.json"), default=None)
    if path is None:
        return None, {}
    return path, json.loads(path.read_text(encoding="utf-8"))


def _get_api_key() -> str:
    """Carrega a API_SECRET_KEY do .env do Analise-Quant."""
    key = os.getenv("QUANT_API_KEY") or os.getenv("API_SECRET_KEY")
    if key and len(key) >= 24:
        return key

    env_path = QUANT_DIR / ".env"
    if env_path.exists():
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("API_SECRET_KEY="):
                        val = line.split("=", 1)[1].strip().strip("'").strip('"')
                        if len(val) >= 24:
                            return val
        except Exception:
            pass
    return ""


def _auth_headers() -> dict:
    key = _get_api_key()
    headers = {"Content-Type": "application/json"}
    if key:
        headers["X-API-Key"] = key
    return headers


async def quant_get_status(auto_start: bool = False) -> str:
    """
    Retorna o status consolidado do QuantTrack (API, sinais de hoje e posições em carteira).
    """
    if not is_port_open(QUANT_PORT):
        if auto_start:
            started, msg = start_project("analise_quant")
            if started:
                return "O QuantTrack estava desligado. Inicializei o servidor em segundo plano; tente novamente em instantes."
            return f"Não foi possível iniciar o QuantTrack: {msg}"

        # Fallback de leitura rápida direta do banco SQLite mesmo com a API desligada
        if QUANT_DB_PATH.exists():
            try:
                conn = sqlite3.connect(QUANT_DB_PATH)
                cur = conn.cursor()
                cur.execute("SELECT COUNT(*), SUM(total_investido) FROM posicoes WHERE status IN ('aberta', 'aberto')")
                row = cur.fetchone()
                abertos = row[0] if row else 0
                investido = (row[1] or 0.0) if row else 0.0
                conn.close()
                return (
                    f"QuantTrack Dashboard está fechado no momento, senhor. "
                    f"No banco de dados local constam {abertos} posições em aberto, "
                    f"somando R$ {investido:,.2f} investidos. Posso abrir o servidor se desejar."
                )
            except Exception:
                pass
        return "O servidor do QuantTrack está fechado no momento, senhor. Posso iniciá-lo se desejar."

    # Se a API estiver online, busca dados ricos via HTTP
    try:
        loop = asyncio.get_running_loop()

        def _fetch():
            sinais_res = requests.get(f"{QUANT_API_URL}/api/sinais/hoje", headers=_auth_headers(), timeout=2.5)
            trades_res = requests.get(f"{QUANT_API_URL}/api/trades", headers=_auth_headers(), timeout=2.5)
            return sinais_res, trades_res

        s_res, t_res = await loop.run_in_executor(None, _fetch)

        sinais_txt = "Nenhum novo sinal hoje"
        if s_res.status_code == 200:
            s_data = s_res.json()
            sinais = s_data.get("sinais", []) if isinstance(s_data, dict) else s_data
            if sinais:
                ativos = ", ".join([s.get("ticker", "") for s in sinais[:4]])
                sinais_txt = f"{len(sinais)} novos sinais de compra ({ativos})"

        posicoes_txt = "Nenhuma posição aberta"
        if t_res.status_code == 200:
            trades = t_res.json()
            if isinstance(trades, list):
                abertos = [t for t in trades if t.get("status") in ("aberta", "aberto")]
                if abertos:
                    tickers = ", ".join([p.get("ticker", "") for p in abertos[:4]])
                    posicoes_txt = f"{len(abertos)} posições em aberto ({tickers})"

        return f"QuantTrack online. {sinais_txt}. Carteira: {posicoes_txt}."

    except Exception as e:
        logger.error(f"Erro ao buscar status do QuantTrack: {e}")
        return "QuantTrack online na porta 8001, mas houve lentidão ao coletar o resumo da API."


async def execute_quant_action(action: str, params: Optional[dict] = None) -> str:
    """
    Executa comandos no QuantTrack: screener, análise individual de ticker, scheduler e posições.
    """
    params = params or {}
    action = action.lower().strip()

    # Ciclo de vida
    if action in ("start", "iniciar", "open", "abrir"):
        started, msg = start_project("analise_quant")
        return "Iniciando o servidor do QuantTrack em segundo plano, senhor." if started else f"Não foi possível iniciar o QuantTrack: {msg}"

    if action in ("shutdown", "fechar", "close", "sair"):
        stopped, msg = stop_project("analise_quant")
        return "QuantTrack encerrado com sucesso, senhor." if stopped else f"Não consegui fechar o QuantTrack: {msg}"

    if not is_port_open(QUANT_PORT):
        started, msg = start_project("analise_quant")
        if started:
            return "O servidor do QuantTrack estava desligado. Inicializei o processo em segundo plano; aguarde alguns segundos."
        return f"O servidor do QuantTrack está desligado e falhou ao iniciar: {msg}"

    loop = asyncio.get_running_loop()

    try:
        # Disparo do Screener
        if action in ("run_screener", "screener", "varredura"):
            def _post_screener():
                return requests.post(f"{QUANT_API_URL}/api/screener/run", headers=_auth_headers(), timeout=3.0)
            res = await loop.run_in_executor(None, _post_screener)
            if res.status_code in (200, 202):
                return "Screener quantitativo disparado com sucesso. A varredura de mercado está rodando em segundo plano."
            return f"O screener retornou código {res.status_code}."

        # Status do Screener
        if action == "screener_status":
            def _get_sc_status():
                return requests.get(f"{QUANT_API_URL}/api/screener/status", headers=_auth_headers(), timeout=2.0)
            res = await loop.run_in_executor(None, _get_sc_status)
            if res.status_code == 200:
                d = res.json()
                rodando = d.get("running", False)
                return "O screener está trabalhando no momento." if rodando else "O screener está ocioso."
            return "Não consegui consultar o status do screener."

        # Análise síncrona de um ativo específico
        if action in ("analise", "analisar_ativo", "analisar"):
            ticker = params.get("ticker", "").upper().strip()
            if not ticker:
                return "Por favor, informe o ticker do ativo que deseja analisar (ex: PETR4, VALE3, BBAS3)."

            def _analisar():
                return requests.get(f"{QUANT_API_URL}/api/analise-sync/{ticker}", headers=_auth_headers(), timeout=12.0)

            res = await loop.run_in_executor(None, _analisar)
            if res.status_code == 200:
                data = res.json()
                sinal = data.get("sinal", "Neutro")
                rsi = data.get("rsi", "N/A")
                score = data.get("score_final", data.get("score", "N/A"))
                preco = data.get("preco_atual", data.get("preco", "N/A"))
                return (
                    f"Análise de {ticker}: Sinal {sinal}. "
                    f"Preço atual: R$ {preco}. IFR/RSI: {rsi}. Score: {score}."
                )
            elif res.status_code == 404:
                return f"Não foram encontrados dados suficientes para o ticker {ticker}."
            return f"A análise de {ticker} respondeu com erro ({res.status_code})."

        # Agendador Automático (Scheduler)
        if action == "scheduler_status":
            def _sc_status():
                return requests.get(f"{QUANT_API_URL}/api/scheduler/status", headers=_auth_headers(), timeout=2.0)
            res = await loop.run_in_executor(None, _sc_status)
            if res.status_code == 200:
                ativo = res.json().get("ativo", False)
                return "O agendador automático de coletas está ativo." if ativo else "O agendador automático está pausado."
            return "Erro ao consultar o agendador."

        if action == "scheduler_run_now":
            def _sc_run():
                return requests.post(f"{QUANT_API_URL}/api/scheduler/run-now", headers=_auth_headers(), timeout=3.0)
            res = await loop.run_in_executor(None, _sc_run)
            if res.status_code in (200, 202):
                return "Rotina agendada executada sob demanda com sucesso."
            return f"Erro ao acionar agendador ({res.status_code})."

        # Resumo da Carteira (Trades MTM)
        if action in ("carteira", "posicoes", "trades"):
            def _get_trades():
                return requests.get(f"{QUANT_API_URL}/api/trades/mtm", headers=_auth_headers(), timeout=4.0)
            res = await loop.run_in_executor(None, _get_trades)
            if res.status_code == 200:
                d = res.json()
                total = d.get("total_posicoes", len(d.get("itens", [])))
                resumo = d.get("pnl_total_formatado", "")
                return f"Carteira QuantTrack: {total} posições registradas. {resumo}."
            return "Não foi possível calcular a valorização da carteira no momento."

        return f"Ação '{action}' não reconhecida no QuantTrack."

    except requests.exceptions.Timeout:
        return "A requisição ao QuantTrack excedeu o tempo limite."
    except Exception as e:
        logger.error(f"Erro na ação {action} do QuantTrack: {e}")
        return f"Erro ao executar '{action}' no QuantTrack: {str(e)}"
