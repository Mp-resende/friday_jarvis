"""Os testes usam um banco temporário e chaves falsas: nada aqui toca nas suas memórias ou nas APIs."""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["JARVIS_DB_PATH"] = os.path.join(tempfile.mkdtemp(), "teste.db")
os.environ["GOOGLE_API_KEY"] = "teste"
for key in ("GOOGLE_API_KEY_BACKUP", "GROQ_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID",
            "GMAIL_USER", "GMAIL_APP_PASSWORD", "GEMINI_REALTIME_MODEL"):
    os.environ[key] = ""  # load_dotenv não sobrescreve variável já definida
