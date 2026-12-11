"""Versão online: LLM e voz por API compatível com OpenAI (ex.: Groq).
Usa um servidor falso local; nenhuma chamada sai da máquina.
    python -m pytest tests -q
"""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

import config  # noqa: E402
import llm_local  # noqa: E402
import voice  # noqa: E402

PEDIDOS: list[dict] = []


class Falso(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, codigo, obj):
        corpo = json.dumps(obj).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        PEDIDOS.append({"path": self.path, "auth": self.headers.get("Authorization")})
        if self.headers.get("Authorization") != "Bearer gsk_teste":
            return self._json(401, {"error": "sem chave"})
        self._json(200, {"data": [{"id": "qwen/teste"}, {"id": "whisper-large-v3-turbo"}]})

    def do_POST(self):
        corpo = self.rfile.read(int(self.headers["Content-Length"]))
        PEDIDOS.append({"path": self.path, "auth": self.headers.get("Authorization"),
                        "tipo": self.headers.get("Content-Type"), "corpo": corpo})
        if self.path.endswith("/audio/transcriptions"):
            assert b'name="model"' in corpo and b"whisper-large-v3-turbo" in corpo and b"RIFF" in corpo
            return self._json(200, {"text": " Dor forte no dente há dois dias. "})
        dados = json.loads(corpo)
        if dados.get("reasoning_effort") == "rejeitar":
            return self._json(400, {"error": "reasoning_effort not supported"})
        self._json(200, {"choices": [{"message": {"content": "<think>x</think>Laranja"}}]})


@pytest.fixture
def servidor(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), Falso)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}/openai/v1"
    for k, v in {"LLM_BACKEND": "openai", "LLM_URL": url, "LLM_API_KEY": "gsk_teste", "LLM_MODEL": "qwen/teste",
                 "LLM_REASONING_EFFORT": "none", "VOZ_BACKEND": "api", "VOZ_URL": url,
                 "VOZ_API_KEY": "gsk_teste", "VOZ_MODELO": "whisper-large-v3-turbo"}.items():
        monkeypatch.setattr(config, k, v)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    PEDIDOS.clear()
    yield url
    srv.shutdown()


def test_llm_online_manda_chave_e_tira_pensamento(servidor):
    assert llm_local.disponivel()
    assert llm_local.chat("sis", "usu") == "Laranja"
    post = [p for p in PEDIDOS if p["path"].endswith("/chat/completions")][0]
    assert post["auth"] == "Bearer gsk_teste"
    assert json.loads(post["corpo"])["reasoning_effort"] == "none"


def test_modelo_errado_aparece_como_indisponivel(servidor, monkeypatch):
    monkeypatch.setattr(config, "LLM_MODEL", "nao/existe")
    assert not llm_local.disponivel()


def test_parametro_recusado_tenta_de_novo_sem_ele(servidor, monkeypatch):
    monkeypatch.setattr(config, "LLM_REASONING_EFFORT", "rejeitar")
    assert llm_local.chat("sis", "usu") == "Laranja"
    posts = [json.loads(p["corpo"]) for p in PEDIDOS if p["path"].endswith("/chat/completions")]
    assert len(posts) == 2 and "reasoning_effort" not in posts[1]


def test_voz_pela_api_sem_ffmpeg_nem_whisper(servidor, tmp_path, monkeypatch):
    monkeypatch.setattr(voice.shutil, "which", lambda nome: None)
    monkeypatch.setattr(voice, "_PASTAS_BREW", [])
    assert voice.faltando() == []
    wav = tmp_path / "fala.wav"
    wav.write_bytes(b"RIFF....WAVEfmt ")
    assert voice.transcrever(str(wav)) == "Dor forte no dente há dois dias."
    post = [p for p in PEDIDOS if p["path"].endswith("/audio/transcriptions")][0]
    assert post["auth"] == "Bearer gsk_teste" and post["tipo"].startswith("multipart/form-data")


def test_voz_pela_api_sem_chave_diz_o_que_falta(monkeypatch):
    monkeypatch.setattr(config, "VOZ_BACKEND", "api")
    monkeypatch.setattr(config, "VOZ_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setattr(config, "VOZ_API_KEY", "")
    falta = voice.faltando()
    assert len(falta) == 1 and "CAMIA_LLM_API_KEY" in falta[0]["como_resolver"]
