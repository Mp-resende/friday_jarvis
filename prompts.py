"""Instruções do J.A.R.V.I.S montadas a partir das configurações editáveis (settings.py)."""
from timezone_utils import get_now_brasilia

_STYLE = {
    "conciso": "Responda em no máximo 1-2 frases curtas e diretas.",
    "equilibrado": "Responda de forma objetiva, com até 3-4 frases quando necessário.",
    "detalhado": "Pode dar respostas completas e explicativas quando o assunto pedir.",
}

_DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]

_PROJECTS_GUIDE = (
    "PROJETOS DO USUÁRIO: cada um tem sua ferramenta control_* (as ações estão na descrição dela). "
    "Para saber o que está aberto, parado ou disponível, chame get_projects_status. "
    "Peça confirmação antes de gastar moedas ou listar cartas no FIFA (galeria_comprar/galeria_revender) "
    "e só então envie 'confirmado': true."
)


_PROJECTS_GUIDE_TEXT = (
    "PROJETOS DO USUÁRIO: use control_project para abrir, fechar e comandar cada um, e get_projects_status para ver "
    "quais estão abertos. Compras e revendas no FIFA e fechar o CAD só saem quando o usuário tocar em Confirmar."
)


def memory_context(max_memories: int = 15) -> str:
    """Perfil + memórias recentes para o assistente já começar a conversa 'lembrando'."""
    try:
        from tools.base import user_profile, recent_memories
        prof = user_profile()
        mems = recent_memories(max_memories, "user")
        learned = recent_memories(max_memories, "auto")
    except Exception:
        return ""
    parts = []
    if prof:
        parts.append("Perfil do usuário:\n" + "\n".join(f"- {k}: {v}" for k, v in prof.items()))
    if mems:
        parts.append("Memórias permanentes recentes:\n" + "\n".join(f"- {m}" for m in mems))
    if learned:
        parts.append("Aprendido em conversas anteriores (mais recente primeiro; em conflito, vale o mais recente):\n"
                     + "\n".join(f"- {m}" for m in learned))
    return "\n\n".join(parts)


def build_instructions(cfg: dict, channel: str = "voice", include_memory: bool = True) -> str:
    a = cfg["assistant"]
    now = get_now_brasilia()
    title = a.get("user_title") or "senhor"
    lines = [
        f"Você é {a['name']}, o assistente pessoal de IA de {a['user_name']}, inspirado no JARVIS do Homem de Ferro.",
        f"Personalidade: {a['personality']}. Trate o usuário como '{title}'.",
        f"Idioma: responda sempre em {a.get('language', 'pt-BR')}.",
        _STYLE.get(a.get("response_style"), _STYLE["conciso"]),
        f"Agora: {_DIAS[now.weekday()]}, {now.strftime('%d/%m/%Y %H:%M')} (Brasília). Cidade padrão: {a.get('city')}.",
        "Use as ferramentas sempre que precisar de dados reais ou executar ações; nunca invente resultados.",
        "Quando o usuário contar algo importante sobre si ou pedir para lembrar, salve com save_memory.",
        "Antes de dizer que não sabe algo pessoal do usuário, consulte search_memories.",
    ]
    if channel == "voice":
        lines += [
            _PROJECTS_GUIDE,
            "Você está falando por voz: não use markdown, listas, emojis nem leia links ou códigos em voz alta.",
            "FEEDBACK IMEDIATO: Sempre que você for executar uma busca na web, consulta externa, leitura de arquivos ou tarefa que possa levar mais de 1 segundo, fale PRIMEIRO uma frase curta e natural (ex: 'Verificando isso agora, senhor...', 'Deixe-me pesquisar...', 'Só um momento...') para que o usuário ouça sua resposta imediatamente sem silêncio.",
            "Nunca fique em silêncio absoluto esperando uma ferramenta terminar.",
            "Se a resposta tiver conteúdo longo (código, links, tabelas), use send_to_telegram_handoff e fale só um resumo.",
            "Confirme ações destrutivas antes de executar. E-mails, edições de código, o Piloto e fechaduras/portões só saem quando o usuário tocar em Confirmar no painel ou no Telegram.",
        ]
    elif channel == "chat":
        lines.append("Você está no chat escrito do painel: pode usar markdown leve (negrito, listas, blocos de código).")
    elif channel == "telegram":
        lines.append("Você está no Telegram: use mensagens curtas e Markdown simples.")
    if channel in ("chat", "telegram"):
        lines.append(_PROJECTS_GUIDE_TEXT)
    if a.get("extra_instructions"):
        lines.append("Instruções adicionais do usuário: " + a["extra_instructions"].strip())

    try:
        import settings as _settings
        vocab = _settings.parse_custom_vocabulary(a.get("custom_vocabulary"))
        if vocab:
            lines.append("Vocabulário e termos próprios do usuário (respeite exatamente esta grafia): " + ", ".join(vocab))
    except Exception:
        pass

    if a.get("active_window_context", True) and channel in ("voice", "chat"):
        try:
            from tools.system import get_active_window_info
            win = get_active_window_info()
            if win.get("title") or win.get("process"):
                lines.append(
                    f"Contexto atual da tela — aplicativo em foco: {win.get('process') or 'desconhecido'} "
                    f"| janela: '{win.get('title') or ''}' (categoria: {win.get('category', 'other')})."
                )
        except Exception:
            pass

    text = "\n".join(lines)
    if include_memory:
        mem = memory_context()
        if mem:
            text += "\n\n" + mem
    return text


# Compatibilidade com imports antigos
AGENT_INSTRUCTION = "Você é JARVIS, o mordomo de IA inspirado no Homem de Ferro. Responda em português, de forma concisa."
SESSION_INSTRUCTION = "Responda com extrema brevidade e elegância."
