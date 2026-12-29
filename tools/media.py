"""Integração com o Spotify (voz, chat e dashboard compartilham este módulo)."""
import os
import json
import time
import shutil
import asyncio
import logging
import threading
import webbrowser
from typing import Optional
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from tools._lk import function_tool, RunContext

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_PATH = os.path.join(_ROOT, ".spotify_cache")
_LEGACY_CACHE = os.path.join(_ROOT, ".cache")  # cache padrão do spotipy usado em versões antigas
LOCAL_PLAYLISTS = os.path.join(_ROOT, "minha_playlist.json")

SCOPES = (
    "user-read-playback-state user-modify-playback-state user-read-currently-playing "
    "playlist-read-private playlist-read-collaborative user-library-read"
)
_ESSENTIAL = {"user-read-playback-state", "user-modify-playback-state"}

_client = None
_client_lock = threading.Lock()
_auth_state = {"running": False, "error": None}


def _migrate_legacy_cache():
    """Tokens antigos ficavam em .cache — o Jarvis lia .spotify_cache e nunca os encontrava."""
    if os.path.exists(CACHE_PATH) or not os.path.exists(_LEGACY_CACHE):
        return
    try:
        with open(_LEGACY_CACHE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if "refresh_token" in data and "scope" in data:
            shutil.copyfile(_LEGACY_CACHE, CACHE_PATH)
            logging.info("[SPOTIFY] Token migrado de .cache para .spotify_cache")
    except Exception:
        pass


def _cached_token() -> Optional[dict]:
    _migrate_legacy_cache()
    try:
        with open(CACHE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _oauth(scope: str):
    from spotipy.oauth2 import SpotifyOAuth
    client_id = os.getenv("SPOTIFY_CLIENT_ID")
    client_secret = os.getenv("SPOTIFY_CLIENT_SECRET")
    if not client_id or not client_secret:
        return None
    return SpotifyOAuth(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=os.getenv("SPOTIFY_REDIRECT_URI", "http://127.0.0.1:8080/callback"),
        scope=scope,
        cache_path=CACHE_PATH,
        open_browser=False,
    )


def get_spotify():
    """Cliente Spotify autenticado a partir do token salvo (não abre navegador). None se não autorizado."""
    global _client
    with _client_lock:
        if _client is not None:
            return _client
        token = _cached_token()
        if not token:
            return None
        granted = set((token.get("scope") or "").split())
        if not _ESSENTIAL.issubset(granted):
            logging.warning(f"[SPOTIFY] Token sem escopos de reprodução ({granted}). Reautorize pelo painel.")
            return None
        # Usa exatamente os escopos já concedidos: o spotipy descarta o cache se pedirmos escopos a mais.
        auth = _oauth(" ".join(sorted(granted)))
        if auth is None:
            return None
        import spotipy
        _client = spotipy.Spotify(auth_manager=auth, requests_timeout=10, retries=1)
        return _client


def reset_client():
    global _client
    with _client_lock:
        _client = None


def auth_status() -> dict:
    token = _cached_token()
    granted = sorted((token or {}).get("scope", "").split())
    missing = sorted(set(SCOPES.split()) - set(granted))
    return {
        "configured": bool(os.getenv("SPOTIFY_CLIENT_ID") and os.getenv("SPOTIFY_CLIENT_SECRET")),
        "authorized": bool(token) and _ESSENTIAL.issubset(set(granted)),
        "granted_scopes": granted,
        "missing_scopes": missing,
        "auth_running": _auth_state["running"],
        "auth_error": _auth_state["error"],
    }


class _CallbackHandler(BaseHTTPRequestHandler):
    code = None
    error = None

    def do_GET(self):
        params = parse_qs(urlparse(self.path).query)
        ok = "code" in params
        if ok:
            _CallbackHandler.code = params["code"][0]
        else:
            _CallbackHandler.error = params.get("error", ["callback inválido"])[0]
        self.send_response(200 if ok else 400)
        self.send_header("Content-type", "text/html; charset=utf-8")
        self.end_headers()
        msg = "Spotify autorizado! Pode fechar esta aba e voltar ao J.A.R.V.I.S." if ok else f"Erro: {_CallbackHandler.error}"
        color = "#1DB954" if ok else "#ff4d6d"
        self.wfile.write(
            f"<html><body style='background:#05070d;color:#e6f6ff;font-family:Segoe UI,sans-serif;"
            f"display:grid;place-items:center;height:100vh'><h2 style='color:{color}'>{msg}</h2></body></html>".encode("utf-8")
        )

    def log_message(self, *args):
        pass


def authorize_interactive(timeout: int = 120) -> tuple:
    """Abre o navegador para autorizar o Spotify e captura o callback local. Retorna (ok, mensagem)."""
    if _auth_state["running"]:
        return False, "Uma autorização do Spotify já está em andamento."
    auth = _oauth(SCOPES)
    if auth is None:
        return False, "SPOTIFY_CLIENT_ID/SPOTIFY_CLIENT_SECRET ausentes no .env"
    redirect = urlparse(auth.redirect_uri)
    _auth_state.update(running=True, error=None)
    _CallbackHandler.code = _CallbackHandler.error = None
    try:
        httpd = HTTPServer((redirect.hostname or "127.0.0.1", redirect.port or 8080), _CallbackHandler)
    except OSError as e:
        _auth_state.update(running=False, error=str(e))
        return False, f"Porta do callback ocupada ({redirect.port}): {e}"
    httpd.timeout = 1
    try:
        webbrowser.open(auth.get_authorize_url())
        deadline = time.time() + timeout
        while time.time() < deadline and not (_CallbackHandler.code or _CallbackHandler.error):
            httpd.handle_request()
        if not _CallbackHandler.code:
            err = _CallbackHandler.error or "tempo esgotado aguardando a autorização"
            _auth_state["error"] = err
            return False, f"Autorização do Spotify não concluída: {err}"
        auth.get_access_token(_CallbackHandler.code, as_dict=False, check_cache=False)
        reset_client()
        return True, "Spotify autorizado com sucesso."
    except Exception as e:
        _auth_state["error"] = str(e)
        return False, f"Falha na autorização do Spotify: {e}"
    finally:
        httpd.server_close()
        _auth_state["running"] = False


def start_authorization_background():
    threading.Thread(target=authorize_interactive, daemon=True).start()


def _friendly_error(e: Exception) -> str:
    msg = str(e)
    low = msg.lower()
    if "no active device" in low or "active device not found" in low or "404" in low and "device" in low:
        return "Não encontrei um dispositivo Spotify ativo. Abra o Spotify e toque algo uma vez, senhor."
    if "restriction" in low or "403" in low:
        return "O Spotify recusou o comando (precisa de Premium ou o dispositivo bloqueou). Tente tocar algo no app, senhor."
    if "premium" in low:
        return "O controle de reprodução exige Spotify Premium, senhor."
    if "scope" in low:
        return "Faltam permissões no Spotify. Reautorize em Config → Integrações → Spotify."
    return f"O Spotify não respondeu corretamente: {msg[:160]}"


def now_playing() -> dict:
    sp = get_spotify()
    if sp is None:
        return {"authorized": False, "is_playing": False}
    state = sp.current_playback()
    if not state or not state.get("item"):
        return {"authorized": True, "is_playing": False}
    item = state["item"]
    duration = item.get("duration_ms") or 1
    return {
        "authorized": True,
        "is_playing": state.get("is_playing", False),
        "track": item.get("name", ""),
        "artist": ", ".join(a["name"] for a in item.get("artists", [])),
        "album": (item.get("album") or {}).get("name", ""),
        "cover_url": ((item.get("album") or {}).get("images") or [{}])[0].get("url", ""),
        "progress_ms": state.get("progress_ms", 0),
        "duration_ms": duration,
        "progress_pct": round(state.get("progress_ms", 0) / duration * 100, 1),
        "volume": (state.get("device") or {}).get("volume_percent"),
        "device": (state.get("device") or {}).get("name"),
        "shuffle": state.get("shuffle_state", False),
    }


def user_playlists(limit: int = 50) -> list:
    sp = get_spotify()
    if sp is None:
        return []
    items = sp.current_user_playlists(limit=limit).get("items", [])
    return [
        {"name": p["name"], "uri": p["uri"], "id": p["id"],
         "tracks": (p.get("tracks") or {}).get("total"),
         "cover_url": (p.get("images") or [{}])[0].get("url", "") if p.get("images") else ""}
        for p in items if p
    ]


def available_devices() -> list:
    """Lista todos os dispositivos Spotify conectados à conta."""
    sp = get_spotify()
    if sp is None:
        return []
    try:
        res = sp.devices() or {}
        devs = res.get("devices", [])
        return [
            {
                "id": d["id"],
                "name": d.get("name", "Dispositivo sem nome"),
                "type": d.get("type", "Dispositivo"),
                "is_active": bool(d.get("is_active", False)),
                "volume_percent": d.get("volume_percent"),
                "is_restricted": bool(d.get("is_restricted", False)),
            }
            for d in devs
            if d and d.get("id")
        ]
    except Exception as e:
        logging.error(f"[SPOTIFY] erro ao listar dispositivos: {e}")
        return []


def _no_device(e: Exception) -> bool:
    low = str(e).lower()
    return "no active device" in low or "active device not found" in low or "no_active_device" in low


def wake_device(sp, wait: int = 25):
    """Abre o app do Spotify no PC, espera o dispositivo aparecer e transfere a reprodução (force_play)."""
    def pick():
        devs = (sp.devices() or {}).get("devices", [])
        return next((d for d in devs if d.get("type") == "Computer"), devs[0] if devs else None)
    dev = pick()
    if dev is None:
        logging.info("[SPOTIFY] Sem dispositivo ativo — abrindo o aplicativo do Spotify")
        try:
            if os.name == "nt":
                os.startfile("spotify:")  # type: ignore[attr-defined]
            else:
                from tools.system import launch_app_by_name
                launch_app_by_name("spotify")
        except Exception as e:
            logging.error(f"[SPOTIFY] não consegui abrir o app: {e}")
            return None
        for _ in range(wait):
            time.sleep(1)
            dev = pick()
            if dev:
                break
    if dev is None:
        return None
    time.sleep(1.5)
    sp.transfer_playback(dev["id"], force_play=True)
    time.sleep(1)
    return dev


def command(cmd: str, query: str = "", value=None, wake_wait: int = 25) -> str:
    """Executa um comando no Spotify. Se não houver dispositivo ativo, abre o app no PC,
    ativa o dispositivo e repete o comando.

    wake_wait limita quantos segundos esperamos o dispositivo aparecer (a voz usa 25s;
    chamadas HTTP usam um valor curto para não travar a requisição)."""
    sp = get_spotify()
    if sp is None:
        return "O Spotify não está autorizado. Autorize em Config → Integrações → Spotify, senhor."
    cmd = (cmd or "").lower().strip().replace(" ", "_")
    try:
        try:
            return _exec(sp, cmd, query, value)
        except Exception as e:
            if not _no_device(e) or cmd in ("now_playing", "track_info", "volume", "shuffle", "pause", "transfer", "transfer_playback", "set_device", "device"):
                raise
            if wake_device(sp, wait=wake_wait) is None:
                return ("Abri o Spotify, mas ele não registrou o dispositivo a tempo, senhor. "
                        "Toque qualquer música nele uma vez e tente novamente.")
            if cmd in ("play", "resume", "play_pause"):
                return "Spotify aberto e reprodução iniciada, senhor."
            return _exec(sp, cmd, query, value)
    except Exception as e:
        logging.error(f"[SPOTIFY] {cmd}: {e}")
        return _friendly_error(e)


def _exec(sp, cmd: str, query: str, value) -> str:
    if True:
        if cmd in ("play", "resume"):
            sp.start_playback()
            return "Música retomada, senhor."
        if cmd == "pause":
            sp.pause_playback()
            return "Música pausada, senhor."
        if cmd == "play_pause":
            state = sp.current_playback()
            if state and state.get("is_playing"):
                sp.pause_playback()
                return "Música pausada, senhor."
            sp.start_playback()
            return "Música retomada, senhor."
        if cmd in ("next", "skip"):
            sp.next_track()
            return "Próxima faixa, senhor."
        if cmd in ("previous", "back"):
            sp.previous_track()
            return "Faixa anterior, senhor."
        if cmd == "volume":
            v = max(0, min(100, int(value if value is not None else 50)))
            sp.volume(v)
            return f"Volume do Spotify em {v}%."
        if cmd == "shuffle":
            sp.shuffle(bool(value))
            return "Modo aleatório " + ("ativado." if value else "desativado.")
        if cmd in ("now_playing", "track_info"):
            info = now_playing()
            if info.get("track"):
                return f"Tocando agora: {info['track']} — {info['artist']}."
            return "Nada tocando no momento, senhor."
        if cmd in ("play_track", "track") and query:
            items = sp.search(q=query, limit=1, type="track")["tracks"]["items"]
            if not items:
                return f"Não encontrei a música '{query}', senhor."
            sp.start_playback(uris=[items[0]["uri"]])
            return f"Tocando {items[0]['name']} — {items[0]['artists'][0]['name']}."
        if cmd in ("play_playlist", "playlist") and query:
            q = query.lower()
            mine = next((p for p in user_playlists() if q in p["name"].lower()), None)
            if mine:
                sp.start_playback(context_uri=mine["uri"])
                return f"Tocando a sua playlist '{mine['name']}', senhor."
            found = (sp.search(q=query, limit=1, type="playlist").get("playlists") or {}).get("items") or []
            found = [p for p in found if p]
            if not found:
                return f"Não encontrei a playlist '{query}', senhor."
            sp.start_playback(context_uri=found[0]["uri"])
            return f"Tocando a playlist '{found[0]['name']}', senhor."
        if cmd in ("transfer", "transfer_playback", "set_device", "device"):
            target_raw = str(value if value is not None and str(value).strip() else query).strip()
            if not target_raw:
                return "Informe qual dispositivo deseja usar, senhor."
            devs = (sp.devices() or {}).get("devices", [])
            target = next((d for d in devs if d.get("id") == target_raw), None)
            if not target:
                target = next((d for d in devs if target_raw.lower() in d.get("name", "").lower()), None)
            target_id = target["id"] if target else target_raw
            target_name = target["name"] if target else "o dispositivo selecionado"
            sp.transfer_playback(device_id=target_id, force_play=True)
            return f"Reprodução transferida para {target_name}, senhor."
        return f"Comando do Spotify desconhecido: {cmd}"


# ───────────────────────── Ferramentas do agente ─────────────────────────
@function_tool()
async def spotify_control(
    context: RunContext,  # type: ignore
    command_name: str,
    query: Optional[str] = None,
    value: Optional[int] = None) -> str:
    """
    Control Spotify playback.
    command_name: 'play', 'pause', 'next', 'previous', 'now_playing', 'volume' (value 0-100),
    'shuffle' (value 1/0), 'play_track' (query = song/artist), 'play_playlist' (query = playlist name),
    'transfer' (query/value = device name or id).
    """
    return await asyncio.to_thread(command, command_name, query or "", value)


@function_tool()
async def list_spotify_devices(context: RunContext) -> str:  # type: ignore
    """
    List available Spotify devices (e.g. computer, smartphone, smart speaker).
    """
    def _run():
        devs = available_devices()
        if not devs:
            return "Nenhum dispositivo Spotify encontrado no momento, senhor. Abra o Spotify em algum aparelho."
        items = []
        for d in devs:
            status = " (ativo agora)" if d["is_active"] else ""
            items.append(f"{d['name']} [{d['type']}]{status}")
        return "Dispositivos Spotify disponíveis: " + "; ".join(items)
    return await asyncio.to_thread(_run)


@function_tool()
async def transfer_spotify_playback(
    context: RunContext,  # type: ignore
    device_name: str) -> str:
    """
    Transfer Spotify music playback to a specific device by name (e.g. 'PC', 'celular', 'sala').
    """
    return await asyncio.to_thread(command, "transfer", device_name)


@function_tool()
async def list_my_playlists(context: RunContext) -> str:  # type: ignore
    """
    List the user's Spotify playlists.
    """
    try:
        lists = await asyncio.to_thread(user_playlists)
        if lists:
            return "Suas playlists: " + "; ".join(f"{p['name']} ({p['tracks']} faixas)" for p in lists[:30])
        if os.path.exists(LOCAL_PLAYLISTS):
            with open(LOCAL_PLAYLISTS, encoding="utf-8") as f:
                local = json.load(f).get("playlists", [])
            return "Playlists locais configuradas: " + "; ".join(p["name"] for p in local)
        return "Não encontrei playlists, senhor."
    except Exception as e:
        return _friendly_error(e)


@function_tool()
async def play_playlist(
    context: RunContext,  # type: ignore
    playlist_name: str) -> str:
    """
    Play one of the user's Spotify playlists by (partial) name.
    """
    return await asyncio.to_thread(command, "play_playlist", playlist_name)


@function_tool()
async def get_playlist_tracks(
    context: RunContext,  # type: ignore
    playlist_name: str,
    limit: int = 10) -> str:
    """
    List tracks from one of the user's playlists.
    """
    def _run():
        sp = get_spotify()
        if sp is None:
            return "O Spotify não está autorizado, senhor."
        pl = next((p for p in user_playlists() if playlist_name.lower() in p["name"].lower()), None)
        if not pl:
            return f"Não encontrei a playlist '{playlist_name}'."
        items = sp.playlist_items(pl["id"], limit=limit).get("items", [])
        tracks = [f"{i['track']['name']} — {i['track']['artists'][0]['name']}" for i in items if i.get("track")]
        return f"Faixas de '{pl['name']}': " + "; ".join(tracks) if tracks else "A playlist está vazia."
    try:
        return await asyncio.to_thread(_run)
    except Exception as e:
        return _friendly_error(e)


@function_tool()
async def diagnose_spotify_scopes(context: RunContext) -> str:  # type: ignore
    """
    Check whether Spotify is authorized and which permissions are missing.
    """
    s = auth_status()
    if not s["configured"]:
        return "As credenciais do Spotify não estão no .env, senhor."
    if not s["authorized"]:
        return "O Spotify não está autorizado. Use Config → Integrações → Autorizar Spotify."
    if s["missing_scopes"]:
        return "Spotify autorizado. Permissões opcionais faltando: " + ", ".join(s["missing_scopes"])
    return "Spotify autorizado com todas as permissões."


# Compatibilidade com código antigo
def _get_spotify():
    return get_spotify()
