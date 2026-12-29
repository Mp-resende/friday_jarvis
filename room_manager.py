"""
room_manager.py — Gerenciador de Salas e Dispositivos para o J.A.R.V.I.S.

Garante que o agente de voz permaneça em apenas UMA sala por vez e gerencia a
transferência fluida de presença entre até 3 dispositivos autorizados:
  1. Computador / Desktop (sala: jarvis-desktop)
  2. Celular / Smartphone (sala: jarvis-mobile)
  3. Tablet / Dispositivo Secundário (sala: jarvis-tablet)
"""
import os
import time
import asyncio
import logging
import threading
from typing import Optional, Dict, Any, List
from dotenv import load_dotenv

import agent_state

_HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(_HERE, ".env"))

logger = logging.getLogger("jarvis.room_manager")

# Configuração dos 3 dispositivos com suas respectivas salas no LiveKit
DEVICES: Dict[str, Dict[str, Any]] = {
    "desktop": {
        "id": "desktop",
        "name": "Computador (Desktop)",
        "room": "jarvis-desktop",
        "aliases": ["desktop", "computador", "pc", "computador principal", "notebook", "desk", "jarvis-desktop"],
    },
    "mobile": {
        "id": "mobile",
        "name": "Celular (Smartphone)",
        "room": "jarvis-mobile",
        "aliases": ["mobile", "celular", "smartphone", "telefone", "android", "iphone", "jarvis-mobile"],
    },
    "tablet": {
        "id": "tablet",
        "name": "Tablet",
        "room": "jarvis-tablet",
        "aliases": ["tablet", "ipad", "segundo aparelho", "outro", "jarvis-tablet"],
    },
}

_transfer_lock = threading.Lock()


def resolve_device(target: Optional[str]) -> Dict[str, Any]:
    """Resolve o dispositivo por ID, alias, nome em português ou nome de sala.
    Retorna o dicionário do dispositivo ou o padrão (desktop) se não reconhecido.
    """
    if not target:
        return DEVICES["desktop"]

    t = str(target).strip().lower()
    for dev_id, dev_data in DEVICES.items():
        if t == dev_id or t == dev_data["room"].lower():
            return dev_data
        for alias in dev_data.get("aliases", []):
            if alias in t or t in alias:
                return dev_data

    # Fallback: cria estrutura para sala personalizada se necessário
    if t.startswith("jarvis-"):
        return {
            "id": t.replace("jarvis-", ""),
            "name": t.replace("jarvis-", "").capitalize(),
            "room": t,
            "aliases": [t],
        }

    return DEVICES["desktop"]


def get_device_by_room(room_name: Optional[str]) -> Optional[Dict[str, Any]]:
    """Localiza as informações do dispositivo associado à sala."""
    if not room_name:
        return None
    for dev_data in DEVICES.values():
        if dev_data["room"] == room_name:
            return dev_data
    return None


def get_devices_status() -> List[Dict[str, Any]]:
    """Retorna a lista dos 3 dispositivos com a marcação de qual está ativo."""
    cur = agent_state.get_current_room()
    active_room = cur.get("room")
    res = []
    for dev_id, dev_data in DEVICES.items():
        is_active = bool(active_room and active_room == dev_data["room"])
        res.append({
            "id": dev_id,
            "name": dev_data["name"],
            "room": dev_data["room"],
            "is_active": is_active,
        })
    return res


async def async_transfer_agent_to_room(target_room: str, target_device_id: Optional[str] = None) -> Dict[str, Any]:
    """Transfere o agente LiveKit para a sala indicada, desocupando salas antigas."""
    from livekit.api import (
        LiveKitAPI,
        CreateAgentDispatchRequest,
        ListParticipantsRequest,
        RoomParticipantIdentity,
        DeleteAgentDispatchRequest,
    )

    url = os.getenv("LIVEKIT_URL")
    key = os.getenv("LIVEKIT_API_KEY")
    secret = os.getenv("LIVEKIT_API_SECRET")

    dev = resolve_device(target_device_id or target_room)
    target_room = dev["room"]
    target_name = dev["name"]

    if not all([url, key, secret]):
        logger.error("[ROOM_MANAGER] Credenciais LiveKit ausentes no ambiente.")
        return {"success": False, "error": "Credenciais LiveKit ausentes."}

    cur = agent_state.get_current_room()
    old_room = cur.get("room")

    api = LiveKitAPI(url, key, secret)
    try:
        # Se havia sala anterior diferente da sala de destino, remove o agente de lá
        if old_room and old_room != target_room:
            logger.info(f"[ROOM_MANAGER] Desocupando sala anterior: {old_room}")
            try:
                # 1. Deletar dispatches pendentes na sala antiga
                dispatches = await api.agent_dispatch.list_dispatch(old_room)
                for d in dispatches:
                    try:
                        await api.agent_dispatch.delete_dispatch(d.id, old_room)
                    except Exception as ed:
                        logger.debug(f"[ROOM_MANAGER] Falha ao deletar dispatch antigo {d.id}: {ed}")
            except Exception as e_disp:
                logger.debug(f"[ROOM_MANAGER] Erro ao listar dispatches na sala antiga {old_room}: {e_disp}")

            try:
                # 2. Desconectar o agente da sala antiga se estiver presente
                parts = await api.room.list_participants(ListParticipantsRequest(room=old_room))
                for p in parts.participants:
                    if p.identity.startswith("agent-") or getattr(p, "kind", 0) == 4 or p.is_agent:
                        await api.room.remove_participant(RoomParticipantIdentity(room=old_room, identity=p.identity))
                        logger.info(f"[ROOM_MANAGER] Participante agente removido de {old_room}")
            except Exception as e_parts:
                logger.debug(f"[ROOM_MANAGER] Falha ao remover participante agente de {old_room}: {e_parts}")

        # 3. Verifica se o agente já está na sala de destino
        already_in_target = False
        try:
            parts_target = await api.room.list_participants(ListParticipantsRequest(room=target_room))
            if any(p.identity.startswith("agent-") or getattr(p, "kind", 0) == 4 or p.is_agent for p in parts_target.participants):
                logger.info(f"[ROOM_MANAGER] Agente já está na sala de destino {target_room}.")
                already_in_target = True
        except Exception:
            pass

        # 4. Despacha o agente para a nova sala se ainda não estiver nela
        dispatch_id = None
        if not already_in_target:
            d = await api.agent_dispatch.create_dispatch(
                CreateAgentDispatchRequest(room=target_room, agent_name="jarvis")
            )
            dispatch_id = getattr(d, "id", None)
            logger.info(f"[ROOM_MANAGER] Novo dispatch criado para {target_room}: {dispatch_id}")

        # 5. Atualiza o estado global
        agent_state.set_current_room(target_room, dev["id"], dev["name"])
        agent_state.push_event("system", f"Jarvis transferido para {target_name} ({target_room})")

        return {
            "success": True,
            "target_room": target_room,
            "target_device": dev["id"],
            "target_name": target_name,
            "dispatch_id": dispatch_id,
            "previous_room": old_room,
        }
    except Exception as e:
        logger.error(f"[ROOM_MANAGER] Erro ao transferir agente para {target_room}: {e}")
        return {"success": False, "error": str(e)}
    finally:
        await api.aclose()


def transfer_agent_to_room(target_room: str, target_device_id: Optional[str] = None) -> Dict[str, Any]:
    """Versão síncrona / thread-safe de transferência de sala."""
    with _transfer_lock:
        return asyncio.run(async_transfer_agent_to_room(target_room, target_device_id))
