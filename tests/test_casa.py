"""Home Assistant de mentira num servidor HTTP local."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import confirmations
from tools import home

STATES = [("light.sala", "Luz da Sala", "off", {}), ("light.sala_jantar", "Luz da Sala de Jantar", "on", {}),
          ("climate.quarto", "Ar do Quarto", "cool", {}), ("lock.entrada", "Fechadura da Entrada", "locked", {}),
          ("cover.portao", "Portão", "closed", {"device_class": "gate"}), ("switch.garagem", "Garagem", "off", {}),
          ("cover.cortina", "Cortina", "open", {"device_class": "curtain"}), ("cover.x", "Cobertura", "open", {}),
          ("sensor.temp", "Temperatura do Quarto", "23.5", {"unit_of_measurement": "°C"}), ("script.boa_noite", "Boa Noite", "off", {})]


@pytest.fixture
def ha(monkeypatch):
    calls = []

    class H(BaseHTTPRequestHandler):
        def _send(self, body, status=200):
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.headers["Authorization"] != "Bearer tok":
                return self._send({}, 401)
            self._send([{"entity_id": i, "state": s, "attributes": {"friendly_name": n, **a}} for i, n, s, a in STATES])

        def do_POST(self):
            calls.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            self._send([])

        def log_message(self, *a): pass
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("HOME_ASSISTANT_URL", f"http://127.0.0.1:{srv.server_port}/")
    monkeypatch.setenv("HOME_ASSISTANT_TOKEN", "tok")
    yield calls
    srv.shutdown()


def test_sem_configurar_explica(monkeypatch):
    monkeypatch.delenv("HOME_ASSISTANT_URL", raising=False)
    assert "Config → Chaves" in home.control("luz", "ligar") and "Config → Chaves" in home.list_devices()


def test_lista_e_sensor(ha):
    assert "Temperatura" not in home.list_devices() and "23.5°C" in home.list_devices("temperatura quarto")


def test_comandos_diretos(ha):
    home.control("luz da sala", "ligar")
    home.control("Luz da Sala", "brilho", "40%")
    home.control("luz da sala", "cor", "azul")
    home.control("ar do quarto", "temperatura", "22")
    home.control("cortina", "fechar")
    home.control("todas as luzes", "desligar")
    assert ha == [("/api/services/light/turn_on", {"entity_id": ["light.sala"]}),
                  ("/api/services/light/turn_on", {"entity_id": ["light.sala"], "brightness_pct": 40.0}),
                  ("/api/services/light/turn_on", {"entity_id": ["light.sala"], "color_name": "blue"}),
                  ("/api/services/climate/set_temperature", {"entity_id": ["climate.quarto"], "temperature": 22.0}),
                  ("/api/services/cover/close_cover", {"entity_id": ["cover.cortina"]}),
                  ("/api/services/light/turn_off", {"entity_id": ["light.sala", "light.sala_jantar"]})]


@pytest.mark.parametrize("device,action,path", [
    ("fechadura", "destrancar", "lock/unlock"), ("portão", "abrir", "cover/open_cover"),
    ("garagem", "ligar", "switch/turn_on"), ("cobertura", "abrir", "cover/open_cover"), ("boa noite", "ligar", "script/turn_on")])
def test_sensiveis_esperam_confirmacao(ha, device, action, path):
    assert "AINDA NÃO" in home.control(device, action) and ha == []
    assert "Comando enviado" in confirmations.resolve(confirmations.pending()[-1]["id"], True)
    assert ha[0][0] == f"/api/services/{path}"


def test_parar_portao_e_imediato(ha):
    home.control("portão", "parar")
    assert ha[0][0] == "/api/services/cover/stop_cover"


def test_erros_nao_enviam_nada(ha, monkeypatch):
    assert "Qual deles" in home.control("sala", "ligar")
    assert "Não encontrei" in home.control("piscina", "ligar")
    assert "entre 10 e 32" in home.control("ar do quarto", "temperatura", "80")
    assert "aceita" in home.control("luz da sala", "destrancar")
    monkeypatch.setenv("HOME_ASSISTANT_TOKEN", "errado")
    assert "recusou o token" in home.control("luz da sala", "ligar")
    monkeypatch.setenv("HOME_ASSISTANT_URL", "http://127.0.0.1:9")
    assert "não respondeu" in home.list_devices()
    assert ha == []
