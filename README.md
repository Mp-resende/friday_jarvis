# J.A.R.V.I.S — assistente pessoal (v4)

Assistente de voz em tempo real (LiveKit + Gemini Live), chat escrito, bot do Telegram e painel
de controle futurista — todos usando as mesmas ferramentas, a mesma memória e as mesmas configurações.

## Como usar

| Ação | Como |
|---|---|
| Ligar tudo | dois cliques em **`run_jarvis.bat`** (API, voz, Telegram e interface sobem em segundo plano) |
| Ver o que está acontecendo ao ligar | `run_jarvis.bat debug` |
| Desligar tudo | botão **Desligar** na barra lateral, ou **`parar_jarvis.bat`** |
| Falar só pelo microfone do PC, sem interface | `jarvis_console.bat` |
| Mostrar/ocultar a janela | `Ctrl+Shift+J` (global) |
| Conversar por voz | clique no orbe, no botão de voz do topo ou `Ctrl+Espaço` |
| Paleta de comandos | `Ctrl+K` |

A interface abre no aplicativo (Electron) ou no navegador em http://127.0.0.1:8002 — escolha em
**Config → Inicialização**. A porta vem de `PORT` no `.env` (padrão `8002`; HTTPS em `8003`).
A porta `8000` é usada pelo projeto API Clubs.

## Primeira vez

Copie `.env.example` para `.env` (`copy .env.example .env` no Windows) e preencha as suas chaves.
O `.env` está no `.gitignore`: nunca o envie ao GitHub.

## Onde ficam as coisas

| Arquivo | Para quê |
|---|---|
| `launcher.py` | Sobe e supervisiona os componentes; reinicia o que cair |
| `dashboard_server.py` | API local + servidor da interface (`dashboard/`) |
| `agent.py` | Agente de voz (Gemini Live). Lê voz, modelo e ferramentas de `jarvis_settings.json` |
| `telegram_agent.py` | Bot do Telegram: conversa por texto ou áudio (até 5 min), lembretes, sinais de trading, relatório diário, alertas |
| `chat_executor.py` | Motor do chat escrito (painel e Telegram) com as ferramentas |
| `settings.py` / `jarvis_settings.json` | Todas as configurações editáveis pela aba **Config** |
| `prompts.py` | Monta a personalidade a partir das configurações + perfil + memórias |
| `tools/` | Ferramentas (sistema, áudio, Spotify, memória, comunicação, visão, trading) |
| `health_check.py` | Diagnóstico (`python health_check.py` mostra no terminal) |
| `KMS/logs/` | `api.log`, `agent.out.log`, `telegram.log`, `launcher.log` |
| `.env` | Chaves (editáveis em **Config → Chaves e integrações**) |

## Atualizar as bibliotecas

Feche o Jarvis e rode **`atualizar_dependencias.bat`**. Ele guarda as versões atuais em
`requirements_anterior.txt`; para voltar atrás: `venv\Scripts\pip install -r requirements_anterior.txt`.
Depois disso o modelo de voz `gemini-3.8-live` pode ser escolhido em **Config → Voz**.

## Confirmação de ações

E-mails, edições de código, o início do Piloto e fechaduras, portões ou alarmes pedidos ao Jarvis só acontecem depois de você tocar em **Confirmar** no
painel ou no Telegram (o pedido vale por 10 minutos). Veja `confirmations.py`.

## Atividade: histórico, desfazer e gastos

A aba **Atividade** mostra o que o Jarvis fez. Dá para desfazer edição de arquivo (se ninguém mexeu nele depois),
memória, lembrete e perfil: pelo painel, por `/desfazer` no Telegram ou pedindo ao Jarvis. Guarda 90 dias.

O gasto de IA é uma **estimativa** pela tabela paga do Google, em `model_config.json` → `prices` (atualize se os
preços mudarem). Na camada gratuita não há cobrança. O limite mensal fica em **Config → Gastos de IA**.

## Modo Piloto

Inicie na aba **Atividade** ou peça: "Jarvis, no modo piloto, abra a Calculadora e some 12 com 30". Ele usa o mouse
e o teclado, um passo por vez, e envia ao Gemini a imagem da janela em uso.

- **Para parar:** mexa no mouse, toque em Parar ou mande `/parar` no Telegram.
- Enviar, comprar, apagar, instalar e parecidos pausam até você confirmar aquele passo.
- Não usa Jarvis, Telegram, Claude, terminais, editores de código nem gerenciadores de senha, e não digita senhas.

## Avisos do Claude Code

`venv\Scripts\python claude_hook.py --install` ativa (e `--uninstall` remove) os avisos nas próximas sessões.
O Jarvis fala quando uma tarefa de mais de 1 minuto termina ou quando o Claude Code precisa de você. Ele recebe só o
nome da pasta do projeto e o estado, nunca o texto da conversa.

## Casa inteligente

Em **Config → Chaves**, preencha o endereço do Home Assistant e um token de longa duração (criado no seu perfil do
Home Assistant, em Segurança). Depois: "ligue a luz da sala", "ar do quarto em 22 graus", "apague todas as luzes".

## Celular

O painel só escuta neste PC. Para liberar, preencha **Acesso pelo celular** em **Config → Chaves** com o
IP do Tailscale (recomendado) ou da rede local e reinicie.

## Backup

A API copia `jarvis_memory.db` para `backups/` uma vez por dia e guarda os 7 últimos.

## Testes

`venv\Scripts\python -m pip install pytest` e depois `venv\Scripts\python -m pytest tests`.
Usam um banco temporário e chaves falsas.

## Memória

As memórias ficam em `jarvis_memory.db` (SQLite) com busca semântica por embeddings do Gemini
(`gemini-embedding-001`). Memórias antigas são indexadas automaticamente na primeira busca.
O agente começa cada conversa já sabendo o seu perfil e as memórias recentes.

**Memória automática** (`memory_learner.py`): quando a voz encerra, ou após 3 minutos sem mensagens no chat
ou no Telegram, o Gemini extrai até 5 fatos duradouros sobre você. Senhas, códigos, chaves, CPF e cartões são
ocultados antes da análise. Veja e apague na aba Memória; desligue em **Config → Assistente → Aprender sozinho**.

## Palavra de ativação

Rode **`iniciar_ouvinte.bat`** e diga **"Hey Jarvis"**. A detecção é local (openWakeWord): o áudio não sai do PC.
Ajuste o rigor em **Config → Voz** e reinicie o ouvinte. A opção "Google" aceita só "Jarvis", mas envia as falas
captadas à internet. Registro em `KMS/logs/wake.log`.

## Spotify

Se a aba Música pedir, clique em **Autorizar Spotify** (abre o navegador uma vez). O token fica em
`.spotify_cache`. O redirect cadastrado no app do Spotify deve ser `http://127.0.0.1:8080/callback`.

## Instalação do zero

```bat
python -m venv venv
venv\Scripts\pip install -r requirements.txt
cd jarvis-gui && npm install
```
