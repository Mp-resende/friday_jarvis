"""O que a aba Projetos mostra de cada projeto: o que ele fez, o último erro, desde quando roda e a situação do código.

Só lê o que os projetos já gravam. Nada aqui abre, fecha ou altera um projeto.
"""
import asyncio
import json
import logging
import os
import re
import sqlite3
import subprocess
import threading
import time
from collections import deque
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psutil

from timezone_utils import get_now_brasilia
from tools.process_supervisor import load_manifest, window_processes
from validator import redact_secrets

logger = logging.getLogger("jarvis.projects")
ROOT = Path(__file__).resolve().parent.parent
Facts = list[tuple[str, str]]


def _now() -> datetime:
    return get_now_brasilia().replace(tzinfo=None)


def _num(n) -> str:
    return f"{int(n or 0):,}".replace(",", ".")


def _day(iso: str) -> str:
    return "/".join(reversed(iso[:10].split("-")))


def _read_db(path):
    return closing(sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True, timeout=2))


# ───────────────────────── o que ele fez ─────────────────────────
def _facts_fifa(running: bool) -> Facts:
    from tools.fifa_adapter import FIFA_DIR, execute_fifa_action
    out = [("Agora", asyncio.run(execute_fifa_action("get_status", auto_start=False)))] if running else []
    state = FIFA_DIR / "data" / "piloto" / "estado.json"
    if state.is_file():
        last = json.loads(state.read_text(encoding="utf-8")).get("ultimo_resumo")
        out += [("Piloto", last)] if last else []
    return out


def task_running(key: str) -> bool:
    """Há tarefa que dê para parar? Na dúvida, sim: o botão de parar não pode sumir por falha de leitura."""
    if key != "fifa_bot":
        return True
    from tools.fifa_adapter import send_fifa_socket_command
    try:
        res = asyncio.run(send_fifa_socket_command({"action": "get_status"}))
        return (res.get("data") or {}).get("automation_active") is not False
    except Exception as e:
        logger.warning(f"Tarefa do {key} desconhecida: {type(e).__name__}: {e}")
        return True


def _facts_clubs(running: bool) -> Facts:
    from tools.clubs_adapter import STATS_PATH, is_clubs_bot_active
    stats = json.loads(STATS_PATH.read_text(encoding="utf-8"))
    sessions = [(datetime.strptime(s["date"], "%d/%m/%Y").date(), s) for s in stats.get("sessions", []) if s.get("date")]
    today = _now().date()

    def total(since):
        got = [s for d, s in sessions if d >= since]
        games = sum(s.get("matches") or 0 for s in got)
        return (f"{games} {'partida' if games == 1 else 'partidas'}, {_num(sum(s.get('real_coins') or 0 for s in got))} moedas, "
                f"{_num(sum(s.get('real_xp') or 0 for s in got))} XP")
    out = [("Agora", "Jogando" if is_clubs_bot_active() else "Aguardando comando")] if running else []
    out += [("Hoje", total(today)), ("7 dias", total(today - timedelta(days=6)))]
    played = [d for d, s in sessions if s.get("matches")]
    return out + ([("Última partida", max(played).strftime("%d/%m/%Y"))] if played else [])


def _facts_quant(running: bool) -> Facts:
    from tools.quant_adapter import QUANT_DB_PATH, latest_signals
    _, data = latest_signals()
    n = len(data.get("sinais", []))
    out = [("Última varredura", f"{_day(data['data_geracao'])}, {n} {'sinal' if n == 1 else 'sinais'}"
            if data.get("data_geracao") else "Nenhuma")]
    with _read_db(QUANT_DB_PATH) as conn:
        cfg = conn.execute("SELECT scheduler_ativo, scheduler_horario FROM config LIMIT 1").fetchone()
        opened = conn.execute("SELECT COUNT(*) FROM posicoes WHERE status IN ('aberta','aberto')").fetchone()[0]
    out.append(("Posições abertas", str(opened)))
    return out + ([("Rotina diária", f"Ativa, às {cfg[1]}" if cfg[0] else "Pausada")] if cfg else [])


def _facts_pomodoro(running: bool) -> Facts:
    if not running:
        return []
    from tools.pomodoro import get_pomodoro_status
    return [("Agora", asyncio.run(get_pomodoro_status(None)))]


def _facts_api_clubs(running: bool) -> Facts:
    from tools.api_clubs_adapter import get_api_clubs_status
    s = get_api_clubs_status()["season_summary"]
    out = [("Campanha", f"{s['wins']} vitórias, {s['ties']} empates e {s['losses']} derrotas")] if s else []
    with _read_db(load_manifest()["api_clubs"]["db_path"]) as conn:
        row = conn.execute("SELECT MAX(finished_at) FROM ingest_runs WHERE status='success'").fetchone()
    if row and row[0]:
        when = datetime.fromisoformat(row[0].replace("Z", "+00:00"))
        when = (when if when.tzinfo else when.replace(tzinfo=timezone.utc)).astimezone(get_now_brasilia().tzinfo)
        out.append(("Dados da EA de", when.strftime("%d/%m/%Y %H:%M")))
    return out


def _facts_gerador(running: bool) -> Facts:
    folder = Path(load_manifest()["gerador_solar"]["dir"]) / "projetos_gerados"
    done = [(datetime.fromtimestamp(d.stat().st_mtime), d.name) for d in folder.iterdir()
            if d.is_dir() and not re.fullmatch(r"[0-9a-f]{8}", d.name)] if folder.is_dir() else []  # sem os testes sem nome
    if not done:
        return []
    when, name = max(done)
    month = sum(1 for d, _ in done if (d.year, d.month) == (_now().year, _now().month))
    return [("Último projeto", f"{name}, em {when:%d/%m/%Y}"), ("Neste mês", f"{month} de {len(done)} projetos")]


FACTS = {"fifa_bot": _facts_fifa, "bot_clubs": _facts_clubs, "analise_quant": _facts_quant,
         "pomodoro": _facts_pomodoro, "api_clubs": _facts_api_clubs, "gerador_solar": _facts_gerador}


def facts(key: str, running: bool) -> Facts:
    try:
        return FACTS[key](running) if key in FACTS else []
    except Exception as e:
        logger.warning(f"Dados de {key} indisponíveis: {type(e).__name__}: {e}")
        return [("Dados", "Não consegui ler os dados deste projeto.")]


# ───────────────────────── registro e último erro ─────────────────────────
_DATED = re.compile(r"^(\d{4}-\d\d-\d\d)[ T](\d\d:\d\d:\d\d)\S*\s*(.*)")
_LEVEL = re.compile(r"^[\s|-]*(?:[\w.]+\s+-\s+)?(?:ERROR|CRITICAL)\b[\s|:-]*(.*)")


def _tail(path, size: int = 300_000) -> list[str]:
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - size))
        return f.read().decode("utf-8", errors="replace").splitlines()


def log_lines(proj: dict, n: int = 150) -> list[str]:
    """Últimas linhas do registro do projeto, sem segredos."""
    path = proj.get("log")
    return [redact_secrets(line) for line in _tail(path)[-n:]] if path and os.path.isfile(path) else []


def last_error(proj: dict, hours: int = 24) -> dict | None:
    """Erro mais recente do registro nas últimas `hours` horas. `log_only_errors`: toda linha com data é um erro."""
    path = proj.get("log")
    if not path or not os.path.isfile(path):
        return None
    limit, found = _now() - timedelta(hours=hours), None
    waiting = False  # o erro veio sem texto: vale a próxima linha com conteúdo
    for line in _tail(path):
        m = _DATED.match(line)
        if not m:
            if waiting and line.strip() and not line.startswith("Traceback"):
                found["text"], waiting = line.strip(), False
            continue
        waiting = False
        level = _LEVEL.match(m[3])
        text = m[3] if proj.get("log_only_errors") else level[1] if level else None
        if text is not None and datetime.fromisoformat(f"{m[1]} {m[2]}") >= limit:
            found = {"at": f"{m[1]} {m[2]}", "text": text.strip() or "Erro sem descrição"}
            waiting = not text.strip()
    if found:
        found["text"] = redact_secrets(found["text"])[:220]
    return found


def _no_price(m) -> str:
    n, unit = int(m[2] or 0), {"d": ("dia", "dias"), "mo": ("mês", "meses"), "y": ("ano", "anos")}.get(m[3])
    since = "" if not unit else f" no último {unit[0]}" if n == 1 else f" nos últimos {n} {unit[1]}"
    return f"Sem preço de {m[1]}{since}"


# Erros comuns dos projetos em linguagem simples. Vale a primeira que casar; o texto original fica nos Detalhes
_SIMPLE = [(re.compile(rx), out) for rx, out in (
    (r"([\w^]+)(?:\.SA)?'?\]?: possibly delisted(?:.*period=(\d+)(d|mo|y)\b)?", _no_price),
    (r"DME '([^']+)' interrompido por segurança.*sem_resposta", r"DME '\1' interrompido: a EA não respondeu"),
    (r"DME '([^']+)' interrompido por segurança", r"DME '\1' interrompido por segurança"),
    (r"DME '([^']+)' não existe mais", r"O DME '\1' não existe mais no Web App"),
    (r"DME '([^']+)' não encontrado", r"Não achei o DME '\1' no Web App"),
    (r"página de montagem do DME", "Não consegui abrir a montagem do DME"),
    (r"não preencheu o elenco", "O construtor da EA não preencheu o elenco"),
    (r"Limite de (\d+) falhas", r"\1 falhas seguidas: o bot pulou para o próximo DME"),
    (r"browser has been closed|Chrome encerrado|Chrome parou|navegador perdida", "O navegador do bot fechou no meio da tarefa"),
    (r"Não foi possível carregar o Web App", "Não consegui entrar no Web App da EA"),
    (r"checagem do Web App falhou", "Rotina bloqueada: a EA mudou o Web App"),
    (r"Erro EA (\d+)", r"A EA recusou um pedido (erro \1)"),
    (r"Max retries exceeded|getaddrinfo|ConnectionError|ConnectTimeout", "Falha de conexão com um serviço da internet"),
    (r"Timeout \d+ms exceeded|TimeoutError", "Uma etapa demorou demais e foi cancelada"),
)]


def simple_error(text: str) -> str:
    """O erro em uma frase curta. O que não é conhecido passa como está, sem os símbolos do começo."""
    for rx, out in _SIMPLE:
        m = rx.search(text)
        if m:
            return out(m) if callable(out) else m.expand(out)
    return re.sub(r"^[^\w'\"(\[$]+", "", text) or text


# ───────────────────────── desde quando roda ─────────────────────────
def _python_processes() -> list[tuple[float, str, str]]:
    """Início, nome e comando. Só dos candidatos: ler o comando de todos os processos do PC leva segundos."""
    out = []
    for p in psutil.process_iter(["name"]):
        name = (p.info["name"] or "").lower()
        if name.startswith("python") or "upzinautoplay" in name:
            try:
                out.append((p.create_time(), name, " ".join(p.cmdline()).lower()))
            except psutil.Error:
                pass
    return out


def started_at(manifest: dict, running: set[str]) -> dict[str, float]:
    """Hora de início (epoch) dos projetos abertos."""
    if not running:
        return {}
    try:
        ports = {c.laddr.port: c.pid for c in psutil.net_connections("tcp") if c.status == psutil.CONN_LISTEN and c.pid}
    except psutil.Error:
        ports = {}
    out = {}
    procs = None
    for key in running:
        proj = manifest[key]
        pid = ports.get(proj.get("port"))
        try:
            if pid is None:
                if proj.get("process_name"):
                    times = [p.create_time() for p in window_processes(proj["process_name"])]
                else:
                    procs = _python_processes() if procs is None else procs
                    args, folder = (proj.get("args") or "").lower(), str(proj.get("dir") or "").lower()
                    times = [t for t, n, cmd in procs if (args and args in cmd) or (proj.get("mutex_gui") and folder and folder in cmd)
                             or (key == "bot_clubs" and "upzinautoplay" in n)]
                if times:
                    out[key] = min(times)
            else:
                out[key] = psutil.Process(pid).create_time()
        except psutil.Error:
            pass
    return out


# ───────────────────────── código ─────────────────────────
CODE_TTL = 300
_code: dict[str, dict] = {}
_code_at = 0.0
_code_lock = threading.Lock()


def _git(folder: str, *args: str) -> str | None:
    try:
        r = subprocess.run(["git", "--no-optional-locks", "-C", folder, *args], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.stdout.strip() if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def read_code(proj: dict) -> dict:
    """Versão, último commit e o que ainda não foi para o GitHub (pela última sincronização feita no PC)."""
    folder, out = proj.get("dir") or "", {"git": False, "version": ""}
    file = proj.get("version_file")
    if file and os.path.isfile(os.path.join(folder, file)):
        found = re.search(r"\d+\.\d+\.\d+", Path(folder, file).read_text(encoding="utf-8-sig", errors="replace"))
        out["version"] = found[0] if found else ""
    # Só a própria pasta: sem isso o git subiria até achar o repositório de outra
    if not os.path.exists(os.path.join(folder, ".git")):
        return {**out, "unversioned": True} if os.path.isdir(folder) else out
    status = _git(folder, "status", "--porcelain=v2", "--branch")
    if status is None:
        return out
    lines = status.splitlines()
    head = dict(line[2:].split(" ", 1) for line in lines if line.startswith("# branch.") and " " in line[2:])
    ahead = re.match(r"\+(\d+)", head.get("branch.ab", ""))
    at, _, subject = (_git(folder, "log", "-1", "--format=%ct|%s") or "|").partition("|")
    out.update(git=True, branch=head.get("branch.head", ""), changed=sum(1 for line in lines if not line.startswith("#")),
               ahead=int(ahead[1]) if ahead else 0, tracked="branch.ab" in head, remote=bool(_git(folder, "remote")),
               commit_at=int(at) if at else None, commit=redact_secrets(subject)[:120])
    if not out["version"]:
        found = re.match(r"v(\d+\.\d+\.\d+)", subject)
        out["version"] = found[1] if found else ""
    return out


def _refresh_code(targets: dict):
    global _code_at
    try:
        for key, proj in targets.items():
            _code[key] = read_code(proj)
        _code_at = time.time()
    except Exception:
        logger.exception("Falha ao ler a situação do código")
        _code_at = time.time()
    finally:
        _code_lock.release()


def code_status(manifest: dict) -> dict[str, dict]:
    """O que já se sabe do código. O git roda em segundo plano, para a tela nunca esperar por ele."""
    if time.time() - _code_at > CODE_TTL and _code_lock.acquire(blocking=False):
        threading.Thread(target=_refresh_code, args=({**manifest, "jarvis": {"dir": str(ROOT)}},), daemon=True).start()
    return dict(_code)


def code_risk(code: dict | None) -> str:
    """Aviso quando o trabalho só existe neste PC."""
    if not code:
        return ""
    if not code["git"]:
        return "A pasta não tem controle de versão: não há histórico nem cópia no GitHub." if code.get("unversioned") else ""
    if not code["remote"]:
        return "O código só existe neste PC: não há repositório no GitHub ligado a ele."
    return "" if code["tracked"] else f"A versão atual ({code['branch']}) nunca foi enviada ao GitHub."
