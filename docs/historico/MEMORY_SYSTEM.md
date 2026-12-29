# 🧠 Sistema de Memória Jarvis - Documentação Completa

## Visão Geral

O Jarvis agora possui um sistema de **dois níveis de memória**:

### 1️⃣ **Memória Permanente (SQLite)**
- Persiste entre sessões
- Informações importantes
- Recuperadas ao iniciar o Jarvis
- Exemplo: "O usuário trabalha como desenvolvedor"

### 2️⃣ **Memória Temporária (Session Memory)**
- Apenas durante a sessão ativa
- Informações menos críticas
- Limpa ao encerrar o Jarvis
- Exemplo: "Nesta conversa, discutimos filmes de ficção científica"

---

## 🎯 Como Usar

### **Salvar Informação com Nível de Importância**

**Importância HIGH (Permanente):**
```
Você: "Jarvis, meu email é usuario@gmail.com"
Jarvis: "Entendi, vou guardar isso permanentemente"
```

**Importância LOW (Temporária - padrão):**
```
Você: "Preciso enviar um email para João"
Jarvis: "Anotei! Vou lembrar disso durante nossa conversa"
```

---

## 📋 Ferramentas Disponíveis

### **1. `save_memory(info, importance="low")`**
Salva informação com nível de importância.

```
Usuário: "Jarvis, lembre que preciso fazer uma reunião às 14h"
Jarvis: (salva como LOW - temporária)

Usuário: "Jarvis, minha cor favorita é azul"
Jarvis: (salva como HIGH - permanente se marcado assim)
```

---

### **2. `remember_preference(preference_name, preference_value)`**
Registra preferências apenas para esta sessão.

Exemplos:
- `remember_preference("temperatura", "21°C")`
- `remember_preference("volume_musica", "70%")`
- `remember_preference("localidade", "São Paulo")`

---

### **3. `set_current_topic(topic)`**
Define o tópico atual da conversa. Útil quando muda de assunto.

```
Você: "Vamos falar sobre fotografia"
Jarvis: (muda contexto para "fotografia")
→ Qualquer referência a "lentes" ou "câmera" será entendida como fotografia
```

---

### **4. `get_session_context()`**
Retorna todo o contexto da sessão atual.

```
Você: "Qual é o contexto da nossa conversa?"
Jarvis: 
- Tópico atual: Recomendações musicais
- Preferências: género=rock, volume=70%
- Histórico recente: (últimas 5 mensagens)
```

---

### **5. `clear_session_memory()`**
Limpa TODA memória temporária da sessão.

```
Você: "Jarvis, limpa tudo e começamos do zero"
Jarvis: (remove todas preferências, contexto e histórico temporário)
Note: Memórias permanentes no banco de dados NÃO são afetadas
```

---

## 📊 Estrutura da Memória Temporária

```
Session Memory
├── short_term (Deque com máximo 20 itens)
│   └── Informações temporárias com categoria
│
├── conversation_history (Deque com máximo 50 mensagens)
│   └── Histórico da conversa: [speaker, message, timestamp]
│
├── current_topic
│   └── Tópico atual da conversa
│
└── user_preferences (Dict)
    └── Preferências: {chave: valor}
```

---

## 💡 Casos de Uso

### **Exemplo 1: Recomendações Personalizadas**
```
Você: "Quero uma recomendação de série"
Jarvis: remember_preference("genero_serie", "ficção científica")
Você: "E depois música também"
Jarvis: set_current_topic("recomendações musicais")
Jarvis: remember_preference("genero_musica", "rock")
→ Contexto salvo apenas para esta sessão
```

### **Exemplo 2: Assistência de Projeto**
```
Você: "Estou trabalhando em um projeto de Python"
Jarvis: set_current_topic("desenvolvimento Python")
Você: "Preciso de ajuda com async/await"
Jarvis: remember_preference("nivel_experiencia", "intermediario")
→ Próximas respostas consideram o contexto de projeto Python
```

### **Exemplo 3: Mudança de Contexto**
```
Sessão 1: Trabalho em arquitetura (memória permanente)
Sessão 2: Conversa sobre viagem
  - Jarvis: "Vejo que você é arquiteto"
  - Prefere: set_current_topic("planejamento de viagem")
  - Limpa preferências antigas: clear_session_memory()
```

---

## 🔄 Fluxo de uma Sessão

```
1. Iniciar Jarvis
   ↓
2. Carregar memórias permanentes (SQLite)
   ↓
3. Inicializar memória temporária vazia
   ↓
4. Obter contexto combinado (permanente + temporário)
   ↓
5. Incluir no prompt do LLM
   ↓
6. Usuário interage com Jarvis
   ├─ Informações podem ser salvas (LOW ou HIGH)
   ├─ Preferências registradas
   └─ Tópicos mudados conforme necessário
   ↓
7. Ao encerrar:
   └─ Memória temporária é LIMPA
   └─ Memória permanente persiste para próxima sessão
```

---

## ⚙️ Implementação Técnica

### **Em tools.py:**
```python
# Classe principal
class SessionMemory:
    def __init__(self, max_items: int = 20)
    def add_temporary_info(info, category)
    def add_conversation(speaker, message)
    def set_topic(topic)
    def add_preference(key, value)
    def get_context()
    def clear()

# Instância global
session_memory = SessionMemory()
```

### **Em agent.py:**
```python
# Contexto incluído nos prompts
current_instructions = f"""
{SESSION_INSTRUCTION}

# Memórias permanentes:
{memory_text}

# Contexto desta sessão:
{session_context}
"""
```

---

## 📌 Resumo Rápido

| Função | Duração | Quando Usar |
|--------|---------|-------------|
| `save_memory(..., "high")` | Permanente | Informação importante |
| `save_memory(..., "low")` | Temporária | Nota para agora |
| `remember_preference()` | Temporária | Preferência da sessão |
| `set_current_topic()` | Temporária | Muda assunto da conversa |
| `get_session_context()` | Leitura | Verificar contexto atual |
| `clear_session_memory()` | Reset | Começar do zero |

---

## 🔐 Privacidade

- Memória temporária: **NÃO é salva em arquivos** (RAM apenas)
- Memória permanente: Salva em `jarvis_memory.db` (banco local)
- Nada é enviado para nuvem sem consentimento

---

## ✅ Checklist de Funcionalidades

- [x] Armazenamento temporário em memória
- [x] Histórico de conversa
- [x] Registro de preferências
- [x] Tópico atual
- [x] Limpeza automática ao encerrar
- [x] Integração com prompts
- [x] Tools para usuário controlar memória
- [x] Dois níveis de persistência

🎉 **Sistema completo e pronto para usar!**
