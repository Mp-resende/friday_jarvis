"""
Groq Client — Integração com a API gratuita da Groq (GPT-OSS 120B e 20B).
Utilizado como fallback automático de alto desempenho para texto/chat/ferramentas.
"""
import os
import json
import inspect
import logging
from typing import List, Dict, Any, Callable, Optional
import requests

from api_manager import get_groq_api_key

logger = logging.getLogger("jarvis.groq")

GROQ_DEFAULT_MODEL = "openai/gpt-oss-120b"
GROQ_FAST_MODEL = "openai/gpt-oss-20b"
GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"


def _function_to_openai_schema(fn: Callable) -> Dict[str, Any]:
    """Converte uma função Python com type hints e docstring para o schema de ferramenta OpenAI/Groq."""
    sig = inspect.signature(fn)
    doc = inspect.getdoc(fn) or f"Função {fn.__name__}"
    properties = {}
    required = []

    type_map = {
        str: "string",
        int: "integer",
        float: "number",
        bool: "boolean",
    }

    for name, param in sig.parameters.items():
        if name in ("self", "cls", "context"):
            continue
        p_type = type_map.get(param.annotation, "string")
        prop_def: Dict[str, Any] = {"type": p_type}
        properties[name] = prop_def
        if param.default is inspect.Parameter.empty:
            required.append(name)

    return {
        "type": "function",
        "function": {
            "name": fn.__name__,
            "description": doc[:1024],
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        },
    }


def call_groq_chat(
    messages: List[Dict[str, str]],
    system_instruction: str = "",
    tools: Optional[List[Callable]] = None,
    model: str = GROQ_DEFAULT_MODEL,
    temperature: float = 0.3,
    max_tokens: int = 1024,
    max_tool_turns: int = 5,
) -> Dict[str, Any]:
    """Executa chat completion na Groq com suporte a function calling (ferramentas).
    Retorna {'reply': str, 'model': str}."""
    api_key = get_groq_api_key()
    if not api_key:
        raise RuntimeError("GROQ_API_KEY não configurada no .env")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    # Monta histórico de mensagens
    groq_messages: List[Dict[str, Any]] = []
    if system_instruction:
        groq_messages.append({"role": "system", "content": system_instruction})

    for m in messages:
        role = m.get("role", "user")
        if role == "model":
            role = "assistant"
        groq_messages.append({"role": role, "content": str(m.get("content", ""))})

    # Mapeamento de ferramentas
    tools_map: Dict[str, Callable] = {}
    tools_schema: Optional[List[Dict[str, Any]]] = None

    if tools:
        tools_map = {fn.__name__: fn for fn in tools}
        tools_schema = [_function_to_openai_schema(fn) for fn in tools]

    candidate_models = [model]
    if model != GROQ_FAST_MODEL:
        candidate_models.append(GROQ_FAST_MODEL)

    last_error = None
    for target_model in candidate_models:
        try:
            turns = 0
            while turns < max_tool_turns:
                turns += 1
                payload: Dict[str, Any] = {
                    "model": target_model,
                    "messages": groq_messages,
                    "temperature": temperature,
                    # O raciocínio do GPT-OSS conta no limite: folga para a resposta não sair cortada
                    "max_completion_tokens": max(max_tokens, 2048),
                    "reasoning_effort": "low",
                }
                if tools_schema:
                    payload["tools"] = tools_schema
                    payload["tool_choice"] = "auto"

                resp = requests.post(GROQ_API_URL, headers=headers, json=payload, timeout=30)
                if resp.status_code != 200:
                    err_msg = f"Groq API {resp.status_code}: {resp.text[:300]}"
                    raise RuntimeError(err_msg)

                data = resp.json()
                import cost_tracker
                used = data.get("usage") or {}
                cost_tracker.record(f"groq/{target_model}", used.get("prompt_tokens", 0), used.get("completion_tokens", 0))
                choice = data["choices"][0]
                message = choice.get("message", {})
                groq_messages.append({k: message[k] for k in ("role", "content", "tool_calls") if message.get(k)})

                # Se houver tool_calls solicitadas pelo modelo
                tool_calls = message.get("tool_calls")
                if tool_calls and tools_map:
                    for tc in tool_calls:
                        func_call = tc.get("function", {})
                        fn_name = func_call.get("name")
                        fn_args_raw = func_call.get("arguments", "{}")
                        try:
                            fn_args = json.loads(fn_args_raw) if isinstance(fn_args_raw, str) else fn_args_raw
                        except Exception:
                            fn_args = {}

                        logger.info(f"[GROQ_TOOL] Chamando ferramenta '{fn_name}' com args: {fn_args}")
                        fn = tools_map.get(fn_name)
                        if fn:
                            try:
                                result = fn(**fn_args)
                            except Exception as e:
                                result = f"Erro ao executar {fn_name}: {e}"
                        else:
                            result = f"Ferramenta desconhecida: {fn_name}"

                        groq_messages.append({
                            "role": "tool",
                            "tool_call_id": tc.get("id"),
                            "name": fn_name,
                            "content": str(result),
                        })
                    continue  # Próxima iteração para o modelo formular a resposta final

                # Sem tool calls: resposta final em texto
                content = (message.get("content") or "").strip()
                if content:
                    return {"reply": content, "model": f"groq/{target_model}"}

            # Se excedeu turnos de ferramentas
            final_content = (groq_messages[-1].get("content") or "").strip()
            return {"reply": final_content or "Concluído.", "model": f"groq/{target_model}"}

        except Exception as e:
            logger.warning(f"[GROQ] Falha no modelo {target_model}: {e}")
            last_error = e

    raise RuntimeError(f"Falha ao chamar Groq: {last_error}")
