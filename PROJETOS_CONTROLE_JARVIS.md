# 🎛️ Controle dos Projetos em Desenvolvimento pelo Jarvis

Este documento detalha o sistema de controle unificado e desacoplado que permite ao assistente Jarvis gerenciar, abrir, monitorar e executar ações funcionais nos nossos projetos de software locais.

---

## 🏛️ Arquitetura de Controle em Camadas

```
                        ┌─────────────────────────────────────────┐
                        │          JARVIS (Voz / Chat)            │
                        └───────────────────┬─────────────────────┘
                                            │
                    ┌───────────────────────┴───────────────────────┐
                    ▼                                               ▼
         [ ProcessSupervisor ]                            [ ControlAdapters ]
      - projects_manifest.json                         - fifa_adapter.py (Porta 8765)
      - Detecção de portas ativas (< 2ms)              - pomodoro.py (Porta 8082)
      - Start assíncrono (.bat / .exe)                 - integrations.py (Porta 8001)
      - Encerramento gracioso de processos             - Retorno enxuto (< 30 tokens)
```

* **Zero Visão Computacional / Custo Zero de IA:** Nenhuma cota de visão do Gemini é consumida para automação de interface.
* **Latência Ultrabaixa (< 15ms):** As ferramentas conversam direto com portas locais via Sockets TCP ou HTTP REST.
* **Contexto Otimizado (~180 tokens):** O prompt de sistema do agente possui uma guia condensada de comandos sem inchar a janela de contexto.

---

## 📂 Manifesto de Projetos (`projects_manifest.json`)

Localizado na raiz do Jarvis (`friday_jarvis/projects_manifest.json`), centraliza os caminhos, comandos de inicialização e portas dos projetos:

```json
{
  "fifa_bot": {
    "name": "FIFA UT Bot",
    "dir": "C:\\Users\\Usuario\\Desktop\\Programação\\FIFA_UT_BOT",
    "start_cmd": "executar_UT_FIFA.bat",
    "port": 8765,
    "web_port": 8766,
    "type": "tcp_socket",
    "token_env": "TK_CONTROL_TOKEN"
  },
  "pomodoro": {
    "name": "Pomodoro Dev Tracker",
    "dir": "C:\\Users\\Usuario\\Desktop\\Programação\\App_Pomodoro_Notion",
    "start_cmd": "releases\\windows\\pomodoro_notion.exe",
    "port": 8082,
    "type": "http_api",
    "url": "http://localhost:8082/api"
  },
  "analise_quant": {
    "name": "QuantTrack / Análise Quantitativa",
    "dir": "C:\\Users\\Usuario\\Desktop\\Programação\\Analise-Quant",
    "start_cmd": "abrir_dashboard.bat",
    "port": 8001,
    "type": "http_api",
    "url": "http://127.0.0.1:8001"
  }
}
```

---

## 🚀 Guia de Execução: Projetos do Grupo 1

### 1. FIFA UT Bot (`control_fifa_bot`)
Adaptador: `tools/fifa_adapter.py` | Comunicação: Socket TCP `127.0.0.1:8765`

| Ação Solicitada | Parâmetro `action` | `extra_data` (JSON) | O que faz no Bot |
|---|---|---|---|
| Iniciar Bot | `start` | `{}` | Inicia `executar_UT_FIFA.bat` em background sem travar o Jarvis. |
| Fechar Bot | `shutdown` | `{}` | Mata os processos associados na porta 8765. |
| Status Completo | `get_status` | `{}` | Retorna navegador aberto/fechado, tarefas na fila e estado do bot. |
| Abrir Pacotes | `open_packages` | `{"qtd": 5, "modo": "api"}` ou `{"modo": "visual"}` | Inicia abertura automática no modo rápido (API) ou visual (animações). |
| Executar Fila de DME | `run_dme_queue` | `{"recycle": true}` | Executa os DMEs acumulados na fila com reciclagem de pacotes. |
| Rodar DMEs Diários | `run_daily_dmes` | `{}` | Executa automaticamente as melhorias diárias com limite. |
| Parar Tarefa Ativa | `stop_task` | `{}` | **Botão de emergência:** interrompe compras, aberturas ou DMEs. |
| Limpar Fila | `clear_dme_queue` | `{}` | Zera todas as tarefas agendadas na fila de DMEs. |
| Adicionar DME à Fila | `add_dme` | `{"dme_nome": "Melhoria de Bronze Diária", "qtd": 5}` | Adiciona repetições do DME à lista de execução. |
| Sincronizar DMEs | `inspect` | `{}` | Lê os DMEs favoritos na tela do Web App para atualizar o bot. |
| Ir para Favoritos | `go_to_favorites`| `{}` | Navega o Chrome diretamente até a tela de DMEs favoritos. |
| Diagnóstico EA | `diagnostico` | `{}` | Testa conectividade e validade do token de sessão da EA. |
| Galeria: Ler Clube | `galeria_clube` | `{}` | Escaneia cartas do clube para a Galeria do FUT. |
| Galeria: Ranking | `galeria_ranking`| `{}` | Consulta ranking de conjuntos por menor custo de token. |
| Galeria: Preço Real | `galeria_sondar` | `{}` | Sonda preços de mercado ao vivo para os conjuntos. |
| Galeria: Simular | `galeria_simular`| `{"set_id": 90, "alvo": "S"}` | Projeta custo do conjunto sem gastar moedas. |
| Galeria: Comprar | `galeria_comprar`| `{"set_id": 90, "alvo": "S", "teto": 18000, "confirmado": true}` | Compra cartas após confirmação verbal ou modal. |
| Galeria: Revender | `galeria_revender`| `{"set_id": 0, "liquidar": true, "confirmado": true}` | Lista cartas compradas no mercado de transferência após confirmação. |
| Galeria: Gravar Notas | `galeria_sincronizar` | `{}` | Atualiza o status após envio no jogo. |
| Galeria: Relatório | `galeria_relatorio`| `{}` | Exibe saldo de compras, vendas e prejuízo/lucro da galeria. |
| Ajustar Anti-Ban | `update_settings`| `{"speed": 1.2, "randomness": 0.5, "pause": 10}` | Atualiza velocidade, variação de cliques e pausas longas. |

---

### 2. Pomodoro Dev Tracker (`control_pomodoro` / `get_pomodoro_status`)
Adaptador: `tools/pomodoro.py` | Comunicação: HTTP `http://localhost:8082/api`

| Ação Solicitada | Função / Parâmetro | O que faz no Pomodoro |
|---|---|---|
| Abrir Aplicativo | `control_pomodoro(action="open")` | Inicia `pomodoro_notion.exe` em segundo plano. |
| Fechar Aplicativo | `control_pomodoro(action="shutdown")` | Encerra o processo do Pomodoro na porta 8082. |
| Iniciar Foco | `control_pomodoro(action="start", task_name="Tarefa X", category="Python")` | Inicia o contador de 25 min com a tarefa e tecnologia. |
| Pausar / Retomar | `control_pomodoro(action="pause")` | Alterna entre estado pausado e contagem ativa. |
| Resetar Ciclo | `control_pomodoro(action="reset")` | Zera a contagem atual sem contabilizar. |
| Concluir e Salvar | `control_pomodoro(action="finish")` | Finaliza a sessão com sucesso e sincroniza no Notion. |
| Consultar Status | `get_pomodoro_status()` | Retorna tempo restante, status atual e total de pomodoros concluídos no dia. |

---

### 3. QuantTrack / Analise-Quant (`get_trading_status` / `control_quant_trading` / `query_trading_db`)
Adaptador: `tools/quant_adapter.py` | Comunicação: HTTP `http://127.0.0.1:8001` (com `X-API-Key`) + SQLite `quanttrack.db`

| Ação Solicitada | Função / Parâmetro | O que faz no QuantTrack |
|---|---|---|
| Iniciar Servidor | `control_quant_trading(action="start")` | Dispara `abrir_dashboard.bat` (uvicorn porta 8001) em background. |
| Fechar Servidor | `control_quant_trading(action="shutdown")` | Encerra o processo do servidor na porta 8001. |
| Status Consolidado | `get_trading_status()` | Lê sinais de hoje e posições em aberto via API ou SQLite local. |
| Disparar Screener | `control_quant_trading(action="run_screener")` | Inicia a varredura quantitativa do mercado em segundo plano. |
| Status do Screener | `control_quant_trading(action="screener_status")` | Informa se o screener está rodando ou ocioso. |
| Analisar Ativo | `control_quant_trading(action="analisar", ticker="PETR4")` | Executa análise técnica/quantitativa completa do ativo (sinal, IFR, score). |
| Resumo da Carteira | `control_quant_trading(action="carteira")` | Retorna posições e valorização a mercado (Mark-to-Market). |
| Agendador Automático | `control_quant_trading(action="scheduler_status")` | Verifica se as coletas automáticas estão ativas. |
| Forçar Coleta Agora | `control_quant_trading(action="scheduler_run_now")` | Dispara as rotinas agendadas imediatamente sob demanda. |
| Consultar Banco | `query_trading_db(sql_query="...")` | Executa consulta SQL segura (somente leitura) no `quanttrack.db`. |

---

### 4. EA FC Clubs Bot (`control_clubs_bot`)
Adaptador: `tools/clubs_adapter.py` | Comunicação: Win32 Named Mutexes + `stats_history.json` + `config.json`

| Ação Solicitada | Função / Parâmetro | O que faz no Clubs Bot |
|---|---|---|
| Abrir Interface | `control_clubs_bot(action="start")` | Dispara `Clubs_bot.bat` em segundo plano para abrir a GUI. |
| Parar Automação / Fechar | `control_clubs_bot(action="stop")` | Encerra os processos do bot (`main.py` e `gui.py`) com segurança. |
| Status da Automação | `control_clubs_bot(action="status")` | Detecta em < 1ms se a interface e a partida estão ativas, e o modo atual. |
| Alterar Modo de Jogo | `control_clubs_bot(action="set_mode", extra_data='{"modo": "RATING_FARMER"}')` | Atualiza `IN_MATCH_MODE` no `config.json` (`RATING_FARMER` ou `AFK_XP`). |
| Relatório de Partidas | `control_clubs_bot(action="stats")` | Lê `stats_history.json` e resume total de partidas, XP e moedas ganhas. |

---

### 5. FC27 Clubs API & PWA (`control_api_clubs`)
Adaptador: `tools/api_clubs_adapter.py` | Comunicação: Híbrida (SQLite `fc27_clubs.db` < 2ms + REST HTTP porta 8000)

| Ação Solicitada | Função / Parâmetro | O que faz no FC27 Clubs |
|---|---|---|
| Iniciar Servidor / PWA | `control_api_clubs(action="start")` | Dispara `iniciar.bat` (FastAPI + Worker + PWA) na porta 8000. |
| Parar Servidor | `control_api_clubs(action="stop")` | Encerra os processos ativos na porta 8000. |
| Status / Resumo da Temporada | `control_api_clubs(action="status")` | Retorna vitórias, empates, derrotas, gols pró/contra, divisão e skill rating do clube MVL ES. |
| Artilharia e Assistências | `control_api_clubs(action="artilharia", extra_data='{"limit": 5}')` | Ranking com os maiores goleadores e assistentes do clube (gols, passes, nota média). |
| Histórico de Partidas | `control_api_clubs(action="ultimas_partidas", extra_data='{"limit": 5}')` | Lista dos últimos jogos disputados com placares, adversários e status. |
| Sincronizar com EA Sports | `control_api_clubs(action="sync", extra_data='{"target": "season"}')` | Dispara endpoint de sincronização da temporada ou partidas via API REST. |

---

### 6. CADCraft 2D (`control_cadcraft`)
Adaptador: `tools/cadcraft_adapter.py` | Comunicação: `cadcraft-cli.exe` nativo (< 10ms) + GUI porta 7979

| Ação Solicitada | Função / Parâmetro | O que faz no CADCraft |
|---|---|---|
| Abrir Aplicativo Gráfico | `control_cadcraft(action="start")` | Inicia o software gráfico `cadcraft.exe` em segundo plano. |
| Fechar Aplicativo | `control_cadcraft(action="stop")` | Encerra o processo do `cadcraft.exe`. |
| Status Operacional | `control_cadcraft(action="status")` | Verifica se a porta 7979 / GUI está rodando e se a CLI está pronta. |
| Inspecionar DXF | `control_cadcraft(action="info", extra_data='{"file": "desenho.dxf"}')` | Extrai contagem de entidades (linhas, círculos, cotas), layers e extents. |
| Converter Desenho | `control_cadcraft(action="convert", extra_data='{"in_file": "a.dxf", "out_file": "a.svg"}')` | Converte DXF para DWG, SVG, PNG ou PDF sem abrir janela gráfica. |
| Gerar Amostra Paramétrica | `control_cadcraft(action="sample", extra_data='{"kind": "bracket"}')` | Cria arquivo DXF de suporte mecânico (`bracket`) ou planta baixa (`floorplan`). |
| Comandos do Motor CAD | `control_cadcraft(action="commands")` | Lista comandos suportados pelo motor paramétrico (desenho, cotagem, restrições). |

---

### 7. SolidCraft 3D (`control_solidcraft`)
Adaptador: `tools/solidcraft_adapter.py` | Comunicação: TCP Socket JSON-RPC (porta 27878) + supervisor de processo

| Ação Solicitada | Função / Parâmetro | O que faz no SolidCraft |
|---|---|---|
| Iniciar SolidCraft 3D | `control_solidcraft(action="start")` | Inicia o modelador CAD 3D em background. |
| Fechar SolidCraft | `control_solidcraft(action="stop")` | Encerra o processo `solidcraft.exe`. |
| Status do Modelador | `control_solidcraft(action="status")` | Verifica conectividade com o canal de controle TCP na porta 27878. |
| Enviar RPC | `control_solidcraft(action="rpc", extra_data='{"method": "engine.execute", "params": {...}}')` | Dispara ações no kernel 3D (extrusão, sketches, captura de tela) via JSON lines. |

---

### 8. Status Geral dos Projetos (`get_projects_status`)
* Ferramenta: `get_projects_status()`
* Verifica simultaneamente as portas locais (`8765`, `8082`, `8001`, `8000`, `7979`, `27878`) e os Mutexes de desktop em **< 5 milissegundos**, devolvendo quais aplicações estão online e quais estão paradas.
