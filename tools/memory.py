import asyncio
import logging
from typing import Optional
from tools._lk import function_tool, RunContext
from datetime import timedelta
from timezone_utils import get_now_brasilia
from tools.base import (
    DB_PATH,
    session_memory,
    get_now_brasilia_str,
    db_connect as _db_connect,
    add_memory,
    search_memory,
    recent_memories,
)


def get_all_memories():
    return recent_memories(50)


@function_tool()
async def take_note(
    context: RunContext,  # type: ignore
    note: str,
    permanent: bool = True,
) -> str:
    """
    Quickly save a note. Permanent notes go to the long-term memory; temporary ones stay in the session.
    """
    try:
        if permanent:
            await asyncio.to_thread(add_memory, note)
            return f"Noted permanently, sir: {note}"
        session_memory.add_temporary_info(note, "quick_note")
        return f"I have kept that for this session, sir: {note}"
    except Exception as e:
        logging.error(f"Error taking note: {e}")
        return f"I couldn't store that note, sir. Error: {str(e)}"


@function_tool()
async def save_memory(
    context: RunContext,  # type: ignore
    info: str,
    importance: str = "high") -> str:
    """
    Save a fact about the user or something they asked you to remember.
    importance='high' (default): saved permanently (survives restarts, searchable later).
    importance='low': kept only for the current session.
    """
    try:
        if importance.lower() != "low":
            await asyncio.to_thread(add_memory, info)
            logging.info(f"Memória PERMANENTE salva: {info}")
            return f"I will remember that permanently: {info}"
        session_memory.add_temporary_info(info, "user_note")
        return f"I've noted that for this session: {info}"
    except Exception as e:
        logging.error(f"Error saving memory: {e}")
        return "I had trouble saving that, sir."


@function_tool()
async def search_memories(
    context: RunContext,  # type: ignore
    query: str) -> str:
    """
    Search the user's permanent memories by meaning (semantic search). Use it before saying you don't remember something.
    """
    try:
        results = await asyncio.wait_for(asyncio.to_thread(search_memory, query, 6), timeout=3.5)
        if not results:
            return f"I found no memories related to '{query}', sir."
        return "Here's what I remember:\n" + "\n".join(f"- {r['content']}" for r in results)
    except asyncio.TimeoutError:
        return f"A busca nas memórias demorou mais que o esperado, senhor."
    except Exception as e:
        logging.error(f"search_memories error: {e}")
        return f"I had trouble searching my memories, sir. Error: {str(e)}"


@function_tool()
async def get_session_context(context: RunContext) -> str: # type: ignore
    """
    Get the current session context (temporary memories, preferences, recent conversation).
    """
    try:
        context_text = session_memory.get_context()
        return f"Here's what we've discussed so far:\n{context_text}"
    except Exception as e:
        logging.error(f"Error getting session context: {e}")
        return "I couldn't retrieve the session context, sir."

@function_tool()
async def remember_preference(
    context: RunContext, # type: ignore
    preference_name: str,
    preference_value: str) -> str:
    """
    Remember a user preference for this session only (temporary memory).
    """
    try:
        session_memory.add_preference(preference_name, preference_value)
        return f"I've noted that you prefer {preference_name}: {preference_value}. I'll remember this for our conversation."
    except Exception as e:
        logging.error(f"Error adding preference: {e}")
        return "I couldn't register that preference, sir."

@function_tool()
async def set_current_topic(
    context: RunContext, # type: ignore
    topic: str) -> str:
    """
    Set the current conversation topic to help Jarvis understand context.
    """
    try:
        session_memory.set_topic(topic)
        return f"Got it! We're now discussing: {topic}"
    except Exception as e:
        logging.error(f"Error setting topic: {e}")
        return "I couldn't set the topic, sir."

@function_tool()
async def clear_session_memory(context: RunContext) -> str: # type: ignore
    """
    Clear all temporary session memories.
    """
    try:
        session_memory.clear()
        return "I've cleared my session memories. Starting fresh, sir!"
    except Exception as e:
        logging.error(f"Error clearing session memory: {e}")
        return "I couldn't clear the session memory, sir."

@function_tool()
async def set_user_profile(
    context: RunContext, # type: ignore
    key: str,
    value: str) -> str:
    """
    Permanently save a user preference or profile fact (persists across restarts).
    """
    try:
        def _write():
            with _db_connect() as conn:
                old = conn.execute("SELECT value FROM user_profile WHERE key=?", (key,)).fetchone()
                conn.execute(
                    "INSERT OR REPLACE INTO user_profile (key, value, updated_at) VALUES (?, ?, ?)",
                    (key, value, get_now_brasilia_str("%Y-%m-%d %H:%M:%S"))
                )
            import action_log
            action_log.record("perfil", f"{key}: {value}",
                              undo={"kind": "profile", "key": key, "old": old[0] if old else None, "new": value})
        await asyncio.get_running_loop().run_in_executor(None, _write)
        logging.info(f"User profile updated: {key} = {value}")
        return f"Noted permanently, sir. {key} = {value}."
    except Exception as e:
        logging.error(f"Error setting user profile: {e}")
        return f"Failed to save profile data: {str(e)}"

@function_tool()
async def get_user_profile(
    context: RunContext, # type: ignore
    key: Optional[str] = None) -> str:
    """
    Retrieve one or all permanent user profile facts.
    """
    try:
        def _read():
            with _db_connect() as conn:
                if key:
                    row = conn.execute("SELECT value FROM user_profile WHERE key=?", (key,)).fetchone()
                    return [(key, row[0])] if row else []
                return conn.execute("SELECT key, value FROM user_profile ORDER BY key").fetchall()
        rows = await asyncio.get_running_loop().run_in_executor(None, _read)
        if key:
            return f"{key}: {rows[0][1]}" if rows else f"No profile entry found for '{key}', sir."
        if not rows:
            return "Your profile is empty, sir. Use set_user_profile to add entries."
        items = "\n".join(f"- {r[0]}: {r[1]}" for r in rows)
        return f"Your profile, sir:\n{items}"
    except Exception as e:
        logging.error(f"Error getting user profile: {e}")
        return f"Failed to retrieve profile: {str(e)}"

def get_all_user_profile() -> dict:
    """Retorna todos os dados do perfil como dicionário (síncrono, usar via executor)."""
    try:
        with _db_connect() as conn:
            rows = conn.execute("SELECT key, value FROM user_profile").fetchall()
        return {r[0]: r[1] for r in rows}
    except Exception:
        return {}

def create_reminder(description: str, minutes: int = 0, at_time: str = "") -> str:
    """Cria lembrete. `at_time` aceita 'HH:MM' (hoje/amanhã) ou 'AAAA-MM-DD HH:MM'. Retorna o horário gravado."""
    from datetime import datetime
    now = get_now_brasilia()
    at_time = (at_time or "").strip()
    if at_time:
        if len(at_time) <= 5:
            h, m = (int(x) for x in at_time.split(":"))
            target = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if target <= now:
                target += timedelta(days=1)
        else:
            target = now.tzinfo.localize(datetime.strptime(at_time[:16], "%Y-%m-%d %H:%M")) if hasattr(now.tzinfo, "localize") else datetime.strptime(at_time[:16], "%Y-%m-%d %H:%M")
    else:
        target = now + timedelta(minutes=max(1, int(minutes or 0)))
    remind_str = target.strftime("%Y-%m-%d %H:%M:%S")
    with _db_connect() as conn:
        reminder_id = conn.execute(
            "INSERT INTO reminders (description, remind_at, created_at) VALUES (?, ?, ?)",
            (description, remind_str, now.strftime("%Y-%m-%d %H:%M:%S")),
        ).lastrowid
    import action_log
    action_log.record("lembrete", f"{description} ({remind_str[:16]})", undo={"kind": "reminder", "id": reminder_id})
    logging.info(f"Reminder set: '{description}' at {remind_str}")
    return remind_str


@function_tool()
async def set_reminder(
    context: RunContext,  # type: ignore
    description: str = "Lembrete",
    minutes: int = 0,
    at_time: str = "") -> str:
    """
    Set a persistent reminder (delivered on Telegram and shown in the dashboard).
    Use `minutes` for relative time ("in 20 minutes") or `at_time` as 'HH:MM' or 'YYYY-MM-DD HH:MM' for a clock time.
    """
    try:
        when = await asyncio.to_thread(create_reminder, description, minutes, at_time)
        return f"Reminder set, sir: '{description}' at {when[11:16]} ({when[:10]})."
    except Exception as e:
        logging.error(f"Error setting reminder: {e}")
        return f"Failed to set reminder: {str(e)}"

@function_tool()
async def list_reminders(context: RunContext) -> str:  # type: ignore
    """
    List all pending (not yet triggered) reminders.
    """
    try:
        def _read():
            with _db_connect() as conn:
                return conn.execute(
                    "SELECT description, remind_at FROM reminders WHERE is_done=0 ORDER BY remind_at ASC LIMIT 20"
                ).fetchall()
        rows = await asyncio.get_running_loop().run_in_executor(None, _read)
        if not rows:
            return "You have no pending reminders, sir."
        items = "\n".join(f"- {r[0]} → {r[1]}" for r in rows)
        return f"Your pending reminders, sir:\n{items}"
    except Exception as e:
        logging.error(f"Error listing reminders: {e}")
        return f"Failed to retrieve reminders: {str(e)}"


@function_tool()
async def add_knowledge_relation(
    context: RunContext,  # type: ignore
    subject: str,
    relation: str,
    object: str
) -> str:
    """
    Add a structured logical relation (subject, relation, object) to the Knowledge Graph.
    Example: subject="Project X", relation="is located at", object="C:\\Projects"
    """
    try:
        def _write():
            with _db_connect() as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO knowledge_graph (subject, relation, object, timestamp) VALUES (?, ?, ?, ?)",
                    (subject.strip(), relation.strip(), object.strip(), get_now_brasilia_str("%Y-%m-%d %H:%M:%S"))
                )
        await asyncio.get_running_loop().run_in_executor(None, _write)
        logging.info(f"Knowledge Graph updated: {subject} -[{relation}]-> {object}")
        return f"Relation successfully added to knowledge graph, sir: '{subject}' {relation} '{object}'."
    except Exception as e:
        logging.error(f"Error adding knowledge relation: {e}")
        return f"I had trouble saving that relationship, sir. Error: {str(e)}"


@function_tool()
async def query_knowledge_graph(
    context: RunContext,  # type: ignore
    entity: str
) -> str:
    """
    Search the Knowledge Graph for any relations matching the entity in the subject or object.
    """
    try:
        def _read():
            with _db_connect() as conn:
                return conn.execute(
                    "SELECT subject, relation, object FROM knowledge_graph WHERE subject LIKE ? OR object LIKE ? ORDER BY timestamp DESC",
                    (f"%{entity}%", f"%{entity}%")
                ).fetchall()
        rows = await asyncio.get_running_loop().run_in_executor(None, _read)
        if not rows:
            return f"I found no relations matching '{entity}' in the knowledge graph, sir."
        
        items = "\n".join(f"- {r[0]} — [{r[1]}] → {r[2]}" for r in rows)
        return f"Here is what I found in the knowledge graph for '{entity}', sir:\n{items}"
    except Exception as e:
        logging.error(f"Error querying knowledge graph: {e}")
        return f"I had trouble querying the knowledge graph, sir. Error: {str(e)}"


@function_tool()
async def show_knowledge_graph(context: RunContext) -> str:  # type: ignore
    """
    Retrieve and display all entries in the Knowledge Graph.
    """
    try:
        def _read():
            with _db_connect() as conn:
                return conn.execute(
                    "SELECT subject, relation, object FROM knowledge_graph ORDER BY timestamp DESC LIMIT 100"
                ).fetchall()
        rows = await asyncio.get_running_loop().run_in_executor(None, _read)
        if not rows:
            return "The knowledge graph is currently empty, sir."
        
        items = "\n".join(f"- {r[0]} — [{r[1]}] → {r[2]}" for r in rows)
        return f"Here is the complete knowledge graph, sir:\n{items}"
    except Exception as e:
        logging.error(f"Error showing knowledge graph: {e}")
        return f"I couldn't retrieve the knowledge graph, sir. Error: {str(e)}"


@function_tool()
async def get_daily_productivity_digest(context: RunContext) -> str:  # type: ignore
    """
    Generate a detailed daily productivity report consolidating:
    - Count and description of completed reminders today.
    - Number of completed Pomodoros today (from local Pomodoro JSON).
    - Number and messages of Git commits today.
    """
    try:
        loop = asyncio.get_running_loop()
        now_br = get_now_brasilia()
        today_str = now_br.strftime("%Y-%m-%d")
        
        # 1. Reminders from SQLite
        today_midnight = now_br.replace(hour=0, minute=0, second=0, microsecond=0).strftime("%Y-%m-%d %H:%M:%S")
        def _get_reminders():
            with _db_connect() as conn:
                return conn.execute(
                    "SELECT description, remind_at FROM reminders WHERE is_done=1 AND remind_at >= ?",
                    (today_midnight,)
                ).fetchall()
        reminders_rows = await loop.run_in_executor(None, _get_reminders)
        completed_reminders_count = len(reminders_rows)
        completed_reminders_list = [f"{r[0]} (agendado para {r[1]})" for r in reminders_rows]
        
        # 2. Pomodoro Count from JSON
        pomodoro_count = 0
        import json
        import os
        pomodoro_path = os.getenv(
            "POMODORO_COUNTER_PATH",
            os.path.join(os.path.expanduser("~"), "Desktop", "Programação", "App_Pomodoro_Notion", "pomodoros_contador.json"),
        )
        if os.path.exists(pomodoro_path):
            try:
                with open(pomodoro_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if data.get("data") == today_str:
                        pomodoro_count = data.get("count", 0)
            except Exception as pe:
                logging.warning(f"Error reading pomodoros JSON: {pe}")
        
        # 3. Git Commits today
        import subprocess
        commit_count = 0
        commit_list = []
        try:
            project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            res = await loop.run_in_executor(
                None,
                lambda: subprocess.run(
                    ["git", "log", "--since=midnight", "--oneline"],
                    cwd=project_root,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True
                )
            )
            if res.returncode == 0:
                lines = [line.strip() for line in res.stdout.strip().split("\n") if line.strip()]
                commit_count = len(lines)
                commit_list = lines
        except Exception as ge:
            logging.warning(f"Error executing git log: {ge}")
            
        # Formulate Report
        report = []
        report.append(f"### Relatório de Produtividade Diária — {now_br.strftime('%d/%m/%Y')}")
        
        # Reminders Section
        if completed_reminders_count > 0:
            report.append(f"✅ **Lembretes Concluídos ({completed_reminders_count}):**")
            for cr in completed_reminders_list:
                report.append(f"  - {cr}")
        else:
            report.append("✅ **Lembretes Concluídos (0):** Nenhum lembrete concluído hoje.")
            
        # Pomodoro Section
        report.append(f"🍅 **Contador de Pomodoros:** {pomodoro_count} ciclo(s) realizado(s) hoje.")
        
        # Git Section
        if commit_count > 0:
            report.append(f"💻 **Commits no Repositório ({commit_count}):**")
            for c in commit_list:
                report.append(f"  - {c}")
        else:
            report.append("💻 **Commits no Repositório (0):** Nenhum commit realizado hoje.")
            
        return "\n".join(report)
    except Exception as e:
        logging.error(f"Error compiling daily digest: {e}")
        return f"I had trouble compiling your daily productivity digest, sir. Error: {str(e)}"

def backup_database(max_backups: int = 7) -> str:
    """Faz um backup seguro do banco de dados SQLite jarvis_memory.db com rotação."""
    import os
    import shutil
    from pathlib import Path
    try:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        backup_dir = Path(base_dir) / "backups"
        backup_dir.mkdir(exist_ok=True)

        now_str = get_now_brasilia_str().replace("/", "-").replace(" ", "_").replace(":", "-")
        backup_file = backup_dir / f"jarvis_memory_{now_str}.db"

        # Tenta VACUUM INTO seguro ou fallback para copy2
        try:
            with _db_connect() as conn:
                conn.execute(f"VACUUM INTO '{backup_file.as_posix()}'")
        except Exception:
            db_source = Path(base_dir) / "jarvis_memory.db"
            if db_source.exists():
                shutil.copy2(db_source, backup_file)

        # Rotação de backups: Manter apenas os últimos max_backups
        backups = sorted(backup_dir.glob("jarvis_memory_*.db"), key=os.path.getmtime, reverse=True)
        for old_backup in backups[max_backups:]:
            try:
                old_backup.unlink()
            except Exception as ex:
                logging.warning(f"Falha ao remover backup antigo {old_backup}: {ex}")

        return f"Backup realizado com sucesso: {backup_file.name}"
    except Exception as e:
        logging.error(f"Erro ao realizar backup do banco: {e}")
        return f"Erro ao realizar backup: {e}"


