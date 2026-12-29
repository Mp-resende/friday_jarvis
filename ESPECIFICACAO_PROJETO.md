# 📋 Especificação Técnica do Projeto — Friday Jarvis
`
> **Versão da Especificação**: 2.0.0  
> **Status**: Ativo & Modularizado  
> **Arquitetura Base**: LiveKit Agents Framework + Google Gemini (Realtime & Multimodal) + Electron GUI + Telegram Bot + REST API
`
---
`
## 1. Visão Geral e Propósito
`
O **Friday Jarvis** é um ecossistema de assistência pessoal inteligente multimodal de alta performance, projetado para operar localmente no Windows com integração a serviços em nuvem. O sistema combina:
`
1. **Voz em Tempo Real de Baixa Latência**: Conversação fluida via LiveKit WebRTC e VAD (Silero) com o modelo Google Gemini (Realtime Voice Charon).
2. **Ativação por Voz (Wake-Word Listener)**: Detecção contínua e inteligente de palavras-chave (Jarvis, Ativar Jarvis) para inicialização em segundo plano.
3. **Agente Multicanal**: Além da voz direta, opera simultaneamente via **Telegram Bot**, **Dashboard Web REST** e **Interface Desktop Electron**.
4. **Capacidade Operacional de 70+ Ferramentas (Tools)**: Automação completa do sistema operacional Windows, hardware, áudio, mídia (Spotify), comunicação (Email SMTP/IMAP, Notion, Telegram, Calendário), navegação web real (Playwright), OCR, visão computacional, desenvolvimento de código, automação de trading e controle de bots.
5. **Memória de Longo e Curto Prazo em Quatro Camadas**: Memória de sessão volátil (RAM), banco relacional persistente (SQLite), memória semântica vetorial (Mem0 + Qdrant Embeddings) e Grafo de Conhecimento relacional (Knowledge Graph).
6. **Agendador de Tarefas Autônomo com Heartbeat**: Execução de rotinas e lembretes recorrentes com envio automático de alertas via Telegram.
7. **Telemetria, Cache e Resiliência**: Rastreamento de latência de LLM, estatísticas de cache LRU, monitoramento de saúde de serviços, tolerância a falhas e controle de concorrência.
`
---
`
## 2. Arquitetura do Sistema
`
```mermaid
graph TD
    UserVoice[🎤 Microfone / Entrada de Voz] --> LiveKitClient[LiveKit Agents / WebRTC Worker]
    WakeWord[👂 Wake-Word Listener<br/>wake_word.py] -->|Gatilho| AgentPy[Voice Agent Core<br/>agent.py]
`
    TelegramUser[📱 Telegram App] --> TelegramBot[Telegram Agent<br/>telegram_agent.py]
    ElectronApp[💻 Electron GUI<br/>jarvis-gui/] --> DashboardAPI[Dashboard REST Server :8000<br/>dashboard_server.py]
    WebBrowser[🌐 Web Dashboard<br/>dashboard/] --> DashboardAPI
`
    LiveKitClient --> AgentPy
`
    subgraph Core Engine [Núcleo do Jarvis]
        AgentPy --> GeminiRealtime[Google Gemini Realtime Voice]
        AgentPy --> ToolOrchestrator[Tools Orchestrator & Registry<br/>tools/]
        AgentPy --> SchedulerLoop[Scheduler Heartbeat Loop<br/>scheduler.py]
    end
`
    subgraph Tool Modules [Módulos de Ferramentas - 70+ Funções]
        ToolOrchestrator --> ModBase[base.py: Clients, Fallback & Config]
        ToolOrchestrator --> ModSys[system.py: Apps, Processos, Janelas, Terminal]
        ToolOrchestrator --> ModHw[hardware.py: CPU/RAM, Áudio, Mouse/Teclado]
        ToolOrchestrator --> ModMedia[media.py: Spotify OAuth & Playlists]
        ToolOrchestrator --> ModComm[communication.py: Email, Notion, Telegram, ICS]
        ToolOrchestrator --> ModVision[ai_vision.py: Gemini OCR, Tela, Código]
        ToolOrchestrator --> ModMem[memory.py: SQLite, Mem0, Grafo de Conhecimento]
        ToolOrchestrator --> ModPomo[pomodoro.py: Gestão de Foco Pomodoro]
        ToolOrchestrator --> ModInfra[infrastructure.py: Health, Analytics, Cache]
        ToolOrchestrator --> ModInteg[integrations.py: Clima, Web, Trading, FIFA]
        ToolOrchestrator --> ModWeb[web_tools.py: Playwright Chromium Automation]
    end
`
    subgraph Storage & Persistence [Persistência & Dados]
        ModMem --> SQLiteDB[(jarvis_memory.db)]
        ModMem --> QdrantDB[(Vector DB .qdrant / Mem0)]
        SchedulerLoop --> SchedDB[(scheduler.db)]
        ModInfra --> PerfDB[(performance.db & analytics.db)]
    end
`
`
---
`
## 3. Estrutura de Diretórios e Módulos
`
`
friday_jarvis/
├── agent.py                    # Ponto de entrada do Voice Agent (LiveKit Worker)
├── telegram_agent.py           # Agente autônomo para Telegram (polling e comandos)
├── dashboard_server.py         # Servidor HTTP REST (porta 8000) e API JSON
├── wake_word.py                # Ouvinte de ativação por voz em background
├── scheduler.py                # Motor de agendamento cron e tarefas recorrentes
├── prompts.py                  # Instruções de sistema e personas do agente
├── model_config.json           # Configuração de prioridade e fallback de LLMs
├── timezone_utils.py           # Utilitários de fuso horário de Brasília (UTC-3)
├── logger_config.py            # Configuração unificada de logs
├── error_handler.py            # Tratamento centralizado de erros e diagnósticos
├── validator.py                # Validação de entradas, sanitização e anti-injection
├── cache_utils.py              # Camada de cache LRU com TTL e métricas
├── analytics.py                # Rastreamento de uso de ferramentas e eventos
├── performance_tracker.py      # Monitoramento de latência e consumo de recursos
├── health_check.py             # Diagnóstico completo de saúde de serviços
├── web_tools.py                # Automação de navegador web com Playwright
│
├── tools/                      # Pacote modularizado de ferramentas (70+ functions)
│   ├── __init__.py             # Fachada principal de exportação de ferramentas
│   ├── base.py                 # Sessão volátil, init SQLite, clientes Notion/GenAI/Mem0
│   ├── system.py               # Execução de apps, processos, janelas, scripts, clipboard
│   ├── hardware.py             # Telemetria do SO, controle de volume, teclado, mouse
│   ├── media.py                # Controle de reprodução e playlists do Spotify
│   ├── communication.py        # Envio/leitura de Email, Notion, Telegram, Calendário
│   ├── ai_vision.py            # Visão multimodal Gemini, OCR de tela, manipulação de código
│   ├── memory.py               # Memória SQLite, Mem0 vetorial, Grafo de Conhecimento
│   ├── pomodoro.py             # Ciclos de foco e pausas Pomodoro
│   ├── infrastructure.py       # Estatísticas de saúde, performance e cache
│   └── integrations.py         # Clima, busca web, briefing matinal, trading, FIFA bot
│
├── dashboard/                  # Frontend Web Vanilla (HTML/CSS/JavaScript)
│   ├── index.html              # Interface do painel de controle
│   └── ...                     # Estilos, scripts e componentes de UI
│
├── jarvis-gui/                 # Aplicativo Desktop Electron
│   ├── package.json            # Configuração do Electron e dependências
│   ├── main.js                 # Processo principal Electron
│   ├── preload.js              # Ponte segura IPC
│   └── src/                    # Interface gráfica desktop com LiveKit client
│
├── .env                        # Chaves de API e segredos (não versionado)
├── requirements.txt            # Dependências Python do ecossistema
├── run_jarvis.bat              # Script de inicialização da stack completa
├── jarvis_console.bat          # Inicialização em modo console
├── iniciar_ouvinte.bat         # Inicialização do ouvinte de voz
└── start_api.bat               # Inicialização isolada do Dashboard Server
`
`
---
`
## 4. Catálogo Detalhado de Ferramentas (70+ Tools)
`
### 4.1. Sistema Operacional & Arquivos (	ools/system.py)
| Ferramenta | Descrição |
|---|---|
| open_app(app_name) | Abre aplicativos registrados ou via PATH / URI do Windows. |
| close_app(app_name) | Encerra processos e fecha janelas de programas específicos. |
| list_running_processes(limit, filter_name) | Lista processos em execução com consumo de CPU e RAM. |
| manage_window(action, window_title) | Minimiza, maximiza, restaura, foca ou fecha janelas abertas. |
| ind_file(filename, search_dir, max_results) | Localiza arquivos no disco com suporte a padrões glob. |
| list_allowed_scripts() | Lista scripts Python/Bat homologados na pasta segura. |
| 
un_script(script_name, args) | Executa scripts autorizados com limite de tempo e captura de saída. |
| 
un_terminal_command(command, working_dir, timeout_sec) | Executa comandos no PowerShell/CMD com validação e proteção. |
| clipboard_control(action, text) | Lê o conteúdo ou copia novos dados para a área de transferência. |
| get_clipboard_history(limit) | Consulta o histórico recente de itens copiados. |
`
### 4.2. Hardware & Periféricos (	ools/hardware.py)
| Ferramenta | Descrição |
|---|---|
| get_system_status() | Retorna percentual de CPU, RAM, Bateria, Uptime e carga média. |
| get_system_time() | Informa data, hora exata, dia da semana e fuso de Brasília. |
| set_system_volume(volume_level) | Ajusta o volume mestre do sistema (0% a 100%). |
| 	oggle_mute() | Alterna o estado de mudo (mute/unmute) do áudio do Windows. |
| keyboard_control(action, text, key, combination) | Digita textos, pressiona teclas (enter, esc, 5) ou atalhos (ctrl+c, lt+tab). |
| mouse_control(action, x, y, clicks, button) | Move o cursor, clica (esquerdo/direito), duplo-clique ou rola a página. |
| get_screen_size() | Retorna a resolução do monitor principal em largura x altura. |
| list_audio_devices() | Lista os dispositivos de reprodução e microfones conectados. |
| set_audio_device(device_name) | Altera o dispositivo de saída de áudio ativo no Windows. |
`
### 4.3. Mídia & Spotify (	ools/media.py)
| Ferramenta | Descrição |
|---|---|
| spotify_control(action, query, volume) | Executa play, pause, next, previous, shuffle, repeat ou volume no Spotify. |
| diagnose_spotify_scopes() | Valida permissões do token OAuth2 e diagnostica problemas de autenticação. |
| list_my_playlists() | Lista as playlists da biblioteca do usuário. |
| play_playlist(playlist_name, shuffle) | Inicia a reprodução de uma playlist específica por nome. |
| get_playlist_tracks(playlist_name, limit) | Retorna os títulos e artistas das faixas contidas em uma playlist. |
`
### 4.4. Comunicação & Produtividade (	ools/communication.py)
| Ferramenta | Descrição |
|---|---|
| send_email(to_email, subject, body, cc) | Envia e-mails formatados via SMTP Gmail com suporte a CC. |
| 
ead_email(limit, unread_only, folder) | Lê e pesquisa e-mails na caixa de entrada via IMAP seguro. |
| create_calendar_event(title, start_time_str, end_time_str, description, location) | Cria eventos de agenda com geração e registro de arquivos padrão .ics. |
| search_notion(query) | Pesquisa páginas, blocos e bancos de dados no workspace do Notion. |
| create_notion_note(title, content) | Cria notas estruturadas diretamente no Notion. |
| send_telegram_message(message, chat_id) | Envia mensagens de texto e avisos para o Telegram configurado. |
| send_telegram_screenshot() | Tira screenshot instantâneo do monitor e despacha pelo Telegram. |
`
### 4.5. Visão Computacional, OCR & Código (	ools/ai_vision.py)
| Ferramenta | Descrição |
|---|---|
| nalyze_screen(prompt) | Captura o monitor e realiza análise visual multimodal via Gemini. |
| extract_text_from_screen() | Realiza OCR visual na tela para extrair textos, tabelas ou formulários. |
| summarize_document(file_path) | Lê e resume arquivos de texto, PDF, Markdown ou logs do sistema. |
| 
ead_code_file(file_path) | Lê o código-fonte de um arquivo com numeração de linhas. |
| modify_code_file(file_path, old_text, new_text) | Prepara substituições cirúrgicas em arquivos de código. |
| confirm_and_apply_code_change(change_id) | Aplica com validação a alteração de código pendente. |
| dd_function_to_file(file_path, function_code) | Adiciona novas funções ou classes ao final de um arquivo. |
| get_file_summary(file_path) | Mapeia classes, métodos, funções e dependências de um código. |
`
### 4.6. Memória & Grafo de Conhecimento (	ools/memory.py)
| Ferramenta | Descrição |
|---|---|
| save_memory(info, importance) | Salva fatos no SQLite relacional e no Mem0 vetorial. |
| search_memories(query, limit) | Realiza busca semântica em memórias históricas. |
| get_session_context() | Recupera o resumo e contexto acumulado na sessão ativa. |
| 
emember_preference(key, value) | Memoriza preferências de sessão em memória volátil. |
| set_current_topic(topic) | Atualiza o tópico principal corrente da conversa. |
| clear_session_memory() | Limpa a memória volátil sem afetar a memória persistente. |
| set_user_profile(key, value) | Grava preferências e dados permanentes do perfil do usuário. |
| get_user_profile(key) | Obtém um atributo específico do perfil do usuário. |
| get_all_user_profile() | Retorna o dicionário completo do perfil do usuário. |
| get_all_memories() | Lista todas as memórias permanentes salvas. |
| 	ake_note(title, content, tags) | Registra notas rápidas categorizadas no SQLite. |
| set_reminder(description, minutes, remind_at) | Cria lembretes agendados com disparo automático. |
| list_reminders() | Lista os lembretes pendentes na base de dados. |
| dd_knowledge_relation(source, relation, target) | Cria arestas no Grafo de Conhecimento relacional. |
| query_knowledge_graph(entity) | Consulta nós e relações conectadas a uma entidade. |
| show_knowledge_graph(limit) | Apresenta uma visão global das entidades do grafo. |
| get_daily_productivity_digest() | Gera um compilado diário de notas, lembretes e tarefas concluídas. |
| ackup_database() | Executa backup de segurança de todos os bancos .db. |
`
### 4.7. Foco & Pomodoro (	ools/pomodoro.py)
| Ferramenta | Descrição |
|---|---|
| control_pomodoro(action, focus_minutes, break_minutes) | Inicia, pausa, retoma ou encerra ciclos de foco Pomodoro. |
| get_pomodoro_status() | Informa tempo restante, ciclo atual e status do cronômetro. |
`
### 4.8. Navegação Web Playwright (web_tools.py)
| Ferramenta | Descrição |
|---|---|
| open_browser(url) | Abre o Chromium automatizado e navega para um endereço web. |
| 
ead_webpage_text() | Extrai e limpa o texto visível da página atual. |
| click_web_element(text_to_click) | Clica em botões, abas ou links contendo o texto informado. |
| 	ype_web_text(text) | Digita em inputs ou caixas de pesquisa e confirma com Enter. |
| rowser_tab_control(action, index_or_url) | Cria nova aba, alterna entre abas ou fecha abas abertas. |
| close_browser() | Fecha a instância do navegador Playwright e libera recursos. |
`
### 4.9. Integrações & Automações Especiais (	ools/integrations.py)
| Ferramenta | Descrição |
|---|---|
| get_weather(city) | Consulta a meteorologia atual com temperatura, sensação e umidade. |
| search_web(query) | Realiza buscas na internet com extração de resultados relevantes. |
| get_morning_briefing() | Briefing matinal inteligente (clima, mercado, agenda, lembretes). |
| get_trading_status() | Monitora o status e saúde do sistema de trading quantitativo. |
| query_trading_db(sql_query) | Executa consultas SQL seguras (Read-Only) no banco de trading. |
| control_fifa_bot(action, extra_data) | Envia comandos via socket TCP para o bot automatizado de FIFA. |
| shutdown_agent() | Encerra com segurança a sessão ativa do agente. |
`
### 4.10. Infraestrutura, Telemetria & Modelos (	ools/infrastructure.py & 	ools/base.py)
| Ferramenta | Descrição |
|---|---|
| get_health_status() | Diagnostica a saúde de todas as APIs, bancos e serviços do Jarvis. |
| get_performance_stats() | Retorna métricas de latência média do Gemini, chamadas e CPU. |
| get_usage_analytics(days) | Analisa a frequência de uso de ferramentas e comandos. |
| get_cache_statistics() | Relata a taxa de acerto (hit rate), tamanho e eficiência do cache. |
| get_current_models() | Retorna os modelos LLM e de Embedding ativos com ordem de fallback. |
`
---
`
## 5. Subsistemas de Arquitetura
`
### 5.1. Sistema de Memória Multicamada
1. **Sessão Volátil (SessionMemory em RAM)**:
   - Deque com limite de mensagens de conversação e fatos de curto prazo.
   - Preserva o tópico da conversa e preferências efêmeras da sessão.
2. **Relacional Persistente (jarvis_memory.db SQLite)**:
   - Tabelas: memories, user_profile, 
eminders, quick_notes, knowledge_nodes, knowledge_relations.
   - Indexação otimizada e sanitização de queries contra injeção SQL.
3. **Memória Semântica Vetorial (Mem0 + Qdrant Local)**:
   - Vetorização com modelos de embedding Google Gemini (	ext-embedding-004).
   - Busca semântica por proximidade de vetores para resgate de contexto relevante.
4. **Grafo de Conhecimento (Knowledge Graph)**:
   - Mapeamento de entidades (Sujeito -> Relação -> Objeto) para raciocínio relacional complexo.
`
### 5.2. Motor de Agendamento & Tarefas (scheduler.py)
- Armazenamento em scheduler.db com controle de status (ctive, done, paused).
- Padrões de recorrência suportados: NONE (única vez), DAILY, WEEKLY, MONTHLY, CUSTOM.
- Gatilhos contextuais: TIME, LOCATION, CONDITION.
- Loop contínuo concorrente (scheduler_heartbeat_loop em gent.py) que avalia tarefas pendentes a cada 30 segundos e despacha alertas diretamente via Telegram.
`
### 5.3. Sistema de Telemetria e Resiliência
- **Fallback Automático de Modelos (model_config.json)**:
  - Ordem prioritária configurável para LLMs (gemini-2.5-flash, gemini-2.0-flash, gemini-3-flash, etc.).
  - Em caso de indisponibilidade ou rate limit da API, o sistema realiza failover transparente.
- **Camada de Cache Inteligente (cache_utils.py)**:
  - Cache de respostas de API com TTL (Time-To-Live) e evicção automática.
- **Validação e Segurança (alidator.py)**:
  - sanitize_path: Prevenção contra vulnerabilidades de Path Traversal (../).
  - alidate_sql_input: Bloqueio de comandos DROP, DELETE, UPDATE, ALTER em consultas dinâmicas.
  - mask_sensitive_data: Ocultação automática de chaves e senhas nos logs de sistema.
`
---
`
## 6. Interfaces de Usuário e Comunicação
`
### 6.1. Voice Agent (LiveKit + Silero VAD)
- Processamento de áudio full-duplex de ultrabaixa latência via WebRTC.
- Detecção de atividade de voz inteligente (Silero VAD) com filtragem de ruídos transitórios.
- Persona configurada em prompts.py (eficiente, cortês e técnica).
`
### 6.2. Telegram Bot (	elegram_agent.py)
- Executado assincronamente com a biblioteca python-telegram-bot.
- Suporte a Function Calling nativo do Google GenAI para execução de tarefas remotas.
- Capacidade de envio de capturas de tela e recebimento de comandos de qualquer lugar.
`
### 6.3. Dashboard Web & API REST (dashboard_server.py)
- Servidor HTTP multi-thread na porta 8000.
- Mais de 30 endpoints REST cobrindo:
  - /api/health, /api/settings, /api/memories, /api/reminders
  - /api/performance, /api/activity, /api/chat, /api/system
  - /api/spotify/*, /api/browser/*, /api/ai/*, /api/telegram/*, /api/email
- Rate limiting integrado (100 req/min por IP) e middleware de captura de logs do frontend.
`
### 6.4. Electron Desktop GUI (jarvis-gui/)
- Aplicação desktop moderna desenvolvida em Electron.
- Integração direta com o dashboard REST e conexão WebRTC nativa ao LiveKit.
`
---
`
## 7. Variáveis de Ambiente e Configuração (.env)
`
`env
# ── LiveKit Cloud / Server ──────────────────────────────
LIVEKIT_URL=wss://seu-projeto.livekit.cloud
LIVEKIT_API_KEY=sua_livekit_api_key
LIVEKIT_API_SECRET=sua_livekit_api_secret
`
# ── Google Gemini API ──────────────────────────────────
GOOGLE_API_KEY=sua_google_gemini_api_key
`
# ── Spotify Web API ────────────────────────────────────
SPOTIFY_CLIENT_ID=seu_spotify_client_id
SPOTIFY_CLIENT_SECRET=seu_spotify_client_secret
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8080/callback
`
# ── Telegram Bot ───────────────────────────────────────
TELEGRAM_BOT_TOKEN=seu_telegram_bot_token
TELEGRAM_CHAT_ID=seu_telegram_chat_id
`
# ── Comunicação & Produtividade ─────────────────────────
GMAIL_USER=seu_email@gmail.com
GMAIL_APP_PASSWORD=sua_senha_de_app_gmail
NOTION_TOKEN=seu_notion_integration_token
`
# ── Servidor Dashboard ────────────────────────────────
PORT=8000
`
`
---
`
## 8. Execução e Inicialização
`
`at
# 1. Execução completa (Voice Agent + Telegram + Dashboard + Scheduler)
run_jarvis.bat
`
# 2. Execução em modo Console
jarvis_console.bat
`
# 3. Execução apenas do Ouvinte de Voz (Wake-Word)
iniciar_ouvinte.bat
`
# 4. Execução apenas da API REST / Dashboard Web
start_api.bat
`
# 5. Execução do Bot do Telegram Isolado
start_telegram.bat
`
`