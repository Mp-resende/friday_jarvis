import os
import logging
import subprocess
import json
from typing import Optional
from tools._lk import function_tool, RunContext
from tools.base import off_loop
from tools.base import get_now_brasilia

_NIRCMD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "nircmd.exe")


def _nircmd(*args) -> bool:
    exe = _NIRCMD if os.path.exists(_NIRCMD) else "nircmd"
    try:
        return subprocess.run([exe, *map(str, args)], capture_output=True, timeout=5).returncode == 0
    except Exception:
        return False


def com_init():
    """pycaw usa COM: cada thread (servidor HTTP, to_thread do agente) precisa inicializar."""
    try:
        import comtypes
        comtypes.CoInitialize()
    except Exception:
        pass


def _endpoint_volume():
    """Interface de volume do Windows via pycaw (None se indisponível)."""
    try:
        com_init()
        from pycaw.pycaw import AudioUtilities
        speakers = AudioUtilities.GetSpeakers()
        if hasattr(speakers, "EndpointVolume"):
            return speakers.EndpointVolume
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import IAudioEndpointVolume
        iface = speakers.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        return cast(iface, POINTER(IAudioEndpointVolume))
    except Exception as e:
        logging.debug(f"pycaw indisponível: {e}")
        return None


def set_volume_level(level: int) -> int:
    """Define o volume mestre (0-100). Usa pycaw, com fallback para nircmd."""
    level = max(0, min(100, int(level)))
    vol = _endpoint_volume()
    if vol is not None:
        try:
            vol.SetMasterVolumeLevelScalar(level / 100.0, None)
            if level > 0:
                vol.SetMute(0, None)
            return level
        except Exception as e:
            logging.warning(f"pycaw SetMasterVolume falhou: {e}")
    if not _nircmd("setsysvolume", int(level * 655.35)):
        raise RuntimeError("Não foi possível ajustar o volume (pycaw e nircmd indisponíveis).")
    return level


def get_volume_level():
    vol = _endpoint_volume()
    if vol is None:
        return None
    try:
        return int(round(vol.GetMasterVolumeLevelScalar() * 100))
    except Exception:
        return None


def toggle_system_mute():
    """Alterna o mudo. Retorna True (mudo), False (com som) ou None (estado desconhecido)."""
    vol = _endpoint_volume()
    if vol is not None:
        try:
            muted = not bool(vol.GetMute())
            vol.SetMute(int(muted), None)
            return muted
        except Exception as e:
            logging.warning(f"pycaw SetMute falhou: {e}")
    if not _nircmd("mutesysvolume", 2):
        raise RuntimeError("Não foi possível alternar o mudo (pycaw e nircmd indisponíveis).")
    return None


from cache_utils import cache_response

@function_tool()
@cache_response(ttl=5)
async def get_system_status(context: RunContext) -> str: # type: ignore
    """
    Get the current system status including CPU, RAM, and Battery percentage.
    """
    try:
        # Roda a medição em thread separada com amostragem de 0.1s para não travar o loop de eventos e obter valor preciso
        import asyncio
        import psutil
        cpu = await asyncio.to_thread(psutil.cpu_percent, interval=0.1)
        ram = psutil.virtual_memory().percent
        battery = psutil.sensors_battery()
        bat_percent = f"{battery.percent}%" if battery else "Desktop/No Battery"
        status = f"CPU is at {cpu}%, RAM is at {ram}%, Battery: {bat_percent}."
        logging.info(f"System status checked: {status}")
        return status
    except Exception as e:
        logging.error(f"Error checking system status: {e}")
        return "Failed to check system status."

@function_tool()
async def get_system_time(context: RunContext) -> str:  # type: ignore
    """
    Get the exact local date and time. Use this whenever the user asks what time or date it is.
    """
    now = get_now_brasilia()
    dias = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
    return f"Agora são {now.strftime('%H:%M')} de {dias[now.weekday()]}, {now.strftime('%d/%m/%Y')} (horário de Brasília)."


@function_tool()
async def set_system_volume(
    context: RunContext,  # type: ignore
    level: int) -> str:
    """
    Set the Windows master volume to a specific level (0 to 100).
    """
    try:
        import asyncio
        level = await asyncio.to_thread(set_volume_level, level)
        return f"System volume set to {level}%, sir."
    except Exception as e:
        logging.error(f"Error setting volume: {e}")
        return f"I could not adjust the system volume, sir: {e}"


@function_tool()
async def toggle_mute(context: RunContext) -> str:  # type: ignore
    """
    Toggle the Windows system audio mute state (mute/unmute).
    """
    try:
        import asyncio
        muted = await asyncio.to_thread(toggle_system_mute)
        if muted is None:
            return "Audio mute state has been toggled, sir."
        return "Audio muted, sir." if muted else "Audio restored, sir."
    except Exception as e:
        logging.error(f"Error toggling mute: {e}")
        return f"I couldn't toggle the mute state, sir: {e}"


@function_tool()
@off_loop
async def keyboard_control(
    context: RunContext, # type: ignore
    action: str,
    text: Optional[str] = None,
    key: Optional[str] = None) -> str:
    """
    Control the keyboard. Actions: 'type' (requires text), 'press' (requires key), 'hotkey' (requires key combination).
    """
    try:
        import confirmations
        import pyautogui
        if confirmations.on_confirm_window():
            return confirmations.OWN_WINDOW
        pyautogui.PAUSE = 0.5
        if action == "type" and text:
            pyautogui.write(text, interval=0.1)
            return f"Typed: {text}"
        elif action == "press" and key:
            pyautogui.press(key)
            return f"Pressed key: {key}"
        elif action == "hotkey" and key:
            keys = key.replace(" ", "").split("+")
            pyautogui.hotkey(*keys)
            return f"Executed hotkey: {key}"
        return "Invalid keyboard action."
    except Exception as e:
        logging.error(f"Keyboard error: {e}")
        return f"Failed to control keyboard: {e}"

@function_tool()
@off_loop
async def mouse_control(
    context: RunContext, # type: ignore
    action: str,
    x: Optional[int] = None,
    y: Optional[int] = None,
    clicks: int = 1,
    direction: str = "down") -> str:
    """
    Control the mouse. Actions: 'move', 'click', 'double_click', 'scroll' (requires direction 'up'/'down').
    """
    try:
        import confirmations
        import pyautogui
        if action in ("click", "double_click"):
            point = (x, y) if x is not None and y is not None else pyautogui.position()
            if confirmations.on_confirm_window(*point):
                return confirmations.OWN_WINDOW
        if action == "move" and x is not None and y is not None:
            pyautogui.moveTo(x, y, duration=0.5)
            return f"Moved mouse to {x}, {y}"
        elif action == "click":
            if x is not None and y is not None:
                pyautogui.click(x, y, clicks=clicks)
            else:
                pyautogui.click(clicks=clicks)
            return "Mouse clicked."
        elif action == "double_click":
            if x is not None and y is not None:
                pyautogui.doubleClick(x, y)
            else:
                pyautogui.doubleClick()
            return "Mouse double-clicked."
        elif action == "scroll":
            amount = 300 if direction == "up" else -300
            pyautogui.scroll(amount)
            return f"Scrolled {direction}."
        return "Invalid mouse action."
    except Exception as e:
        logging.error(f"Mouse error: {e}")
        return f"Failed to control mouse: {e}"

@function_tool()
@off_loop
async def get_screen_size(context: RunContext) -> str: # type: ignore
    """
    Get the current monitor resolution.
    """
    import pyautogui
    width, height = pyautogui.size()
    return f"The screen resolution is {width}x{height} pixels."

@function_tool()
@off_loop
async def list_audio_devices(context: RunContext) -> str: # type: ignore
    """
    List all available audio playback (output) devices on the system.
    """
    try:
        com_init()
        from pycaw.pycaw import AudioUtilities
        device_list = []
        try:
            # Lista os dispositivos ativos de reprodução (reprodução = 0, ativo = 1)
            devices = AudioUtilities.GetAllDevices(0, 1)
            device_list = [f"• {d.FriendlyName}" for d in devices if d.FriendlyName]
        except Exception:
            # Fallback PowerShell
            cmd = (
                'powershell -Command "'
                'Get-PnpDevice -Class AudioEndpoint -Status OK | '
                'Select-Object FriendlyName | '
                'Format-Table -HideTableHeaders"'
            )
            result = subprocess.check_output(cmd, shell=True, timeout=5).decode('utf-8').strip()
            if result:
                device_list = [f"• {line.strip()}" for line in result.split('\n') if line.strip()]
        
        if device_list:
            devices_text = "\n".join(device_list)
            return f"Sir, here are the available audio output devices:\n{devices_text}\n\nUse 'set audio device to [device name]' to switch."
        else:
            return "I couldn't find any audio devices, sir."
    except Exception as e:
        logging.error(f"Error listing audio devices: {e}")
        return f"I couldn't retrieve the list of audio devices. Error: {str(e)}"

@function_tool()
@off_loop
async def set_audio_device(
    context: RunContext, # type: ignore
    device_name: str) -> str:
    """
    Change the default Windows audio playback device to the specified device.
    """
    try:
        if not device_name or len(device_name.strip()) == 0:
            return "Please specify which audio device you want to switch to, sir."
        
        device_name = device_name.strip()
        logging.info(f"Attempting to switch audio device to: {device_name}")
        
        nircmd_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "nircmd.exe")
        nircmd_exe = nircmd_path if os.path.exists(nircmd_path) else "nircmd"

        # Sem shell=True: o nome do dispositivo vai como argumento/variável de ambiente, nunca interpolado
        result = subprocess.run([nircmd_exe, "setdefaultsounddevice", device_name, "1"], capture_output=True, timeout=5)
        if result.returncode == 0:
            return f"Audio output has been switched to {device_name}, sir. Enjoy!"

        ps_script = (
            "$devices = Get-AudioDevice -List | Where-Object {$_.Name -like ('*' + $env:JARVIS_AUDIO_DEVICE + '*')}; "
            "if ($devices) { Set-AudioDevice -InputObject $devices[0]; "
            "Write-Host 'Device changed to:' $devices[0].Name } "
            "else { Write-Host 'Device not found' }"
        )
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True, timeout=5,
            env={**os.environ, "JARVIS_AUDIO_DEVICE": device_name},
        )
        if "Device changed to" in result.stdout.decode('utf-8', errors='ignore'):
            return f"I've switched your audio to {device_name}, sir."
        
        return f"I couldn't find or switch to the audio device '{device_name}'. Please check the name via 'list audio devices'."
    except subprocess.TimeoutExpired:
        return "The operation timed out, sir. Please try again."
    except Exception as e:
        logging.error(f"Error setting audio device: {e}")
        return f"Failed to switch audio device. Error: {str(e)}"
