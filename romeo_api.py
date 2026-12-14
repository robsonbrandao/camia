"""
Servidor HTTP de DEMONSTRAÇÃO das duas portas propostas para o ROMEO.

Mostra que a integração é uma API comum (JSON por HTTP), que o ROMEO de
verdade pode implementar do jeito dele. Usa o ROMEO simulado (pacientes
fictícios). Sem bibliotecas extras.

    python romeo_api.py                 # escuta em http://127.0.0.1:8600
    CAMIA_ROMEO_URL=http://127.0.0.1:8600 streamlit run app.py

Rotas (todas pedem o cabeçalho  Authorization: Bearer <token>; token em
ROMEO_TOKEN, padrão "demo"):

    GET  /camia/v1/status
    GET  /camia/v1/anamneses-novas?limite=10      -> [{codigo, relato, idade, sexo, ficticio}]
    POST /camia/v1/anamneses/{codigo}/recebida    -> {"ok": true}
    POST /camia/v1/atendimentos/{codigo}          corpo: a devolução da CamIA (romeo.payload_devolucao)

Se o ROMEO simulado estiver "fora do ar" (chave na página Integração ROMEO),
responde 503, como um servidor caído.
"""

from __future__ import annotations

import hmac
import json
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import romeo_simulado as rs

TOKEN = os.environ.get("ROMEO_TOKEN", "demo")


class Porta(BaseHTTPRequestHandler):
    server_version = "ROMEO-simulado/1"

    def _responder(self, codigo: int, corpo):
        dados = json.dumps(corpo, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def _autorizado(self) -> bool:
        cab = self.headers.get("Authorization", "")
        return hmac.compare_digest(cab, f"Bearer {TOKEN}")

    def _corpo(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n).decode() or "{}") if n else {}

    def _rodar(self, fn):
        if not self._autorizado():
            return self._responder(401, {"erro": "token inválido"})
        try:
            self._responder(200, fn())
        except rs.ForaDoAr as e:
            self._responder(503, {"erro": str(e)})
        except rs.CodigoDesconhecido as e:
            self._responder(404, {"erro": f"código desconhecido: {e}"})
        except (ValueError, json.JSONDecodeError) as e:
            self._responder(400, {"erro": str(e)})

    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        if u.path == "/camia/v1/status":
            return self._rodar(rs.api_status)
        if u.path == "/camia/v1/anamneses-novas":
            limite = int((parse_qs(u.query).get("limite") or ["10"])[0])
            return self._rodar(lambda: rs.api_anamneses_novas(min(max(limite, 1), 50)))
        self._responder(404, {"erro": "rota não existe"})

    def do_POST(self):  # noqa: N802
        u = urlparse(self.path)
        m = re.fullmatch(r"/camia/v1/anamneses/([A-Za-z0-9\-]+)/recebida", u.path)
        if m:
            return self._rodar(lambda: rs.api_confirmar_recebimento(m.group(1)))
        m = re.fullmatch(r"/camia/v1/atendimentos/([A-Za-z0-9\-]+)", u.path)
        if m:
            return self._rodar(lambda: rs.api_receber_atendimento(m.group(1), self._corpo()))
        self._responder(404, {"erro": "rota não existe"})

    def log_message(self, fmt, *args):     # uma linha por chamada, sem corpo (sem dados)
        sys.stderr.write("ROMEO simulado: " + fmt % args + "\n")


def servir(porta: int = 8600, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, porta), Porta)


if __name__ == "__main__":
    porta = int(os.environ.get("ROMEO_PORTA", "8600"))
    srv = servir(porta)
    print(f"ROMEO simulado ouvindo em http://127.0.0.1:{porta}  (token: {TOKEN!r}). Ctrl+C para parar.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
