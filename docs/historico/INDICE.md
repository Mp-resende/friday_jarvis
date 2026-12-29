# 📚 Índice de Documentação — Friday Jarvis
`
Bem-vindo à documentação oficial do ecossistema **Friday Jarvis**. Utilize este índice para navegar rapidamente por todas as especificações técnicas, guias práticos e arquitetura.
`
---
`
## 🚀 Comece Aqui
`
1. 📋 **[ESPECIFICACAO_PROJETO.md](ESPECIFICACAO_PROJETO.md)** — **Especificação Técnica do Projeto (Novo)**
   - Arquitetura geral do ecossistema (LiveKit + Gemini + Electron + Telegram + REST API).
   - Catálogo de todas as 70+ ferramentas modulares.
   - Detalhamento dos subsistemas de memória em 4 camadas, agendador heartbeat e telemetria.
   - *Tempo de leitura: 10 minutos*
`
2. 🎯 **[README.md](README.md)** — Visão Geral & Setup
   - Instalação passo a passo e configuração do .env.
   - Modos de execução e scripts .bat.
   - *Tempo de leitura: 5 minutos*
`
3. 🤖 **[FUNCIONALIDADES.md](FUNCIONALIDADES.md)** — Catálogo de Funcionalidades
   - Lista explicativa com parâmetros e exemplos reais das 70+ ferramentas.
   - *Tempo de leitura: 15 minutos*
`
4. 📖 **[GUIA_PRATICO.md](GUIA_PRATICO.md)** — Exemplos Práticos de Conversação
   - Comandos de voz e texto recomendados no dia a dia.
   - *Tempo de leitura: 10 minutos*
`
---
`
## 📂 Mapa da Documentação
`
`
📦 Friday Jarvis Docs
├── 🌟 ARQUITETURA & ESPECIFICAÇÃO
│   ├── ESPECIFICACAO_PROJETO.md ...... Especificação técnica completa
│   ├── README.md .................... Visão geral, setup e inicialização
│   ├── FUNCIONALIDADES.md ........... Catálogo de todas as 70+ ferramentas
│   └── GUIA_PRATICO.md .............. Exemplos práticos de uso
│
├── 🧠 SISTEMA DE MEMÓRIA
│   ├── MEMORY_SYSTEM.md ............. Arquitetura de 4 camadas (RAM + SQLite + Mem0 + Grafo)
│   ├── CHEATSHEET_MEMORIA.md ........ Dicas rápidas de uso da memória
│   ├── EXEMPLOS_MEMORIA.md .......... Exemplos práticos de contexto
│   └── IMPLEMENTACAO_COMPLETA.md .... Histórico de implementação
│
├── 🎵 INTEGRAÇÃO SPOTIFY
│   ├── SPOTIFY_SETUP_GUIDE.md ....... Guia de configuração OAuth2 PKCE
│   ├── SPOTIFY_PLAYLISTS_GUIDE.md ... Guia de reprodução e playlists
│   └── SPOTIFY_OAUTH_STATUS.md ...... Status e escopos de autenticação
│
├── 🛡️ QUALIDADE & SEGURANÇA
│   ├── AUDITORIA_COMPLETA.md ........ Relatório de segurança e performance
│   └── CHECKLIST_VALIDACAO.md ....... Checklist de validação de rotinas
│
└── 💻 CÓDIGO-FONTE PRINCIPAL
    ├── agent.py ..................... Voice Agent Core (LiveKit Worker)
    ├── telegram_agent.py ............ Agente autônomo do Telegram
    ├── dashboard_server.py .......... Servidor HTTP REST (porta 8000)
    ├── scheduler.py ................. Agendador de tarefas e lembretes
    ├── wake_word.py ................. Ouvinte de ativação por voz
    ├── tools/ ....................... Pacote modular com 70+ ferramentas
    ├── web_tools.py ................. Automação Playwright Chromium
    └── jarvis-gui/ .................. Interface Desktop Electron
`
`
---
`
*Friday Jarvis — Assistente Pessoal Inteligente Multimodal*
`