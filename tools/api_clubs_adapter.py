"""
api_clubs_adapter.py - Adaptador de Controle para FC27 Clubs API & PWA (EA FC Clubs)

Permite ao Jarvis monitorar estatísticas do clube (MVL ES), consultar artilharia,
últimas partidas e disparar sincronizações com a API da EA Sports.
Opera de forma híbrida: lê diretamente do SQLite local para latência < 5ms
e aciona a API REST (porta 8000) para operações de sync.
"""

import json
import logging
import os
import sqlite3
import urllib.request
import urllib.error
from pathlib import Path
from typing import Dict, Any, Optional, List

from tools.process_supervisor import (
    is_port_open,
    start_project,
    stop_project,
    load_manifest
)

logger = logging.getLogger(__name__)

DEFAULT_CLUB_ID = "682077"
DEFAULT_DB_PATH = os.getenv(
    "API_CLUBS_DB_PATH",
    str(Path.home() / "Desktop" / "Programação" / "API_Clubs" / "fc27-clubs" / "data" / "fc27_clubs.db"),
)
API_BASE_URL = "http://127.0.0.1:8000"


def _get_db_connection() -> Optional[sqlite3.Connection]:
    """Retorna uma conexão read-only com o banco SQLite do FC27 Clubs."""
    manifest = load_manifest().get("api_clubs") or {}
    db_path = manifest.get("db_path", DEFAULT_DB_PATH)
    if not os.path.exists(db_path):
        return None
    try:
        # uri=True with ?mode=ro allows safe concurrent reading
        uri = f"file:{os.path.abspath(db_path).replace(os.sep, '/')}?mode=ro"
        con = sqlite3.connect(uri, uri=True, timeout=2.0)
        con.row_factory = sqlite3.Row
        return con
    except Exception as e:
        logger.warning(f"Erro ao conectar com fc27_clubs.db: {e}")
        return None


def get_api_clubs_status(club_id: str = DEFAULT_CLUB_ID) -> Dict[str, Any]:
    """
    Retorna o status do servidor FC27 Clubs e um resumo da campanha do clube.
    Latência média: < 5ms.
    """
    api_online = is_port_open(8000)
    res: Dict[str, Any] = {
        "api_online": api_online,
        "club_id": club_id,
        "club_name": "MVL ES",
        "season_summary": None
    }

    con = _get_db_connection()
    if con:
        try:
            row = con.execute(
                "SELECT * FROM club_overall_stats WHERE club_id = ? LIMIT 1",
                (club_id,)
            ).fetchone()
            if row:
                res["season_summary"] = {
                    "games_played": row["games_played"],
                    "wins": row["wins"],
                    "ties": row["ties"],
                    "losses": row["losses"],
                    "goals_scored": row["goals"],
                    "goals_conceded": row["goals_against"],
                    "skill_rating": row["skill_rating"],
                    "division": row["best_division"],
                    "unbeaten_streak": row["unbeaten_streak"]
                }
        except Exception as e:
            res["db_error"] = str(e)
        finally:
            con.close()

    return res


def get_api_clubs_artilharia(club_id: str = DEFAULT_CLUB_ID, limit: int = 5) -> List[Dict[str, Any]]:
    """Retorna os principais artilheiros e garçons do clube."""
    con = _get_db_connection()
    if not con:
        return []

    try:
        query = """
            SELECT 
                playername,
                SUM(goals) as total_goals,
                SUM(assists) as total_assists,
                COUNT(DISTINCT match_id) as matches_count,
                ROUND(AVG(rating), 1) as avg_rating
            FROM player_match_stats
            WHERE club_id = ?
            GROUP BY playername
            ORDER BY total_goals DESC, total_assists DESC
            LIMIT ?
        """
        rows = con.execute(query, (club_id, limit)).fetchall()
        return [
            {
                "player": r["playername"],
                "goals": r["total_goals"],
                "assists": r["total_assists"],
                "matches": r["matches_count"],
                "avg_rating": r["avg_rating"]
            }
            for r in rows
        ]
    except Exception as e:
        logger.warning(f"Erro ao consultar artilharia: {e}")
        return []
    finally:
        con.close()


def get_api_clubs_ultimas_partidas(club_id: str = DEFAULT_CLUB_ID, limit: int = 5) -> List[Dict[str, Any]]:
    """Retorna o histórico das últimas partidas disputadas pelo clube."""
    con = _get_db_connection()
    if not con:
        return []

    try:
        query = """
            SELECT 
                m.match_id,
                m.played_at,
                m.club_a_id,
                m.club_b_id,
                m.club_a_goals,
                m.club_b_goals,
                m.dnf,
                ca.name as club_a_name,
                cb.name as club_b_name
            FROM matches m
            LEFT JOIN clubs ca ON m.club_a_id = ca.club_id
            LEFT JOIN clubs cb ON m.club_b_id = cb.club_id
            WHERE m.club_a_id = ? OR m.club_b_id = ?
            ORDER BY m.played_at DESC
            LIMIT ?
        """
        rows = con.execute(query, (club_id, club_id, limit)).fetchall()
        partidas = []
        for r in rows:
            is_club_a = str(r["club_a_id"]) == str(club_id)
            meus_gols = r["club_a_goals"] if is_club_a else r["club_b_goals"]
            gols_adv = r["club_b_goals"] if is_club_a else r["club_a_goals"]
            adv_nome = (r["club_b_name"] or r["club_b_id"]) if is_club_a else (r["club_a_name"] or r["club_a_id"])
            
            if meus_gols > gols_adv:
                resultado = "Vitória"
            elif meus_gols == gols_adv:
                resultado = "Empate"
            else:
                resultado = "Derrota"

            partidas.append({
                "match_id": r["match_id"],
                "data": r["played_at"],
                "adversario": adv_nome,
                "placar": f"{meus_gols} x {gols_adv}",
                "resultado": resultado,
                "dnf": bool(r["dnf"])
            })
        return partidas
    except Exception as e:
        logger.warning(f"Erro ao consultar últimas partidas: {e}")
        return []
    finally:
        con.close()


def sync_api_clubs(endpoint: str = "season", club_id: str = DEFAULT_CLUB_ID) -> Dict[str, Any]:
    """
    Aciona a sincronização de dados via API REST na porta 8000.
    endpoint pode ser: 'season' ou 'matches'
    """
    if not is_port_open(8000):
        return {
            "status": "error",
            "message": "Servidor FC27 Clubs offline (porta 8000 fechada). Inicie o serviço antes de sincronizar."
        }

    url = f"{API_BASE_URL}/clubs/{club_id}/{endpoint}/sync"
    try:
        req = urllib.request.Request(url, method="POST", data=b"{}")
        req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=10.0) as response:
            data = json.loads(response.read().decode("utf-8"))
            return {"status": "ok", "url": url, "response": data}
    except Exception as e:
        return {"status": "error", "message": f"Falha na sincronização: {e}"}


def execute_api_clubs_action(action: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Ponto de entrada unificado para controle do FC27 Clubs.
    Ações suportadas:
      - 'status': status do servidor e estatísticas gerais
      - 'artilharia': ranking de gols e assistências
      - 'ultimas_partidas': lista dos últimos confrontos
      - 'sync': sincronização de temporada ou partidas
      - 'start': inicia o serviço via iniciar.bat
      - 'stop': encerra processos na porta 8000
    """
    params = params or {}
    act = (action or "").strip().lower()
    club_id = str(params.get("club_id", DEFAULT_CLUB_ID))

    if act == "status":
        return get_api_clubs_status(club_id)

    elif act in ("artilharia", "top_scorers", "ranking"):
        limit = int(params.get("limit", 5))
        ranking = get_api_clubs_artilharia(club_id, limit)
        return {"club_id": club_id, "artilharia": ranking}

    elif act in ("ultimas_partidas", "partidas", "jogos", "historico"):
        limit = int(params.get("limit", 5))
        jogos = get_api_clubs_ultimas_partidas(club_id, limit)
        return {"club_id": club_id, "partidas": jogos}

    elif act in ("sync", "sincronizar", "atualizar"):
        target = params.get("target", "season")
        return sync_api_clubs(target, club_id)

    elif act == "start":
        ok, msg = start_project("api_clubs")
        return {"status": "ok" if ok else "error", "message": msg}

    elif act == "stop":
        ok, msg = stop_project("api_clubs")
        return {"status": "ok" if ok else "error", "message": msg}

    else:
        return {
            "status": "error",
            "message": f"Ação desconhecida '{action}'. Use status, artilharia, ultimas_partidas, sync, start ou stop."
        }
