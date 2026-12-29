"""
Clubs Adapter — Adaptador de controle do EA FC Clubs Bot para o Jarvis.
Monitoramento instantâneo via Win32 Named Mutexes, leitura de estatísticas e gestão de processos.
"""

import json
import logging
import os
import subprocess
from pathlib import Path
from typing import Dict, Any, Tuple, Optional
import psutil

from tools.process_supervisor import is_mutex_active, start_project

logger = logging.getLogger("ClubsAdapter")

CLUBS_DIR = Path(os.getenv("BOT_CLUBS_PATH", str(Path.home() / "Desktop" / "Programação" / "bot_clubs")))
CONFIG_PATH = CLUBS_DIR / "config.json"
STATS_PATH = CLUBS_DIR / "stats_history.json"

MUTEX_GUI = "Local\\UpzinAutoplay_GUI_Mutex"
MUTEX_BOT = "Local\\UpzinAutoplay_Bot_Mutex"


def is_clubs_gui_open() -> bool:
    """Verifica se a interface gráfica do Clubs Bot está aberta (em < 0.5ms)."""
    return is_mutex_active(MUTEX_GUI)


def is_clubs_bot_active() -> bool:
    """Verifica se o motor de automação do bot está jogando/em partida (em < 0.5ms)."""
    return is_mutex_active(MUTEX_BOT)


def find_clubs_processes() -> list[int]:
    """Localiza os PIDs pertencentes à pasta do bot_clubs."""
    pids = []
    my_pid = os.getpid()
    clubs_dir_str = str(CLUBS_DIR).lower()

    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        if p.info["pid"] == my_pid:
            continue
        pname = (p.info["name"] or "").lower()
        if pname not in ("python.exe", "pythonw.exe", "upzinautoplay.exe", "cmd.exe"):
            continue
        try:
            cmd = " ".join(p.info["cmdline"] or []).lower()
            if "-c" in cmd and "process_iter" in cmd:
                continue
            if clubs_dir_str in cmd or "bot_clubs" in cmd or "upzinautoplay" in pname:
                pids.append(p.info["pid"])
        except Exception:
            pass
    return pids


def stop_clubs() -> Tuple[bool, str]:
    """Encerra a interface e o motor do bot do Clubs sem afetar outros programas."""
    pids = find_clubs_processes()
    if not pids and not is_clubs_gui_open() and not is_clubs_bot_active():
        return True, "O bot do Clubs já está fechado."
    from tools.process_supervisor import mark_stop_requested
    mark_stop_requested("bot_clubs")

    killed_any = False
    errors = []
    for pid in pids:
        try:
            res = subprocess.run(
                f"taskkill /F /T /PID {pid}",
                shell=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                timeout=5
            )
            if res.returncode == 0:
                killed_any = True
            else:
                errors.append(f"PID {pid}: {(res.stderr or '').strip() or res.returncode}")
        except Exception as e:
            logger.error(f"Erro ao matar PID {pid} do Clubs: {e}")
            errors.append(f"PID {pid}: {e}")

    if killed_any:
        return True, "Clubs Bot encerrado com sucesso, senhor."
    return False, f"Falha ao encerrar o Clubs Bot ({'; '.join(errors) or 'processos não respondem'})."


def get_clubs_status() -> str:
    """Retorna um resumo de voz do estado atual, configuração e estatísticas do Clubs Bot."""
    gui_open = is_clubs_gui_open()
    bot_active = is_clubs_bot_active()

    # Leitura da configuração
    cfg = {}
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f)
        except Exception:
            pass

    modo = cfg.get("IN_MATCH_MODE", "RATING_FARMER")
    posicao = cfg.get("POSITION_MODE", "DEFENSIVE")

    # Leitura do histórico de partidas
    total_matches = 0
    total_xp = 0
    ultimas_partidas = 0
    if STATS_PATH.exists():
        try:
            with open(STATS_PATH, "r", encoding="utf-8") as f:
                stats = json.load(f)
                total_matches = stats.get("total_matches_all_time", 0)
                total_xp = stats.get("total_real_xp_all_time", 0)
                sessions = stats.get("sessions", [])
                if sessions:
                    ultimas_partidas = sessions[0].get("matches", 0)
        except Exception:
            pass

    if not gui_open and not bot_active:
        return (
            f"O Clubs Bot está fechado no momento, senhor. "
            f"No histórico constam {total_matches} partidas disputadas e {total_xp:,} XP acumulados. "
            f"Posso abri-lo se desejar."
        )

    estado = "jogando ativamente" if bot_active else "interface aberta aguardando comando"
    return (
        f"Clubs Bot está {estado} no modo {modo} ({posicao}). "
        f"Total de {total_matches} partidas no histórico ({total_xp:,} XP acumulados)."
    )


def update_clubs_mode(modo: str) -> str:
    """Atualiza o modo de partida no config.json (ex: RATING_FARMER ou AFK_XP)."""
    modo_norm = modo.upper().strip()
    if not CONFIG_PATH.exists():
        return "Arquivo de configuração do Clubs Bot não encontrado."

    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)

        cfg["IN_MATCH_MODE"] = modo_norm

        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=4)

        return f"Modo do Clubs Bot alterado com sucesso para {modo_norm}."
    except Exception as e:
        logger.error(f"Erro ao salvar config do Clubs: {e}")
        return f"Falha ao atualizar modo do Clubs Bot: {str(e)}"


async def execute_clubs_action(action: str, params: Optional[dict] = None) -> str:
    """Despachante principal de ações do Clubs Bot para o Jarvis."""
    params = params or {}
    action = action.lower().strip()

    if action in ("status", "get_status"):
        return get_clubs_status()

    if action in ("start", "iniciar", "open", "abrir"):
        if is_clubs_gui_open():
            return "A interface do Clubs Bot já está aberta na tela, senhor."
        started, msg = start_project("bot_clubs")
        return "Iniciando a interface do Clubs Bot em segundo plano, senhor." if started else f"Não foi possível iniciar o Clubs Bot: {msg}"

    if action in ("stop", "parar", "shutdown", "fechar", "sair"):
        ok, msg = stop_clubs()
        return msg

    if action in ("set_mode", "modo"):
        modo = params.get("modo") or params.get("mode") or "RATING_FARMER"
        return update_clubs_mode(modo)

    if action in ("stats", "relatorio", "historico"):
        if STATS_PATH.exists():
            try:
                with open(STATS_PATH, "r", encoding="utf-8") as f:
                    stats = json.load(f)
                    total = stats.get("total_matches_all_time", 0)
                    xp = stats.get("total_real_xp_all_time", 0)
                    coins = stats.get("total_real_coins_all_time", 0)
                    return f"Relatório Clubs: {total} partidas jogadas, {xp:,} XP e {coins:,} moedas conquistadas."
            except Exception:
                pass
        return "Não foi possível ler o histórico de estatísticas do Clubs."

    return f"Ação '{action}' não reconhecida para o Clubs Bot."
