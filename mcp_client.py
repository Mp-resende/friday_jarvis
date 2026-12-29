"""
mcp_client.py — Cliente MCP (Model Context Protocol) plugável para o J.A.R.V.I.S.

Lê servidores configurados em `mcp_servers.json`, descobre ferramentas via JSON-RPC 2.0
(transportes `stdio` e `http`/Streamable HTTP) e expõe dinamicamente:
  - RawFunctionTools do LiveKit para o agente de voz (`get_livekit_mcp_tools`)
  - Callables Python tipados para o chat/Telegram (`get_chat_mcp_tools`)
"""
import asyncio
import inspect
import json
import logging
import os
import re
import threading
from typing import Any, Callable, Optional

import httpx

logger = logging.getLogger("jarvis.mcp")

_HERE = os.path.dirname(os.path.abspath(__file__))
MCP_CONFIG_FILE = os.path.join(_HERE, "mcp_servers.json")
MCP_PROTOCOL_VERSION = "2024-11-05"

_lock = threading.Lock()
_cached_tools: list[dict] = []
_server_status: dict[str, dict] = {}
_loaded = False


def load_mcp_config() -> dict:
    """Carrega `mcp_servers.json` retornando sempre um dicionário com `mcpServers`."""
    if not os.path.exists(MCP_CONFIG_FILE):
        return {"mcpServers": {}}
    try:
        with open(MCP_CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("mcpServers"), dict):
            return data
    except Exception as e:
        logger.warning(f"[MCP] Erro ao ler {MCP_CONFIG_FILE}: {e}")
    return {"mcpServers": {}}


def save_mcp_config(data: dict) -> dict:
    """Persiste `mcp_servers.json` de forma atômica."""
    if not isinstance(data, dict) or not isinstance(data.get("mcpServers"), dict):
        raise ValueError("Formato inválido: esperado objeto com chave 'mcpServers'.")
    tmp = MCP_CONFIG_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, MCP_CONFIG_FILE)
    return data


def _sanitize_name(server_name: str, tool_name: str) -> str:
    raw = f"mcp_{server_name}_{tool_name}"
    clean = re.sub(r"[^a-zA-Z0-9_]", "_", raw)
    return clean[:64]


def _format_mcp_result(result: Any) -> str:
    if isinstance(result, dict):
        content = result.get("content")
        if isinstance(content, list):
            parts = []
            for item in content:
                if isinstance(item, dict):
                    if item.get("type") == "text":
                        parts.append(str(item.get("text", "")))
                    else:
                        parts.append(json.dumps(item, ensure_ascii=False))
                else:
                    parts.append(str(item))
            text = "\n".join(p for p in parts if p).strip()
            if result.get("isError"):
                return f"Erro MCP: {text or 'falha desconhecida'}"
            return text or json.dumps(result, ensure_ascii=False)
        return json.dumps(result, ensure_ascii=False)
    return str(result)


async def _stdio_rpc_session(server_cfg: dict, requests_list: list[tuple[str, dict]], timeout: float = 15.0) -> list[Any]:
    """Abre sessão MCP stdio efêmera, inicializa, executa chamadas e encerra o processo com segurança."""
    command = server_cfg.get("command")
    if not command:
        raise ValueError("Servidor stdio sem 'command'.")
    args = [str(a) for a in (server_cfg.get("args") or [])]
    env = os.environ.copy()
    for k, v in (server_cfg.get("env") or {}).items():
        env[str(k)] = str(v)
    cwd = server_cfg.get("cwd") or _HERE

    proc = await asyncio.create_subprocess_exec(
        command,
        *args,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
        cwd=cwd,
    )

    req_id = 0

    async def _send(payload: dict) -> None:
        assert proc.stdin is not None
        line = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        proc.stdin.write(line)
        await proc.stdin.drain()

    async def _read_response(expected_id: int) -> Any:
        assert proc.stdout is not None
        deadline = asyncio.get_running_loop().time() + timeout
        while True:
            rem = deadline - asyncio.get_running_loop().time()
            if rem <= 0:
                raise TimeoutError(f"Timeout aguardando resposta MCP (id={expected_id}).")
            line_bytes = await asyncio.wait_for(proc.stdout.readline(), timeout=rem)
            if not line_bytes:
                err_txt = ""
                if proc.stderr:
                    try:
                        err_txt = (await asyncio.wait_for(proc.stderr.read(), timeout=0.5)).decode("utf-8", errors="ignore")
                    except Exception:
                        pass
                raise RuntimeError(f"Servidor MCP encerrou stdout inesperadamente. {err_txt[:300]}")
            line = line_bytes.decode("utf-8", errors="ignore").strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("id") == expected_id:
                if "error" in msg and msg["error"]:
                    raise RuntimeError(f"MCP error: {msg['error']}")
                return msg.get("result")

    try:
        req_id += 1
        await _send({
            "jsonrpc": "2.0",
            "id": req_id,
            "method": "initialize",
            "params": {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "friday-jarvis", "version": "1.0.0"},
            },
        })
        await _read_response(req_id)
        await _send({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})

        outputs = []
        for method, params in requests_list:
            req_id += 1
            await _send({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}})
            outputs.append(await _read_response(req_id))
        return outputs
    finally:
        try:
            if proc.stdin:
                proc.stdin.close()
            if proc.returncode is None:
                proc.terminate()
                try:
                    await asyncio.wait_for(proc.wait(), timeout=2.0)
                except asyncio.TimeoutError:
                    proc.kill()
        except Exception:
            pass


def _parse_http_json_or_sse(resp: httpx.Response, expected_id: int) -> Any:
    ctype = (resp.headers.get("content-type") or "").lower()
    if "text/event-stream" in ctype:
        for line in resp.text.splitlines():
            line = line.strip()
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if not payload or payload == "[DONE]":
                continue
            try:
                msg = json.loads(payload)
                if msg.get("id") == expected_id:
                    if "error" in msg and msg["error"]:
                        raise RuntimeError(f"MCP error: {msg['error']}")
                    return msg.get("result")
            except ValueError:
                continue
        raise RuntimeError("Resposta SSE MCP sem resultado correspondente.")
    msg = resp.json()
    if isinstance(msg, dict) and "error" in msg and msg["error"]:
        raise RuntimeError(f"MCP error: {msg['error']}")
    return msg.get("result") if isinstance(msg, dict) else msg


async def _http_rpc_session(server_cfg: dict, requests_list: list[tuple[str, dict]], timeout: float = 15.0) -> list[Any]:
    """Executa sessão MCP via HTTP / Streamable HTTP (JSON-RPC sobre POST)."""
    url = str(server_cfg.get("url") or "").strip()
    if not url:
        raise ValueError("Servidor HTTP MCP sem 'url'.")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    for k, v in (server_cfg.get("headers") or {}).items():
        headers[str(k)] = str(v)

    req_id = 1
    async with httpx.AsyncClient(timeout=timeout) as client:
        init_payload = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": "initialize",
            "params": {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "friday-jarvis", "version": "1.0.0"},
            },
        }
        r_init = await client.post(url, headers=headers, json=init_payload)
        r_init.raise_for_status()
        sid = r_init.headers.get("Mcp-Session-Id") or r_init.headers.get("mcp-session-id")
        if sid:
            headers["Mcp-Session-Id"] = sid
        _parse_http_json_or_sse(r_init, req_id)

        try:
            await client.post(url, headers=headers, json={"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        except Exception:
            pass

        outputs = []
        for method, params in requests_list:
            req_id += 1
            resp = await client.post(url, headers=headers, json={"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}})
            resp.raise_for_status()
            outputs.append(_parse_http_json_or_sse(resp, req_id))
        return outputs


async def _run_server_rpc(server_cfg: dict, requests_list: list[tuple[str, dict]], timeout: float = 15.0) -> list[Any]:
    transport = (server_cfg.get("transport") or ("http" if server_cfg.get("url") else "stdio")).lower()
    if transport in ("http", "streamable-http", "sse"):
        return await _http_rpc_session(server_cfg, requests_list, timeout=timeout)
    return await _stdio_rpc_session(server_cfg, requests_list, timeout=timeout)


async def call_mcp_tool_async(server_name: str, tool_name: str, arguments: Optional[dict] = None) -> str:
    """Executa uma ferramenta em um servidor MCP configurado."""
    cfg = load_mcp_config()
    srv = cfg.get("mcpServers", {}).get(server_name)
    if not srv or not srv.get("enabled", True):
        return f"Servidor MCP '{server_name}' não encontrado ou desativado."
    try:
        res_list = await _run_server_rpc(srv, [("tools/call", {"name": tool_name, "arguments": arguments or {}})], timeout=25.0)
        return _format_mcp_result(res_list[0] if res_list else {})
    except Exception as e:
        logger.error(f"[MCP] Erro ao chamar {server_name}.{tool_name}: {e}")
        return f"Falha ao executar ferramenta MCP {server_name}.{tool_name}: {e}"


def call_mcp_tool_sync(server_name: str, tool_name: str, arguments: Optional[dict] = None) -> str:
    """Versão síncrona segura para chamadas do chat/API."""
    try:
        asyncio.get_running_loop()
        # Se já existe event loop nesta thread, roda em thread isolada
        out: dict = {}

        def _runner():
            out["res"] = asyncio.run(call_mcp_tool_async(server_name, tool_name, arguments))

        t = threading.Thread(target=_runner, daemon=True)
        t.start()
        t.join(timeout=30)
        return out.get("res", "Timeout ao executar ferramenta MCP.")
    except RuntimeError:
        return asyncio.run(call_mcp_tool_async(server_name, tool_name, arguments))


async def _discover_all_async() -> tuple[list[dict], dict[str, dict]]:
    cfg = load_mcp_config()
    servers = cfg.get("mcpServers", {})
    discovered: list[dict] = []
    status_map: dict[str, dict] = {}

    for srv_name, srv_cfg in servers.items():
        if not isinstance(srv_cfg, dict):
            continue
        transport = (srv_cfg.get("transport") or ("http" if srv_cfg.get("url") else "stdio")).lower()
        if not srv_cfg.get("enabled", False):
            status_map[srv_name] = {
                "name": srv_name,
                "enabled": False,
                "status": "disabled",
                "transport": transport,
                "tools": [],
                "error": None,
            }
            continue
        try:
            res_list = await _run_server_rpc(srv_cfg, [("tools/list", {})], timeout=12.0)
            tools_raw = (res_list[0] or {}).get("tools", []) if res_list else []
            names = []
            for t in tools_raw:
                t_name = t.get("name")
                if not t_name:
                    continue
                schema = t.get("inputSchema") or {"type": "object", "properties": {}}
                if "type" not in schema:
                    schema["type"] = "object"
                if "properties" not in schema:
                    schema["properties"] = {}
                discovered.append({
                    "server": srv_name,
                    "original_name": t_name,
                    "full_name": _sanitize_name(srv_name, t_name),
                    "description": t.get("description") or f"MCP tool {t_name} from {srv_name}",
                    "input_schema": schema,
                })
                names.append(t_name)
            status_map[srv_name] = {
                "name": srv_name,
                "enabled": True,
                "status": "connected",
                "transport": transport,
                "tools": names,
                "error": None,
            }
            logger.info(f"[MCP] Servidor '{srv_name}' conectado ({len(names)} ferramenta(s)).")
        except Exception as e:
            logger.warning(f"[MCP] Falha ao descobrir servidor '{srv_name}': {e}")
            status_map[srv_name] = {
                "name": srv_name,
                "enabled": True,
                "status": "error",
                "transport": transport,
                "tools": [],
                "error": str(e),
            }
    return discovered, status_map


def discover_mcp_tools(force_reload: bool = False) -> list[dict]:
    """Retorna a lista de ferramentas MCP descobertas (com cache em memória)."""
    global _cached_tools, _server_status, _loaded
    with _lock:
        if _loaded and not force_reload:
            return list(_cached_tools)

    try:
        try:
            asyncio.get_running_loop()
            box: dict = {}

            def _run():
                box["res"] = asyncio.run(_discover_all_async())

            th = threading.Thread(target=_run, daemon=True)
            th.start()
            th.join(timeout=20)
            tools_list, st_map = box.get("res", ([], {}))
        except RuntimeError:
            tools_list, st_map = asyncio.run(_discover_all_async())
    except Exception as e:
        logger.error(f"[MCP] Erro na descoberta: {e}")
        tools_list, st_map = [], {}

    with _lock:
        _cached_tools = tools_list
        _server_status = st_map
        _loaded = True
    return list(tools_list)


def get_mcp_status(force_reload: bool = False) -> dict:
    """Retorna status consolidado dos servidores MCP configurados."""
    tools = discover_mcp_tools(force_reload=force_reload)
    with _lock:
        servers = list(_server_status.values())
    return {
        "config_file": MCP_CONFIG_FILE,
        "servers": servers,
        "total_tools": len(tools),
    }


def get_livekit_mcp_tools(force_reload: bool = False) -> list:
    """Constrói RawFunctionTools do LiveKit para todas as ferramentas MCP ativas."""
    if os.environ.get("JARVIS_LIGHT_TOOLS") == "1":
        return []
    from tools._lk import function_tool, RunContext

    specs = discover_mcp_tools(force_reload=force_reload)
    out = []
    for spec in specs:
        srv = spec["server"]
        orig = spec["original_name"]
        raw_schema = {
            "name": spec["full_name"],
            "description": f"[MCP:{srv}] {spec['description']}"[:1024],
            "parameters": spec["input_schema"],
        }

        async def _caller(raw_arguments: dict[str, Any], context: RunContext, _s=srv, _t=orig) -> str:  # type: ignore
            return await call_mcp_tool_async(_s, _t, raw_arguments)

        _caller.__name__ = spec["full_name"]
        out.append(function_tool(_caller, raw_schema=raw_schema))
    return out


_JSON_TYPE_MAP = {
    "string": str,
    "integer": int,
    "number": float,
    "boolean": bool,
}


def get_chat_mcp_tools(force_reload: bool = False) -> list[Callable]:
    """Constrói callables Python com assinatura dinâmica para Gemini AFC e Groq."""
    specs = discover_mcp_tools(force_reload=force_reload)
    callables: list[Callable] = []
    for spec in specs:
        srv = spec["server"]
        orig = spec["original_name"]
        schema = spec["input_schema"] or {}
        props = schema.get("properties") or {}
        required = set(schema.get("required") or [])

        params = []
        annotations: dict[str, Any] = {"return": str}
        for pname, pdef in props.items():
            if not pname.isidentifier():
                continue
            jtype = pdef.get("type", "string")
            if isinstance(jtype, list):
                jtype = next((x for x in jtype if x != "null"), "string")
            ptype = _JSON_TYPE_MAP.get(jtype, str)
            annotations[pname] = ptype
            default = inspect.Parameter.empty if pname in required else None
            params.append(inspect.Parameter(pname, inspect.Parameter.POSITIONAL_OR_KEYWORD, default=default, annotation=ptype))

        def _make_fn(_s: str, _t: str, _full: str, _doc: str, _params: list, _ann: dict):
            def _fn(*args, **kwargs) -> str:
                bound = _fn.__signature__.bind(*args, **kwargs)
                bound.apply_defaults()
                clean_args = {k: v for k, v in bound.arguments.items() if v is not None}
                return call_mcp_tool_sync(_s, _t, clean_args)

            _fn.__name__ = _full
            _fn.__doc__ = _doc
            _fn.__annotations__ = _ann
            _fn.__signature__ = inspect.Signature(parameters=_params, return_annotation=str)  # type: ignore
            return _fn

        callables.append(
            _make_fn(srv, orig, spec["full_name"], f"[MCP:{srv}] {spec['description']}"[:1024], params, annotations)
        )
    return callables
