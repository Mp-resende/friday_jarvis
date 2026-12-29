import os
import json
import math
import asyncio
import functools
import array
import sqlite3
import logging
import threading
from collections import deque
from typing import Optional

import requests
from tools._lk import function_tool, RunContext
from timezone_utils import get_now_brasilia, get_now_brasilia_str

# Módulos de infraestrutura internos do Jarvis (opcionais)
try:
    from cache_utils import cache_response, get_cache_stats, invalidate_cache
    from performance_tracker import track_performance, get_performance_report
    from analytics import log_usage, get_usage_report
    from health_check import run_health_check, get_health_status
    from validator import sanitize_path, validate_sql_input, mask_sensitive_data, InputValidator
    _INFRA_MODULES_AVAILABLE = True
except ImportError as e:
    _INFRA_MODULES_AVAILABLE = False
    logging.warning(f"Módulos de infraestrutura não disponíveis: {e}")

    def cache_response(*args, **kwargs):
        return lambda fn: fn

    def get_cache_stats():
        return {"total_entries": 0, "max_size": 0, "hit_rate": "0%", "hits": 0, "misses": 0, "evictions": 0, "memory_usage_mb": 0.0}

    def invalidate_cache(*args, **kwargs):
        return None

    def track_performance(*args, **kwargs):
        return lambda fn: fn

    def get_performance_report(hours: int = 24):
        return {"slowest_tools": [], "gemini_api_stats": {}, "recommendation": []}

    def log_usage(*args, **kwargs):
        return None

    def get_usage_report(days: int = 7):
        return {"most_used_tools": [], "peak_hours": [], "user_preferences": {}, "insights": []}

    async def run_health_check(*args, **kwargs):
        return {"overall_status": "unknown", "services": {}, "alerts": ["Módulos de infraestrutura indisponíveis."]}

    def get_health_status():
        return {"overall_status": "unknown", "services": {}, "alerts": []}

    def sanitize_path(filepath: str):
        return None

    def validate_sql_input(text: str) -> bool:
        return True

    def mask_sensitive_data(data: str) -> str:
        return data

    class InputValidator:
        def __init__(self, text: str, max_length: int = 5000):
            self.text = text
            self.is_valid = True
            self.error = None
        def __enter__(self): return self
        def __exit__(self, *args): pass

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANALISE_QUANT_PATH = os.getenv(
    "ANALISE_QUANT_PATH",
    os.path.join(os.path.expanduser("~"), "Desktop", "Programação", "Analise-Quant"),
)
DB_PATH = os.getenv("JARVIS_DB_PATH") or os.path.join(PROJECT_ROOT, "jarvis_memory.db")  # variável usada pelos testes
MEM0_USER_ID = "jarvis_user"  # mantido por compatibilidade
EMBED_MODEL = "gemini-embedding-001"
EMBED_DIMS = 768


def off_loop(fn):
    """Roda uma ferramenta async de corpo síncrono (subprocess, pyautogui, psutil, I/O) numa thread
    própria, para não congelar o áudio da voz. Preserva assinatura/docstring para o function_tool."""
    @functools.wraps(fn)
    async def wrapper(*args, **kwargs):
        return await asyncio.to_thread(lambda: asyncio.run(fn(*args, **kwargs)))
    return wrapper


# ───────────────────────── Memória de sessão (temporária) ─────────────────────────
class SessionMemory:
    """Memória temporária da sessão ativa (limpa ao reiniciar)."""

    def __init__(self, max_items: int = 20):
        self.short_term = deque(maxlen=max_items)
        self.conversation_history = deque(maxlen=50)
        self.current_topic = None
        self.user_preferences = {}

    def add_temporary_info(self, info: str, category: str = "general"):
        self.short_term.append({"timestamp": get_now_brasilia().isoformat(), "category": category, "content": info})
        logging.info(f"[SESSÃO] {category}: {info}")

    def add_conversation(self, speaker: str, message: str):
        self.conversation_history.append({"speaker": speaker, "message": message, "timestamp": get_now_brasilia().isoformat()})

    def set_topic(self, topic: str):
        self.current_topic = topic
        self.add_temporary_info(f"Tópico mudou para: {topic}", "topic_change")

    def add_preference(self, key: str, value: str):
        self.user_preferences[key] = value
        self.add_temporary_info(f"Preferência registrada: {key} = {value}", "preference")

    def get_context(self) -> str:
        context = []
        if self.current_topic:
            context.append(f"Tópico atual: {self.current_topic}")
        if self.user_preferences:
            context.append("Preferências desta sessão: " + ", ".join(f"{k}={v}" for k, v in self.user_preferences.items()))
        if self.short_term:
            context.append("Notas da sessão:")
            context.extend(f"  - {i['content']}" for i in list(self.short_term)[-10:])
        if self.conversation_history:
            context.append("Contexto recente:")
            context.extend(f"  {m['speaker']}: {m['message']}" for m in list(self.conversation_history)[-5:])
        return "\n".join(context) if context else "Nenhum contexto temporário."

    def clear(self):
        self.short_term.clear()
        self.conversation_history.clear()
        self.current_topic = None
        self.user_preferences.clear()
        logging.info("Memória de sessão limpa.")


session_memory = SessionMemory()


def resolve_path(filename):
    """Resolve o arquivo na pasta local ou na Analise-Quant, sem sair dessas pastas."""
    roots = [PROJECT_ROOT]
    if ANALISE_QUANT_PATH:
        roots.append(ANALISE_QUANT_PATH)
    for root in roots:
        root_real = os.path.realpath(root)
        candidate = os.path.realpath(os.path.join(root_real, filename))
        try:
            inside = os.path.commonpath([candidate, root_real]) == root_real
        except ValueError:  # drives diferentes no Windows
            inside = False
        if inside and os.path.exists(candidate):
            return candidate
    return None


# ───────────────────────── Banco SQLite ─────────────────────────
def db_connect() -> sqlite3.Connection:
    """Conexão SQLite com timeout e WAL (vários processos acessam o mesmo banco)."""
    conn = sqlite3.connect(DB_PATH, timeout=10, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def now_db() -> str:
    """Timestamp padrão do banco (horário de Brasília, ordenável)."""
    return get_now_brasilia_str("%Y-%m-%d %H:%M:%S")


def init_db():
    with db_connect() as conn:
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                description TEXT NOT NULL,
                remind_at DATETIME NOT NULL,
                is_done INTEGER DEFAULT 0,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS user_profile (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS knowledge_graph (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject TEXT NOT NULL,
                relation TEXT NOT NULL,
                object TEXT NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(subject, relation, object) ON CONFLICT REPLACE
            );
            CREATE TABLE IF NOT EXISTS activity_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                count INTEGER DEFAULT 1,
                UNIQUE(date)
            );
            CREATE TABLE IF NOT EXISTS memory_vectors (
                memory_id INTEGER PRIMARY KEY,
                model TEXT NOT NULL,
                vec BLOB NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_reminders_due ON reminders(is_done, remind_at);
        ''')
        # Bancos anteriores à memória automática não têm a coluna de origem
        if "source" not in {r[1] for r in conn.execute("PRAGMA table_info(memories)")}:
            try:
                conn.execute("ALTER TABLE memories ADD COLUMN source TEXT NOT NULL DEFAULT 'user'")
            except sqlite3.OperationalError as e:  # outro processo do Jarvis acabou de criar
                if "duplicate column" not in str(e):
                    raise
        # Normaliza timestamps antigos gravados como dd/mm/aaaa (quebravam a ordenação)
        conn.execute("""
            UPDATE memories SET timestamp =
                substr(timestamp, 7, 4) || '-' || substr(timestamp, 4, 2) || '-' || substr(timestamp, 1, 2) || substr(timestamp, 11)
            WHERE timestamp LIKE '__/__/____%'
        """)
        conn.execute("""
            UPDATE user_profile SET updated_at =
                substr(updated_at, 7, 4) || '-' || substr(updated_at, 4, 2) || '-' || substr(updated_at, 1, 2) || substr(updated_at, 11)
            WHERE updated_at LIKE '__/__/____%'
        """)
        conn.execute("""
            UPDATE reminders SET created_at =
                substr(created_at, 7, 4) || '-' || substr(created_at, 4, 2) || '-' || substr(created_at, 1, 2) || substr(created_at, 11)
            WHERE created_at LIKE '__/__/____%'
        """)


init_db()


def log_activity():
    """Conta uma interação no mapa de atividade do dia."""
    try:
        with db_connect() as conn:
            conn.execute(
                "INSERT INTO activity_log (date, count) VALUES (?, 1) ON CONFLICT(date) DO UPDATE SET count = count + 1",
                (get_now_brasilia_str("%Y-%m-%d"),),
            )
    except Exception as e:
        logging.debug(f"activity log: {e}")


def log_tool(name: str, ms: float = 0, success: bool = True):
    """Registra uma execução de ferramenta (abas de uso e desempenho)."""
    try:
        from performance_tracker import _perf_tracker
        log_usage(name, execution_time_ms=ms, success=success)
        _perf_tracker.record_tool_execution(name, ms, "success" if success else "error")
    except Exception as e:
        logging.debug(f"métrica de ferramenta: {e}")


# ───────────────────────── Clientes externos ─────────────────────────
_notion_client = None
_genai_client = None
_model_config = None
_current_llm_model = "gemini-2.5-flash"
_current_embedding_model = "models/" + EMBED_MODEL


def _get_notion():
    global _notion_client
    if _notion_client is not None:
        return _notion_client
    notion_key = os.getenv("NOTION_API_KEY")
    if not notion_key:
        return None
    from notion_client import Client
    _notion_client = Client(auth=notion_key)
    return _notion_client


def _on_key_rotated(new_key: str):
    global _genai_client
    _genai_client = None

try:
    from api_manager import (
        get_active_google_key,
        rotate_google_key,
        is_quota_error,
        register_key_rotated_callback,
    )
    register_key_rotated_callback(_on_key_rotated)
except ImportError:
    def get_active_google_key():
        return os.getenv("GOOGLE_API_KEY")
    def rotate_google_key(reason=""):
        return False
    def is_quota_error(exc):
        return False


def _get_genai_client():
    global _genai_client
    if _genai_client is None:
        from google import genai
        from google.genai import types as genai_types
        key = get_active_google_key() or os.getenv("GOOGLE_API_KEY")
        # Timeout evita threads presas para sempre se a rede/API travar
        _genai_client = genai.Client(api_key=key,
                                     http_options=genai_types.HttpOptions(timeout=60_000))
        import cost_tracker
        cost_tracker.meter(_genai_client)
    return _genai_client


def _get_mem0():
    """Compatibilidade: o mem0/Qdrant foi substituído pela memória semântica em SQLite."""
    return None


# ───────────────────────── Memória semântica (SQLite + embeddings Gemini) ─────────────────────────
_embed_lock = threading.Lock()


def _embed(text: str) -> Optional[list]:
    """Gera embedding normalizado (768 dims). Retorna None se a API falhar."""
    if not (get_active_google_key() or os.getenv("GOOGLE_API_KEY")):
        return None
    for attempt in range(2):
        try:
            from google.genai import types as genai_types
            resp = _get_genai_client().models.embed_content(
                model=EMBED_MODEL,
                contents=text[:2000],
                config=genai_types.EmbedContentConfig(output_dimensionality=EMBED_DIMS),
            )
            vec = list(resp.embeddings[0].values)
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            return [v / norm for v in vec]
        except Exception as e:
            if attempt == 0 and is_quota_error(e) and rotate_google_key("embed quota"):
                continue
            logging.warning(f"[MEMÓRIA] Embedding indisponível: {e}")
            return None


def _store_vector(conn, memory_id: int, vec: list):
    conn.execute(
        "INSERT OR REPLACE INTO memory_vectors (memory_id, model, vec) VALUES (?, ?, ?)",
        (memory_id, EMBED_MODEL, array.array("f", vec).tobytes()),
    )


def add_memory(content: str, source: str = "user") -> int:
    """Grava uma memória permanente (texto + vetor semântico quando disponível).
    source: 'user' (pedida pelo usuário) ou 'auto' (aprendida sozinha, memory_learner.py)."""
    content = content.strip()
    with db_connect() as conn:
        dup = conn.execute("SELECT id FROM memories WHERE lower(content) = lower(?)", (content,)).fetchone()
        if dup:
            return dup[0]
        cur = conn.execute("INSERT INTO memories (content, timestamp, source) VALUES (?, ?, ?)",
                           (content, now_db(), source))
        memory_id = cur.lastrowid
    import action_log
    action_log.record("memória aprendida" if source == "auto" else "memória", content,
                      undo={"kind": "memory", "id": memory_id})
    vec = _embed(content)
    if vec:
        with db_connect() as conn:
            _store_vector(conn, memory_id, vec)
    return memory_id


def delete_memory(memory_id: int):
    with db_connect() as conn:
        conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
        conn.execute("DELETE FROM memory_vectors WHERE memory_id = ?", (memory_id,))


def _backfill_vectors(limit: int = 40):
    """Gera vetores para memórias antigas que ainda não têm (em lotes pequenos)."""
    with db_connect() as conn:
        rows = conn.execute(
            "SELECT m.id, m.content FROM memories m LEFT JOIN memory_vectors v ON v.memory_id = m.id "
            "WHERE v.memory_id IS NULL OR v.model != ? ORDER BY m.id DESC LIMIT ?",
            (EMBED_MODEL, limit),
        ).fetchall()
    for mid, content in rows:
        vec = _embed(content)
        if not vec:
            return
        with db_connect() as conn:
            _store_vector(conn, mid, vec)


_index_thread = None


def start_background_indexing():
    """Indexa memórias antigas em segundo plano (antes isso acontecia dentro da busca e podia levar 10s+)."""
    global _index_thread
    if _index_thread and _index_thread.is_alive():
        return

    def _run():
        if not _embed_lock.acquire(blocking=False):
            return
        try:
            for _ in range(25):  # até ~1000 memórias por rodada
                with db_connect() as conn:
                    missing = conn.execute(
                        "SELECT COUNT(*) FROM memories m LEFT JOIN memory_vectors v ON v.memory_id = m.id "
                        "WHERE v.memory_id IS NULL OR v.model != ?", (EMBED_MODEL,)).fetchone()[0]
                if not missing:
                    break
                before = missing
                _backfill_vectors(40)
                with db_connect() as conn:
                    after = conn.execute(
                        "SELECT COUNT(*) FROM memories m LEFT JOIN memory_vectors v ON v.memory_id = m.id "
                        "WHERE v.memory_id IS NULL OR v.model != ?", (EMBED_MODEL,)).fetchone()[0]
                if after >= before:  # API indisponível: tenta de novo numa próxima oportunidade
                    break
        finally:
            _embed_lock.release()

    _index_thread = threading.Thread(target=_run, daemon=True, name="memory-indexer")
    _index_thread.start()


def search_memory(query: str, k: int = 5) -> list:
    """Busca semântica (cosseno). Cai para busca por palavra-chave se não houver embeddings."""
    query = (query or "").strip()
    if not query:
        return []
    start_background_indexing()
    qvec = _embed(query)
    results = []
    if qvec:
        with db_connect() as conn:
            rows = conn.execute(
                "SELECT m.id, m.content, m.timestamp, v.vec FROM memories m "
                "JOIN memory_vectors v ON v.memory_id = m.id WHERE v.model = ?",
                (EMBED_MODEL,),
            ).fetchall()
        for mid, content, ts, blob in rows:
            vec = array.array("f")
            vec.frombytes(blob)
            score = sum(a * b for a, b in zip(qvec, vec))
            results.append({"id": mid, "content": content, "timestamp": ts, "score": round(score, 3)})
        results.sort(key=lambda r: r["score"], reverse=True)
        results = [r for r in results if r["score"] >= 0.45][:k]
    if not results:
        words = [w for w in query.lower().split() if len(w) > 2] or [query.lower()]
        with db_connect() as conn:
            rows = conn.execute("SELECT id, content, timestamp FROM memories ORDER BY id DESC LIMIT 500").fetchall()
        for mid, content, ts in rows:
            hits = sum(1 for w in words if w in content.lower())
            if hits:
                results.append({"id": mid, "content": content, "timestamp": ts, "score": hits / len(words)})
        results.sort(key=lambda r: r["score"], reverse=True)
        results = results[:k]
    return results


def recent_memories(limit: int = 15, source: Optional[str] = None) -> list:
    with db_connect() as conn:
        rows = conn.execute("SELECT content FROM memories WHERE ? IS NULL OR source = ? ORDER BY id DESC LIMIT ?",
                            (source, source, limit)).fetchall()
    return [r[0] for r in rows]


def user_profile() -> dict:
    try:
        with db_connect() as conn:
            return {k: v for k, v in conn.execute("SELECT key, value FROM user_profile ORDER BY key").fetchall()}
    except Exception:
        return {}


# ───────────────────────── Telegram (envio robusto) ─────────────────────────
def tg_send(text: str, markdown: bool = True, chat_id: Optional[str] = None) -> tuple:
    """Envia mensagem ao Telegram. Se o Markdown for inválido, reenvia como texto puro.
    Divide mensagens longas (limite de 4096 caracteres). Retorna (ok, detalhe)."""
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = chat_id or os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        return False, "TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID não configurados no .env"
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    chunks = [text[i:i + 3900] for i in range(0, len(text), 3900)] or [""]
    for chunk in chunks:
        payload = {"chat_id": chat_id, "text": chunk, "disable_web_page_preview": True}
        if markdown:
            payload["parse_mode"] = "Markdown"
        try:
            r = requests.post(url, json=payload, timeout=10)
            if r.status_code == 400 and markdown:
                payload.pop("parse_mode", None)
                r = requests.post(url, json=payload, timeout=10)
            if r.status_code != 200:
                return False, f"Telegram API {r.status_code}: {r.text[:200]}"
        except requests.RequestException as e:
            return False, f"Falha de rede ao enviar ao Telegram: {e}"
    return True, "ok"


def tg_send_photo(path: str, caption: str = "") -> tuple:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        return False, "TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID não configurados no .env"
    try:
        with open(path, "rb") as photo:
            r = requests.post(
                f"https://api.telegram.org/bot{token}/sendPhoto",
                data={"chat_id": chat_id, "caption": caption[:1000]},
                files={"photo": photo},
                timeout=30,
            )
        return (r.status_code == 200), (r.text[:200] if r.status_code != 200 else "ok")
    except Exception as e:
        return False, str(e)


def take_screenshot_to_telegram(caption: str = "Aqui está a sua tela agora, senhor.") -> tuple:
    """Tira um print da tela e envia ao Telegram."""
    import tempfile
    import pyautogui
    path = os.path.join(tempfile.gettempdir(), "jarvis_screen.png")
    pyautogui.screenshot().save(path)
    try:
        return tg_send_photo(path, caption)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


# ───────────────────────── Configuração de modelos ─────────────────────────
def _load_model_config():
    global _model_config
    if _model_config is not None:
        return _model_config
    try:
        with open(os.path.join(PROJECT_ROOT, "model_config.json"), "r", encoding="utf-8") as f:
            _model_config = json.load(f)
        return _model_config
    except Exception as e:
        logging.warning(f"Failed to load model_config.json: {e}")
        return None


def chat_model_candidates(preferred: Optional[str] = None) -> list:
    """Modelo preferido (configurações) seguido dos fallbacks ativos Gemini do model_config.json."""
    names = [preferred] if preferred else []
    config = _load_model_config() or {}
    active = sorted(
        [
            m for m in config.get("llm_models", [])
            if m.get("active")
            and (m.get("provider", "gemini") or "gemini").lower() == "gemini"
            and not str(m.get("name", "")).startswith("groq/")
        ],
        key=lambda x: x.get("priority", 999),
    )
    names += [m["name"] for m in active]
    names += ["gemini-2.5-flash", "gemini-flash-latest"]
    seen, out = set(), []
    for n in names:
        if n and not str(n).startswith("groq/") and n not in seen:
            seen.add(n)
            out.append(n)
    return out


def generate_with_fallback(contents, config, preferred: Optional[str] = None, tag: str = "") -> tuple:
    """Uma geração simples no Gemini, tentando os modelos de reserva e a troca de chave. Retorna (texto, modelo)."""
    from google.genai import types as gt
    from api_manager import is_quota_error, rotate_google_key
    client, last_err = _get_genai_client(), None
    for model in chat_model_candidates(preferred):
        cfg = config
        if model.startswith("gemini-2.5-flash"):
            cfg = config.model_copy(update={"thinking_config": gt.ThinkingConfig(thinking_budget=0)})
        for attempt in range(2):
            try:
                resp = client.models.generate_content(model=model, contents=contents, config=cfg)
                return (resp.text or "").strip(), model
            except Exception as e:
                last_err = e
                logging.warning(f"[{tag or 'gemini'}] Modelo {model} (tentativa {attempt + 1}) falhou: {e}")
                if attempt == 0 and is_quota_error(e) and rotate_google_key(f"{tag} quota em {model}"):
                    client = _get_genai_client()
                    continue
                break
    raise RuntimeError(f"Todos os modelos Gemini falharam: {last_err}")


def _get_llm_model_with_fallback(preferred_model=None):
    global _current_llm_model
    try:
        import settings
        preferred_model = preferred_model or settings.get("chat.model")
    except Exception:
        pass
    _current_llm_model = chat_model_candidates(preferred_model)[0]
    return _current_llm_model


def _get_embedding_model_with_fallback(preferred_model=None):
    return _current_embedding_model


@function_tool()
async def get_current_models(context: RunContext) -> str:  # type: ignore
    """Informa quais modelos de IA o Jarvis está usando (voz, chat e embeddings)."""
    try:
        import settings
        cfg = settings.load()
        return (
            f"Voz: {cfg['voice']['model']} (voz {cfg['voice']['voice']}). "
            f"Chat: {cfg['chat']['model']}. Embeddings: {EMBED_MODEL}. "
            f"Fallbacks de chat: {', '.join(chat_model_candidates(cfg['chat']['model'])[1:])}."
        )
    except Exception as e:
        return f"I couldn't retrieve model information, sir. Error: {e}"
