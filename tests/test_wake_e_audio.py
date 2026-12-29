"""Ouvinte local da palavra de ativação e mensagens de voz no Telegram."""
import asyncio
from types import SimpleNamespace

import pytest

import dictation_service
import telegram_agent as tg
import wake_word


class Stop(BaseException):
    """Encerra o laço infinito do ouvinte."""


class Detector:
    name, phrase, frame = "falso", "Hey Jarvis", 1280

    def __init__(self, hits):
        self.hits, self.resets = list(hits), 0

    def reset(self):
        self.resets += 1

    def heard(self, pcm):
        if not self.hits:
            raise Stop
        hit = self.hits.pop(0)
        if isinstance(hit, Exception):
            raise hit
        return hit


@pytest.fixture
def env(monkeypatch):
    log = []

    class Mic:
        def __init__(self, frame):
            log.append("abre")

        def read(self):
            return b""

        def close(self):
            log.append("fecha")
    monkeypatch.setattr(wake_word, "is_jarvis_running", lambda: False)
    monkeypatch.setattr(wake_word, "_wake_jarvis", lambda: log.append("acorda"))
    monkeypatch.setattr(wake_word.time, "sleep", lambda s: None)
    return SimpleNamespace(log=log, Mic=Mic)


def run(detector, mic):
    with pytest.raises(Stop):
        wake_word.listen_locally(detector, mic)


def test_ativa_so_quando_ouve_e_solta_o_microfone_antes(env):
    d = Detector([False, False, True, False])
    run(d, env.Mic)
    assert env.log == ["abre", "fecha", "acorda", "abre", "fecha"]
    assert d.resets == 2


def test_erro_no_microfone_nao_derruba_o_ouvinte(env):
    run(Detector([OSError("desconectado"), True]), env.Mic)
    assert env.log.count("acorda") == 1


def test_microfone_fechado_durante_a_conversa(env, monkeypatch):
    calls = []

    def busy():
        calls.append(1)
        if len(calls) > 3:
            raise Stop
        return True
    monkeypatch.setattr(wake_word, "is_jarvis_running", busy)
    run(Detector([True]), env.Mic)
    assert env.log == []


def test_sem_detector_local_nao_cai_para_o_google(monkeypatch):
    def broken(threshold):
        raise ImportError("openwakeword")
    monkeypatch.setattr(wake_word, "local_detector", broken)
    monkeypatch.setattr(wake_word, "listen_with_google", lambda: pytest.fail("enviaria áudio à internet"))
    monkeypatch.setattr(wake_word.settings, "load", lambda: {"voice": {}})
    with pytest.raises(SystemExit):
        wake_word.listen_for_wake_word()


def test_modelo_real_ignora_silencio():
    pytest.importorskip("openwakeword")
    d = wake_word.OpenWakeWord(0.5)
    d.reset()
    assert not any(d.heard(bytes(2 * d.frame)) for _ in range(20))


# ───────────────────────── Telegram ─────────────────────────
@pytest.fixture
def chat(monkeypatch):
    sent, asked, downloads = [], [], []

    async def send(**kw):
        sent.append(kw["text"])

    async def action(**kw):
        pass

    async def get_file():
        async def download():
            return bytearray(b"OggS")
        downloads.append(1)
        return SimpleNamespace(download_as_bytearray=download)

    import chat_executor
    import memory_learner
    monkeypatch.setattr(tg, "CHAT_ID", "7")
    monkeypatch.setattr(tg, "_histories", {})
    monkeypatch.setattr(memory_learner, "note", lambda *a: None)
    monkeypatch.setattr(chat_executor, "run_chat", lambda text, *a: asked.append(text) or {"reply": "feito"})

    def talk(user=7, duration=5):
        voice = SimpleNamespace(duration=duration, file_size=1000, mime_type="audio/ogg", get_file=get_file)
        update = SimpleNamespace(effective_user=SimpleNamespace(id=user), effective_chat=SimpleNamespace(id=7),
                                 message=SimpleNamespace(voice=voice, audio=None))
        asyncio.run(tg.handle_audio(update, SimpleNamespace(bot=SimpleNamespace(send_message=send, send_chat_action=action))))
    return SimpleNamespace(talk=talk, sent=sent, asked=asked, downloads=downloads)


def test_audio_vira_pedido(chat, monkeypatch):
    monkeypatch.setattr(dictation_service, "transcribe", lambda data, mime: "que horas são")
    chat.talk()
    assert chat.asked == ["que horas são"]
    assert chat.sent == ["🎙️ que horas são", "feito"]


def test_estranho_e_audio_longo_nem_sao_baixados(chat):
    chat.talk(user=99)
    assert chat.sent == []
    chat.talk(duration=3600)
    assert "longo demais" in chat.sent[0]
    assert chat.downloads == [] and chat.asked == []


def test_silencio_e_falha_avisam_sem_executar(chat, monkeypatch):
    monkeypatch.setattr(dictation_service, "transcribe", lambda data, mime: "")
    chat.talk()

    def fail(data, mime):
        raise RuntimeError("https://api.telegram.org/file/bot123:SEGREDO/x")
    monkeypatch.setattr(dictation_service, "transcribe", fail)
    chat.talk()
    assert "Não identifiquei fala" in chat.sent[0] and "Não consegui transcrever" in chat.sent[1]
    assert "SEGREDO" not in "".join(chat.sent) and chat.asked == []


def test_transcricao_usa_groq_se_o_gemini_cair(monkeypatch):
    def down(*a, **k):
        raise RuntimeError("503")
    monkeypatch.setattr(dictation_service, "generate_with_fallback", down)
    monkeypatch.setattr(dictation_service, "get_groq_api_key", lambda: "x")
    monkeypatch.setattr(dictation_service, "_groq_transcribe", lambda *a: "oi")
    assert dictation_service.transcribe(b"x") == "oi"


def test_ditado_continua_funcionando(monkeypatch):
    monkeypatch.setattr(dictation_service, "generate_with_fallback", lambda *a, **k: ('"Olá, mundo."', "m"))
    monkeypatch.setattr(dictation_service.agent_state, "push_event", lambda *a: None)
    r = dictation_service.process_dictation(raw_text="olá mundo", window_info={"process": "x"}, paste=False)
    assert r["ok"] and r["text"] == "Olá, mundo." and r["model"] == "m" and not r["pasted"]


def test_audio_sem_fala_vira_vazio(monkeypatch):
    monkeypatch.setattr(dictation_service, "generate_with_fallback", lambda *a, **k: ("[SEM_FALA]", "m"))
    assert dictation_service.transcribe(b"x") == ""
