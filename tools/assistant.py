"""Ferramentas do Piloto, do histórico, do gasto de IA e do Claude Code (voz)."""
import asyncio

from tools._lk import RunContext, function_tool


def request_pilot(goal: str) -> str:
    """Prepara o Piloto; ele só começa depois que o usuário confirma."""
    import confirmations
    import pilot
    goal = goal.strip()
    if not goal:
        return "Diga o que o Piloto deve fazer."
    if pilot.status()["active"]:
        return "O Piloto já está em uso."
    return confirmations.request("pilot", f"Piloto: usar o mouse e o teclado para\n{goal}\n\n"
                                 "As imagens da janela em uso vão para o Gemini.", {"goal": goal})


def undo_last() -> str:
    """Desfaz a última ação reversível. Mexer em arquivo pede confirmação, como na edição."""
    import action_log
    import confirmations
    last = action_log.last_undoable()
    if not last:
        return "Não há nada recente que eu possa desfazer."
    if action_log.is_file_edit(last["id"]):
        return confirmations.request("undo", f"Desfazer: {last['detail']}", {"id": last["id"]})
    return f"{last['detail']}: {action_log.undo(last['id'])}"


def history_text(limit: int = 10) -> str:
    import action_log
    items = action_log.recent(max(1, min(int(limit), 30)))
    if not items:
        return "Ainda não há ações registradas."
    return "\n".join(f"- {a['at'][5:16]} {a['tool']}: {a['detail']}"
                     f"{' [desfeita]' if a['undone'] else '' if a['ok'] else ' [falhou]'}" for a in items)


@function_tool()
async def start_pilot(context: RunContext, goal: str) -> str:  # type: ignore
    """
    Pilot mode: operate the PC with mouse and keyboard, step by step, to reach a goal in apps or websites.
    Use only when the user asks for the pilot or for a multi-step task on screen with no dedicated tool.
    It starts after the user taps Confirm. Write the goal completely, in Portuguese.
    """
    return await asyncio.to_thread(request_pilot, goal)


@function_tool()
async def stop_pilot(context: RunContext) -> str:  # type: ignore
    """
    Stop Pilot mode immediately.
    """
    import pilot
    return await asyncio.to_thread(pilot.stop)


@function_tool()
async def get_action_history(context: RunContext, limit: int = 10) -> str:  # type: ignore
    """
    List the latest actions Jarvis performed.
    """
    return await asyncio.to_thread(history_text, limit)


@function_tool()
async def undo_last_action(context: RunContext) -> str:  # type: ignore
    """
    Undo the last reversible action (memory, reminder, profile or file edit). File edits need the user to tap Confirm.
    """
    return await asyncio.to_thread(undo_last)


@function_tool()
async def get_ai_costs(context: RunContext) -> str:  # type: ignore
    """
    Estimated AI spending this month, by task, and the monthly limit.
    """
    import cost_tracker
    return await asyncio.to_thread(cost_tracker.summary)


@function_tool()
async def get_claude_sessions(context: RunContext) -> str:  # type: ignore
    """
    Show what the Claude Code sessions on this PC are doing (working, waiting for the user or finished).
    """
    import claude_watch
    return await asyncio.to_thread(claude_watch.summary)
