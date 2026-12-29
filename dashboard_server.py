"""
J.A.R.V.I.S — API local + servidor do painel (http://127.0.0.1:PORT).

Serve a interface (pasta dashboard/) e a API REST usada por ela e pelo Electron.
Segurança: só aceita Host local; páginas de outras origens precisam do token
gerado em .dashboard_token (injetado automaticamente pelo Electron).
"""
import os
import sys
import json
import hmac
import time
import ssl
import socket
import ipaddress
import asyncio
import secrets
import logging
import threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

_here = os.path.dirname(os.path.abspath(__file__))
os.chdir(_here)
sys.path.insert(0, _here)

from dotenv import load_dotenv
load_dotenv(os.path.join(_here, ".env"), override=True)
os.environ.setdefault("JARVIS_LIGHT_TOOLS", "1")  # não carrega o livekit.agents (só o agente de voz precisa)

from logger_config import setup_logging, LOG_DIR
setup_logging("api")
logger = logging.getLogger("jarvis.api")

import settings
import agent_state
import tools  # noqa: F401  (inicializa o banco)
from tools.base import (db_connect, add_memory, delete_memory, search_memory, tg_send,
                        take_screenshot_to_telegram, now_db)
from timezone_utils import get_now_brasilia

PORT = int(os.environ.get("PORT", 8002))
HTTPS_PORT = int(os.environ.get("HTTPS_PORT", PORT + 1))
API_HOST = os.environ.get("API_HOST", "127.0.0.1")
HTTPS_HOST = os.environ.get("HTTPS_HOST") or "127.0.0.1"
DASHBOARD_DIR = os.path.join(_here, "dashboard")
ENV_PATH = os.path.join(_here, ".env")
_TOKEN_FILE = os.path.join(_here, ".dashboard_token")
START_TIME = time.time()

SECRET_HINTS = ("KEY", "SECRET", "TOKEN", "PASSWORD")
ENV_FIELDS = [
    ("LIVEKIT_URL", "LiveKit URL"), ("LIVEKIT_API_KEY", "LiveKit API Key"), ("LIVEKIT_API_SECRET", "LiveKit API Secret"),
    ("GOOGLE_API_KEY", "Google Gemini API Key"),
    ("GOOGLE_API_KEY_BACKUP", "Google Gemini API Key (Backup)"),
    ("GROQ_API_KEY", "Groq API Key (Fallback gratuito)"),
    ("TELEGRAM_BOT_TOKEN", "Telegram Bot Token"), ("TELEGRAM_CHAT_ID", "Telegram Chat ID"),
    ("SPOTIFY_CLIENT_ID", "Spotify Client ID"), ("SPOTIFY_CLIENT_SECRET", "Spotify Client Secret"),
    ("SPOTIFY_REDIRECT_URI", "Spotify Redirect URI"),
    ("NOTION_API_KEY", "Notion API Key"), ("NOTION_DEFAULT_PARENT_ID", "Notion Página padrão"),
    ("GMAIL_USER", "Gmail usuário"), ("GMAIL_APP_PASSWORD", "Gmail senha de app"),
    ("HOME_ASSISTANT_URL", "Home Assistant: endereço"), ("HOME_ASSISTANT_TOKEN", "Home Assistant: token de longa duração"),
    ("ANALISE_QUANT_PATH", "Pasta Analise-Quant"), ("TK_CONTROL_TOKEN", "Token FIFA Bot"), ("PORT", "Porta da API"),
    ("HTTPS_HOST", "Acesso pelo celular: IP que escuta (vazio = só este PC)"),
]


def _load_api_token() -> str:
    try:
        with open(_TOKEN_FILE, "r", encoding="utf-8") as f:
            tok = f.read().strip()
        if len(tok) >= 32:
            return tok
    except OSError:
        pass
    tok = secrets.token_urlsafe(32)
    try:
        with open(_TOKEN_FILE, "w", encoding="utf-8") as f:
            f.write(tok)
    except OSError:
        logger.warning("Não foi possível gravar %s", _TOKEN_FILE)
    return tok


API_TOKEN = _load_api_token()
_LOCAL_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
_LOCAL_ORIGINS = {f"http://{h}" for h in _LOCAL_HOSTS}
_ELECTRON_ORIGINS = {"null", "file://"}


def get_local_ip() -> str:
    """Descobre o IP local do computador na rede local (Wi-Fi/Ethernet)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


_TAILSCALE_NET = ipaddress.ip_network("100.64.0.0/10")


def get_tailscale_ip() -> str | None:
    """Retorna o IP da interface Tailscale caso esteja ativa na máquina."""
    try:
        from ssl_cert_utils import get_all_host_ips
        for ip_str in get_all_host_ips():
            try:
                ip = ipaddress.ip_address(ip_str)
                if ip in _TAILSCALE_NET:
                    return ip_str
            except ValueError:
                pass
    except Exception:
        pass
    return None


def is_allowed_host(host_header: str) -> bool:
    """Verifica se o host da requisição é local, de rede privada/LAN ou Tailscale."""
    if not host_header:
        return False
    host = host_header.split(":")[0].strip().lower()
    if host in ("localhost", "127.0.0.1"):
        return True
    if host.endswith(".ts.net"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback or (ip in _TAILSCALE_NET)
    except ValueError:
        return False


# ───────────────────────── utilidades ─────────────────────────
class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _is_secret(key: str) -> bool:
    return any(h in key.upper() for h in SECRET_HINTS)


def _mask(value: str) -> str:
    if not value:
        return ""
    return "•" * 8 + value[-4:] if len(value) > 8 else "•" * len(value)


def read_env() -> dict:
    data = {}
    if os.path.exists(ENV_PATH):
        with open(ENV_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    data[k.strip()] = v.strip()
    return data


def write_env(updates: dict):
    lines = []
    if os.path.exists(ENV_PATH):
        with open(ENV_PATH, "r", encoding="utf-8") as f:
            lines = f.readlines()
    done = set()
    out = []
    for line in lines:
        st = line.strip()
        if st and not st.startswith("#") and "=" in st:
            k = st.split("=", 1)[0].strip()
            if k in updates:
                out.append(f"{k}={updates[k]}\n")
                done.add(k)
                continue
        out.append(line)
    for k, v in updates.items():
        if k not in done:
            out.append(f"{k}={v}\n")
    with open(ENV_PATH, "w", encoding="utf-8") as f:
        f.writelines(out)
    for k, v in updates.items():
        os.environ[k] = v


def run_async(coro):
    return asyncio.run(coro)


_cache: dict = {}


def cached(key: str, ttl: float, fn):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    val = fn()
    _cache[key] = (time.time(), val)
    return val


# ───────────────────────── handlers GET ─────────────────────────
def get_ping(q):
    return {"ok": True, "uptime": round(time.time() - START_TIME)}


def get_health(q):
    from health_check import run_health_check
    force = q.get("force", ["0"])[0] == "1"
    return run_async(run_health_check(max_age=0 if force else 20))


def get_config(q):
    return {"settings": settings.load(), "meta": settings.meta()}


def get_env(q):
    env = read_env()
    fields = []
    for key, label in ENV_FIELDS:
        val = env.get(key, "")
        fields.append({"key": key, "label": label, "secret": _is_secret(key), "set": bool(val),
                       "value": _mask(val) if _is_secret(key) else val})
    return {"fields": fields}


_audio_cache = {"ts": 0, "devices": []}


def get_system(q):
    import psutil
    from tools.hardware import get_volume_level

    def _snapshot():
        vm = psutil.virtual_memory()
        disk = psutil.disk_usage(os.path.abspath(os.sep))
        batt = None
        try:
            b = psutil.sensors_battery()
            batt = {"percent": round(b.percent), "plugged": b.power_plugged} if b else None
        except Exception:
            pass
        procs = cached("procs", 10, lambda: sorted(
            (p.info for p in psutil.process_iter(["name", "memory_percent", "pid"]) if p.info.get("name")),
            key=lambda x: x.get("memory_percent") or 0, reverse=True)[:8])
        net = psutil.net_io_counters()
        return {
            "cpu_pct": psutil.cpu_percent(interval=None),
            "cpu_count": psutil.cpu_count(),
            "ram_pct": vm.percent, "ram_used_gb": round(vm.used / 2**30, 1), "ram_total_gb": round(vm.total / 2**30, 1),
            "disk_pct": disk.percent, "disk_free_gb": round(disk.free / 2**30, 1),
            "battery": batt,
            "uptime_secs": time.time() - psutil.boot_time(),
            "net_sent_mb": round(net.bytes_sent / 2**20, 1), "net_recv_mb": round(net.bytes_recv / 2**20, 1),
            "processes": [{"name": p["name"], "pid": p["pid"], "ram_pct": round(p.get("memory_percent") or 0, 1)} for p in procs],
        }
    data = dict(cached("system", 2, _snapshot))
    data["volume_pct"] = cached("volume", 2, get_volume_level)
    if time.time() - _audio_cache["ts"] > 120:
        _audio_cache["ts"] = time.time()
        try:
            from tools.hardware import com_init
            com_init()
            from pycaw.pycaw import AudioUtilities
            try:
                devs = AudioUtilities.GetAllDevices(0, 1)  # saídas (render) ativas
            except TypeError:
                devs = AudioUtilities.GetAllDevices()
            _audio_cache["devices"] = [d.FriendlyName for d in devs if getattr(d, "FriendlyName", None)][:15]
        except Exception:
            _audio_cache["devices"] = []
    data["audio_devices"] = _audio_cache["devices"]
    import launcher
    data["components"] = {"api": True, "agent": launcher.is_running("agent"), "telegram": launcher.is_running("telegram")}
    return data


def get_weather(q):
    from tools.integrations import fetch_weather
    city = q.get("city", [settings.get("assistant.city", "São Paulo")])[0]
    raw = cached("weather:" + city.lower(), 600, lambda: fetch_weather(city))
    if not raw:
        _cache.pop("weather:" + city.lower(), None)
        return {"city": city, "available": False}
    return {"city": city, "available": True, "raw": raw}


def get_time(q):
    now = get_now_brasilia()
    return {"iso": now.isoformat(), "formatted": now.strftime("%d/%m/%Y %H:%M:%S")}


def get_memories(q):
    with db_connect() as conn:
        rows = conn.execute("SELECT id, content, timestamp FROM memories ORDER BY id DESC LIMIT 500").fetchall()
        vec = {r[0] for r in conn.execute("SELECT memory_id FROM memory_vectors").fetchall()}
    return {"memories": [{"id": r[0], "content": r[1], "timestamp": r[2], "indexed": r[0] in vec} for r in rows]}


def get_profile(q):
    with db_connect() as conn:
        rows = conn.execute("SELECT key, value, updated_at FROM user_profile ORDER BY key").fetchall()
    return {"profile": [{"key": r[0], "value": r[1], "updated_at": r[2]} for r in rows]}


def get_reminders(q):
    done = q.get("done", ["0"])[0] == "1"
    with db_connect() as conn:
        rows = conn.execute("SELECT id, description, remind_at, is_done FROM reminders WHERE is_done=? "
                            "ORDER BY remind_at " + ("DESC LIMIT 30" if done else "ASC"), (1 if done else 0,)).fetchall()
    return {"reminders": [{"id": r[0], "description": r[1], "remind_at": r[2], "done": bool(r[3])} for r in rows]}


def get_knowledge(q):
    with db_connect() as conn:
        rows = conn.execute("SELECT id, subject, relation, object FROM knowledge_graph ORDER BY id DESC LIMIT 200").fetchall()
    return {"relations": [{"id": r[0], "subject": r[1], "relation": r[2], "object": r[3]} for r in rows]}


def get_activity(q):
    with db_connect() as conn:
        rows = conn.execute("SELECT date, count FROM activity_log ORDER BY date DESC LIMIT 365").fetchall()
    return {"activity": {r[0]: r[1] for r in rows}}


def get_stats(q):
    today = get_now_brasilia().strftime("%Y-%m-%d")
    with db_connect() as conn:
        mem = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
        rem = conn.execute("SELECT COUNT(*) FROM reminders WHERE is_done=0").fetchone()[0]
        act = (conn.execute("SELECT count FROM activity_log WHERE date=?", (today,)).fetchone() or [0])[0]
        kg = conn.execute("SELECT COUNT(*) FROM knowledge_graph").fetchone()[0]
    return {"memories": mem, "reminders": rem, "interactions_today": act, "relations": kg}


def get_spotify_status(q):
    from tools import media
    status = media.auth_status()
    if not status["authorized"]:
        return {"auth": status, "is_playing": False, "devices": []}
    try:
        info = cached("spotify_now", 1.5, media.now_playing)
    except Exception as e:
        info = {"is_playing": False, "error": media._friendly_error(e)}
    try:
        devices = cached("spotify_devices", 3.0, media.available_devices)
    except Exception:
        devices = []
    return {"auth": status, "devices": devices, **info}


def get_spotify_devices(q):
    from tools import media
    try:
        return {"devices": cached("spotify_devices", 2.0, media.available_devices)}
    except Exception as e:
        return {"devices": [], "error": media._friendly_error(e)}


def get_spotify_playlists(q):
    from tools import media
    try:
        return {"playlists": cached("spotify_pl", 120, media.user_playlists)}
    except Exception as e:
        return {"playlists": [], "error": media._friendly_error(e)}


def get_trading_status(q):
    from tools.integrations import _QUANT_DB_PATH, ANALISE_QUANT_PATH
    import sqlite3
    out = {"path": ANALISE_QUANT_PATH, "available": os.path.isdir(ANALISE_QUANT_PATH), "signals": [],
           "generated_at": None, "open_positions": 0, "closed_positions": 0, "realized_profit": None}
    from tools.quant_adapter import latest_signals
    path, data = latest_signals()
    if path:
        out["generated_at"] = data.get("data_geracao")
        out["signals"] = data.get("sinais", [])[:20]
    if os.path.exists(_QUANT_DB_PATH):
        try:
            with sqlite3.connect(_QUANT_DB_PATH, timeout=3) as conn:
                out["open_positions"] = conn.execute("SELECT COUNT(*) FROM posicoes WHERE status IN ('aberta','aberto')").fetchone()[0]
                out["closed_positions"] = conn.execute("SELECT COUNT(*) FROM posicoes WHERE status='fechada'").fetchone()[0]
                out["realized_profit"] = conn.execute("SELECT ROUND(SUM(lucro_realizado),2) FROM posicoes").fetchone()[0]
        except Exception as e:
            out["db_error"] = str(e)
    return out


LOG_SOURCES = {"api": "api.log", "agent": "agent.out.log", "telegram": "telegram.log", "launcher": "api.out.log"}


def get_logs(q):
    source = q.get("source", ["api"])[0]
    n = max(20, min(1000, int(q.get("lines", ["250"])[0])))
    path = os.path.join(LOG_DIR, LOG_SOURCES.get(source, "api.log"))
    lines = []
    if os.path.exists(path):
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - 400_000))
            lines = f.read().decode("utf-8", errors="replace").splitlines()[-n:]
    return {"source": source, "lines": lines, "sources": list(LOG_SOURCES)}


def get_agent_status(q):
    from agent_state import get_state
    st = get_state()
    import launcher
    st["process_running"] = launcher.is_running("agent")
    st["process"] = _proc_stats("agent") if st["process_running"] else None
    if not st["process_running"]:
        st["status"] = "offline"
    elif st["status"] == "offline":
        # A sessão de voz terminou, mas o agente segue no ar esperando a próxima.
        st["status"] = "idle"
    return st


_proc_handles: dict = {}


def _proc_stats(name: str):
    """RAM/CPU do componente (soma processo + filhos). Reutiliza o objeto para o cpu_percent ser válido."""
    import psutil
    import launcher
    pid = launcher.desired_state().get("pids", {}).get(name)
    if not pid:
        return None
    try:
        p = _proc_handles.get(pid) or psutil.Process(pid)
        _proc_handles.clear()
        _proc_handles[pid] = p
        procs = [p] + p.children(recursive=True)
        rss = sum(x.memory_info().rss for x in procs if x.is_running())
        return {"pid": pid, "ram_mb": round(rss / 2**20), "cpu_pct": round(p.cpu_percent(None), 1),
                "threads": p.num_threads()}
    except Exception:
        return None


def get_briefing(q):
    from tools.integrations import get_morning_briefing
    return {"briefing": cached("briefing", 300, lambda: run_async(get_morning_briefing(None)))}


def get_clipboard(q):
    import pyperclip
    return {"text": pyperclip.paste()[:5000]}


import room_manager

_last_dispatch = {"ts": 0.0}
_dispatch_lock = threading.Lock()


def get_livekit_status(q):
    """Retorna o status da sala ativa e a lista dos dispositivos disponíveis."""
    cur = agent_state.get_current_room()
    return {
        "current_room": cur.get("room"),
        "current_device": cur.get("device"),
        "current_device_name": cur.get("device_name"),
        "is_active": bool(cur.get("room")),
        "devices": room_manager.DEVICES,
        "devices_status": room_manager.get_devices_status(),
        "agent_running": __import__("launcher").is_running("agent"),
    }


def post_livekit_transfer(b):
    """Transfere o agente LiveKit exclusivamente para outro dispositivo/sala."""
    target = b.get("target") or b.get("device") or b.get("room") or "desktop"
    dev = room_manager.resolve_device(target)
    res = room_manager.transfer_agent_to_room(dev["room"], dev["id"])
    if not res.get("success"):
        raise ApiError(res.get("error", "Falha na transferência de sala."), 500)
    return res


def get_livekit_token(q):
    """Gera token de áudio WebRTC para o dispositivo especificado.
    Garante que o agente esteja apenas nesta sala, transferindo se necessário.
    """
    from livekit.api import AccessToken, VideoGrants
    url, key, secret = (os.environ.get(k, "") for k in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"))
    if not all([url, key, secret]):
        raise ApiError("Credenciais LiveKit ausentes. Configure em Config → Chaves & Integrações.", 500)

    # Resolve o dispositivo alvo (desktop, mobile ou tablet)
    req_dev = (q.get("device") or [""])[0]
    req_room = (q.get("room") or [""])[0]
    dev = room_manager.resolve_device(req_dev or req_room or "desktop")
    room = dev["room"]

    # Verifica se deve disparar transferência / despacho para esta sala
    auto_transfer = (q.get("transfer") or ["1"])[0] in ("1", "true", "yes")
    cur = agent_state.get_current_room()
    active_room = cur.get("room")

    if auto_transfer or not active_room or active_room != room:
        threading.Thread(target=room_manager.transfer_agent_to_room, args=(room, dev["id"]), daemon=True).start()

    user_ident = f"user-{dev['id']}-{int(time.time())}"
    token = (AccessToken(key, secret)
             .with_identity(user_ident)
             .with_name(f"{settings.get('assistant.user_name', 'User')} ({dev['name']})")
             .with_grants(VideoGrants(room_join=True, room=room, can_publish=True, can_subscribe=True, can_publish_data=True))
             .to_jwt())

    return {
        "url": url,
        "token": token,
        "room": room,
        "device": dev["id"],
        "device_name": dev["name"],
        "agent_running": __import__("launcher").is_running("agent")
    }


def _apk_sha256(apk_path: str) -> str | None:
    if not os.path.isfile(apk_path):
        return None
    import hashlib
    h = hashlib.sha256()
    with open(apk_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def get_connect_mobile(q):
    """Dados de conexão para dispositivos móveis no Wi-Fi ou Tailscale (sem expor o token)."""
    if HTTPS_HOST in ("127.0.0.1", "localhost"):
        return {"reachable": False, "hint": "O acesso pelo celular está desligado: o painel só escuta neste PC. "
                "Para ligar, preencha “Acesso pelo celular” em Config → Chaves com o IP do Tailscale "
                f"({get_tailscale_ip() or 'não detectado'}) ou da rede ({get_local_ip()}) e reinicie o Jarvis."}
    ip = get_local_ip() if HTTPS_HOST == "0.0.0.0" else HTTPS_HOST
    ts_ip = get_tailscale_ip() if HTTPS_HOST in ("0.0.0.0", get_tailscale_ip()) else None
    apk_path = os.path.join(_here, "jarvis.apk")
    apk_exists = os.path.isfile(apk_path)
    url = f"https://{ip}:{HTTPS_PORT}/"
    ts_url = f"https://{ts_ip}:{HTTPS_PORT}/" if ts_ip else None
    qr_svg = ""
    ts_qr_svg = ""
    try:
        import qrcode
        import qrcode.image.svg
        factory = qrcode.image.svg.SvgPathImage
        img = qrcode.make(url, image_factory=factory)
        qr_svg = img.to_string(encoding="unicode")
        if ts_url:
            ts_img = qrcode.make(ts_url, image_factory=factory)
            ts_qr_svg = ts_img.to_string(encoding="unicode")
    except Exception as e:
        logger.warning("Falha ao gerar QR code: %s", e)

    return {
        "reachable": True,
        "local_ip": ip,
        "tailscale_ip": ts_ip,
        "port": PORT,
        "https_port": HTTPS_PORT,
        "connect_url": url,
        "tailscale_url": ts_url,
        "qr_svg": qr_svg,
        "tailscale_qr_svg": ts_qr_svg,
        "apk_available": apk_exists,
        "apk_url": f"https://{ip}:{HTTPS_PORT}/jarvis.apk" if apk_exists else None,
        "tailscale_apk_url": f"https://{ts_ip}:{HTTPS_PORT}/jarvis.apk" if apk_exists and ts_ip else None,
        "apk_sha256": _apk_sha256(apk_path) if apk_exists else None,
    }


def get_mobile_version(q):
    """Informações da versão mais recente do APK para auto-update."""
    ip = get_local_ip()
    ts_ip = get_tailscale_ip()
    apk_path = os.path.join(_here, "jarvis.apk")
    apk_exists = os.path.isfile(apk_path)
    apk_size = os.path.getsize(apk_path) if apk_exists else 0
    return {
        "version_code": 13,
        "version_name": "1.3.9",
        "apk_available": apk_exists,
        "apk_url": f"https://{ip}:{HTTPS_PORT}/jarvis.apk" if apk_exists else None,
        "tailscale_apk_url": f"https://{ts_ip}:{HTTPS_PORT}/jarvis.apk" if (apk_exists and ts_ip) else None,
        "apk_size": apk_size,
        "apk_sha256": _apk_sha256(apk_path) if apk_exists else None,
        "changelog": "Correções de segurança: configuração dinâmica de host/token, TLS com certificate pinning e verificação SHA-256 + assinatura na atualização."
    }


# ───────────────────────── handlers POST ─────────────────────────
def post_chat(b):
    msg = str(b.get("message", "")).strip()
    if not msg:
        raise ApiError("Mensagem vazia")
    from chat_executor import run_chat
    result = run_chat(msg, b.get("history") or [], "chat")
    import memory_learner
    memory_learner.note("chat", msg, result["reply"])
    return result


def post_config(b):
    partial = b.get("settings") or {}
    if not isinstance(partial, dict):
        raise ApiError("Formato inválido")
    return {"settings": settings.save(partial), "message": "Configurações salvas."}


def post_config_reset(b):
    return {"settings": settings.reset(b.get("section")), "message": "Padrões restaurados."}


def post_env(b):
    updates = {}
    allowed = {k for k, _ in ENV_FIELDS}
    for k, v in (b.get("values") or {}).items():
        v = str(v).strip()
        if k not in allowed or v.startswith("••") or "\n" in v:
            continue
        updates[k] = v
    if updates:
        write_env(updates)
        if any(k.startswith("SPOTIFY") for k in updates):
            from tools import media
            media.reset_client()
    return {"updated": sorted(updates), "message": f"{len(updates)} chave(s) atualizada(s). Reinicie o agente para aplicar na voz."}


def post_memory(b):
    content = str(b.get("content", "")).strip()
    if not content:
        raise ApiError("Conteúdo vazio")
    return {"id": add_memory(content), "message": "Memória salva."}


def post_memory_search(b):
    return {"results": search_memory(str(b.get("query", "")), int(b.get("k", 8)))}


def post_profile(b):
    key, value = str(b.get("key", "")).strip(), str(b.get("value", "")).strip()
    if not key:
        raise ApiError("Chave obrigatória")
    with db_connect() as conn:
        conn.execute("INSERT OR REPLACE INTO user_profile (key, value, updated_at) VALUES (?, ?, ?)", (key, value, now_db()))
    return {"message": f"Perfil atualizado: {key}"}


def post_reminder(b):
    from tools.memory import create_reminder
    desc = str(b.get("description", "")).strip()
    if not desc:
        raise ApiError("Descrição obrigatória")
    when = create_reminder(desc, int(b.get("minutes") or 0), str(b.get("at_time") or ""))
    return {"remind_at": when, "message": f"Lembrete para {when[:16]}"}


def post_volume(b):
    from tools.hardware import set_volume_level
    level = set_volume_level(int(b.get("level", 50)))
    _cache.pop("volume", None)
    return {"level": level}


def post_mute(b):
    from tools.hardware import toggle_system_mute
    return {"muted": toggle_system_mute()}


def post_audio_device(b):
    import subprocess
    name = str(b.get("device_name", "")).strip()[:200]
    if not name:
        raise ApiError("device_name vazio")
    from tools.hardware import _nircmd
    ok = _nircmd("setdefaultsounddevice", name, 1)
    return {"ok": ok, "message": f"Saída de áudio: {name}" if ok else "Não foi possível trocar o dispositivo (nircmd)."}


def post_app_open(b):
    from tools.system import launch_app_by_name
    return {"message": launch_app_by_name(str(b.get("app_name", "")))}


def post_app_close(b):
    import re
    from tools.system import close_process
    app = str(b.get("app_name", "")).strip()
    if not re.fullmatch(r"[\w .\-]{1,60}", app):
        raise ApiError("Nome de app inválido")
    msg = close_process(app, bool(b.get("force")))
    return {"ok": msg.endswith("closed, sir."), "message": msg}


def post_spotify(b):
    from tools import media
    _cache.pop("spotify_now", None)
    _cache.pop("spotify_devices", None)
    # O Spotify pode levar ~25s para acordar um dispositivo (wake_device). Executa em
    # thread para não segurar a requisição HTTP nem a interface.
    result = {}

    def _run():
        try:
            result["message"] = media.command(b.get("command", ""), str(b.get("query", "")),
                                              b.get("value"), wake_wait=6)
        except Exception as e:
            result["message"] = f"Falha no comando do Spotify: {e}"

    worker = threading.Thread(target=_run, daemon=True)
    worker.start()
    worker.join(timeout=8)
    if "message" not in result:
        return {"message": "Comando enviado ao Spotify — aguardando um dispositivo disponível.",
                "pending": True}
    return {"message": result["message"]}


def post_spotify_authorize(b):
    from tools import media
    media.start_authorization_background()
    return {"message": "Abrindo o navegador para autorizar o Spotify..."}


def post_trading_query(b):
    import sqlite3
    from tools.integrations import _is_safe_query, _QUANT_DB_PATH
    sql = str(b.get("sql_query", "")).strip()
    ok, reason = _is_safe_query(sql)
    if not ok:
        raise ApiError(reason)
    if not os.path.exists(_QUANT_DB_PATH):
        raise ApiError(f"Banco não encontrado: {_QUANT_DB_PATH}", 404)
    with sqlite3.connect(f"file:{_QUANT_DB_PATH}?mode=ro", uri=True, timeout=3) as conn:
        conn.row_factory = sqlite3.Row
        rows = [dict(r) for r in conn.execute(sql).fetchmany(200)]
    return {"rows": rows, "count": len(rows)}


def post_telegram(b):
    ok, detail = tg_send(str(b.get("message", "")))
    if not ok:
        raise ApiError(detail, 502)
    return {"message": "Enviado ao Telegram."}


def post_telegram_screenshot(b):
    ok, detail = take_screenshot_to_telegram()
    if not ok:
        raise ApiError(detail, 502)
    return {"message": "Print enviado ao Telegram."}


def post_email(b):
    from tools.communication import _send_email_sync
    to, subject, message = (str(b.get(k, "")).strip() for k in ("to", "subject", "message"))
    if not all([to, subject, message]):
        raise ApiError("Preencha destinatário, assunto e mensagem")
    return {"message": _send_email_sync(to, subject, message)}


def post_notion_search(b):
    from tools.base import _get_notion
    notion = _get_notion()
    if not notion:
        raise ApiError("NOTION_API_KEY não configurada")
    items = []
    for r in notion.search(query=str(b.get("query", ""))).get("results", [])[:15]:
        title = ""
        for v in (r.get("properties") or {}).values():
            if v.get("type") == "title":
                title = "".join(t.get("plain_text", "") for t in v.get("title", []))
                break
        if not title and r.get("title"):
            title = "".join(t.get("plain_text", "") for t in r["title"])
        items.append({"title": title or "(sem título)", "url": r.get("url", ""), "type": r.get("object")})
    return {"results": items}


def post_notion_create(b):
    from tools.base import _get_notion
    notion, parent = _get_notion(), os.environ.get("NOTION_DEFAULT_PARENT_ID", "")
    if not notion or not parent:
        raise ApiError("Configure NOTION_API_KEY e NOTION_DEFAULT_PARENT_ID")
    title, content = str(b.get("title", "Nota do Jarvis")), str(b.get("content", ""))
    page = notion.pages.create(
        parent={"page_id": parent},
        properties={"title": {"title": [{"text": {"content": title}}]}},
        children=[{"object": "block", "type": "paragraph", "paragraph": {"rich_text": [{"text": {"content": content[:1900]}}]}}],
    )
    return {"message": f"Nota criada: {title}", "url": page.get("url", "")}


def post_ai_screen(b):
    from tools.ai_vision import _analyze_screenshot
    region = b.get("region") if isinstance(b.get("region"), dict) else None
    result = _analyze_screenshot(
        str(b.get("query") or "Descreva o que está na tela"),
        region=region,
        audio_base64=str(b.get("audio_base64") or ""),
        audio_mime=str(b.get("audio_mime") or "audio/webm"),
    )
    if region:
        try:
            agent_state.push_event("system", f"Draw to Focus: {result[:90]}")
        except Exception:
            pass
    return {"result": result, "region": bool(region)}


def post_ai_camera(b):
    """Analisa uma foto enviada pela câmera do celular usando o Gemini Vision."""
    import base64
    from io import BytesIO
    from PIL import Image
    from tools.base import _get_genai_client, _get_llm_model_with_fallback

    img_data = b.get("image", "")
    query = str(b.get("query") or "Você é o JARVIS. O usuário acabou de apontar a câmera do celular para isto e precisa de sua análise. Analise com atenção os detalhes da imagem e responda em português, de forma concisa e elegante.")

    if not img_data:
        raise ApiError("Nenhuma imagem fornecida")

    if "," in img_data:
        img_data = img_data.split(",", 1)[1]

    try:
        raw_bytes = base64.b64decode(img_data)
        img = Image.open(BytesIO(raw_bytes))
    except Exception as e:
        raise ApiError(f"Formato de imagem inválido: {e}")

    client = _get_genai_client()
    if not client:
        raise ApiError("Google Gemini API Key não configurada")
    import cost_tracker

    for attempt in range(2):
        try:
            with cost_tracker.task("visão"):
                resp = client.models.generate_content(model=_get_llm_model_with_fallback(), contents=[img, query])
            return {"result": resp.text or "Não consegui identificar detalhes nesta imagem, senhor."}
        except Exception as e:
            from api_manager import is_quota_error, rotate_google_key
            if attempt == 0 and is_quota_error(e) and rotate_google_key("câmera vision quota"):
                client = _get_genai_client()
                continue
            logger.error(f"Erro na análise visual da câmera: {e}")
            raise ApiError(f"Falha ao analisar imagem: {str(e)}")


def post_ai_ocr(b):
    from tools.ai_vision import _ocr_screen
    region = b.get("region") if isinstance(b.get("region"), dict) else None
    return {"text": _ocr_screen(region=region), "region": bool(region)}


def get_active_window_api(q):
    from tools.system import get_active_window_info
    return get_active_window_info()


def post_dictation_process(b):
    from dictation_service import process_dictation
    return process_dictation(
        audio_base64=b.get("audio_base64") or "",
        mime_type=str(b.get("mime_type") or "audio/webm"),
        raw_text=b.get("raw_text") or "",
        window_info=b.get("window") if isinstance(b.get("window"), dict) else None,
        paste=b.get("paste"),
    )


def get_mcp_servers_api(q):
    import mcp_client
    force = q.get("refresh", ["0"])[0] == "1"
    cfg = mcp_client.load_mcp_config()
    st = mcp_client.get_mcp_status(force_reload=force)
    return {"config": cfg, "status": st}


def post_mcp_servers_api(b):
    import mcp_client
    cfg = b.get("config")
    if not isinstance(cfg, dict):
        raise ApiError("Objeto 'config' inválido")
    mcp_client.save_mcp_config(cfg)
    st = mcp_client.get_mcp_status(force_reload=True)
    return {"message": f"Servidores MCP salvos ({st.get('total_tools', 0)} ferramenta(s) ativa(s)).", "status": st}


def post_mcp_reload_api(b):
    import mcp_client
    st = mcp_client.get_mcp_status(force_reload=True)
    return {"message": f"MCP recarregado: {st.get('total_tools', 0)} ferramenta(s) ativa(s).", "status": st}


def post_ai_summarize(b):
    from tools.ai_vision import _summarize_file
    return {"summary": _summarize_file(str(b.get("filepath", "")))}


def post_web_search(b):
    from tools.integrations import _ddg_search
    q = str(b.get("query", "")).strip()
    if not q:
        raise ApiError("Busca vazia")
    return {"result": _ddg_search(q, 8)}


def post_clipboard(b):
    import pyperclip
    pyperclip.copy(str(b.get("text", "")) if b.get("action", "set") == "set" else "")
    return {"message": "OK"}


def post_backup(b):
    from tools.memory import backup_database
    return {"message": backup_database()}


def post_frontend_log(b):
    level = getattr(logging, str(b.get("level", "INFO")).upper(), logging.INFO)
    logging.getLogger("frontend").log(level, f"{b.get('message', '')} {json.dumps(b.get('details') or '', ensure_ascii=False)[:500]}")
    return {"ok": True}


def _component(name: str, action: str):
    import launcher
    if action == "stop":
        launcher.set_desired(name, False)
        n = launcher.stop(name)
        return {"message": f"{launcher.LABELS[name]} parado ({n} processo(s))."}
    if action == "restart":
        launcher.stop(name)
    launcher.set_desired(name, True)
    launcher.start(name)
    return {"message": f"{launcher.LABELS[name]} {'reiniciado' if action == 'restart' else 'iniciado'}."}


def post_component(b):
    name, action = b.get("component"), b.get("action", "start")
    if name not in ("agent", "telegram") or action not in ("start", "stop", "restart"):
        raise ApiError("Componente/ação inválidos")
    return _component(name, action)


_wake = {"id": 0, "ts": 0.0, "ui_seen": 0.0}


def get_signals(q):
    """Consulta leve da interface: pedidos de voz (wake word) e ações aguardando confirmação."""
    import confirmations
    import pilot
    _wake["ui_seen"] = time.time()
    return {"wake": _wake["id"] if time.time() - _wake["ts"] < 30 else 0, "confirmations": confirmations.pending(),
            "pilot": pilot.status()}


def post_voice_wake(b):
    """O ouvinte de wake word pede para a interface iniciar a conversa (abre a interface se preciso)."""
    _wake.update(id=int(time.time() * 1000), ts=time.time())
    if time.time() - _wake["ui_seen"] > 15:
        import launcher
        launcher.open_gui(settings.get("system.open_gui", "electron"))
    return {"ok": True}


def post_confirmation(b):
    import confirmations
    return {"message": confirmations.resolve(int(b["id"]), b.get("approve") is True)}


def get_projects(q):
    from tools import projects
    return cached("projects", 3, projects.overview)


def get_project_log(q):
    from tools import project_info
    from tools.process_supervisor import load_manifest
    proj = load_manifest().get(q.get("id", [""])[0])
    if not proj:
        raise ApiError("Projeto desconhecido", 404)
    return {"lines": project_info.log_lines(proj)}


def post_project(b):
    from tools import projects
    project, action = str(b.get("project") or ""), str(b.get("action") or "")
    if action == "seen":
        ok, msg = True, projects.mark_seen(project, str(b.get("at") or ""))
    else:
        ok, msg = projects.panel_action(project, action)
    _cache.pop("projects", None)
    if not ok:
        raise ApiError(msg)
    return {"message": msg}


def get_activity_center(q):
    """Tudo da aba Atividade: Piloto, histórico, gastos e Claude Code."""
    import action_log
    import claude_hook
    import claude_watch
    import cost_tracker
    import pilot
    return {"pilot": pilot.status(), "actions": action_log.recent(100), "costs": cost_tracker.report(),
            "claude": {"installed": claude_hook.installed(), "sessions": claude_watch.sessions()}}


def post_action_undo(b):
    import action_log
    import pilot
    if pilot.is_acting():
        raise ApiError("Espere o Piloto terminar para desfazer.")
    return {"message": action_log.undo(int(b["id"]))}


def post_pilot_start(b):
    """Iniciado pelo próprio usuário no painel, então dispensa a confirmação do início (os passos sensíveis não)."""
    import pilot
    return {"message": pilot.launch(str(b.get("goal") or ""))}


def post_pilot_stop(b):
    import pilot
    return {"message": pilot.stop()}


def post_claude_event(b):
    import claude_watch
    claude_watch.event(b)
    return {"ok": True}


def post_shutdown(b):
    def _kill():
        time.sleep(0.6)
        try:
            import launcher
            for name in launcher.COMPONENTS:
                launcher.set_desired(name, False)
            launcher.stop_all(include_launcher=True)
        except Exception:
            logger.exception("Falha ao encerrar componentes")
        finally:
            logger.info("API encerrada pelo painel.")
            os._exit(0)
    threading.Thread(target=_kill, daemon=True).start()
    return {"message": "Encerrando o J.A.R.V.I.S..."}


def post_cache_clear(b):
    _cache.clear()
    try:
        from cache_utils import invalidate_cache
        invalidate_cache()
    except Exception:
        pass
    return {"message": "Cache limpo."}


# ───────────────────────── handlers DELETE ─────────────────────────
def del_memory(q):
    delete_memory(int(q["id"][0]))
    return {"message": "Memória excluída."}


def del_reminder(q):
    with db_connect() as conn:
        if q.get("purge", ["0"])[0] == "1":
            conn.execute("DELETE FROM reminders WHERE id=?", (int(q["id"][0]),))
        else:
            conn.execute("UPDATE reminders SET is_done=1 WHERE id=?", (int(q["id"][0]),))
    return {"message": "Lembrete concluído."}


def del_profile(q):
    with db_connect() as conn:
        conn.execute("DELETE FROM user_profile WHERE key=?", (q["key"][0],))
    return {"message": "Entrada removida do perfil."}


def del_knowledge(q):
    with db_connect() as conn:
        conn.execute("DELETE FROM knowledge_graph WHERE id=?", (int(q["id"][0]),))
    return {"message": "Relação removida."}


ROUTES = {
    "GET": {
        "/api/ping": get_ping, "/api/health": get_health, "/api/config": get_config, "/api/env": get_env,
        "/api/system": get_system, "/api/weather": get_weather, "/api/time": get_time,
        "/api/memories": get_memories, "/api/profile": get_profile, "/api/reminders": get_reminders,
        "/api/knowledge": get_knowledge, "/api/activity": get_activity, "/api/stats": get_stats,
        "/api/spotify/status": get_spotify_status, "/api/spotify/playlists": get_spotify_playlists,
        "/api/spotify/devices": get_spotify_devices,
        "/api/trading/status": get_trading_status, "/api/logs": get_logs, "/api/agent/status": get_agent_status,
        "/api/briefing": get_briefing, "/api/clipboard": get_clipboard, "/api/livekit/token": get_livekit_token,
        "/api/livekit/status": get_livekit_status,
        "/api/connect-mobile": get_connect_mobile,
        "/api/mobile/version": get_mobile_version,
        "/api/window/active": get_active_window_api,
        "/api/mcp/servers": get_mcp_servers_api,
        "/api/signals": get_signals, "/api/activity-center": get_activity_center,
        "/api/projects": get_projects, "/api/projects/log": get_project_log,
    },
    "POST": {
        "/api/chat": post_chat, "/api/config": post_config, "/api/config/reset": post_config_reset,
        "/api/env": post_env, "/api/memories": post_memory, "/api/memories/search": post_memory_search,
        "/api/profile": post_profile, "/api/reminders": post_reminder, "/api/volume": post_volume,
        "/api/mute": post_mute, "/api/audio-device": post_audio_device, "/api/app/open": post_app_open,
        "/api/app/close": post_app_close, "/api/spotify/control": post_spotify,
        "/api/spotify/authorize": post_spotify_authorize, "/api/trading/query": post_trading_query,
        "/api/telegram/send": post_telegram, "/api/telegram/screenshot": post_telegram_screenshot,
        "/api/email": post_email, "/api/notion/search": post_notion_search, "/api/notion/create": post_notion_create,
        "/api/ai/screen": post_ai_screen, "/api/ai/camera": post_ai_camera, "/api/vision/camera": post_ai_camera,
        "/api/ai/ocr": post_ai_ocr, "/api/ai/summarize": post_ai_summarize,
        "/api/dictation/process": post_dictation_process,
        "/api/mcp/servers": post_mcp_servers_api,
        "/api/mcp/reload": post_mcp_reload_api,
        "/api/web/search": post_web_search, "/api/clipboard": post_clipboard, "/api/backup": post_backup,
        "/api/logs/frontend": post_frontend_log, "/api/system/component": post_component,
        "/api/livekit/transfer": post_livekit_transfer,
        "/api/actions/undo": post_action_undo, "/api/pilot/start": post_pilot_start, "/api/pilot/stop": post_pilot_stop,
        "/api/claude/event": post_claude_event, "/api/projects": post_project,
        "/api/voice/wake": post_voice_wake, "/api/confirmations": post_confirmation,
        "/api/system/shutdown": post_shutdown, "/api/cache/clear": post_cache_clear,
        # compatibilidade com a interface antiga
        "/api/system/start_agent": lambda b: _component("agent", "start"),
        "/api/system/restart": lambda b: _component("agent", "restart"),
        "/api/system/stop_agent": lambda b: _component("agent", "stop"),
    },
    "DELETE": {
        "/api/memories": del_memory, "/api/reminders": del_reminder,
        "/api/profile": del_profile, "/api/knowledge": del_knowledge,
    },
}

CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                 ".js": "application/javascript; charset=utf-8", ".png": "image/png", ".jpg": "image/jpeg",
                 ".svg": "image/svg+xml", ".ico": "image/x-icon", ".json": "application/json", ".woff2": "font/woff2",
                 ".apk": "application/vnd.android.package-archive"}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass  # requisições de polling não poluem o log

    def _headers(self, status=200, ctype="application/json; charset=utf-8", length=None, cache=False, extra_headers=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        origin = self.headers.get("Origin")
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        else:
            self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Jarvis-Token")
        self.send_header("Cache-Control", "max-age=60" if cache else "no-store")
        if length is not None:
            self.send_header("Content-Length", str(length))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()

    def _json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
        self._headers(status, length=len(body))
        self.wfile.write(body)

    def _has_valid_token(self, url) -> bool:
        token_hdr = self.headers.get("X-Jarvis-Token", "")
        if token_hdr and hmac.compare_digest(token_hdr.encode(), API_TOKEN.encode()):
            return True

        query_token = parse_qs(url.query).get("token", [""])[0]
        if query_token and hmac.compare_digest(query_token.encode(), API_TOKEN.encode()):
            return True
        return False

    def _guard(self) -> bool:
        host = self.headers.get("Host", "")
        if not is_allowed_host(host):
            self._json({"error": "Forbidden host"}, 403)
            return False

        url = urlparse(self.path)
        if url.path == "/jarvis.apk":
            if self._has_valid_token(url):
                return True
            logger.warning("Download do APK bloqueado sem token: Host=%s", host)
            self._json({"error": "Forbidden"}, 403)
            return False

        # Arquivos estáticos da UI (HTML, JS, CSS, ícones) permanecem acessíveis para carregar o shell
        if not url.path.startswith("/api/"):
            return True

        # Rotas explicitamente públicas
        if self.command == "GET" and url.path == "/api/ping":
            return True

        if self._has_valid_token(url):
            return True

        origin = self.headers.get("Origin")
        logger.warning("Requisição bloqueada: %s %s Origin=%s Host=%s", self.command, url.path, origin, host)
        self._json({"error": "Forbidden"}, 403)
        return False

    def do_OPTIONS(self):
        host = self.headers.get("Host", "")
        if not is_allowed_host(host):
            return self._json({"error": "Forbidden host"}, 403)
        self._headers(204, length=0)

    def _dispatch(self, method):
        if not self._guard():
            return
        url = urlparse(self.path)
        if not url.path.startswith("/api/"):
            if method == "GET":
                return self._static(url.path)
            return self._json({"error": "Not found"}, 404)
        fn = ROUTES[method].get(url.path)
        if fn is None:
            return self._json({"error": f"Rota inexistente: {url.path}"}, 404)
        try:
            if method == "POST":
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length).decode("utf-8") if length else ""
                arg = json.loads(raw) if raw else {}
            else:
                arg = parse_qs(url.query)
            result = fn(arg)
        except ApiError as e:
            self._json({"error": str(e)}, e.status)
        except (KeyError, ValueError) as e:
            self._json({"error": f"Parâmetro inválido: {e}"}, 400)
        except Exception as e:
            logger.exception(f"Erro em {method} {url.path}")
            self._json({"error": str(e)}, 500)
        else:
            self._json(result)

    def _static(self, path):
        if path == "/jarvis.apk":
            apk_path = os.path.join(_here, "jarvis.apk")
            if os.path.isfile(apk_path):
                with open(apk_path, "rb") as f:
                    body = f.read()
                self._headers(
                    200,
                    "application/vnd.android.package-archive",
                    len(body),
                    extra_headers={"Content-Disposition": 'attachment; filename="jarvis.apk"'},
                )
                self.wfile.write(body)
                return

        if path in ("", "/"):
            path = "/index.html"
        base = os.path.abspath(DASHBOARD_DIR)
        file_path = os.path.abspath(os.path.join(base, path.lstrip("/")))
        if os.path.commonpath([file_path, base]) != base or not os.path.isfile(file_path):
            return self._json({"error": "Arquivo não encontrado"}, 404)
        with open(file_path, "rb") as f:
            body = f.read()
        ext = os.path.splitext(file_path)[1].lower()
        self._headers(200, CONTENT_TYPES.get(ext, "application/octet-stream"), len(body), cache="/lib/" in path)
        self.wfile.write(body)

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_DELETE(self):
        self._dispatch("DELETE")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # no Windows, reuse permitiria duas instâncias na mesma porta

    def handle_error(self, request, client_address):
        # Navegador que cancela uma consulta ou celular que cai não é erro do servidor
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError, ssl.SSLError)):
            logger.exception(f"Erro na conexão de {client_address[0]}")


def _daily_backup():
    """Um backup do banco por dia, enquanto a API estiver de pé."""
    import glob
    from tools.memory import backup_database
    while True:
        files = glob.glob(os.path.join(_here, "backups", "jarvis_memory_*.db"))
        if not files or time.time() - max(map(os.path.getmtime, files)) > 86400:
            logger.info(backup_database())
        time.sleep(3600)


def _run_https_server(local_ip: str):
    from ssl_cert_utils import get_or_create_ssl_cert
    try:
        cert_path, key_path = get_or_create_ssl_cert(local_ip=local_ip)
        ssl_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ssl_ctx.load_cert_chain(certfile=cert_path, keyfile=key_path)
        httpsd = Server((HTTPS_HOST, HTTPS_PORT), Handler)
        httpsd.socket = ssl_ctx.wrap_socket(httpsd.socket, server_side=True)
        logger.info(f"🔒 J.A.R.V.I.S HTTPS (WebRTC seguro) em https://{HTTPS_HOST}:{HTTPS_PORT}/")
        httpsd.serve_forever()
    except Exception as e:
        logger.warning(f"Servidor HTTPS para mobile não iniciado: {e}")


def main():
    try:
        httpd = Server((API_HOST, PORT), Handler)
    except OSError as e:
        logger.error(f"Porta {PORT} ocupada ({e}). Outro J.A.R.V.I.S já está rodando?")
        sys.exit(1)
    local_ip = get_local_ip()
    ts_ip = get_tailscale_ip()
    logger.info(f"⚡ J.A.R.V.I.S API + painel em http://{API_HOST}:{PORT}")
    if API_HOST not in ("127.0.0.1", "localhost"):
        logger.info(f"📱 Acesso mobile Wi-Fi em http://{local_ip}:{PORT}/")
    if ts_ip and HTTPS_HOST not in ("127.0.0.1", "localhost"):
        logger.info(f"🌐 Acesso mobile Tailscale em https://{ts_ip}:{HTTPS_PORT}/")
    
    # Inicia HTTPS em background para acesso Mobile e WebRTC
    https_thread = threading.Thread(target=_run_https_server, args=(local_ip,), daemon=True)
    https_thread.start()
    threading.Thread(target=_daily_backup, daemon=True).start()
    import announcer
    threading.Thread(target=announcer.loop, daemon=True, name="announcer").start()

    try:
        from tools.base import start_background_indexing
        start_background_indexing()
    except Exception as e:
        logger.warning(f"Indexação de memórias não iniciada: {e}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        httpd.shutdown()


if __name__ == "__main__":
    main()
