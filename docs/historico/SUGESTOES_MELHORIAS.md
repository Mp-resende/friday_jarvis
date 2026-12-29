# 💡 Sugestões de Melhorias e Otimizações - Friday Jarvis

**Data**: 30/06/2026  
**Status Atual**: ✅ Operacional (74 ferramentas, todos sistemas funcionando)

---

## 🎯 Melhorias Recomendadas

### 1. 🔐 Configuração de Email (Opcional)

**Status Atual**: Gmail não configurado  
**Impacto**: Funções `send_email` e `read_email` não funcionam

**Ação Recomendada**:
```env
# Adicionar ao .env
GMAIL_USER=seu_email@gmail.com
GMAIL_APP_PASSWORD=senha_de_app_gmail
```

**Como obter senha de app**:
1. Acesse Google Account → Security
2. Ative 2-Step Verification
3. Crie App Password
4. Use a senha gerada de 16 caracteres

---

### 2. 🗄️ Limpeza de Arquivos Temporários

**Arquivos de teste criados**:
- `_test_health.py`
- `_test_functionality.py`
- `_test_livekit.py`

**Ação Recomendada**:
```powershell
# Manter os testes para uso futuro OU
# Mover para pasta scratch/
Move-Item _test*.py scratch/
```

---

### 3. 📊 Monitoramento de Performance

**Módulo Existente**: `performance_tracker.py`  
**Status**: Implementado mas não monitorado

**Sugestão**: Dashboard de métricas em tempo real

```python
# Adicionar ao dashboard_server.py endpoint
@app.get("/api/performance")
async def get_performance():
    from performance_tracker import get_performance_report
    return get_performance_report()
```

**Benefício**: Visualizar latência de ferramentas, uso de CPU/RAM, cache hit rate

---

### 4. 🔄 Backup Automático do Banco de Dados

**Risco**: `jarvis_memory.db` pode corromper sem backup

**Sugestão**: Implementar backup periódico

```python
# Adicionar ao scheduler.py
import shutil
from pathlib import Path
from timezone_utils import get_now_brasilia_str

def backup_database():
    """Faz backup diário do banco de dados"""
    backup_dir = Path("backups")
    backup_dir.mkdir(exist_ok=True)
    
    timestamp = get_now_brasilia_str().replace(" ", "_").replace(":", "-")
    backup_file = backup_dir / f"jarvis_memory_{timestamp}.db"
    
    shutil.copy2("jarvis_memory.db", backup_file)
    
    # Manter apenas últimos 7 backups
    backups = sorted(backup_dir.glob("*.db"), reverse=True)
    for old_backup in backups[7:]:
        old_backup.unlink()
```

**Agendar**: Uma vez por dia (ex: 3h da manhã)

---

### 5. 🧹 Limpeza Automática de Cache

**Módulo Existente**: `cache_utils.py`  
**Problema**: Cache pode crescer indefinidamente

**Sugestão**: TTL (Time To Live) e limpeza periódica

```python
# Adicionar ao cache_utils.py
def clean_expired_cache(max_age_hours=24):
    """Remove entradas de cache mais antigas que max_age_hours"""
    import time
    
    now = time.time()
    max_age_seconds = max_age_hours * 3600
    
    # Implementar com base na estrutura atual do cache
    # Se usando arquivo: verificar timestamps
    # Se usando dicionário em memória: adicionar campo timestamp
```

---

### 6. 📝 Logging Estruturado

**Status Atual**: Logs misturados sem níveis consistentes  
**Problema**: Difícil debug em produção

**Sugestão**: Implementar logging JSON estruturado

```python
# Criar logger_config.py melhorado
import logging
import json
from timezone_utils import get_now_brasilia_iso

class JSONFormatter(logging.Formatter):
    def format(self, record):
        log_obj = {
            "timestamp": get_now_brasilia_iso(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno
        }
        
        if record.exc_info:
            log_obj["exception"] = self.formatException(record.exc_info)
        
        return json.dumps(log_obj, ensure_ascii=False)
```

**Benefício**: Logs parseáveis, fácil integração com ELK/Grafana

---

### 7. 🎤 Melhoria no Wake Word

**Arquivo Atual**: `wake_word.py`  
**Modelo**: Porcupine ou similar

**Sugestões**:
- Adicionar confirmação sonora quando detectar wake word
- Implementar "sleep mode" após X minutos de inatividade
- Reduzir sensibilidade em ambientes barulhentos

```python
# Adicionar ao wake_word.py
def play_confirmation_sound():
    """Toca beep quando detecta wake word"""
    import winsound
    winsound.Beep(800, 200)  # 800Hz por 200ms
```

---

### 8. 🔔 Sistema de Notificações Aprimorado

**Status Atual**: Telegram como única notificação ativa

**Sugestão**: Adicionar múltiplos canais

```python
# Criar tools/notifications.py
class NotificationManager:
    def send(self, message, priority="normal", channels=None):
        """
        Envia notificação via múltiplos canais
        
        Args:
            message: Texto da notificação
            priority: low, normal, high, critical
            channels: Lista de canais (telegram, desktop, email)
        """
        channels = channels or self._get_default_channels(priority)
        
        for channel in channels:
            if channel == "telegram":
                self._send_telegram(message)
            elif channel == "desktop":
                self._send_desktop_notification(message)
            elif channel == "email":
                self._send_email_notification(message)
```

**Prioridades**:
- **low**: Nada
- **normal**: Telegram
- **high**: Telegram + Desktop
- **critical**: Telegram + Desktop + Email

---

### 9. 🌐 Dashboard: Live Updates via WebSockets

**Status Atual**: Dashboard estático, precisa refresh manual

**Sugestão**: Implementar WebSockets para updates em tempo real

```python
# Adicionar ao dashboard_server.py
from fastapi import WebSocket

connected_clients = []

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    connected_clients.append(websocket)
    
    try:
        while True:
            # Enviar updates periódicos
            data = {
                "memories": len(get_all_memories()),
                "reminders": count_pending_reminders(),
                "health": get_health_status(),
            }
            await websocket.send_json(data)
            await asyncio.sleep(5)  # Update a cada 5s
    finally:
        connected_clients.remove(websocket)
```

**Frontend** (dashboard/app.js):
```javascript
const ws = new WebSocket('ws://localhost:8000/ws');
ws.onmessage = (event) => {
    const data = JSON.parse(event.data);
    updateDashboard(data);
};
```

---

### 10. 🧠 Análise de Sentimento nas Conversas

**Módulo**: Novo - `tools/sentiment.py`

**Objetivo**: Detectar humor/emoção do usuário para ajustar tom de resposta

```python
async def analyze_sentiment(text):
    """
    Analisa sentimento usando Google Natural Language API
    
    Returns:
        {
            "score": -1.0 a 1.0,  # Negativo a positivo
            "magnitude": 0.0 a inf,  # Intensidade emocional
            "label": "positive|neutral|negative"
        }
    """
    from google.cloud import language_v1
    
    client = language_v1.LanguageServiceClient()
    document = language_v1.Document(
        content=text,
        type_=language_v1.Document.Type.PLAIN_TEXT,
    )
    
    sentiment = client.analyze_sentiment(document=document).document_sentiment
    
    return {
        "score": sentiment.score,
        "magnitude": sentiment.magnitude,
        "label": _get_sentiment_label(sentiment.score)
    }

def _get_sentiment_label(score):
    if score > 0.25:
        return "positive"
    elif score < -0.25:
        return "negative"
    else:
        return "neutral"
```

**Uso**:
- Se sentimento negativo → tom mais empático
- Se sentimento positivo → tom mais animado
- Se magnitude alta → usuário está emocionalmente envolvido

---

### 11. 📈 Analytics Dashboard

**Criar**: `dashboard/analytics.html`

**Métricas a mostrar**:
- Ferramentas mais usadas (top 10)
- Horários de maior atividade
- Taxa de sucesso/erro por ferramenta
- Tempo médio de resposta
- Memórias criadas ao longo do tempo
- Distribuição de tipos de comando

**Gráficos**: Chart.js ou ApexCharts

```html
<div id="tool-usage-chart"></div>
<script>
  const ctx = document.getElementById('tool-usage-chart');
  new Chart(ctx, {
    type: 'bar',
    data: {
      labels: toolNames,
      datasets: [{
        label: 'Uso de Ferramentas',
        data: usageCounts,
        backgroundColor: 'rgba(59, 130, 246, 0.5)'
      }]
    }
  });
</script>
```

---

### 12. 🔒 Rate Limiting para APIs Externas

**Problema**: Chamadas excessivas podem exceder limites da API

**Sugestão**: Implementar rate limiter decorador

```python
# Adicionar ao cache_utils.py ou novo rate_limiter.py
from functools import wraps
import time
from collections import deque

class RateLimiter:
    def __init__(self, max_calls, period):
        self.max_calls = max_calls
        self.period = period
        self.calls = deque()
    
    def __call__(self, func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            now = time.time()
            
            # Remove chamadas antigas
            while self.calls and self.calls[0] < now - self.period:
                self.calls.popleft()
            
            # Verifica limite
            if len(self.calls) >= self.max_calls:
                sleep_time = self.period - (now - self.calls[0])
                await asyncio.sleep(sleep_time)
            
            # Registra chamada
            self.calls.append(time.time())
            
            return await func(*args, **kwargs)
        return wrapper

# Uso
@RateLimiter(max_calls=60, period=60)  # 60 chamadas por minuto
async def search_web(query):
    ...
```

---

### 13. 🎨 Interface: Modo Escuro/Claro

**Status Atual**: Apenas tema escuro

**Sugestão**: Toggle dark/light mode

```javascript
// dashboard/app.js
function toggleTheme() {
    const html = document.documentElement;
    const currentTheme = html.classList.contains('dark') ? 'dark' : 'light';
    const newTheme = currentTheme === 'dark' ? 'light' : 'dark';
    
    html.classList.remove(currentTheme);
    html.classList.add(newTheme);
    
    localStorage.setItem('theme', newTheme);
}

// Carregar tema salvo
const savedTheme = localStorage.getItem('theme') || 'dark';
document.documentElement.classList.add(savedTheme);
```

**CSS** (dashboard/style.css):
```css
:root.light {
    --bg-primary: #ffffff;
    --text-primary: #1f2937;
    --accent: #2563eb;
}

:root.dark {
    --bg-primary: #0f172a;
    --text-primary: #f1f5f9;
    --accent: #60a5fa;
}
```

---

### 14. 🤖 Auto-aprendizado de Preferências

**Módulo**: Expandir `tools/memory.py`

**Objetivo**: Aprender padrões do usuário automaticamente

```python
async def learn_pattern(action, context):
    """
    Aprende padrões de comportamento do usuário
    
    Exemplo:
    - Se usuário sempre pede weather às 7h → sugerir proativamente
    - Se sempre toca playlist X na sexta → oferecer automaticamente
    """
    from datetime import datetime
    from tools.base import _db_connect
    
    conn = _db_connect()
    conn.execute("""
        INSERT INTO user_patterns (action, context, timestamp)
        VALUES (?, ?, ?)
    """, (action, context, datetime.now().isoformat()))
    conn.commit()
    conn.close()

async def suggest_proactive_action():
    """Sugere ações com base em padrões aprendidos"""
    # Análise de padrões por horário/dia da semana
    # Retorna sugestão se confiança > 80%
```

---

### 15. 🔍 Comando de Debug Rápido

**Ferramenta**: `debug_status()`

**Objetivo**: Comando rápido para o usuário verificar status

```python
async def debug_status():
    """
    Retorna status resumido do sistema
    
    Returns:
        Relatório formatado com status de todos componentes
    """
    from tools.infrastructure import get_health_status
    from tools.memory import get_all_memories
    import psutil
    
    return {
        "system": {
            "cpu": psutil.cpu_percent(),
            "ram": psutil.virtual_memory().percent,
            "disk": psutil.disk_usage('/').percent
        },
        "database": {
            "memories": len(get_all_memories()),
            "db_size_mb": os.path.getsize("jarvis_memory.db") / 1024 / 1024
        },
        "health": get_health_status(),
        "uptime": time.time() - START_TIME
    }
```

**Uso**: Usuário fala "Jarvis, status do sistema"

---

## 🏆 Prioridades Recomendadas

### Alta Prioridade
1. ✅ **Backup Automático de DB** - Protege dados críticos
2. ✅ **Rate Limiting** - Evita exceder limites de API
3. ✅ **Logging Estruturado** - Essencial para debug

### Média Prioridade
4. ⚠️ **Dashboard Live Updates** - Melhora UX significativamente
5. ⚠️ **Limpeza Automática de Cache** - Evita crescimento descontrolado
6. ⚠️ **Monitoramento de Performance** - Identifica gargalos

### Baixa Prioridade
7. 💡 **Modo Escuro/Claro** - Nice to have
8. 💡 **Analytics Dashboard** - Interessante mas não essencial
9. 💡 **Auto-aprendizado** - Complexo, benefício a longo prazo

---

## 📋 Checklist de Implementação

```markdown
### Essencial
- [ ] Configurar Gmail (se necessário)
- [ ] Implementar backup automático de DB
- [ ] Adicionar rate limiting em APIs externas
- [ ] Implementar logging estruturado

### Recomendado
- [ ] Dashboard com WebSockets
- [ ] Limpeza periódica de cache
- [ ] Endpoint de performance no dashboard
- [ ] Comando debug_status()

### Futuro
- [ ] Análise de sentimento
- [ ] Auto-aprendizado de padrões
- [ ] Analytics dashboard
- [ ] Sistema multi-canal de notificações
```

---

## 🎓 Notas Técnicas

### Estimativa de Esforço

| Melhoria | Complexidade | Tempo Estimado |
|----------|--------------|----------------|
| Backup DB | Baixa | 1-2 horas |
| Rate Limiting | Média | 2-3 horas |
| Logging JSON | Baixa | 1-2 horas |
| WebSockets Dashboard | Alta | 4-6 horas |
| Analytics Dashboard | Alta | 6-8 horas |
| Análise Sentimento | Média | 3-4 horas |
| Auto-aprendizado | Alta | 8-12 horas |

### Dependências Adicionais

```txt
# Para rate limiting avançado
ratelimit==2.2.1

# Para logging estruturado
python-json-logger==2.0.7

# Para analytics
pandas==2.1.0
plotly==5.17.0

# Para sentimento (se usar Google)
google-cloud-language==2.11.0
```

---

**Criado**: 30/06/2026  
**Próxima Revisão**: Após implementação de melhorias prioritárias
