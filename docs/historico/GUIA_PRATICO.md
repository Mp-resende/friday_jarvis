# 📖 Guia Prático - Como Usar o Jarvis

Este é um guia com exemplos práticos de como usar o Jarvis no dia a dia.

---

## 🎯 Começar a Usar

### **Passo 1: Ativar o Jarvis**

**Opção A - Modo Playground (com interface web)**:
```bash
python run_jarvis.bat
```
- Abre automaticamente https://agents-playground.livekit.io/
- Você vê a interface visual enquanto fala
- Melhor para testar e desenvolvimento

**Opção B - Modo Console (rodar em background)**:
```bash
python jarvis_console.bat
```
- Roda silenciosamente no terminal
- Permite usar o PC normalmente
- Melhor para produção

### **Passo 2: Falar com o Jarvis**

Após iniciar, o Jarvis está ouvindo! Basta **falar naturalmente**:

```
Você: "Que horas são?"
Jarvis: "São 14 horas e 30 minutos, terça-feira 27 de abril de 2026"

Você: "Qual é o tempo em São Paulo?"
Jarvis: "Em São Paulo está 28°C, céu nublado com chance de chuva"

Você: "Toque minha playlist Favorites"
Jarvis: "Reproduzindo Favorites no Spotify..."
```

---

## 💡 Exemplos Práticos por Categoria

### 🌤️ Clima e Informações

```bash
# Previsão do tempo
"Qual é a previsão do tempo?"
"Como está em Brasília?"
"Tempo em São Paulo e Rio"

# Resposta esperada:
→ Mostra temperatura, umidade, condições e próximos dias
```

### 🔍 Busca na Web

```bash
# Buscar informações
"Procure sobre Python 3.11"
"O que é machine learning?"
"Busque receita de bolo de chocolate"

# Resposta esperada:
→ Retorna os 5-10 principais resultados da web
```

### 📧 Enviar Emails

```bash
# Mandar email simples
"Envie um email para joao@email.com com assunto 'Reunião' 
 e mensagem 'Amanhã às 14h na sala de reunião'"

# Resposta esperada:
→ "Email enviado com sucesso para joao@email.com"

# Com cópia
"Mande um email para suporte@empresa.com com cc para gerente@empresa.com
 dizendo que encontrei um bug crítico"

# Resposta esperada:
→ "Email enviado com sucesso"
```

**Configuração Necessária** (no `.env`):
```env
GMAIL_USER=seu_email@gmail.com
GMAIL_APP_PASSWORD=sua_senha_de_app
```

⚠️ **Use App Password, não sua senha normal!**

### 🎵 Spotify

#### **Listar Playlists**
```bash
"Quais são minhas playlists?"
"Mostre minha lista de playlists"
"Quais playlists eu tenho?"

# Resposta esperada:
→ "Você tem 5 playlists:
   1. Favorites
   2. Workout Mix
   3. Lo-fi Study
   4. Rock Clássico
   5. Pop 2024"
```

#### **Tocar Playlist**
```bash
"Toque a playlist Favorites"
"Coloque Workout Mix para tocar"
"Reproduza minha playlist Lo-fi"

# Resposta esperada:
→ "Reproduzindo Favorites no seu dispositivo Spotify..."
→ (Música começa a tocar no seu Spotify)
```

#### **Ver Músicas da Playlist**
```bash
"Quais músicas estão em Favorites?"
"Me mostre as faixas de Workout Mix"

# Resposta esperada:
→ "Playlist Favorites tem 50 músicas:
   1. Song A - Artist 1
   2. Song B - Artist 2
   ..."
```

#### **Controlar Reprodução**
```bash
# Pausar
"Pause a música"
"Pause"

# Tocar
"Toque a música"
"Play"

# Próxima
"Próxima música"
"Skip"
"Próxima"

# Anterior
"Música anterior"
"Voltar"

# Avançar/Retroceder
"Avance 30 segundos"
"Retorne 1 minuto"

# Resposta esperada:
→ "Pronto" ou "Parado" ou "Tocando próxima..."
```

**Configuração Necessária**:
```env
SPOTIFY_CLIENT_ID=seu_id
SPOTIFY_CLIENT_SECRET=seu_secret
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8080/callback
```

Se der erro `invalid_scope`:
1. Acesse https://developer.spotify.com/dashboard
2. Habilite os 4 escopos na sua app
3. Execute: `python diagnose_spotify.py`

### 💾 Memória e Aprendizado

#### **Salvar Informações**
```bash
# Salvar preferências
"Lembre que prefiro Python a JavaScript"
"Memorize que meu projeto é chamado Friday"
"Salve que gosto de café preto"

# Salvar fatos
"Guarde que trabalho com desenvolvimento web"
"Lembre que meu aniversário é 15 de março"

# Resposta esperada:
→ "Pronto, vou lembrar disso"
```

#### **Buscar na Memória**
```bash
# Buscar preferências
"Quais são minhas preferências?"
"O que você sabe sobre mim?"
"Me lembre sobre meus projetos"

# Resposta esperada:
→ "Você prefere Python, está trabalhando em Friday..."
```

#### **Definir Contexto**
```bash
# Definir tópico
"Vamos falar sobre desenvolvimento web"
"Mude o tópico para análise de dados"

# Ver contexto
"Qual é nosso contexto?"
"Qual tópico estamos discutindo?"

# Resposta esperada:
→ "Estamos falando sobre: desenvolvimento web"
```

### 🖥️ Controle do Sistema

#### **Que Horas São?**
```bash
"Que horas são?"
"Qual é a hora?"
"Qual é a data de hoje?"
"Que dia é hoje?"

# Resposta esperada:
→ "São 14 horas e 30 minutos"
→ "Hoje é terça-feira, 27 de abril de 2026"
```

#### **Status do PC**
```bash
"Qual é o status do meu sistema?"
"Quanto de memória estou usando?"
"Qual é o uso de CPU?"

# Resposta esperada:
→ "Seu PC está usando 65% de RAM, 30% de CPU..."
```

#### **Abrir Aplicativos**
```bash
# Abrir programas
"Abra o Google Chrome"
"Inicie o Visual Studio Code"
"Abra o Spotify"
"Inicie o Discord"
"Abra o Bloco de Notas"

# Resposta esperada:
→ "Abrindo Chrome..." (aplicativo abre)

# Abrir múltiplos apps
"Abra Chrome e Discord"

# Com espera
"Abra Chrome, espere 2 segundos, depois abra VS Code"
```

#### **Fechar Aplicativos**
```bash
# Fechar programa
"Feche o Chrome"
"Encerre o Discord"
"Desligue o Spotify"

# Resposta esperada:
→ "Fechando Discord..." (aplicativo fecha)
```

#### **Listar Programas Abertos**
```bash
"Que programas estão abertos?"
"Quais aplicativos estão rodando?"
"Mostre os processos em execução"

# Resposta esperada:
→ "Você tem 8 programas abertos: Chrome, VS Code, Discord..."
```

### 🔊 Áudio

#### **Controlar Volume**
```bash
# Aumentar
"Aumente o volume"
"Aumente o volume para 80%"
"Coloque o volume em 100%"

# Diminuir
"Diminua o volume"
"Baixe o volume para 30%"
"Volume 50%"

# Máximo/Mínimo
"Volume máximo"
"Volume mínimo"
"Mude para volume baixo"

# Resposta esperada:
→ "Volume ajustado para 80%"
```

#### **Mutar/Desmutar**
```bash
# Mutar
"Silenciar"
"Ative o mudo"
"Tire do silencioso" (se já estiver mudo)

# Desmutar
"Tire do silencioso"
"Desative o mudo"
"Aumente o volume" (também desativa mudo)

# Resposta esperada:
→ "Áudio silenciado" ou "Áudio ativado"
```

#### **Trocar Dispositivo de Áudio**
```bash
# Ver dispositivos
"Quais são meus dispositivos de áudio?"
"Mostre meus alto-falantes"
"Quais fones estão disponíveis?"

# Resposta esperada:
→ "Seus dispositivos: 
   1. Alto-falante do PC
   2. Fone Bluetooth (conectado)
   3. Monitor HDMI"

# Trocar dispositivo
"Mude o áudio para o fone"
"Use o alto-falante do PC"
"Troque para o fone Bluetooth"

# Resposta esperada:
→ "Áudio alterado para Fone Bluetooth"
```

### ⌨️ Controlar Teclado e Mouse

#### **Teclado**
```bash
# Teclas simples
"Pressione Enter"
"Aperte Esc"
"Digite espaço"

# Atalhos
"Copie (Ctrl+C)"
"Cole (Ctrl+V)"
"Faça Alt+Tab"
"Ctrl+Home"

# Resposta esperada:
→ "Pronto" (ação executada)
```

#### **Mouse**
```bash
# Mover
"Mova o mouse para 500, 300"
"Coloque o cursor em 100, 100"

# Clicar
"Clique em 400, 400"
"Clique duplo em 500, 500"
"Clique direito em 300, 200"

# Resposta esperada:
→ "Pronto" (mouse se move)
```

### 📁 Desenvolvimento de Código

#### **Ler Arquivo**
```bash
"Leia o arquivo main.py"
"Mostre o conteúdo de app.js"
"Leia src/utils.ts"

# Resposta esperada:
→ (mostra o código do arquivo)
```

#### **Modificar Arquivo**
```bash
"Altere a função greet() para retornar 'Olá, Mundo!'"
"Atualize a linha 10 para console.log('novo')"

# Resposta esperada:
→ "Aqui está a mudança sugerida..." (mostra diff)
→ "Confirmar? (sim/não)"
```

#### **Resumo do Arquivo**
```bash
"Faça um resumo de main.py"
"Quais funções existem em app.js?"
"Mostre a estrutura de utils.ts"

# Resposta esperada:
→ "main.py contém 5 funções:
   1. setup() - Inicializa o app
   2. process() - Processa dados
   ..."
```

### 📌 Notion

#### **Buscar no Notion**
```bash
"Procure 'reunião' no Notion"
"Busque 'tarefas pendentes'"
"Procure meus projetos no Notion"

# Resposta esperada:
→ "Encontrei 3 resultados sobre reunião..."
```

#### **Criar Nota**
```bash
"Crie uma nota no Notion com título 'Ideias' 
 e conteúdo 'Nova startup de AI'"

# Resposta esperada:
→ "Nota criada com sucesso no Notion"
```

**Configuração Necessária**:
```env
NOTION_API_KEY=sua_chave_api
NOTION_DEFAULT_PARENT_ID=seu_page_id
```

### 💬 Telegram

```bash
"Envie uma mensagem no Telegram: 'Tarefa concluída!'"
"Mande uma mensagem no Telegram para avisar"

# Resposta esperada:
→ "Mensagem enviada no Telegram"

# Configuração necessária:
TELEGRAM_BOT_TOKEN=seu_token
TELEGRAM_CHAT_ID=seu_chat_id
```

---

## 🔗 Combinações Úteis

### **Automação de Rotina Matinal**
```bash
"Abra o Chrome e o VS Code, mostre meu email no Gmail,
 qual é a previsão do tempo em São Paulo,
 e toque minha playlist Lo-fi"
```

### **Gerenciamento de Música**
```bash
"Coloque o volume em 50%, depois toque minha playlist Favorites"
```

### **Busca e Memorização**
```bash
"Procure sobre Python decorators e salve na minha memória"
```

### **Desenvolvimento Assistido**
```bash
"Leia o arquivo main.py, me explique o que ele faz,
 e sugira 3 melhorias"
```

---

## 🐛 Quando Algo Não Funciona

### **Diagnóstico Rápido**

```bash
# Verificar tudo
python health_check.py

# Testar Spotify especificamente
python test_spotify.py

# Diagnosticar Spotify
python diagnose_spotify.py
```

### **Problemas Comuns**

**Q: "Jarvis não escuta"**
- A: Verifique se o microfone está plugado e testado

**Q: "Spotify não funciona"**
- A: Execute `python diagnose_spotify.py` para ver o erro

**Q: "Email não envia"**
- A: Verifique se você está usando App Password (não senha normal)

**Q: "Um comando não funciona"**
- A: Verifique se o serviço está configurado em `.env`

---

## 📝 Dicas e Truques

✨ **O Jarvis entende linguagem natural!** Você não precisa ser exato:
- "Qual é a previsão do tempo?" = "Como está o clima?"
- "Toque Favorites" = "Reproduza minha playlist Favorites"
- "Qual é a hora?" = "Que horas são?"

✨ **Pode fazer coisas complexas:**
```bash
"Abra 3 aplicativos, ajuste o volume para 60%,
 mostre meu contexto de memória, e diga-me as horas"
```

✨ **Lembra de preferências:**
```bash
# Uma vez você diz
"Lembre que trabalho com Python"

# Depois o Jarvis usa essa informação automaticamente
"Você trabalha com Python, certo?"
```

---

## 🎓 Próximos Passos

1. **Experimente os exemplos acima**
2. **Leia [FUNCIONALIDADES.md](FUNCIONALIDADES.md) para mais detalhes**
3. **Configure os serviços que precisa em `.env`**
4. **Crie sua própria rotina automática!**

---

**Boa sorte! 🚀**

*Última atualização: Abril 2026*
