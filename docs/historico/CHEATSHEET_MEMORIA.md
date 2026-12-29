# 🚀 Cheat Sheet - Sistema de Memória Jarvis

## Comandos Rápidos

### Salvar Informação
```
# Permanente (lembrará sempre)
"Jarvis, guarda que [informação importante]"
→ Usa: save_memory(info, importance="high")

# Temporária (apenas esta sessão)
"Jarvis, anota que [informação menos importante]"
→ Usa: save_memory(info, importance="low")
```

### Registrar Preferência
```
"Jarvis, minha cor favorita é azul"
→ Usa: remember_preference("cor_favorita", "azul")

"Prefiro café com pouco açúcar"
→ Usa: remember_preference("cafe", "pouco açúcar")
```

### Mudar Assunto
```
"Vamos falar sobre fotografia"
→ Usa: set_current_topic("fotografia")

"Voltamos para o projeto Python?"
→ Usa: set_current_topic("desenvolvimento Python")
```

### Verificar Contexto
```
"Qual é o contexto da nossa conversa?"
"O que você sabe sobre mim até agora?"
→ Usa: get_session_context()
```

### Limpar Tudo
```
"Jarvis, limpa tudo e começamos do zero"
"Apaga tudo que você lembrou"
→ Usa: clear_session_memory()
```

---

## 📊 Comparação Permanente vs Temporária

| Aspecto | Permanente | Temporária |
|---------|-----------|-----------|
| **Duração** | Para sempre | Apenas esta sessão |
| **Armazenamento** | Banco de dados (SQLite) | RAM (memória) |
| **Tamanho** | Ilimitado | Máx 20 itens + 50 mensagens |
| **Exemplo** | Email, profissão | Preferência de volume hoje |
| **Quando usar** | Dados importantes | Contexto da conversa |
| **Limpeza** | Manual ou nunca | Automática ao fechar |

---

## 🎯 Atalhos Comuns

### **Antes de perguntar algo específico:**
```
"Vamos falar sobre [TÓPICO]"
→ Jarvis saberá contextualizar
```

### **Quando Jarvis "esquecer":**
```
"Qual é o contexto atual?"
→ Jarvis mostra tudo que sabe desta sessão
```

### **Quando perder o contexto:**
```
"Começa do zero"
→ Limpa memória temporária, mantém permanente
```

### **Informação que não vai lembrar:**
```
"Vou guardar isso permanentemente"
→ Jarvis sabe que é importante
```

---

## 🔄 Fluxo por Sessão

### **1ª Sessão - 09:00**
```
Inicia Jarvis
  ↓
Carrega dados permanentes
  ↓
Você fala preferências
  ↓
Jarvis registra em memória temporária
  ↓
Você fecha Jarvis
  ↓
Memória temporária = ZERADA
Memória permanente = SALVA
```

### **2ª Sessão - 14:00 (Mesma dia)**
```
Inicia Jarvis
  ↓
Memória temporária vazia (novo contexto)
  ↓
Memória permanente carregada
  ↓
Você continua... (sem contexto da 1ª sessão)
```

### **3ª Sessão - Dia Seguinte**
```
Inicia Jarvis
  ↓
Dados permanentes carregam = ✓
Contexto anterior desaparece = ✓
Começa do zero (temporária)
```

---

## ✅ Checklist de Uso

- [ ] Salvou informações importantes com HIGH?
- [ ] Registrou preferências da sessão?
- [ ] Definiu o tópico da conversa?
- [ ] Verificou o contexto quando precisou?
- [ ] Limpou quando quis começar novo?

---

## 🐛 Troubleshooting

**P: Jarvis está esquecendo coisas que falei?**
A: Provavelmente é memória temporária e a sessão encerrou. Use `save_memory(..., "high")` para dados importantes.

**P: Como faço Jarvis lembrar de algo?**
A: Use `save_memory("informação", importance="high")`

**P: Quando devo limpar?**
A: Use `clear_session_memory()` quando quiser começar nova conversa com novo contexto.

**P: Dados permanentes são públicos?**
A: Não! Tudo fica em `jarvis_memory.db` local no seu PC.

---

## 📱 Exemplos Rápidos

```
❌ ERRADO:
"Lembr a que gosto de rock"
(Apenas temporário, vai perder)

✅ CERTO:
"Jarvis, guarda que meu gênero favorito é rock"
(Salva como permanente)

---

❌ ERRADO:
"Qual é meu email?"
(Sem contexto de permanente)

✅ CERTO:
"Qual é o meu email?"
(Jarvis recupera de permanente)

---

❌ ERRADO:
"Tenho certeza que falei sobre X"
(Sem verificar contexto)

✅ CERTO:
"Qual é o contexto da nossa conversa?"
(Verifica tudo que sabe)
```

---

## 🎓 Dica Pro

Use **dois níveis estrategicamente**:

```
PERMANENTE (HIGH):
- Dados pessoais (email, telefone)
- Profissão e habilidades
- Localizações importantes
- Dados médicos ou sensíveis

TEMPORÁRIA (LOW):
- Preferências do dia
- Contexto desta conversa
- Humores e estados emocionais
- Assuntos específicos da sessão
```

---

## 📞 Teste Rápido

1. Inicia Jarvis
2. Fala: "Guarda meu email: teste@example.com" (HIGH)
3. Fala: "Meu gênero favorito é rock" (LOW)
4. Fecha Jarvis
5. Abre Jarvis novamente
6. Pergunta: "Qual é meu email?" → ✅ Lembra (permanente)
7. Pergunta: "Qual é meu gênero favorito?" → ❌ Não lembra (temporária foi limpa)

🎉 Se funcionar assim, o sistema está perfeito!
