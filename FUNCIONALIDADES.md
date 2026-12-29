# 🤖 Guia Completo de Funcionalidades — Friday Jarvis
`
Este documento descreve detalhadamente as **70+ ferramentas e recursos** disponíveis no ecossistema **Friday Jarvis**, organizadas por módulos operacionais.
`
---
`
## 📋 Sumário de Categorias
`
1. [🖥️ Controle do Sistema & Terminal](#1-️-controle-do-sistema--terminal-toolssystempy)
2. [🔊 Hardware, Áudio & Entrada](#2--hardware-áudio--entrada-toolshardwarepy)
3. [🎵 Mídia & Spotify](#3--mídia--spotify-toolsmediapy)
4. [📬 Comunicação, Notion & Agenda](#4--comunicação-notion--agenda-toolscommunicationpy)
5. [👁️ Visão Computacional, OCR & Código](#5-️-visão-computacional-ocr--código-toolsai_visionpy)
6. [🧠 Memória, Lembretes & Grafo de Conhecimento](#6--memória-lembretes--grafo-de-conhecimento-toolsmemorypy)
7. [⏱️ Gestão de Foco & Pomodoro](#7-️-gestão-de-foco--pomodoro-toolspomodoropy)
8. [🌐 Automação de Navegador Web](#8--automação-de-navegador-web-web_toolspy)
9. [📊 Infraestrutura, Métricas & Cache](#9--infraestrutura-métricas--cache-toolsinfrastructurepy)
10. [📈 Clima, Web, Trading & Automações](#10--clima-web-trading--automações-toolsintegrationspy)
`
---
`
## 1. 🖥️ Controle do Sistema & Terminal (	ools/system.py)
`
### open_app(app_name: str)
Abre aplicativos instalados no Windows por nome amigável, executável ou URI registrada.
- **Exemplo**: *Abra o Google Chrome*, *Inicie o VS Code*, *Abra o Spotify*.
`
### close_app(app_name: str)
Encerra processos e fecha janelas de um aplicativo específico.
- **Exemplo**: *Feche o Discord*, *Encerre o Excel*.
`
### list_running_processes(limit: int = 15, filter_name: str = ")
Lista os processos em execução ordenados por consumo de memória RAM e CPU.
- **Exemplo**: *Quais processos estão rodando?*, *Procure se o python está aberto*.
`
### manage_window(action: str, window_title: str)
Gerencia janelas ativas do sistema (minimize, maximize, 
estore, ocus, close).
- **Exemplo**: *Minimize a janela do navegador*, *Foque na janela do VS Code*.
`
### ind_file(filename: str, search_dir: str = , max_results: int = 5)
Pesquisa arquivos no disco local com suporte a expressões de busca e caminhos comuns.
- **Exemplo**: *Procure pelo arquivo relatorio.pdf no meu computador*.
`
### list_allowed_scripts()
Exibe a lista de scripts homologados no diretório de segurança para execução automatizada.
- **Exemplo**: *Quais scripts estão disponíveis para executar?*.
`
### 
un_script(script_name: str, args: str = )
Executa um script permitido com controle de tempo limite e retorno de saída.
- **Exemplo**: *Execute o script backup_diario.py*.
`
### 
un_terminal_command(command: str, working_dir: str = , timeout_sec: int = 30)
Executa comandos seguros no terminal PowerShell/CMD com validação contra comandos destrutivos.
- **Exemplo**: *Execute git status no terminal*, *Verifique a versão do Python*.
`
### clipboard_control(action: str = read, text: str = )
Lê o texto atual da área de transferência ou copia um novo conteúdo informado.
- **Exemplo**: *Copie esse texto para a área de transferência*, *O que está no meu clipboard?*.
`
### get_clipboard_history(limit: int = 5)
Consulta o histórico recente de itens copiados para a área de transferência.
- **Exemplo**: *Mostre os últimos 3 itens copiados*.
`
---
`
## 2. 🔊 Hardware, Áudio & Entrada ( ools/hardware.py)
`
### get_system_status()
Retorna um relatório completo com consumo de CPU %, RAM %, nível de bateria, tempo de atividade e carga média.
- **Exemplo**: *Qual é o status atual da minha máquina?*, *Quanto de memória RAM estou usando?*.
`
### get_system_time()
Fornece a hora exata, data atual, dia da semana e fuso horário oficial de Brasília.
- **Exemplo**: *Que horas são?*, *Qual é a data de hoje?*.
`
### set_system_volume(volume_level: int)
Ajusta o nível do volume mestre do Windows de 0 a 100%.
- **Exemplo**: *Ajuste o volume para 60%*, *Aumente o som para 80%*.
`
### oggle_mute()
Alterna o estado de mudo (mute/unmute) da saída de som do computador.
- **Exemplo**: *Mute o computador*, *Desative o mudo*.
`
### keyboard_control(action: str, text: str = , key: str = , combination: str = )
Simula digitação de texto, pressão de teclas individuais (enter, esc, ab) ou atalhos (ctrl+c, lt+tab).
- **Exemplo**: *Pressione Enter*, *Envie o atalho Ctrl+Shift+Esc*.
`
### mouse_control(action: str, x: int = 0, y: int = 0, clicks: int = 1, button: str = left)
Movimenta o cursor do mouse, executa cliques (esquerdo/direito), duplo-clique ou rolagem de tela.
- **Exemplo**: *Mova o mouse para a posição 500, 300 e dê um clique*.
`
### get_screen_size()
Retorna a resolução do monitor principal em largura e altura (pixels).
- **Exemplo**: *Qual é a resolução da minha tela?*.
`
### list_audio_devices()
Lista todos os dispositivos de saída de som e microfones detectados no Windows.
- **Exemplo**: *Quais dispositivos de áudio estão disponíveis?*.
`
### set_audio_device(device_name: str)
Altera o dispositivo padrão de reprodução de áudio.
- **Exemplo**: *Troque a saída de áudio para o Headphone Bluetooth*.
`
---
`
## 3. 🎵 Mídia & Spotify ( ools/media.py)
`
### spotify_control(action: str, query: str = , volume: int = -1)
Controla a reprodução do Spotify: play, pause, 
ext, previous, shuffle, 
epeat, olume e busca de faixas.
- **Exemplo**: *Pause a música*, *Pule para a próxima música*, *Toque Bohemian Rhapsody*.
`
### list_my_playlists()
Lista as playlists salvas do usuário na conta do Spotify.
- **Exemplo**: *Quais são as minhas playlists do Spotify?*.
`
### play_playlist(playlist_name: str, shuffle: bool = False)
Inicia a reprodução de uma playlist específica da biblioteca por aproximação de nome.
- **Exemplo**: *Toque minha playlist Rock Clássico no modo aleatório*.
`
### get_playlist_tracks(playlist_name: str, limit: int = 10)
Retorna a listagem de faixas e artistas de uma playlist do usuário.
- **Exemplo**: *Quais músicas estão na playlist Favoritas?*.
`
### diagnose_spotify_scopes()
Valida e diagnostica permissões e tokens de autenticação OAuth2 do Spotify.
- **Exemplo**: *Verifique o status da autenticação do Spotify*.
`
---
`
## 4. 📬 Comunicação, Notion & Agenda ( ools/communication.py)
`
### send_email(to_email: str, subject: str, body: str, cc: str = )
Envia e-mails formatados via Gmail SMTP utilizando senha de aplicativo segura.
- **Exemplo**: *Envie um e-mail para joao@email.com com o assunto 'Relatório' e mensagem 'Segue o arquivo em anexo'*.
`
### 
ead_email(limit: int = 5, unread_only: bool = True, folder: str = INBOX)
Lê e sintetiza e-mails recentes diretamente da caixa de entrada via IMAP.
- **Exemplo**: *Leia meus e-mails não lidos mais recentes*.
`
### create_calendar_event(title: str, start_time_str: str, end_time_str: str = , description: str = , location: str = )
Cria compromissos de agenda e gera arquivos no formato padrão iCalendar (.ics).
- **Exemplo**: *Crie um evento no calendário: 'Reunião de Equipe' amanhã às 14h*.
`
### search_notion(query: str)
Pesquisa notas, bancos de dados e documentos no workspace do Notion.
- **Exemplo**: *Pesquise no Notion sobre o planejamento do 3º trimestre*.
`
### create_notion_note(title: str, content: str)
Cria uma nova página formatada no Notion.
- **Exemplo**: *Crie uma nota no Notion chamada 'Ideias de Projeto' com o resumo da conversa*.
`
### send_telegram_message(message: str, chat_id: str = )
Envia mensagens de texto, notificações e alertas para o Telegram do usuário.
- **Exemplo**: *Envie uma mensagem no Telegram dizendo que o processamento terminou*.
`
### send_telegram_screenshot()
Captura a tela atual do computador e envia instantaneamente como imagem no Telegram.
- **Exemplo**: *Tire um print da tela e envie no meu Telegram*.
`
---
`
## 5. 👁️ Visão Computacional, OCR & Código ( ools/ai_vision.py)
`
### nalyze_screen(prompt: str = Descreva o que está visível na tela.)
Captura o monitor e realiza análise visual inteligente com o modelo multimodal Gemini.
- **Exemplo**: *O que está sendo exibido na minha tela agora?*, *Encontre o erro nessa imagem*.
`
### extract_text_from_screen()
Realiza OCR visual com inteligência artificial para extrair textos, tabelas ou formulários da tela.
- **Exemplo**: *Extraia todo o texto que está visível nessa janela*.
`
### summarize_document(file_path: str)
Lê e sintetiza arquivos de texto, PDF, Markdown ou logs do sistema.
- **Exemplo**: *Resuma o documento relatorio_financeiro.pdf*.
`
### 
ead_code_file(file_path: str, start_line: int = 1, end_line: int = 200)
Lê arquivos de código-fonte com suporte a paginação e numeração de linhas.
- **Exemplo**: *Leia o arquivo agent.py da linha 1 até 50*.
`
### modify_code_file(file_path: str, old_text: str, new_text: str)
Prepara e valida alterações pontuais em arquivos de código com controle de versão.
- **Exemplo**: *Substitua a porta 8000 por 8080 no dashboard_server.py*.
`
### confirm_and_apply_code_change(change_id: str)
Confirma e aplica modificações preparadas com verificação de sintaxe.
- **Exemplo**: *Confirme a alteração de código pendente*.
`
### dd_function_to_file(file_path: str, function_code: str)
Insere novas funções ou métodos no final de um arquivo de código.
- **Exemplo**: *Adicione a função calcular_metricas no arquivo analytics.py*.
`
### get_file_summary(file_path: str)
Mapeia a estrutura de um código-fonte: funções, classes, métodos e dependências importadas.
- **Exemplo**: *Me dê um resumo das funções do arquivo scheduler.py*.
`
---
`
## 6. 🧠 Memória, Lembretes & Grafo de Conhecimento ( ools/memory.py)
`
### save_memory(info: str, importance: str = high)
Armazena fatos de longo prazo no SQLite (jarvis_memory.db) e na base vetorial Mem0.
- **Exemplo**: *Lembre-se de que meu aniversário é dia 15 de maio*.
`
### search_memories(query: str, limit: int = 5)
Executa busca semântica em memórias anteriores usando embeddings.
- **Exemplo**: *O que você sabe sobre minhas preferências de viagem?*.
`
### get_session_context()
Recupera o resumo de informações e mensagens da sessão atual em memória volátil.
- **Exemplo**: *Qual é o contexto atual da nossa conversa?*.
`
### 
emember_preference(key: str, value: str)
Registra preferências efêmeras válidas apenas durante a sessão ativa.
- **Exemplo**: *Durante esta sessão, responda em tom formal*.
`
### set_current_topic(topic: str)
Atualiza o tópico focal da conversa para enriquecer respostas contextuais.
- **Exemplo**: *Agora vamos falar sobre a arquitetura de microsserviços*.
`
### clear_session_memory()
Limpa o histórico volátil da sessão mantendo intactas as memórias permanentes.
- **Exemplo**: *Limpe a memória da sessão atual*.
`
### set_user_profile(key: str, value: str) & get_user_profile(key: str)
Gerencia atributos permanentes do perfil do usuário (nome, cargo, preferências gerais).
- **Exemplo**: *Defina minha profissão como Engenheiro de Software*.
`
### ake_note(title: str, content: str, tags: str = )
Cria notas rápidas categorizadas no banco de dados local com tags de busca.
- **Exemplo**: *Crie uma nota rápida chamada 'Ideia de App' com a tag 'startup'*.
`
### set_reminder(description: str, minutes: int = 0, remind_at: str = )
Agenda lembretes temporais com disparo automático via Telegram.
- **Exemplo**: *Me lembre de tomar remédio daqui a 45 minutos*, *Lembrete amanhã às 09:00 de ligar para o cliente*.
`
### list_reminders()
Lista todos os lembretes pendentes na fila de agendamento.
- **Exemplo**: *Quais são os meus lembretes ativos?*.
`
### dd_knowledge_relation(source: str, relation: str, target: str)
Adiciona arestas relacionais ao Grafo de Conhecimento (Sujeito -> Relação -> Objeto).
- **Exemplo**: *Adicione que o Jarvis usa o framework LiveKit*.
`
### query_knowledge_graph(entity: str) & show_knowledge_graph(limit: int = 20)
Pesquisa entidades e relações estruturadas no grafo de conhecimento.
- **Exemplo**: *O que está conectado à entidade Jarvis no grafo de conhecimento?*.
`
### get_daily_productivity_digest()
Gera um digest diário com notas criadas, lembretes do dia e resumo de tarefas.
- **Exemplo**: *Me dê o resumo de produtividade do dia*.
`
### ackup_database()
Gera cópias de segurança de todos os bancos de dados locais (.db).
- **Exemplo**: *Faça um backup de segurança das bases de dados*.
`
---
`
## 7. ⏱️ Gestão de Foco & Pomodoro ( ools/pomodoro.py)
`
### control_pomodoro(action: str, focus_minutes: int = 25, break_minutes: int = 5)
Controla sessões Pomodoro: start, pause, 
esume, stop, skip.
- **Exemplo**: *Inicie um Pomodoro de 30 minutos de foco*, *Pause o Pomodoro*.
`
### get_pomodoro_status()
Informa o tempo restante, estado atual (Foco / Pausa) e ciclos concluídos.
- **Exemplo**: *Quanto tempo resta no Pomodoro atual?*.
`
---
`
## 8. 🌐 Automação de Navegador Web (web_tools.py)
`
### open_browser(url: str)
Abre o navegador Chromium via Playwright e navega até o endereço solicitado.
- **Exemplo**: *Abra o site https://news.ycombinator.com*.
`
### 
ead_webpage_text()
Lê e extrai todo o conteúdo textual visível da página atual.
- **Exemplo**: *Leia as principais manchetes da página aberta*.
`
### click_web_element(text_to_click: str)
Clica em links, botões ou abas que contenham o texto informado.
- **Exemplo**: *Clique no botão 'Entrar'*, *Clique no link 'Saiba mais'*.
`
### ype_web_text(text: str)
Digita texto no campo de entrada ativo e envia a tecla Enter.
- **Exemplo**: *Digite 'Inteligência Artificial' e aperte Enter*.
`
### rowser_tab_control(action: str, index_or_url: str = )
Gerencia abas do navegador: 
ew_tab, switch_tab, close_tab.
- **Exemplo**: *Abra uma nova aba no Google*, *Feche a aba atual*.
`
### close_browser()
Encerra a instância do navegador Playwright e libera memória.
- **Exemplo**: *Feche o navegador*.
`
---
`
## 9. 📊 Infraestrutura, Métricas & Cache ( ools/infrastructure.py)
`
### get_health_status()
Executa diagnóstico completo de conectividade de rede, APIs (Gemini, LiveKit, Spotify, Notion, Telegram) e bancos SQLite.
- **Exemplo**: *Verifique a saúde de todos os serviços*.
`
### get_performance_stats()
Retorna latências médias de resposta do Gemini, consumo de recursos e total de interações.
- **Exemplo**: *Como está a latência e performance das requisições?*.
`
### get_usage_analytics(days: int = 7)
Exibe estatísticas consolidadas de ferramentas mais utilizadas e volume de uso.
- **Exemplo**: *Quais ferramentas foram mais usadas nos últimos 7 dias?*.
`
### get_cache_statistics()
Apresenta o tamanho do cache em memória e a taxa de acerto (Hit Rate %).
- **Exemplo**: *Qual é o índice de acerto do cache?*.
`
---
`
## 10. 📈 Clima, Web, Trading & Automações ( ools/integrations.py)
`
### get_weather(city: str = São Paulo)
Consulta meteorologia em tempo real com temperatura, sensação térmica, umidade e condições gerais.
- **Exemplo**: *Qual é o clima em Curitiba?*, *Previsão do tempo para amanhã*.
`
### search_web(query: str, max_results: int = 5)
Executa pesquisas na web via DuckDuckGo com extração de resumos e fontes.
- **Exemplo**: *Pesquise novidades sobre o LiveKit Agents*.
`
### get_morning_briefing()
Briefing matinal abrangente: clima local, cotações de mercado, tarefas do dia e manchetes.
- **Exemplo**: *Jarvis, bom dia! Me dê o briefing matinal*.
`
### get_trading_status()
Verifica a execução, saúde e métricas do bot de trading quantitativo.
- **Exemplo**: *Como está o status do bot de trading?*.
`
### query_trading_db(sql_query: str)
Executa consultas SQL seguras em modo somente-leitura na base de dados de trading.
- **Exemplo**: *Consulte os últimos 5 trades executados no banco de dados*.
`
### control_fifa_bot(action: str, extra_data: str = )
Comanda e interage com o bot de automação do FIFA via socket TCP.
- **Exemplo**: *Inicie a rotina de sniping no FIFA bot*.
`
### shutdown_agent()
Desconecta a sessão e finaliza a execução do agente com segurança.
- **Exemplo**: *Desligar Jarvis*, *Encerrar sessão*.
`