import os
import re
import asyncio
import imaplib
import logging
import smtplib
import sqlite3
import requests
from datetime import datetime, timedelta
from email import message_from_bytes
from email.header import decode_header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional
from tools._lk import function_tool, RunContext
from tools.base import _get_notion, DB_PATH, get_now_brasilia_str, tg_send, take_screenshot_to_telegram


def _decode_header_value(value: Optional[str]) -> str:
    if not value:
        return ""
    parts = []
    for chunk, encoding in decode_header(value):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(encoding or "utf-8", errors="replace"))
        else:
            parts.append(chunk)
    return "".join(parts)


def _extract_email_preview(msg, max_length: int = 180) -> str:
    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            content_disposition = str(part.get("Content-Disposition", ""))
            if content_type == "text/plain" and "attachment" not in content_disposition:
                payload = part.get_payload(decode=True)
                if payload:
                    body = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
                    break
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            body = payload.decode(msg.get_content_charset() or "utf-8", errors="replace")

    body = re.sub(r"\s+", " ", body).strip()
    return body[:max_length]


def _read_email_sync(limit: int, unread_only: bool, folder: str) -> str:
    gmail_user = os.getenv("GMAIL_USER")
    gmail_password = os.getenv("GMAIL_APP_PASSWORD")
    if not gmail_user or not gmail_password:
        return "Email reading failed: Gmail credentials are not configured."

    mail = imaplib.IMAP4_SSL("imap.gmail.com", timeout=20)
    try:
        mail.login(gmail_user, gmail_password)
        mail.select(folder)
        criteria = "UNSEEN" if unread_only else "ALL"
        status, data = mail.search(None, criteria)
        if status != "OK":
            return "Email reading failed: could not search the mailbox."

        ids = data[0].split()
        if not ids:
            return "You have no matching emails, sir."

        selected_ids = ids[-limit:][::-1]
        lines = [f"Latest emails from {folder} ({len(selected_ids)} shown):"]
        for idx, msg_id in enumerate(selected_ids, start=1):
            status, msg_data = mail.fetch(msg_id, "(RFC822)")
            if status != "OK" or not msg_data or not msg_data[0]:
                continue
            raw = msg_data[0][1]
            msg = message_from_bytes(raw)
            subject = _decode_header_value(msg.get("Subject")) or "(no subject)"
            sender = _decode_header_value(msg.get("From")) or "(unknown sender)"
            date = _decode_header_value(msg.get("Date")) or "(unknown date)"
            preview = _extract_email_preview(msg)
            lines.append(f"{idx}. From: {sender} | Subject: {subject} | Date: {date}")
            if preview:
                lines.append(f"   Preview: {preview}")
        return "\n".join(lines)
    finally:
        try:
            mail.logout()
        except Exception:
            pass


def _create_calendar_event_sync(
    title: str,
    date: str,
    time_value: str,
    duration_minutes: int,
    description: str,
    location: str,
) -> str:
    start_dt = datetime.strptime(f"{date} {time_value}", "%Y-%m-%d %H:%M")
    end_dt = start_dt + timedelta(minutes=duration_minutes)

    with sqlite3.connect(DB_PATH, timeout=5) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS calendar_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                start_at TEXT NOT NULL,
                end_at TEXT NOT NULL,
                description TEXT,
                location TEXT,
                ics_path TEXT,
                created_at TEXT NOT NULL
            )
            """
        )

        export_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "calendar_exports")
        os.makedirs(export_dir, exist_ok=True)
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", title).strip("_") or "calendar_event"
        ics_path = os.path.join(export_dir, f"{safe_name}_{start_dt.strftime('%Y%m%d_%H%M')}.ics")

        ics_content = "\n".join([
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//Friday Jarvis//Calendar Export//EN",
            "BEGIN:VEVENT",
            f"UID:{safe_name}-{start_dt.strftime('%Y%m%dT%H%M%S')}",
            f"DTSTAMP:{get_now_brasilia_str('%Y%m%dT%H%M%S')}",
            f"DTSTART:{start_dt.strftime('%Y%m%dT%H%M%S')}",
            f"DTEND:{end_dt.strftime('%Y%m%dT%H%M%S')}",
            f"SUMMARY:{title}",
            f"DESCRIPTION:{description or ''}",
            f"LOCATION:{location or ''}",
            "END:VEVENT",
            "END:VCALENDAR",
            "",
        ])
        with open(ics_path, "w", encoding="utf-8") as f:
            f.write(ics_content)

        conn.execute(
            "INSERT INTO calendar_events (title, start_at, end_at, description, location, ics_path, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                title,
                start_dt.strftime("%Y-%m-%d %H:%M:%S"),
                end_dt.strftime("%Y-%m-%d %H:%M:%S"),
                description,
                location,
                ics_path,
                get_now_brasilia_str(),
            ),
        )

    return f"Calendar event created: {title} on {start_dt.strftime('%Y-%m-%d %H:%M')} for {duration_minutes} minute(s). ICS saved to {ics_path}"

def _send_email_sync(to_email: str, subject: str, message: str, cc_email: Optional[str] = None) -> str:
    gmail_user = os.getenv("GMAIL_USER")
    gmail_password = os.getenv("GMAIL_APP_PASSWORD")
    if not gmail_user or not gmail_password:
        return "Email sending failed: Gmail credentials not configured."
    msg = MIMEMultipart()
    msg["From"] = gmail_user
    msg["To"] = to_email
    msg["Subject"] = subject
    recipients = [to_email]
    if cc_email:
        msg["Cc"] = cc_email
        recipients.append(cc_email)
    msg.attach(MIMEText(message, "plain", "utf-8"))
    with smtplib.SMTP("smtp.gmail.com", 587, timeout=20) as server:
        server.starttls()
        server.login(gmail_user, gmail_password)
        server.sendmail(gmail_user, recipients, msg.as_string())
    return f"Email sent successfully to {to_email}"


@function_tool()
async def send_email(
    context: RunContext,  # type: ignore
    to_email: str,
    subject: str,
    message: str,
    cc_email: Optional[str] = None
) -> str:
    """
    Prepare an email. It is only sent after the user taps Confirm on the dashboard or Telegram.
    """
    try:
        import confirmations
        summary = f"Enviar e-mail\nPara: {to_email}" + (f"\nCc: {cc_email}" if cc_email else "") + f"\nAssunto: {subject}\n\n{message}"
        return await asyncio.to_thread(confirmations.request, "email", summary,
                                       {"to": to_email, "cc": cc_email, "subject": subject, "message": message})
    except Exception as e:
        logging.error(f"Error preparing email: {e}")
        return f"An error occurred while preparing the email: {str(e)}"


@function_tool()
async def read_email(
    context: RunContext,  # type: ignore
    limit: int = 5,
    unread_only: bool = True,
    folder: str = "INBOX",
) -> str:
    """
    Read recent emails from Gmail via IMAP.
    """
    try:
        loop = asyncio.get_running_loop()
        return await asyncio.wait_for(loop.run_in_executor(None, _read_email_sync, limit, unread_only, folder), timeout=5.0)
    except asyncio.TimeoutError:
        return "A conexão com a caixa de e-mails demorou muito e foi interrompida para mantermos a resposta ágil."
    except Exception as e:
        logging.error(f"Error reading email: {e}")
        return f"Tive dificuldades para acessar seus e-mails no momento, senhor."


@function_tool()
async def create_calendar_event(
    context: RunContext,  # type: ignore
    title: str,
    date: str,
    time: str,
    duration_minutes: int = 60,
    description: str = "",
    location: str = "",
) -> str:
    """
    Create a local calendar event and export an .ics file for import into any calendar app.
    Expected date format: YYYY-MM-DD. Expected time format: HH:MM.
    """
    try:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None,
            _create_calendar_event_sync,
            title,
            date,
            time,
            duration_minutes,
            description,
            location,
        )
    except ValueError:
        return "Invalid date or time format, sir. Use YYYY-MM-DD for date and HH:MM for time."
    except Exception as e:
        logging.error(f"Error creating calendar event: {e}")
        return f"I failed to create the calendar event, sir. Error: {str(e)}"

@function_tool()
async def search_notion(context: RunContext, query: str) -> str: # type: ignore
    """
    Search for pages or databases in the user's Notion workspace.
    """
    try:
        notion = _get_notion()
        if not notion:
            return "Sir, the NOTION_API_KEY is not configured in the environment variables."
        
        results_obj = await asyncio.wait_for(
            asyncio.to_thread(notion.search, query=query, sort={"direction": "descending", "timestamp": "last_edited_time"}),
            timeout=4.0
        )
        results = results_obj.get("results", [])
        if not results:
            return f"I couldn't find anything related to '{query}' in your Notion, sir."
            
        found_items = []
        for res in results[:5]:
            title = "Untitled"
            if res["object"] == "page":
                props = res.get("properties", {})
                for p_name, p_data in props.items():
                    if p_data.get("type") == "title" and p_data.get("title"):
                        title = p_data["title"][0].get("plain_text", "Untitled")
            elif res["object"] == "database":
                title_arr = res.get("title", [])
                if title_arr:
                    title = title_arr[0].get("plain_text", "Untitled")
            found_items.append(f"- {title} ({res['object']})")
        return f"Sir, I found {len(results)} items. Here are the most recent ones:\n" + "\n".join(found_items)
    except Exception as e:
        logging.error(f"Notion search error: {e}")
        return f"I encountered an error while searching Notion, sir."

@function_tool()
async def create_notion_note(context: RunContext, title: str, content: str) -> str: # type: ignore
    """
    Create a new note (page) in Notion.
    """
    try:
        parent_id = os.getenv("NOTION_DEFAULT_PARENT_ID")
        notion = _get_notion()
        if not notion or not parent_id:
            return "Sir, I am missing the NOTION_API_KEY or NOTION_DEFAULT_PARENT_ID in the environment variables to create notes."
        
        await asyncio.to_thread(
            notion.pages.create,
            parent={"page_id": parent_id},
            properties={
                "title": {
                    "title": [
                        {"text": {"content": title}}
                    ]
                }
            },
            children=[
                {
                    "object": "block",
                    "type": "paragraph",
                    "paragraph": {
                        "rich_text": [
                            {"type": "text", "text": {"content": content}}
                        ]
                    }
                }
            ]
        )
        return f"Done, sir. I have created the note '{title}' in your Notion workspace."
    except Exception as e:
        logging.error(f"Notion create error: {e}")
        return f"I failed to create the note in Notion, sir. Please check the logs."

@function_tool()
async def send_telegram_message(
    context: RunContext,  # type: ignore
    message: str) -> str:
    """
    Sends a message to the user's Telegram. Useful for alerts, links or status updates.
    """
    ok, detail = await asyncio.to_thread(tg_send, message)
    return "Message sent to your Telegram, sir." if ok else f"Failed to send the Telegram message: {detail}"


@function_tool()
async def send_telegram_screenshot(context: RunContext) -> str:  # type: ignore
    """
    Takes a screenshot of the computer and sends it to the user's Telegram.
    """
    try:
        ok, detail = await asyncio.to_thread(take_screenshot_to_telegram)
        return "The screenshot has been sent to your Telegram, sir." if ok else f"Failed to send screenshot: {detail}"
    except Exception as e:
        return f"Error sending telegram screenshot: {str(e)}"


@function_tool()
async def send_to_telegram_handoff(
    context: RunContext,  # type: ignore
    summary_for_voice: str,
    detailed_content: str,
    title: str = "J.A.R.V.I.S — Hand-off",
) -> str:
    """
    Use this when the answer contains long text, code, links or tables: say only a short summary
    by voice and send the full formatted content to the user's Telegram.
    """
    formatted = f"🤖 *{title}*\n\n{detailed_content}"
    ok, detail = await asyncio.to_thread(tg_send, formatted)
    if ok:
        return f"{summary_for_voice} Enviei o conteúdo detalhado no seu Telegram, senhor."
    logging.error(f"Hand-off Telegram falhou: {detail}")
    return f"{summary_for_voice} (Não consegui enviar ao Telegram: {detail})"
