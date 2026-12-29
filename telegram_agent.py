"""
J.A.R.V.I.S — Bot do Telegram.

- Conversa com o Jarvis por texto ou áudio (mesmo motor e ferramentas do chat do painel).
- Entrega lembretes, alertas de novos sinais de trading, relatório diário e alertas de saúde.
Tudo configurável na aba Config → Telegram da interface.
"""
import os
import json
import asyncio
import logging
from dotenv import load_dotenv

_here = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("JARVIS_LIGHT_TOOLS", "1")  # não carrega o livekit.agents (só o agente de voz precisa)
load_dotenv(os.path.join(_here, ".env"))

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import ApplicationBuilder, CallbackQueryHandler, ContextTypes, MessageHandler, CommandHandler, filters

from logger_config import setup_logging
import settings
from timezone_utils import get_now_brasilia
from tools.base import db_connect

setup_logging("telegram")
log = logging.getLogger("jarvis.telegram")

CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
DAILY_STATE = os.path.join(_here, "_daily_report_state.json")
_histories: dict = {}
MAX_AUDIO_SECONDS = 5 * 60
MAX_AUDIO_BYTES = 15 * 1024 * 1024  # o Gemini aceita até 20 MB por requisição


async def safe_send(bot, text: str, chat_id: str = None):
    """Envia em Markdown; se a formatação for inválida, reenvia como texto puro."""
    chat_id = chat_id or CHAT_ID
    for i in range(0, max(len(text), 1), 3900):
        chunk = text[i:i + 3900]
        try:
            await bot.send_message(chat_id=chat_id, text=chunk, parse_mode=ParseMode.MARKDOWN,
                                   disable_web_page_preview=True)
        except BadRequest:
            await bot.send_message(chat_id=chat_id, text=chunk, disable_web_page_preview=True)


def _authorized(update: Update) -> bool:
    return bool(update.effective_user) and str(update.effective_user.id) == str(CHAT_ID)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _authorized(update) or not update.message or not update.message.text:
        return
    await _answer(update, context, update.message.text.strip())


async def handle_audio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mensagem de voz: transcreve, mostra o que entendeu e responde como se fosse texto."""
    if not _authorized(update) or not update.message:
        return
    audio = update.message.voice or update.message.audio
    if not audio:
        return
    chat_id = update.effective_chat.id
    if (audio.duration or 0) > MAX_AUDIO_SECONDS or (audio.file_size or 0) > MAX_AUDIO_BYTES:
        return await safe_send(context.bot, f"Esse áudio é longo demais, senhor. Envie até {MAX_AUDIO_SECONDS // 60} minutos.", chat_id)
    await context.bot.send_chat_action(chat_id=chat_id, action="typing")
    try:
        from dictation_service import transcribe
        import cost_tracker
        data = bytes(await (await audio.get_file()).download_as_bytearray())
        with cost_tracker.task("telegram"):
            text = await asyncio.to_thread(transcribe, data, audio.mime_type or "audio/ogg")
    except Exception as e:
        log.error(f"Falha ao transcrever áudio: {type(e).__name__}")  # o erro pode conter a URL com o token do bot
        return await safe_send(context.bot, "Não consegui transcrever o áudio, senhor. Tente de novo ou escreva.", chat_id)
    if not text:
        return await safe_send(context.bot, "Não identifiquei fala nesse áudio, senhor.", chat_id)
    await context.bot.send_message(chat_id=chat_id, text=f"🎙️ {text[:3900]}")
    await _answer(update, context, text)


async def _answer(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    log.info(f"[TELEGRAM] Mensagem: {text[:80]}")
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    history = _histories.setdefault(update.effective_chat.id, [])
    try:
        from chat_executor import run_chat
        result = await asyncio.to_thread(run_chat, text, list(history), "telegram")
        reply = result["reply"]
        import memory_learner
        memory_learner.note("telegram", text, reply)
    except Exception as e:
        log.exception("Erro no chat do Telegram")
        reply = f"Tive um problema ao processar isso, senhor: {e}"
    history += [{"role": "user", "content": text}, {"role": "assistant", "content": reply}]
    del history[:-20]
    await safe_send(context.bot, reply, update.effective_chat.id)


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _authorized(update):
        await update.message.reply_text(f"Acesso não autorizado. Seu ID: {update.effective_user.id}")
        return
    await safe_send(context.bot, "🤖 *J.A.R.V.I.S online.* Envie qualquer pedido, por texto ou áudio.\n"
                                 "/projetos — ver, abrir e fechar seus projetos\n"
                                 "/status — saúde do sistema\n/lembretes — lembretes pendentes\n/limpar — zera o contexto\n"
                                 "/desfazer — desfaz a última ação\n/gasto — gasto de IA no mês\n/parar — para o Piloto",
                    update.effective_chat.id)


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _authorized(update):
        return
    from health_check import run_health_check
    rep = await run_health_check(max_age=30)
    icon = {"healthy": "🟢", "degraded": "🟡", "unhealthy": "🔴"}
    lines = [f"*Status geral:* {rep['overall_status'].upper()}"]
    lines += [f"{icon.get(s['status'], '⚪')} {s['label']}: {s['detail']}" for s in rep["services"].values()]
    await safe_send(context.bot, "\n".join(lines), update.effective_chat.id)


async def cmd_reminders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _authorized(update):
        return
    with db_connect() as conn:
        rows = conn.execute("SELECT description, remind_at FROM reminders WHERE is_done=0 ORDER BY remind_at LIMIT 15").fetchall()
    text = "\n".join(f"⏰ {r[1][:16]} — {r[0]}" for r in rows) if rows else "Nenhum lembrete pendente."
    await safe_send(context.bot, text, update.effective_chat.id)


async def cmd_clear(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if _authorized(update):
        _histories.pop(update.effective_chat.id, None)
        await update.message.reply_text("Contexto da conversa zerado.")


async def _reply_with(update: Update, context: ContextTypes.DEFAULT_TYPE, fn):
    if _authorized(update):
        text = await asyncio.to_thread(fn)
        await context.bot.send_message(chat_id=update.effective_chat.id, text=text[:3900])


async def cmd_undo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    from tools.assistant import undo_last
    await _reply_with(update, context, undo_last)


async def cmd_cost(update: Update, context: ContextTypes.DEFAULT_TYPE):
    import cost_tracker
    await _reply_with(update, context, cost_tracker.summary)


async def cmd_stop_pilot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    import pilot
    await _reply_with(update, context, pilot.stop)


def _projects_view():
    """Texto e botões de /projetos. O CAD não tem botão de fechar: o desenho aberto pode não estar salvo."""
    from tools.process_supervisor import get_all_projects_status
    from tools.projects import _CAD, status_text
    rows = []
    for key, info in get_all_projects_status().items():
        if not info["running"]:
            rows.append([InlineKeyboardButton(f"▶️ Abrir {info['name']}", callback_data=f"proj:start:{key}")])
        elif key not in _CAD:
            rows.append([InlineKeyboardButton(f"⏹ Fechar {info['name']}", callback_data=f"proj:stop:{key}")])
    return status_text(), InlineKeyboardMarkup(rows)


async def cmd_projects(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _authorized(update):
        return
    text, buttons = await asyncio.to_thread(_projects_view)
    await context.bot.send_message(chat_id=update.effective_chat.id, text=text, reply_markup=buttons)


async def on_project_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not _authorized(update):
        return await query.answer("Acesso não autorizado.")
    await query.answer()
    import action_log
    from tools.process_supervisor import start_project, stop_project
    _, action, key = query.data.split(":")
    ok, msg = await asyncio.to_thread(start_project if action == "start" else stop_project, key)
    token = action_log.channel.set("telegram")
    try:
        action_log.record(key, action, msg, ok)
    finally:
        action_log.channel.reset(token)
    await context.bot.send_message(chat_id=update.effective_chat.id, text=f"{'✅' if ok else '⚠️'} {msg}"[:3900])


async def on_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Botões Confirmar/Cancelar das ações sensíveis (confirmations.py)."""
    query = update.callback_query
    if not _authorized(update):
        return await query.answer("Acesso não autorizado.")
    await query.answer()
    import confirmations
    decision, action_id = query.data.split(":")
    result = await asyncio.to_thread(confirmations.resolve, int(action_id), decision == "ok")
    await query.edit_message_text(f"{(query.message.text or '')[:3000]}\n\n➡️ {result}"[:4000])


async def on_error(update, context: ContextTypes.DEFAULT_TYPE):
    log.warning(f"[TELEGRAM] Erro: {context.error}")


# ───────────────────────── Tarefas de fundo ─────────────────────────
async def reminders_loop(app):
    while True:
        await asyncio.sleep(20)
        try:
            if not settings.get("telegram.reminders", True):
                continue
            now = get_now_brasilia().strftime("%Y-%m-%d %H:%M:%S")
            with db_connect() as conn:
                due = conn.execute("SELECT id, description FROM reminders WHERE is_done=0 AND remind_at <= ?", (now,)).fetchall()
            for rid, desc in due:
                await safe_send(app.bot, f"⏰ *Lembrete:* {desc}")
                with db_connect() as conn:
                    conn.execute("UPDATE reminders SET is_done=1 WHERE id=?", (rid,))
                log.info(f"Lembrete enviado: {desc}")
        except Exception as e:
            log.error(f"reminders_loop: {e}")


async def trading_signals_loop(app):
    from tools.quant_adapter import latest_signals

    def read():
        path, data = latest_signals()
        return ((path.name, path.stat().st_mtime) if path else None), data

    started, seen = False, None
    while True:
        try:
            version, data = await asyncio.to_thread(read)
            is_new = started and version != seen  # o que já existia ao ligar não gera aviso
            started, seen = True, version
            sinais = data.get("sinais", [])
            if is_new and sinais and settings.get("telegram.trading_signals", True):
                tickers = ", ".join(s.get("ticker", "?") for s in sinais[:8])
                await safe_send(app.bot, f"🚨 *Novos sinais de trading*\nGerados: {data.get('data_geracao', '?')} · {len(sinais)} sinais\n{tickers}")
        except Exception as e:
            log.error(f"trading_signals_loop: {e}")
        await asyncio.sleep(60)


async def project_closed_loop(app):
    """Avisa quando um bot ou servidor fecha sem ninguém pedir, com botão para abrir de novo."""
    from tools.projects import ClosedWatch
    watch = ClosedWatch()
    while True:
        try:
            for key, text in await asyncio.to_thread(watch.check):
                if settings.get("telegram.project_alerts", True):
                    button = InlineKeyboardMarkup([[InlineKeyboardButton("▶️ Abrir de novo", callback_data=f"proj:start:{key}")]])
                    await app.bot.send_message(chat_id=CHAT_ID, text=text, reply_markup=button)
                watch.done(key)
        except Exception as e:
            log.error(f"project_closed_loop: {e}")
        await asyncio.sleep(20)


def _last_report_date():
    try:
        with open(DAILY_STATE, "r", encoding="utf-8") as f:
            return json.load(f).get("last_sent")
    except Exception:
        return None


async def daily_report_loop(app):
    while True:
        try:
            cfg = settings.get("telegram", {})
            now = get_now_brasilia()
            today = now.strftime("%Y-%m-%d")
            if cfg.get("daily_report", True) and now.hour >= int(cfg.get("daily_report_hour", 9)) and _last_report_date() != today:
                from tools.integrations import get_morning_briefing
                text = await get_morning_briefing(None)
                await safe_send(app.bot, f"📈 *Relatório diário — {now.strftime('%d/%m/%Y')}*\n\n{text}")
                with open(DAILY_STATE, "w", encoding="utf-8") as f:
                    json.dump({"last_sent": today}, f)
                log.info("Relatório diário enviado.")
        except Exception as e:
            log.error(f"daily_report_loop: {e}")
        await asyncio.sleep(120)


async def health_alert_loop(app):
    """Alerta só quando um serviço PASSA a falhar (sem spam a cada ciclo)."""
    from health_check import run_health_check
    alerted: set = set()
    await asyncio.sleep(60)
    while True:
        try:
            rep = await run_health_check()
            failing = {n for n, s in rep["services"].items() if s["status"] == "unhealthy"}
            new = failing - alerted
            if new and settings.get("telegram.health_alerts", True):
                lines = [f"🔴 {rep['services'][n]['label']}: {rep['services'][n]['detail']}" for n in new]
                await safe_send(app.bot, "⚠️ *Alerta de saúde do J.A.R.V.I.S*\n" + "\n".join(lines))
            recovered = alerted - failing
            if recovered and settings.get("telegram.health_alerts", True):
                await safe_send(app.bot, "✅ Recuperado: " + ", ".join(rep["services"][n]["label"] for n in recovered))
            alerted = failing
        except Exception as e:
            log.error(f"health_alert_loop: {e}")
        await asyncio.sleep(300)


async def post_init(app):
    for coro in (reminders_loop, trading_signals_loop, daily_report_loop, health_alert_loop, project_closed_loop):
        asyncio.get_running_loop().create_task(coro(app))
    log.info("[TELEGRAM] Bot online com tarefas de fundo.")


def build_app():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    app = ApplicationBuilder().token(token).post_init(post_init).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("projetos", cmd_projects))
    app.add_handler(CommandHandler("lembretes", cmd_reminders))
    app.add_handler(CommandHandler("limpar", cmd_clear))
    app.add_handler(CommandHandler("desfazer", cmd_undo))
    app.add_handler(CommandHandler("gasto", cmd_cost))
    app.add_handler(CommandHandler("parar", cmd_stop_pilot))
    app.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), handle_message))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, handle_audio))
    app.add_handler(CallbackQueryHandler(on_confirmation, pattern=r"^(ok|no):\d+$"))
    app.add_handler(CallbackQueryHandler(on_project_button, pattern=r"^proj:(start|stop):\w+$"))
    app.add_error_handler(on_error)
    return app


if __name__ == "__main__":
    if not os.getenv("TELEGRAM_BOT_TOKEN") or not CHAT_ID:
        print("TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID não configurados no .env — bot do Telegram desativado.")
        raise SystemExit(0)
    print("--- J.A.R.V.I.S Telegram online ---", flush=True)
    build_app().run_polling(drop_pending_updates=True)
