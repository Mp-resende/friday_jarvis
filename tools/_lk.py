"""
Ponte para o decorator do LiveKit.

O agente de voz precisa do `function_tool` real. A API do painel e o bot do Telegram só chamam
as funções diretamente — para eles (JARVIS_LIGHT_TOOLS=1) usamos um decorator vazio e evitamos
carregar o livekit.agents inteiro, que levava segundos a cada inicialização.
"""
import os

if os.environ.get("JARVIS_LIGHT_TOOLS") == "1":
    class RunContext:  # noqa: D401 - apenas marcador de tipo
        pass

    def function_tool(*args, **kwargs):
        if args and callable(args[0]):
            return args[0]
        return lambda f: f
else:
    from livekit.agents import function_tool, RunContext  # noqa: F401
