# 📝 Exemplos de Conversas com Sistema de Memória

## Exemplo 1: Primeira Conversa (Sessão 1)

```
[09:00] Usuário inicia Jarvis

Você: "Oi Jarvis, meu nome é Marco"
Jarvis: "Olá Marco! Prazer em trabalhar com você."
→ session_memory.add_temporary_info("Usuário é Marco", "identity")

Você: "Vou trabalhar em um projeto de Python hoje"
Jarvis: "Entendido! Vamos trabalhar em Python."
→ session_memory.set_topic("desenvolvimento Python")

Você: "Prefiro explicações detalhadas"
Jarvis: "Anotei suas preferências."
→ session_memory.add_preference("estilo_explicacao", "detalhado")

Você: "Qual é o melhor framework para web em Python?"
Jarvis: "Baseado no que você mencionou sobre desenvolvimento Python e preferência por explicações detalhadas, vou contar sobre Django e FastAPI..."
→ Jarvis usa o contexto da sessão para personalizar a resposta

Você: "Jarvis, guarda que meu email é marco@email.com"
Jarvis: "Vou guardar isso permanentemente para lembrar sempre."
→ session_memory precisa chamar save_memory("marco@email.com", importance="high")

[11:00] Você fecha o Jarvis
→ Memória temporária é LIMPA
→ Memória permanente (email) persiste
```

---

## Exemplo 2: Mudança de Tópico na Mesma Sessão

```
[14:00] Mesma sessão continua

Você: "Agora quero falar sobre música"
Jarvis: (detecta mudança) set_current_topic("recomendações musicais")

Você: "Que gênero você me recomenda?"
Jarvis: "Qual é seu gênero favorito?"

Você: "Gosto muito de rock progressivo"
Jarvis: "Excelente escolha!"
→ session_memory.add_preference("genero_musica", "rock progressivo")

Você: "Recomenda um álbum?"
Jarvis: "Baseado em sua preferência por rock progressivo... [recomendação]"

Você: "Volta para Python, por favor"
Jarvis: set_current_topic("desenvolvimento Python")
→ Agora foca novamente em Python, mantendo o histórico
```

---

## Exemplo 3: Segunda Sessão (Após Fechar e Reabrir)

```
[Dia seguinte, 09:00]

Você: Inicia novo Jarvis

Jarvis: "Bem-vindo de volta, Marco!"
→ Recuperou "Marco" da memória permanente
→ Recuperou "marco@email.com" da memória permanente

Você: "Temos mais um projeto Python?"
Jarvis: "Claro! Estou pronto para ajudar."
→ Memória TEMPORÁRIA foi limpa (Python anterior não lembrado)
→ Mas PERMANENTE está disponível

Você: "Lembra do email que passei?"
Jarvis: "Sim, você é marco@email.com!"
→ Recuperou da memória permanente

Você: "Ok, meu novo projeto é de IA em Python"
Jarvis: set_topic("IA em Python")
→ Nova sessão, novo contexto
```

---

## Exemplo 4: Limpeza de Contexto

```
Você: "Agora vamos falar de viagem"
Jarvis: set_current_topic("planejamento de viagem")

Você: "Qual é meu gênero de música favorito?"
Jarvis: "Não consigo encontrar essa informação na sessão de viagem..."

Você: "Jarvis, limpa tudo e começamos do zero"
Jarvis: clear_session_memory()
→ Remove:
   - Tópico atual
   - Histórico de mensagens
   - Preferências temporárias
→ Mantém:
   - Memória permanente (email, nome, etc)

Você: "Qual é meu nome?"
Jarvis: "Você é Marco!"
→ Recuperou da memória permanente que persiste
```

---

## Exemplo 5: Importância de Informações

```
Você: "Jarvis, minha comida favorita é pizza"
Jarvis: (automático) save_memory("comida favorita: pizza", importance="low")
→ Memória TEMPORÁRIA (esquecerá ao fechar)

Você: "Jarvis, sou vegetariano"
Jarvis: save_memory("Marco é vegetariano", importance="high")
→ Memória PERMANENTE (lembrará sempre)

[Próxima sessão]

Você: "Lembra do que falei sobre comida ontem?"
Jarvis: "Não consigo encontrar essa informação..."

Você: "E sobre ser vegetariano?"
Jarvis: "Sim! Você é vegetariano, então vou recomendar opções vegetarianas."
```

---

## Exemplo 6: Uso de get_session_context()

```
Você: "Qual é o contexto da nossa conversa?"
Jarvis: (executa get_session_context())
"Aqui está o resumo:

**Tópico atual:** Planejamento de viagem

**Preferências desta sessão:**
- destino = "Itália"
- transporte = "trem"
- tipo_hospedagem = "airbnb"

**Contexto recente:**
- Você: Qual é a melhor época para ir?
- Eu: Primavera é ideal...
- Você: Quanto custa em média?
- Eu: €60-100 por noite..."
```

---

## Exemplo 7: Recomendação Personalizada

```
Você: "Que livro você recomenda?"
Jarvis: get_session_context()
→ Descobre:
  - Tópico: Recomendações de leitura
  - Preferência: genero = "ficção científica"
  - Preferência: nivel = "iniciante"

Jarvis: "Baseado em sua preferência por ficção científica e nível de leitura iniciante, recomendo..."
```

---

## Exemplo 8: Fluxo Completo de uma Sessão

```
09:00 - Início
┌─ Carregar memória permanente (SQLite)
├─ Inicializar memória temporária vazia
└─ Pronto para conversar

09:05 - Durante conversa
├─ Jarvis detecta preferências: remember_preference()
├─ Muda tópico: set_current_topic()
├─ Registra histórico: add_conversation()
└─ Salva notas: save_memory()

12:00 - Encerramento
└─ clear() - memória temporária limpada
    ✓ session_memory zerado
    ✓ current_topic zerado
    ✓ user_preferences zerado
    ✓ conversation_history zerado
    ✓ short_term zerado

Próxima vez que iniciar:
- Permanentes carregam: ✓ (email, dados importantes)
- Temporárias começam vazias: ✓ (novo contexto)
```

---

## 💡 Dicas de Uso

1. **Use HIGH importance para informações que não mudam**
   - Email, telefone, dados pessoais, profissão

2. **Use LOW importance para contexto específico**
   - "Quero falar sobre X", "Meu humor hoje é Y"

3. **Use `set_current_topic()` quando mudar completamente de assunto**
   - Ajuda Jarvis a entender o contexto

4. **Use `get_session_context()` para debugar**
   - Se achar que Jarvis perdeu o contexto, pergunte

5. **Use `clear_session_memory()` para começar do zero**
   - Sem afetar dados permanentes
