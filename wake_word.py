"""Ouvinte da palavra de ativação.

Padrão: detecção LOCAL de "Hey Jarvis" com openWakeWord — o áudio não sai do PC. Com PICOVOICE_ACCESS_KEY e
pvporcupine instalados, usa o Porcupine (também local). O reconhecimento do Google, que envia cada fala captada à
internet, só roda se for escolhido em Config → Voz; nunca é usado como reserva automática.
"""
import logging
import os
import subprocess
import time

import requests
from dotenv import load_dotenv

import settings

load_dotenv()

logger = logging.getLogger("jarvis.wake")

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WAKE_MODEL = "hey_jarvis"
RATE = 16000
FRAME = 1280          # 80 ms: tamanho de bloco recomendado pelo openWakeWord
BUSY_CHECK = 2.0      # intervalo entre verificações de conversa em andamento
HANDOVER = 12         # folga para o Jarvis assumir o microfone


def _wake_jarvis() -> None:
    """Pede à API para iniciar a conversa na interface; com o Jarvis desligado, abre o modo console."""
    import launcher
    if launcher.api_alive():
        with open(os.path.join(_BASE_DIR, ".dashboard_token"), encoding="utf-8") as f:
            token = f.read().strip()
        requests.post(f"http://127.0.0.1:{launcher.PORT}/api/voice/wake", json={}, timeout=15,
                      headers={"X-Jarvis-Token": token}).raise_for_status()
        return
    subprocess.Popen(["cmd", "/c", os.path.join(_BASE_DIR, "jarvis_console.bat")], cwd=_BASE_DIR,
                     creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))


def is_jarvis_running():
    """True durante uma conversa. O worker de voz fica sempre de pé, então o processo sozinho não diz nada."""
    import agent_state
    import launcher
    st = agent_state.get_state()
    return bool(st.get("current_room")) and st.get("status") != "offline" and launcher.is_running("agent")


# ───────────────────────── Detectores locais ─────────────────────────
class OpenWakeWord:
    """'Hey Jarvis' offline. Na primeira vez baixa os modelos (poucos MB)."""
    name, phrase, frame = "openWakeWord", "Hey Jarvis", FRAME

    def __init__(self, threshold: float = 0.5):
        import openwakeword
        from openwakeword import utils
        from openwakeword.model import Model
        folder = os.path.join(os.path.dirname(openwakeword.__file__), "resources", "models")
        needed = ("melspectrogram.onnx", "embedding_model.onnx", f"{WAKE_MODEL}_v0.1.onnx")
        if not all(os.path.exists(os.path.join(folder, n)) for n in needed):
            logger.info("Baixando o modelo de ativação (só na primeira vez)...")
            utils.download_models([WAKE_MODEL])
        self.threshold = threshold
        self._model = Model(wakeword_models=[WAKE_MODEL], inference_framework="onnx")

    def reset(self):
        self._model.reset()

    def heard(self, pcm: bytes) -> bool:
        import numpy as np
        return max(self._model.predict(np.frombuffer(pcm, np.int16)).values()) >= self.threshold


class Porcupine:
    """'Jarvis' offline; exige chave da Picovoice e o pacote pvporcupine."""
    name, phrase = "Porcupine", "Jarvis"

    def __init__(self, access_key: str, threshold: float = 0.5):
        import pvporcupine
        # Escala invertida: aqui, sensibilidade maior detecta com mais facilidade
        self._engine = pvporcupine.create(access_key=access_key, keywords=["jarvis"], sensitivities=[1 - threshold])
        self.frame = self._engine.frame_length

    def reset(self):
        pass

    def heard(self, pcm: bytes) -> bool:
        import array
        return self._engine.process(array.array("h", pcm)) >= 0


class Mic:
    """Microfone 16 kHz mono; aberto de novo a cada escuta, então aceita troca de dispositivo."""

    def __init__(self, frame: int):
        import pyaudio
        self._pa, self._frame, self._stream = pyaudio.PyAudio(), frame, None
        try:
            self._stream = self._pa.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True,
                                         frames_per_buffer=frame)
        except Exception:
            self.close()
            raise

    def read(self) -> bytes:
        return self._stream.read(self._frame, exception_on_overflow=False)

    def close(self):
        try:
            if self._stream is not None:
                self._stream.close()
        finally:
            self._pa.terminate()


def listen_locally(detector, open_mic=Mic):
    """Escuta até ser interrompido. O microfone fica fechado durante uma conversa com o Jarvis."""
    mic, next_check = None, 0.0

    def release():
        nonlocal mic, next_check
        current, mic, next_check = mic, None, 0.0
        if current is not None:
            try:
                current.close()
            except Exception as e:
                logger.debug(f"Erro ao fechar o microfone: {e}")

    logger.info(f"Ouvinte local ativo ({detector.name}). Diga: '{detector.phrase}'.")
    try:
        while True:
            try:
                if time.monotonic() >= next_check:
                    if is_jarvis_running():
                        release()
                        time.sleep(BUSY_CHECK)
                        continue
                    next_check = time.monotonic() + BUSY_CHECK
                if mic is None:
                    detector.reset()
                    mic = open_mic(detector.frame)
                if not detector.heard(mic.read()):
                    continue
                logger.info("Ativação reconhecida.")
                release()  # libera o microfone antes de o Jarvis começar
                _wake_jarvis()
                time.sleep(HANDOVER)
            except Exception as e:
                logger.error(f"Erro no ouvinte: {type(e).__name__}: {e}")
                release()
                time.sleep(5)
    finally:
        release()


def local_detector(threshold: float = 0.5):
    """Porcupine se estiver configurado; senão openWakeWord. Lança erro se nenhum funcionar."""
    key = os.getenv("PICOVOICE_ACCESS_KEY")
    if key:
        try:
            return Porcupine(key, threshold)
        except Exception as e:
            logger.warning(f"Porcupine indisponível ({type(e).__name__}); usando openWakeWord.")
    return OpenWakeWord(threshold)


# ───────────────────────── Google (opcional, online) ─────────────────────────
def listen_with_google():
    import speech_recognition as sr
    recognizer = sr.Recognizer()
    recognizer.dynamic_energy_threshold = True
    recognizer.energy_threshold = 300
    wake_variants = ["jarvis", "jervis"]
    logger.warning("Ouvinte ONLINE (Google) ativo: as falas captadas são enviadas à internet. Diga: 'Jarvis'.")

    while True:
        try:
            if is_jarvis_running():
                time.sleep(10)
                continue
            with sr.Microphone() as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.5)
                audio = recognizer.listen(source, phrase_time_limit=3, timeout=None)
            text = recognizer.recognize_google(audio, language="pt-BR").lower()
            if "desativar" not in text and any(v in text for v in wake_variants):
                logger.info("Ativação reconhecida.")
                _wake_jarvis()
                time.sleep(HANDOVER)
        except (sr.WaitTimeoutError, sr.UnknownValueError):
            continue
        except sr.RequestError as e:
            logger.error(f"Erro de conexão: {e}")
            time.sleep(5)
        except Exception as e:
            logger.error(f"Erro inesperado: {e}")
            time.sleep(2)


def listen_for_wake_word():
    cfg = settings.load()["voice"]
    if cfg.get("wake_engine") == "google":
        return listen_with_google()
    try:
        detector = local_detector(float(cfg.get("wake_threshold", 0.5)))
    except Exception as e:
        logger.error(f"Ativação local indisponível ({type(e).__name__}: {e}). Rode atualizar_dependencias.bat "
                     "ou escolha 'Google' em Config → Voz.")
        raise SystemExit(1)
    listen_locally(detector)


if __name__ == "__main__":
    from logger_config import setup_logging
    setup_logging("wake")
    try:
        listen_for_wake_word()
    except KeyboardInterrupt:
        pass
