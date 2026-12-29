"""Controle dos projetos pelo painel e por texto (chat e Telegram). A voz usa as ferramentas control_* direto.

Ações que gastam moedas ou podem perder desenho não salvo só rodam depois que o usuário confirma.
"""
import asyncio
import json
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from timezone_utils import get_now_brasilia
from tools import project_info
from tools.base import db_connect
from tools.process_supervisor import get_all_projects_status, load_manifest, start_project, stop_project, stop_requested_at

logger = logging.getLogger("jarvis.projects")

# O bot do FIFA recebe a ação crua pelo socket: aqui só passa o que está nesta lista
_FIFA_ACTIONS = {"start", "shutdown", "get_status", "open_packages", "run_dme_queue", "run_daily_dmes", "stop_task",
                 "clear_dme_queue", "add_dme", "inspect", "go_to_favorites", "diagnostico", "galeria_clube",
                 "galeria_sondar", "galeria_simular", "galeria_ranking", "galeria_comprar", "galeria_revender"}
_CAD = {"cadcraft", "solidcraft"}
_ONLY_OPEN_CLOSE = {"gerador_solar", "copiloto"}
_READ_ACTIONS = {"status", "get_status", "stats", "carteira", "screener_status", "scheduler_status", "analisar",
                 "artilharia", "ultimas_partidas", "info", "inspect", "commands", "ping"}


def _params(extra_data: str) -> dict:
    if not extra_data:
        return {}
    data = json.loads(extra_data)
    if not isinstance(data, dict):
        raise ValueError("extra_data precisa ser um objeto JSON")
    return data


def is_read_only(project: str, action: str) -> bool:
    action = (action or "").strip().lower()
    return action in _READ_ACTIONS and not (project == "fifa_bot" and action == "inspect")


def _confirm_summary(project: str, action: str, p: dict) -> str | None:
    """Texto do pedido de confirmação, ou None se a ação pode rodar direto."""
    if project == "fifa_bot" and action == "galeria_comprar":
        teto = f"{p['teto']:,}".replace(",", ".")
        return f"FIFA Bot: comprar cartas do conjunto {p['set_id']} (nota {p['alvo']}), gastando até {teto} moedas."
    if project == "fifa_bot" and action == "galeria_revender":
        return ("FIFA Bot: listar cartas para revenda "
                + ("aceitando prejuízo." if p.get("liquidar") or p.get("prejuizo") else "sem prejuízo."))
    if project in _CAD and (action == "stop" or p.get("restart")):
        return f"Fechar o {project}. O que não foi salvo no desenho aberto se perde."
    return None


def execute(project: str, action: str, p: dict) -> str:
    """Executa sem perguntar. Use `control` a partir do modelo."""
    if project == "fifa_bot":
        from tools.fifa_adapter import execute_fifa_action
        return asyncio.run(execute_fifa_action(action, p))
    if project == "bot_clubs":
        from tools.clubs_adapter import execute_clubs_action
        return asyncio.run(execute_clubs_action(action, p))
    if project == "analise_quant":
        from tools.quant_adapter import execute_quant_action, quant_get_status
        return asyncio.run(quant_get_status() if action == "status" else execute_quant_action(action, p))
    if project == "pomodoro":
        from tools.pomodoro import control_pomodoro, get_pomodoro_status
        if action == "status":
            return asyncio.run(get_pomodoro_status(None))
        return asyncio.run(control_pomodoro(None, action, p.get("tarefa"), p.get("categoria")))
    if project in _ONLY_OPEN_CLOSE:
        if action == "status":
            info = get_all_projects_status()[project]
            return f"{info['name']} está {'aberto' if info['running'] else 'fechado'}."
        if action not in ("start", "stop"):
            return f"Ação '{action}' não disponível. Use status, start ou stop."
        return (start_project if action == "start" else stop_project)(project)[1]
    if project == "api_clubs":
        from tools.api_clubs_adapter import execute_api_clubs_action as run
    elif project == "cadcraft":
        from tools.cadcraft_adapter import execute_cadcraft_action as run
    elif project == "solidcraft":
        from tools.solidcraft_adapter import execute_solidcraft_action as run
    else:
        return f"Projeto desconhecido: {project}."
    return json.dumps(run(action, p), ensure_ascii=False)


def control(project: str, action: str, extra_data: str = "") -> str:
    project, action = (project or "").strip().lower(), (action or "").strip().lower()
    try:
        p = _params(extra_data)
        if project == "fifa_bot":
            if action not in _FIFA_ACTIONS:
                return f"Ação '{action}' não disponível para o FIFA Bot por aqui."
            p.pop("confirmado", None)  # quem confirma é o usuário, no botão
            p.pop("confirm", None)
            if action == "galeria_comprar":
                # Sem valores assumidos: a confirmação mostra exatamente o que será gasto
                if not all(p.get(k) for k in ("set_id", "alvo", "teto")):
                    return "Para comprar, informe set_id, alvo e teto de moedas."
                p = {"set_id": int(p["set_id"]), "alvo": str(p["alvo"])[:1].upper(), "teto": int(p["teto"])}
    except (ValueError, TypeError) as e:
        return f"extra_data inválido: {e}"
    summary = _confirm_summary(project, action, p)
    if summary:
        import confirmations
        return confirmations.request("project", summary, {"project": project, "action": action, "params": p})
    return execute(project, action, p)


def run_confirmed(payload: dict) -> str:
    import action_log
    project, action, p = payload["project"], payload["action"], dict(payload["params"])
    if project == "fifa_bot":
        p["confirmado"] = True
    result = execute(project, action, p)
    action_log.record(project, action, result)
    return result


def status_text() -> str:
    report = get_all_projects_status()
    return "\n".join(f"{'🟢' if i['running'] else '⚪'} {i['name']}" for i in report.values()) or "Nenhum projeto cadastrado."


# ───────────────────────── aba Projetos do painel ─────────────────────────
# Atalhos que aparecem com o projeto aberto: ação, rótulo e aviso antes de rodar (vazio = roda direto)
QUICK = {
    "fifa_bot": [("run_daily_dmes", "DMEs diários", "Rodar os DMEs diários agora?"), ("stop_task", "Parar tarefa", "")],
    "pomodoro": [("start", "Iniciar foco", ""), ("pause", "Pausar", "")],
    "analise_quant": [("run_screener", "Rodar varredura", "")],
    "api_clubs": [("sync", "Sincronizar com a EA", "")],
}
# O dado que resume o projeto parado, em uma linha. Sem ele, vale a descrição
_BRIEF = {"fifa_bot": "Piloto", "bot_clubs": "Última partida", "analise_quant": "Última varredura",
          "api_clubs": "Dados da EA de", "gerador_solar": "Último projeto"}
_START_LIMIT = {"solidcraft": 900}  # compila antes de abrir
_starts: dict[str, float] = {}


def _state(key: str, running: bool) -> str:
    if running:
        _starts.pop(key, None)
        return "running"
    if key not in _starts:
        return "stopped"
    return "starting" if time.time() - _starts[key] < _START_LIMIT.get(key, 60) else "failed"


def _seen() -> dict[str, str]:
    """Hora do último erro que o usuário marcou como visto, por projeto."""
    with db_connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS project_error_seen (project TEXT PRIMARY KEY, at TEXT NOT NULL)")
        return dict(conn.execute("SELECT project, at FROM project_error_seen").fetchall())


def mark_seen(project: str, at: str) -> str:
    """Esconde os erros até `at`, a hora que estava na tela. Um erro mais novo volta a aparecer."""
    if project not in load_manifest():
        raise ValueError("projeto desconhecido")
    if not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", at):
        raise ValueError("hora do erro inválida")
    at = max(at, _seen().get(project, ""))
    with db_connect() as conn:
        conn.execute("INSERT OR REPLACE INTO project_error_seen (project, at) VALUES (?,?)", (project, at))
    return "Erro marcado como visto."


def _open_page(proj: dict) -> tuple[bool, str]:
    """Abre a página no navegador deste PC: o endereço é local e não abriria no celular."""
    url = str(proj.get("url") or "")
    if not proj.get("web_page") or not re.match(r"https?://", url):
        raise ValueError("este projeto não tem página")
    os.startfile(url)
    return True, f"Abri o {proj['name']} no navegador do computador."


def overview() -> dict:
    """Tudo da aba Projetos: um cartão por projeto, com os problemas primeiro, e os alertas do topo."""
    report, manifest = get_all_projects_status(), load_manifest()
    since = project_info.started_at(manifest, {k for k, i in report.items() if i["running"]})
    code, seen = project_info.code_status(manifest), _seen()

    def card(key: str) -> dict:
        info, proj = report[key], manifest[key]
        try:
            error = project_info.last_error(proj)
        except Exception as e:
            logger.warning(f"Registro de {key} ilegível: {type(e).__name__}: {e}")
            error = None
        if error and error["at"] <= seen.get(key, ""):
            error = None
        facts = project_info.facts(key, info["running"])
        brief = next((f"{k}: {v}" for k, v in facts if k == _BRIEF.get(key)), proj.get("description", ""))
        return {"id": key, "name": info["name"], "description": proj.get("description", ""),
                "state": _state(key, info["running"]), "since": since.get(key), "error": error,
                "facts": facts, "brief": brief, "code": code.get(key), "has_log": bool(proj.get("log")),
                "close_warning": "O que não foi salvo no desenho aberto se perde." if key in _CAD else "",
                "has_page": info["running"] and bool(proj.get("web_page")),
                "can_restart": info["running"] and key not in _CAD,
                "actions": [{"id": a, "label": label, "confirm": ask} for a, label, ask in QUICK.get(key, [])
                            if a != "stop_task" or project_info.task_running(key)] if info["running"] else []}
    with ThreadPoolExecutor(max_workers=9) as pool:
        cards = list(pool.map(card, report))
    order = {"failed": 0, "starting": 1, "running": 2, "stopped": 3}
    cards.sort(key=lambda p: order[p["state"]])
    return {"projects": cards, "alerts": _alerts(cards, code)}


def _alerts(cards: list[dict], code: dict) -> list[dict]:
    """Erros (vermelho) primeiro; depois o que só existe neste PC (amarelo)."""
    bad, warn = [], []
    for c in cards:
        if c["state"] == "failed":
            bad.append({"level": "bad", "id": c["id"], "project": c["name"], "text": "Não abriu.", "at": None})
        if c["error"]:
            bad.append({"level": "bad", "id": c["id"], "project": c["name"], "text": project_info.simple_error(c["error"]["text"]), "at": c["error"]["at"]})
    for key, name in [("jarvis", "Jarvis")] + [(c["id"], c["name"]) for c in cards]:
        risk = project_info.code_risk(code.get(key))
        if risk:
            warn.append({"level": "warn", "project": name, "text": risk, "at": None})
    return bad + warn


def _restart(project: str, wait: float = 15) -> tuple[bool, str]:
    ok, msg = stop_project(project)
    end = time.time() + wait
    while ok and get_all_projects_status()[project]["running"]:
        if time.time() > end:
            return False, "Ele ainda está fechando. Tente abrir de novo em instantes."
        time.sleep(0.5)
    return start_project(project) if ok else (ok, msg)


def panel_action(project: str, action: str) -> tuple[bool, str]:
    """Clique do próprio usuário no painel: abrir, fechar, reiniciar, ver a página ou um dos atalhos de QUICK."""
    import action_log
    if project not in load_manifest():
        raise ValueError("projeto desconhecido")
    if action == "restart" and project in _CAD:
        raise ValueError("o CAD não reinicia por aqui, para não perder o desenho")
    if action in ("open", "restart"):
        ok, msg = (start_project if action == "open" else _restart)(project)
        if ok:
            _starts[project] = time.time()
    elif action == "close":
        ok, msg = stop_project(project)
        _starts.pop(project, None)
    elif action == "browse":
        ok, msg = _open_page(load_manifest()[project])
    elif action in {a for a, _, _ in QUICK.get(project, [])}:
        ok, msg = True, execute(project, action, {})
        if msg.startswith("{"):  # os adaptadores mais novos respondem em JSON
            data = json.loads(msg)
            ok = data.get("status") != "error"
            msg = data.get("message") or ("Feito." if ok else "Não deu certo.")
    else:
        raise ValueError("ação desconhecida")
    action_log.record(project, action, msg, ok)
    return ok, msg


# ───────────────────────── aviso de projeto que fechou sozinho ─────────────────────────
class ClosedWatch:
    """Descobre os projetos com `notify_closed` que fecharam sem ninguém pedir ao Jarvis.

    Só avisa do que viu aberto, e na segunda checagem seguida: reiniciar rápido não gera aviso.
    """
    STOP_MARGIN = 120  # segundos: o pedido de fechar pode vir antes da última vez em que ele foi visto aberto

    def __init__(self):
        self.seen: dict[str, float] = {}
        self.missed: dict[str, int] = {}

    def check(self) -> list[tuple[str, str]]:
        """Projeto e texto de cada aviso. Ele se repete até `done`, para não se perder se o envio falhar."""
        manifest, report, now, out = load_manifest(), get_all_projects_status(), time.time(), []
        for key, info in report.items():
            proj = manifest.get(key) or {}
            if not proj.get("notify_closed"):
                continue
            if info["running"]:
                self.seen[key] = now
                self.missed.pop(key, None)
            elif key in self.seen:
                self.missed[key] = self.missed.get(key, 0) + 1
                if self.missed[key] < 2:
                    continue
                if stop_requested_at(key) >= self.seen[key] - self.STOP_MARGIN:
                    self.done(key)
                else:
                    out.append((key, self._text(info["name"], proj, self.seen[key])))
        return out

    def done(self, key: str) -> None:
        self.seen.pop(key, None)
        self.missed.pop(key, None)

    @staticmethod
    def _text(name: str, proj: dict, seen: float) -> str:
        when = datetime.fromtimestamp(seen, get_now_brasilia().tzinfo)
        text = f"⚠️ {name} fechou, e não foi pelo Jarvis. Estava aberto até {when:%H:%M}."
        try:
            error = project_info.last_error(proj)
        except Exception:
            error = None
        # Só o erro de perto do fechamento: um antigo daria uma causa errada
        if error and error["at"] >= (when - timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S"):
            text += f"\nÚltimo erro: {project_info.simple_error(error['text'])}"
        return text
