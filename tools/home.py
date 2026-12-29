"""Casa inteligente pelo Home Assistant (API REST local).

Precisa de HOME_ASSISTANT_URL e HOME_ASSISTANT_TOKEN (Config → Chaves). Luzes, tomadas, clima etc. são
imediatos; fechaduras, alarme, portões, scripts e afins só depois da confirmação do usuário.
"""
import asyncio
import logging
import os
import re
import unicodedata

import requests

from tools._lk import RunContext, function_tool

_DIRECT = {"light", "switch", "fan", "climate", "media_player", "cover", "scene", "input_boolean", "humidifier", "vacuum"}
_SENSITIVE = {"lock", "alarm_control_panel", "script", "automation", "button", "valve", "siren", "water_heater"}
_SAFE_COVERS = {"curtain", "blind", "shade", "shutter", "awning", "window"}
_SENSITIVE_NAME = re.compile(r"\b(portao|portoes|garagem|porta|fechadura|alarme|cerca|gate|garage|door|lock|alarm|forno|"
                             r"fogao|oven|stove|aquecedor|heater|bomba|servidor|roteador)\b")
_SENSORS = {"sensor", "binary_sensor", "weather", "person"}
_ON_OFF = {"ligar": "turn_on", "desligar": "turn_off", "alternar": "toggle"}
_ACTIONS = {
    "lock": {"trancar": "lock", "destrancar": "unlock"},
    "cover": {"abrir": "open_cover", "fechar": "close_cover", "parar": "stop_cover"},
    "valve": {"abrir": "open_valve", "fechar": "close_valve"},
    "alarm_control_panel": {"ligar": "alarm_arm_away", "desligar": "alarm_disarm"},
    "vacuum": {"ligar": "start", "parar": "stop", "desligar": "return_to_base"},
    "scene": {"ligar": "turn_on"},
    "button": {"ligar": "press"},
    "media_player": {**_ON_OFF, "tocar": "media_play", "pausar": "media_pause"},
}
_VALUES = {  # ação: (domínio, serviço, campo, mínimo, máximo)
    "brilho": ("light", "turn_on", "brightness_pct", 0, 100),
    "temperatura": ("climate", "set_temperature", "temperature", 10, 32),
    "volume": ("media_player", "volume_set", "volume_level", 0, 100),
    "posicao": ("cover", "set_cover_position", "position", 0, 100),
    "cor": ("light", "turn_on", "color_name", None, None),
}
_COLORS = {"azul": "blue", "vermelho": "red", "verde": "green", "amarelo": "yellow", "branco": "white", "roxo": "purple",
           "rosa": "pink", "laranja": "orange"}
NOT_SET = ("O Home Assistant ainda não está configurado. Em Config → Chaves, preencha o endereço "
           "(ex.: http://homeassistant.local:8123) e um token de acesso de longa duração.")


def configured() -> bool:
    return bool(os.getenv("HOME_ASSISTANT_URL") and os.getenv("HOME_ASSISTANT_TOKEN"))


def _call(method: str, path: str, body: dict | None = None):
    url = os.getenv("HOME_ASSISTANT_URL", "").strip().rstrip("/")
    if not re.match(r"https?://", url):
        raise RuntimeError("o endereço do Home Assistant precisa começar com http:// ou https://")
    try:
        r = requests.request(method, url + path, json=body, timeout=10, allow_redirects=False,
                             headers={"Authorization": f"Bearer {os.getenv('HOME_ASSISTANT_TOKEN', '').strip()}"})
    except requests.RequestException as e:
        raise RuntimeError(f"o Home Assistant não respondeu ({type(e).__name__})") from None
    if r.status_code == 401:
        raise RuntimeError("o Home Assistant recusou o token")
    if r.status_code != 200:
        raise RuntimeError(f"o Home Assistant respondeu {r.status_code}")
    return r.json()


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFD", str(text).lower())
    return " ".join(re.sub(r"[^a-z0-9]+", " ", "".join(c for c in text if not unicodedata.combining(c))).split())


def _devices(domains: set) -> list[dict]:
    out = []
    for s in _call("GET", "/api/states"):
        domain = s["entity_id"].split(".")[0]
        if domain in domains:
            attr = s.get("attributes") or {}
            out.append({"id": s["entity_id"], "domain": domain, "name": str(attr.get("friendly_name") or s["entity_id"]),
                        "state": str(s.get("state")), "unit": attr.get("unit_of_measurement") or "",
                        "cls": attr.get("device_class")})
    return out


def _match(query: str, devices: list) -> list:
    q = _norm(query)
    exact = [d for d in devices if q in (_norm(d["name"]), _norm(d["id"]))]
    if exact:
        return exact
    words = [w for w in q.split() if w not in ("a", "o", "as", "os", "da", "do", "de", "na", "no")]
    return [d for d in devices if words and all(w in _norm(d["name"]).split() for w in words)]


def list_devices(query: str = "") -> str:
    if not configured():
        return NOT_SET
    try:
        found = _devices(_DIRECT | _SENSITIVE | _SENSORS)
        found = _match(query, found) if query.strip() else [d for d in found if d["domain"] not in _SENSORS]
    except Exception as e:
        return f"Não consegui consultar a casa: {e}."
    if not found:
        return "Nenhum dispositivo encontrado com esse nome."
    lines = [f"- {d['name']}: {d['state']}{d['unit']} ({d['domain']})" for d in found[:40]]
    return "\n".join(lines) + (f"\n(+{len(found) - 40}; refine pelo nome)" if len(found) > 40 else "")


def _needs_confirmation(d: dict) -> bool:
    return (d["domain"] not in _DIRECT or bool(_SENSITIVE_NAME.search(_norm(f"{d['name']} {d['id']}")))
            or (d["domain"] == "cover" and d["cls"] not in _SAFE_COVERS))


def _service(d: dict, action: str, value: str) -> tuple:
    """(domínio, serviço, dados) ou ValueError com a explicação."""
    if action in _VALUES:
        domain, service, field, low, high = _VALUES[action]
        if d["domain"] != domain:
            raise ValueError(f"{d['name']} não aceita '{action}'.")
        if low is None:
            color = _COLORS.get(_norm(value), _norm(value))
            if not re.fullmatch(r"[a-z]{3,20}", color):
                raise ValueError("Diga uma cor simples, por exemplo azul.")
            return domain, service, {field: color}
        try:
            number = float(str(value).replace(",", ".").strip(" %°Cc"))
        except ValueError:
            raise ValueError(f"Faltou o valor de {action}.") from None
        if not low <= number <= high:
            raise ValueError(f"{action} precisa ficar entre {low} e {high}.")
        return domain, service, {field: number / 100 if action == "volume" else number}
    service = _ACTIONS.get(d["domain"], _ON_OFF).get(action)
    if not service:
        options = [*_ACTIONS.get(d["domain"], _ON_OFF), *(k for k, v in _VALUES.items() if v[0] == d["domain"])]
        raise ValueError(f"{d['name']} aceita: {', '.join(options)}.")
    return d["domain"], service, {}


def execute(p: dict) -> str:
    """Envia o comando (direto ou, nos sensíveis, por confirmations.resolve)."""
    import action_log
    ids = p["ids"]
    try:
        _call("POST", f"/api/services/{p['domain']}/{p['service']}", {"entity_id": ids, **p["data"]})
        ok, message = True, f"Comando enviado: {p['action']} {p['label']}."
    except Exception as e:
        ok, message = False, f"Não funcionou: {e}."
    action_log.record("casa", f"{p['action']} {p['label']}", message, ok)
    return message


def control(device: str, action: str, value: str = "") -> str:
    if not configured():
        return NOT_SET
    action = _norm(action)
    try:
        if _norm(device) in ("todas as luzes", "todas luzes", "luzes", "todas"):
            if action not in ("ligar", "desligar"):
                return "Para todas as luzes, só ligar ou desligar."
            found = _devices({"light"})
            label = f"todas as luzes ({len(found)})"
        else:
            found = _match(device, _devices(_DIRECT | _SENSITIVE))
            if len(found) > 1:
                return "Qual deles? " + ", ".join(f"{d['name']} ({d['domain']})" for d in found[:10])
            label = found[0]["name"] if found else ""
        if not found:
            return f"Não encontrei '{device}' na casa."
        domain, service, data = _service(found[0], action, value)
    except ValueError as e:
        return str(e)
    except Exception as e:
        return f"Não consegui acessar a casa: {e}."
    p = {"ids": [d["id"] for d in found], "domain": domain, "service": service, "data": data, "label": label,
         "action": f"{action} {value}".strip()}
    # Parar algo em movimento nunca espera
    if len(found) == 1 and action != "parar" and _needs_confirmation(found[0]):
        import confirmations
        return confirmations.request("home", f"Casa: {p['action']} — {label} ({found[0]['id']})", p)
    return execute(p)


@function_tool()
async def list_home_devices(context: RunContext, query: str = "") -> str:  # type: ignore
    """
    List smart home devices and their state (Home Assistant). Use query to filter by name, including sensors.
    """
    return await asyncio.to_thread(list_devices, query)


@function_tool()
async def control_home_device(context: RunContext, device: str, action: str, value: str = "") -> str:  # type: ignore
    """
    Control a smart home device by name (Home Assistant). device can be 'todas as luzes'.
    action: ligar, desligar, alternar, abrir, fechar, parar, trancar, destrancar, tocar, pausar,
    brilho (value 0-100), temperatura (value in °C), volume (0-100), posicao (0-100), cor (value like azul or blue).
    Locks, gates, alarms and scripts only run after the user taps Confirm.
    """
    return await asyncio.to_thread(control, device, action, value)
