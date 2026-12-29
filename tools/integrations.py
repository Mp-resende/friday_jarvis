import os
import re
import json
import asyncio
import sqlite3
import logging
import requests
import subprocess
import time
from datetime import timedelta
from typing import Optional
from tools._lk import function_tool, RunContext
from tools.base import off_loop
from tools.base import (
    DB_PATH,
    ANALISE_QUANT_PATH,
    get_now_brasilia,
    get_now_brasilia_str
)

try:
    import aiohttp
    _AIOHTTP_AVAILABLE = True
except ImportError:
    _AIOHTTP_AVAILABLE = False

# langchain_community importado localmente em _ddg_search

async def _fetch_text(url: str, timeout: int = 6) -> Optional[str]:
    """HTTP GET assíncrono com fallback para requests."""
    if _AIOHTTP_AVAILABLE:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
                    if resp.status == 200:
                        return await resp.text()
        except Exception:
            pass
    # fallback síncrono em executor
    loop = asyncio.get_running_loop()
    try:
        resp = await loop.run_in_executor(None, lambda: requests.get(url, timeout=timeout))
        return resp.text if resp.status_code == 200 else None
    except Exception:
        return None

_search_cache: dict[str, tuple[float, str]] = {}


def _ddg_search(query: str, max_results: int = 5) -> str:
    """Busca no DuckDuckGo com timeout rigoroso (2.5s) e cache em memória (10 min)."""
    cache_key = f"{query.strip().lower()}_{max_results}"
    cached = _search_cache.get(cache_key)
    if cached and time.time() - cached[0] < 600:
        return cached[1]

    try:
        try:
            from ddgs import DDGS  # pacote novo
        except ImportError:
            from duckduckgo_search import DDGS
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            # Timeout curto de 2.5s para nunca prender a sessão de voz em tempo real
            results = list(DDGS(timeout=2.5).text(query, region="br-pt", max_results=max_results))
        if not results:
            res = f"Nenhum resultado recente encontrado para '{query}'."
        else:
            res = "\n".join(f"- {r.get('title','')}: {r.get('body','')[:200]} ({r.get('href','')})" for r in results)
        _search_cache[cache_key] = (time.time(), res)
        return res
    except Exception as e:
        logging.warning(f"DuckDuckGo search failed or timed out: {e}")
        return f"A busca na web não retornou a tempo para manter a fluidez da conversa."


def fetch_weather(city: str) -> Optional[str]:
    """Clima atual (wttr.in) em uma linha com timeout curto (2.5s), ou None."""
    from urllib.parse import quote
    try:
        r = requests.get(f"https://wttr.in/{quote(city)}?format=%l:+%c+%t+(sensação+%f),+umidade+%h,+vento+%w&lang=pt",
                         timeout=2.5, headers={"User-Agent": "curl/8"})
        if r.status_code == 200 and r.text and "Unknown location" not in r.text:
            return r.text.strip()
    except Exception as e:
        logging.warning(f"wttr.in falhou: {e}")
    return None


from cache_utils import cache_response

_weather_cache: dict = {}


@function_tool()
async def get_weather(
    context: RunContext,  # type: ignore
    city: str = "") -> str:
    """
    Get the current weather for a city (defaults to the user's city from settings).
    """
    if not city:
        try:
            import settings
            city = settings.get("assistant.city", "São Paulo")
        except Exception:
            city = "São Paulo"
    cached = _weather_cache.get(city.lower())
    if cached and time.time() - cached[0] < 600:
        return cached[1]
    try:
        result = await asyncio.wait_for(asyncio.to_thread(fetch_weather, city), timeout=3.5)
        if result:
            _weather_cache[city.lower()] = (time.time(), result)
            return result
    except asyncio.TimeoutError:
        return f"A consulta de clima para {city} demorou além do esperado, senhor."
    return f"Não foi possível obter o clima para {city} no momento."


@function_tool()
async def search_web(
    context: RunContext, # type: ignore
    query: str) -> str:
    """
    Search the web using DuckDuckGo.
    """
    try:
        loop = asyncio.get_running_loop()
        results = await asyncio.wait_for(loop.run_in_executor(None, _ddg_search, query), timeout=4.5)
        return results
    except asyncio.TimeoutError:
        return f"A busca rápida na web para '{query}' demorou muito para responder e foi cancelada para manter nossa conversa ágil."
    except Exception as e:
        logging.error(f"Error searching the web: {e}")
        return "Ocorreu um erro na busca rápida na web."    

@function_tool()
async def get_morning_briefing(
    context: RunContext, # type: ignore
    city: str = "") -> str:
    """
    Get a complete morning briefing: weather, trading signals, pending reminders, and top news.
    """
    try:
        if not city:
            try:
                import settings
                city = settings.get("assistant.city", "São Paulo")
            except Exception:
                city = "São Paulo"

        loop = asyncio.get_running_loop()

        # Execução paralela de todas as partes para responder em menos de 2.5s
        async def _fetch_weather_safe():
            try:
                weather_text = await asyncio.wait_for(asyncio.to_thread(fetch_weather, city), timeout=2.0)
                return f"🌤 Clima ({city}): {weather_text.strip()}" if weather_text else f"🌤 Clima: dados indisponíveis para {city}."
            except Exception:
                return f"🌤 Clima: indisponível no momento."

        async def _fetch_reminders_safe():
            try:
                def _read_reminders():
                    conn = sqlite3.connect(DB_PATH, timeout=2)
                    rows = conn.execute(
                        "SELECT description, remind_at FROM reminders WHERE is_done=0 ORDER BY remind_at ASC LIMIT 5"
                    ).fetchall()
                    conn.close()
                    return rows
                rows = await asyncio.wait_for(loop.run_in_executor(None, _read_reminders), timeout=1.5)
                if rows:
                    reminder_lines = "\n".join(f"  • {r[0]} às {r[1]}" for r in rows)
                    return f"📋 Lembretes pendentes:\n{reminder_lines}"
                return "📋 Lembretes: nenhum lembrete pendente para hoje."
            except Exception:
                return "📋 Lembretes: indisponíveis."

        async def _fetch_trading_safe():
            try:
                from tools.quant_adapter import latest_signals
                path, sinais_data = latest_signals()
                if path is None:
                    return "📈 Trading: nenhuma varredura encontrada."
                data = sinais_data.get("data_geracao", "")
                quando = "/".join(reversed(data.split("-")))
                # Sinal antigo não pode parecer recomendação de hoje
                if data < (get_now_brasilia() - timedelta(days=4)).strftime("%Y-%m-%d"):
                    return f"📈 Trading: sem varredura recente (a última foi em {quando})."
                sinais = sinais_data.get("sinais", [])
                tickers = ", ".join(s.get("ticker", "?") for s in sinais[:5])
                return (f"📈 Sinais de trading de {quando} ({len(sinais)} ativos): {tickers}" if tickers
                        else f"📈 Trading: sem sinais na varredura de {quando}.")
            except Exception:
                return "📈 Trading: indisponível."

        async def _fetch_news_safe():
            try:
                news = await asyncio.wait_for(loop.run_in_executor(None, _ddg_search, "top news today Brazil", 3), timeout=2.5)
                return f"📰 Principais notícias:\n{news[:350]}"
            except Exception:
                return "📰 Notícias: manchetes em atualização."

        results = await asyncio.gather(
            _fetch_weather_safe(),
            _fetch_reminders_safe(),
            _fetch_trading_safe(),
            _fetch_news_safe(),
            return_exceptions=True
        )

        sections = [f"🌅 Bom dia, senhor. Aqui está o seu briefing para {get_now_brasilia_str('%A, %d de %B')}.\n"]
        for r in results:
            if isinstance(r, str):
                sections.append(r)

        return "\n\n".join(sections)
    except Exception as e:
        logging.error(f"Morning briefing error: {e}")
        return f"Briefing rápido de {get_now_brasilia_str('%A, %d de %B')}: Sistemas operacionais, senhor."

@function_tool()
async def get_trading_status(context: RunContext) -> str: # type: ignore
    """
    Retorna o status atual do sistema de trading e análise quantitativa (QuantTrack):
    sinais gerados hoje, posições em aberto e valorização.
    """
    from tools.quant_adapter import quant_get_status
    return await quant_get_status()

@function_tool()
async def control_quant_trading(context: RunContext, action: str, ticker: str | None = None) -> str: # type: ignore
    """
    Controla o sistema de Trading e Análise Quantitativa (QuantTrack).
    Ações disponíveis:
    - 'start' | 'open': Inicia o servidor do QuantTrack (porta 8001) em segundo plano.
    - 'shutdown' | 'fechar': Encerra o processo do servidor.
    - 'run_screener': Dispara a varredura e geração de sinais de mercado em segundo plano.
    - 'screener_status': Verifica se o screener está rodando ou ocioso.
    - 'analisar': Executa análise quantitativa completa de um ticker específico (ex: ticker='PETR4', ticker='VALE3').
    - 'carteira': Resumo da carteira de posições ativas e rentabilidade.
    - 'scheduler_status': Consulta o status do agendador automático de coletas.
    - 'scheduler_run_now': Executa a rotina de coleta sob demanda imediatamente.
    """
    from tools.quant_adapter import execute_quant_action
    params = {}
    if ticker:
        params["ticker"] = ticker
    return await execute_quant_action(action, params)

async def send_fifa_command(command: dict, host: str = "127.0.0.1", port: int = 8765, timeout: float = 2.0) -> dict:
    import asyncio
    token = os.getenv("TK_CONTROL_TOKEN", "seu_token_seguro_aqui")
    payload = {"token": token, "command": command}
    data = (json.dumps(payload) + "\n").encode('utf-8')
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port),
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
        return json.loads(response_line.decode('utf-8'))
    except asyncio.TimeoutError:
        return {"status": "error", "reason": "timeout"}
    except ConnectionRefusedError:
        return {"status": "error", "reason": "FIFA Bot não está rodando"}
    except Exception as e:
        return {"status": "error", "reason": str(e)}

@function_tool()
async def control_fifa_bot(context: RunContext, action: str, extra_data: str | None = None) -> str: # type: ignore
    """
    Controla o FIFA Web Bot v3.5 via voz ou chat.
    Ações disponíveis:
    - 'start': Inicia o processo do bot e o painel em segundo plano.
    - 'shutdown': Encerra o processo do bot do FIFA.
    - 'get_status': Retorna se o navegador está aberto, se há automação rodando e status da fila.
    - 'open_packages': Abre pacotes. extra_data pode conter '{"qtd": 5, "modo": "api"}' ou '{"modo": "visual"}'.
    - 'run_dme_queue': Inicia a execução da fila de DMEs (SBCs).
    - 'run_daily_dmes': Executa os DMEs diários com limite.
    - 'stop_task': Interrompe a tarefa ou fila em andamento imediatamente.
    - 'clear_dme_queue': Limpa a fila de DMEs.
    - 'add_dme': Adiciona DME à fila. extra_data: '{"dme_nome": "Melhoria de Bronze Diária", "qtd": 5}'.
    - 'inspect': Sincroniza os DMEs favoritos do Web App.
    - 'go_to_favorites': Navega até os favoritos de DME.
    - 'diagnostico': Executa diagnóstico de conexão com os servidores da EA.
    - 'galeria_clube', 'galeria_sondar', 'galeria_simular', 'galeria_ranking': Ações da Galeria do FUT.
    - 'galeria_comprar', 'galeria_revender': gastam moedas/listam cartas. Só depois do usuário confirmar,
      com '"confirmado": true' no extra_data.
    """
    from tools.fifa_adapter import execute_fifa_action
    params = {}
    if extra_data:
        try:
            params = json.loads(extra_data)
        except Exception:
            pass
    return await execute_fifa_action(action=action, params=params)

@function_tool()
async def control_clubs_bot(context: RunContext, action: str, extra_data: str | None = None) -> str: # type: ignore
    """
    Controla o EA FC Clubs Bot (Upzin Autoplay).
    Ações disponíveis:
    - 'status': Verifica se a interface está aberta, se o bot está jogando e exibe estatísticas.
    - 'start' | 'open': Inicia a interface gráfica do Clubs Bot.
    - 'stop' | 'shutdown': Encerra o bot do Clubs imediatamente.
    - 'set_mode': Altera o modo de jogo no config.json (extra_data='{"modo": "RATING_FARMER"}' ou '{"modo": "AFK_XP"}').
    - 'stats' | 'relatorio': Relatório com total de partidas, XP e moedas obtidas.
    """
    from tools.clubs_adapter import execute_clubs_action
    params = {}
    if extra_data:
        try:
            params = json.loads(extra_data)
        except Exception:
            pass
    return await execute_clubs_action(action, params)

@function_tool()
async def control_api_clubs(context: RunContext, action: str, extra_data: str | None = None) -> str: # type: ignore
    """
    Controla o FC27 Clubs API & PWA (telemetria e estatísticas do clube MVL ES).
    Ações disponíveis:
    - 'status': Exibe vitórias, empates, derrotas, gols pró/contra, divisão e skill rating do clube.
    - 'artilharia': Retorna os principais artilheiros e garçons do clube (extra_data='{"limit": 5}').
    - 'ultimas_partidas': Histórico dos últimos confrontos com placares e adversários (extra_data='{"limit": 5}').
    - 'sync': Dispara a sincronização de dados via API REST na porta 8000 (extra_data='{"target": "season"}').
    - 'start': Inicia o servidor da API e dashboard PWA.
    - 'stop': Encerra o servidor na porta 8000.
    """
    from tools.api_clubs_adapter import execute_api_clubs_action
    params = {}
    if extra_data:
        try:
            params = json.loads(extra_data)
        except Exception:
            pass
    res = execute_api_clubs_action(action, params)
    return json.dumps(res, ensure_ascii=False)

@function_tool()
async def control_cadcraft(context: RunContext, action: str, extra_data: str | None = None) -> str: # type: ignore
    """
    Controla o CADCraft 2D ao vivo na interface aberta (porta 7979) e via CLI headless.
    Ações ao vivo na tela (requer CADCraft aberto via action='start'):
    - 'command_line': Executa comando estilo AutoCAD ao vivo na tela (extra_data='{"text": "line 0,0 100,0 100,50 c"}' ou '{"text": "circle 50,25 15"}').
    - 'script': Executa múltiplas linhas/comandos de desenho ao vivo na tela (extra_data='{"text": "rectang 0,0 100,50\\ncircle 50,25 10\\nzoom e"}').
    - 'execute': Executa comando estruturado JSON no motor da janela aberta (extra_data='{"command": "line", "params": {"points": [[0,0],[10,0]]}}').
    - 'inspect': Inspeciona o desenho atualmente aberto na tela (extra_data='{"entities": true, "limit": 50}').
    - 'new': Cria um novo desenho limpo na tela (extra_data='{"metric": true}').
    - 'open': Abre um DXF na janela ativa (extra_data='{"path": "caminho.dxf"}').
    - 'save': Salva ou exporta o desenho atual da tela (extra_data='{"path": "saida.dxf"}').
    - 'cancel': Cancela o comando atual na tela (Escape).
    - 'ping': Testa conexão ao vivo com a janela na porta 7979.
    Ações de ciclo de vida e CLI:
    - 'status': Verifica se o CADCraft e a porta 7979 estão ativos.
    - 'start': Abre o CADCraft gráfico com controle ao vivo na porta 7979 (passe '{"restart": true}' se já estiver aberto sem porta).
    - 'stop': Encerra o processo do CADCraft.
    - 'info': Inspeciona um arquivo DXF no disco (extra_data='{"file": "caminho.dxf"}').
    - 'convert': Converte DXF para DWG, SVG, PNG ou PDF (extra_data='{"in_file": "a.dxf", "out_file": "a.svg"}').
    - 'sample': Gera um arquivo DXF de teste (bracket ou floorplan).
    - 'commands': Lista comandos disponíveis do motor CAD.
    """
    from tools.cadcraft_adapter import execute_cadcraft_action
    params = {}
    if extra_data:
        try:
            parsed = json.loads(extra_data)
            params = parsed if isinstance(parsed, dict) else {"raw": extra_data}
        except Exception:
            params = {"raw": extra_data}
    res = execute_cadcraft_action(action, params)
    return json.dumps(res, ensure_ascii=False)

@function_tool()
async def control_solidcraft(context: RunContext, action: str, extra_data: str | None = None) -> str: # type: ignore
    """
    Controla o SolidCraft 3D (modelador CAD 3D paramétrico com canal de controle TCP).
    Ações disponíveis:
    - 'status': Verifica se o SolidCraft está aberto e se o canal de controle (porta 27878) está ativo.
    - 'rpc': Envia comando JSON-RPC para o motor 3D (extra_data='{"method": "engine.execute", "params": {...}}').
    - 'start': Inicia a aplicação 3D do SolidCraft.
    - 'stop': Encerra o processo do SolidCraft.
    """
    from tools.solidcraft_adapter import execute_solidcraft_action
    params = {}
    if extra_data:
        try:
            params = json.loads(extra_data)
        except Exception:
            pass
    res = execute_solidcraft_action(action, params)
    return json.dumps(res, ensure_ascii=False)

@function_tool()
@off_loop
async def control_design_tools(context: RunContext, project: str, action: str) -> str: # type: ignore
    """
    Abre ou fecha o gerador de projetos solares e o CADCraft Copiloto (desenho por texto ou voz).
    project: 'gerador_solar' ou 'copiloto'. action: 'status', 'start' ou 'stop'.
    """
    from tools.projects import _ONLY_OPEN_CLOSE, control
    if project not in _ONLY_OPEN_CLOSE:
        return "Projeto desconhecido. Use 'gerador_solar' ou 'copiloto'."
    return control(project, action)

@function_tool()
async def get_projects_status(context: RunContext) -> str: # type: ignore
    """
    Verifica a saúde e o status de execução de todos os projetos cadastrados: bots do FIFA e do Clubs,
    Pomodoro, QuantTrack, FC27 Clubs API, CADCraft, SolidCraft, gerador de projetos solares e CADCraft Copiloto.
    Use sempre que o usuário perguntar pelo status dos projetos, quais projetos estão rodando, quais consegue executar, abertos ou parados.
    """
    try:
        from tools.process_supervisor import get_all_projects_status
        report = get_all_projects_status()
        ativos = []
        parados = []
        for k, info in report.items():
            name = info.get("name", k)
            if info.get("running"):
                port_str = f" na porta {info['port']}" if info.get("port") else ""
                ativos.append(f"{name}{port_str}")
            else:
                parados.append(name)

        if not ativos:
            return (
                f"Consultei os {len(report)} projetos de desenvolvimento, senhor: todos estão parados no momento "
                f"({', '.join(parados)}). Deseja que eu inicie algum deles?"
            )

        status_msg = f"No momento, {len(ativos)} projeto(s) em execução: {', '.join(ativos)}."
        if parados:
            status_msg += f" Os demais estão parados: {', '.join(parados)}."
        return status_msg
    except Exception as e:
        logging.error(f"Erro em get_projects_status: {e}")
        return f"Não foi possível verificar o status dos projetos: {e}"

@function_tool()
async def shutdown_agent(context: RunContext) -> str: # type: ignore
    """
    Shut down the Jarvis assistant agent.
    """
    try:
        logging.info("Shutdown command received. Closing agent...")
        session = getattr(context, "session", None)
        if session is not None:
            asyncio.get_running_loop().call_later(3.0, lambda: session.shutdown(drain=True))
        return "Of course, sir. I'm going to sleep now. Call me if you need anything else."
    except Exception as e:
        logging.error(f"Error during shutdown: {e}")
        return "I'm having trouble going to sleep, sir."


@function_tool()
async def transfer_session_device(context: RunContext, target_device: str) -> str: # type: ignore
    """Transfere a presença e a conversa de voz do J.A.R.V.I.S para outro dispositivo (computador, celular ou tablet).

    Args:
        target_device: Dispositivo de destino. Exemplos: 'computador' (desktop), 'celular' (smartphone) ou 'tablet'.
    """
    try:
        import room_manager
        dev = room_manager.resolve_device(target_device)
        target_room = dev["room"]
        target_name = dev["name"]

        logging.info(f"[VOICE_TOOL] Solicitada transferência de voz para {target_name} ({target_room})")

        loop = asyncio.get_running_loop()
        loop.create_task(room_manager.async_transfer_agent_to_room(target_room, dev["id"]))

        session = getattr(context, "session", None)
        if session is not None:
            loop.call_later(2.5, lambda: session.shutdown(drain=True))

        return f"Com certeza, senhor. Transferindo minha presença para o seu {target_name}. Já estarei disponível por lá."
    except Exception as e:
        logging.error(f"Erro ao transferir dispositivo de voz: {e}")
        return f"Houve uma dificuldade ao tentar transferir para o {target_device}, senhor: {e}"


_QUANT_DB_PATH = os.path.join(ANALISE_QUANT_PATH, "quanttrack.db")
_QUANT_DB_SCHEMA = """
Tabelas disponíveis em quanttrack.db:

posicoes (id, ticker, status, data_abertura, data_fechamento, preco_medio,
          quantidade_atual, total_investido, lucro_realizado)
  - status: 'aberta' ou 'aberto' | 'fechada' (use status IN ('aberta','aberto'))

eventos  (id, posicao_id, tipo, data, preco, quantidade, valor_financeiro,
          preco_medio_no_momento, lucro_evento, lucro_pct)
  - tipo: 'compra' | 'venda' | 'dividendo'

config   (capital_total, risco_por_trade_pct, screener_win_rate_min,
          screener_fator_lucro_min, screener_vxewz_max, screener_liquidez_min,
          bs_taxa_selic)
"""

def _is_safe_query(sql: str) -> tuple[bool, str]:
    """Valida que a query é somente leitura."""
    q = re.sub(r'--[^\n]*', '', sql)
    q = re.sub(r'/\*.*?\*/', '', q, flags=re.DOTALL)
    q_upper = q.strip().upper()

    if not (q_upper.startswith('SELECT') or q_upper.startswith('WITH')):
        return False, "Apenas consultas SELECT são permitidas."

    blocked = ['INSERT', 'UPDATE', 'DELETE', 'DROP', 'CREATE', 'ALTER',
               'ATTACH', 'DETACH', 'VACUUM', 'REPLACE', 'TRUNCATE', 'PRAGMA']
    for kw in blocked:
        if re.search(r'\b' + kw + r'\b', q_upper):
            return False, f"Operação '{kw}' não permitida. Apenas SELECT."
    return True, ""


@function_tool()
@off_loop
async def query_trading_db(
    context: RunContext,  # type: ignore
    sql_query: str) -> str:
    """
    Executa uma consulta SQL read-only no banco de dados do sistema de trading (quanttrack.db).
    Útil para analisar posições, histórico de trades, lucros e configurações.

    Exemplos de queries:
    - "SELECT * FROM posicoes WHERE status IN ('aberta','aberto')"
    - "SELECT ticker, lucro_realizado FROM posicoes ORDER BY lucro_realizado DESC LIMIT 10"
    - "SELECT SUM(lucro_evento) as total FROM eventos WHERE tipo='venda'"
    - "SELECT COUNT(*) as total_trades, SUM(lucro_realizado) as lucro FROM posicoes WHERE status='fechada'"
    - "SELECT * FROM config"

    Chame sem sql_query para ver o schema completo.
    """
    if not sql_query or sql_query.strip().lower() in ('schema', 'help', ''):
        return _QUANT_DB_SCHEMA

    ok, reason = _is_safe_query(sql_query)
    if not ok:
        return f"❌ Query bloqueada: {reason}\n\nSchema disponível:{_QUANT_DB_SCHEMA}"

    if not os.path.exists(_QUANT_DB_PATH):
        return f"❌ Banco de dados não encontrado em: {_QUANT_DB_PATH}"

    try:
        conn = sqlite3.connect(f"file:{_QUANT_DB_PATH}?mode=ro", uri=True, timeout=3)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(sql_query)
        rows = cursor.fetchmany(50)  # Máximo 50 linhas para não sobrecarregar o modelo
        conn.close()

        if not rows:
            return "✅ Query executada com sucesso. Nenhum resultado encontrado."

        # Formata como tabela de texto
        cols = rows[0].keys()
        header = " | ".join(cols)
        sep = "-" * len(header)
        lines = [header, sep]
        for row in rows:
            lines.append(" | ".join(str(row[c]) if row[c] is not None else "NULL" for c in cols))

        result = "\n".join(lines)
        if len(rows) == 50:
            result += "\n... [limitado a 50 linhas]"
        return f"✅ {len(rows)} resultado(s):\n\n{result}"

    except sqlite3.OperationalError as e:
        return (f"❌ Erro SQL: {e}\n\n"
                f"Verifique a sintaxe ou o nome das tabelas.\n{_QUANT_DB_SCHEMA}")
    except Exception as e:
        logging.error(f"query_trading_db error: {e}")
        return f"❌ Erro inesperado: {str(e)}"

