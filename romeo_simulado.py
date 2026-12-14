"""
ROMEO SIMULADO: um "ROMEO de mentira" para demonstrar a integração proposta.

O ROMEO de verdade é o sistema da faculdade que cadastra os pacientes e guarda
as anamneses, com nome, CPF e datas. Hoje ele NÃO tem API. A proposta da
CamIA é o ROMEO ganhar duas portas (um conector):

    porta 1  "anamneses novas"      ROMEO -> CamIA
             entrega só um CÓDIGO DO CASO e o relato SEM identificação
             (nome, CPF, datas, telefone e endereço saem antes de sair do ROMEO);
             idade em anos no lugar da data de nascimento.
    porta 2  "receber atendimento"  CamIA -> ROMEO
             a CamIA devolve, pelo código, a cor (e o ajuste no box), os
             procedimentos, os medicamentos e a conduta. O ROMEO junta o código
             com o paciente e grava no prontuário.

A tabela que liga o código ao paciente fica SÓ aqui (lado ROMEO). A CamIA
nunca vê nome nem CPF. Assim não há dois sistemas duplicando dados.

Este módulo faz o papel do ROMEO com PACIENTES FICTÍCIOS
(exemplos/romeo_pacientes_ficticios.json), num banco próprio
(romeo_simulado.sqlite, ao lado do banco da CamIA, fora do git). As funções
api_* são as portas: a CamIA chama por romeo.py, direto ou por HTTP
(romeo_api.py). Tudo o que passa pelas portas fica registrado em api_log,
para mostrar ao júri exatamente o que atravessou a fronteira.
"""

from __future__ import annotations

import datetime as dt
import json
import secrets
import sqlite3
from pathlib import Path

import config

RAIZ = Path(__file__).parent
PACIENTES = RAIZ / "exemplos" / "romeo_pacientes_ficticios.json"
VERSAO_API = "camia-romeo/1 (proposta)"

ESTADOS = {"nova": "Nova (esperando a CamIA)", "entregue": "Na CamIA", "atendida": "Atendimento recebido"}

ESQUEMA = """
CREATE TABLE IF NOT EXISTS pacientes (
    id INTEGER PRIMARY KEY,
    prontuario TEXT UNIQUE NOT NULL,
    nome TEXT NOT NULL, cpf TEXT, nascimento TEXT, sexo TEXT, telefone TEXT, endereco TEXT,
    anamnese_modelo TEXT
);
CREATE TABLE IF NOT EXISTS anamneses (
    id INTEGER PRIMARY KEY,
    paciente_id INTEGER NOT NULL REFERENCES pacientes(id),
    registrada_em TEXT NOT NULL,
    texto TEXT NOT NULL,                 -- COM identificação (fica só no ROMEO)
    estado TEXT NOT NULL DEFAULT 'nova', -- nova | entregue | atendida
    codigo TEXT UNIQUE NOT NULL,         -- código do caso: a única coisa que a CamIA conhece
    entregue_em TEXT, atendida_em TEXT
);
CREATE TABLE IF NOT EXISTS atendimentos_camia (   -- o que a CamIA devolveu
    id INTEGER PRIMARY KEY,
    codigo TEXT NOT NULL,
    recebido_em TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS api_log (              -- tudo o que atravessou a fronteira
    id INTEGER PRIMARY KEY,
    quando TEXT NOT NULL,
    direcao TEXT NOT NULL,               -- romeo->camia | camia->romeo
    rota TEXT NOT NULL,
    codigo TEXT,
    corpo TEXT
);
CREATE TABLE IF NOT EXISTS config (chave TEXT PRIMARY KEY, valor TEXT);
"""


class ForaDoAr(Exception):
    """O ROMEO não respondeu (na demo: chave "ROMEO fora do ar" ligada)."""


class CodigoDesconhecido(Exception):
    pass


# ------------------------------------------------------------------ banco
def arquivo() -> Path:
    """romeo_simulado.sqlite ao lado do banco da CamIA (ou CAMIA_ROMEO_DB)."""
    env = config._env("CAMIA_ROMEO_DB", "")
    if env:
        return Path(env)
    import base_casos
    return base_casos.arquivo_banco().parent / "romeo_simulado.sqlite"


def conectar(caminho: Path | None = None) -> sqlite3.Connection:
    caminho = Path(caminho or arquivo())
    caminho.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(caminho, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.executescript(ESQUEMA)
    if not con.execute("SELECT 1 FROM pacientes LIMIT 1").fetchone():
        semear(con)
    return con


def semear(con):
    dados = json.loads(PACIENTES.read_text(encoding="utf-8"))
    for p in dados["pacientes"]:
        con.execute("INSERT OR IGNORE INTO pacientes (prontuario, nome, cpf, nascimento, sexo, telefone, endereco, "
                    "anamnese_modelo) VALUES (?,?,?,?,?,?,?,?)",
                    (p["prontuario"], p["nome"], p["cpf"], p["nascimento"], p["sexo"], p["telefone"],
                     p["endereco"], p["anamnese"]))
    con.commit()


def recomecar(con=None):
    """Apaga anamneses, devoluções e o registro da fronteira (os pacientes ficam)."""
    con = con or conectar()
    for t in ("anamneses", "atendimentos_camia", "api_log"):
        con.execute(f"DELETE FROM {t}")
    con.execute("DELETE FROM config")
    con.commit()


def _agora() -> str:
    return dt.datetime.now().replace(microsecond=0).isoformat()


def fora_do_ar(con=None) -> bool:
    con = con or conectar()
    r = con.execute("SELECT valor FROM config WHERE chave='fora_do_ar'").fetchone()
    return bool(r and r[0] == "1")


def definir_fora_do_ar(valor: bool, con=None):
    con = con or conectar()
    con.execute("INSERT INTO config VALUES ('fora_do_ar', ?) ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor",
                ("1" if valor else "0",))
    con.commit()


# ------------------------------------------------------------------ lado ROMEO (tela de cadastro)
def pacientes(con=None) -> list[dict]:
    con = con or conectar()
    return [dict(r) for r in con.execute("SELECT * FROM pacientes ORDER BY id")]


def paciente(pid: int, con=None) -> dict | None:
    con = con or conectar()
    r = con.execute("SELECT * FROM pacientes WHERE id=?", (pid,)).fetchone()
    return dict(r) if r else None


def _novo_codigo(con) -> str:
    """Código do caso: aleatório (não dá para adivinhar o paciente pela ordem)."""
    while True:
        c = "RC-" + secrets.token_hex(3).upper()
        if not con.execute("SELECT 1 FROM anamneses WHERE codigo=?", (c,)).fetchone():
            return c


def registrar_anamnese(paciente_id: int, texto: str | None = None, con=None) -> dict:
    """A recepção do ROMEO registra a anamnese (com identificação, como hoje)."""
    con = con or conectar()
    p = paciente(paciente_id, con)
    if p is None:
        raise ValueError("Paciente não encontrado no ROMEO.")
    texto = (texto or p["anamnese_modelo"] or "").strip()
    if len(texto.split()) < 3:
        raise ValueError("Escreva a anamnese.")
    cod = _novo_codigo(con)
    cur = con.execute("INSERT INTO anamneses (paciente_id, registrada_em, texto, codigo) VALUES (?,?,?,?)",
                      (paciente_id, _agora(), texto, cod))
    con.commit()
    return anamnese(cur.lastrowid, con)


def anamnese(aid: int, con=None) -> dict | None:
    con = con or conectar()
    r = con.execute("SELECT a.*, p.nome, p.prontuario, p.cpf, p.nascimento, p.sexo, p.telefone, p.endereco "
                    "FROM anamneses a JOIN pacientes p ON p.id = a.paciente_id WHERE a.id=?", (aid,)).fetchone()
    return dict(r) if r else None


def anamneses(con=None) -> list[dict]:
    con = con or conectar()
    return [dict(r) for r in con.execute(
        "SELECT a.*, p.nome, p.prontuario, p.cpf, p.nascimento, p.sexo, p.telefone, p.endereco "
        "FROM anamneses a JOIN pacientes p ON p.id = a.paciente_id ORDER BY a.id DESC")]


def idade(nascimento: str, hoje: dt.date | None = None) -> int | None:
    try:
        n = dt.date.fromisoformat(nascimento)
    except (TypeError, ValueError):
        return None
    hoje = hoje or dt.date.today()
    return hoje.year - n.year - ((hoje.month, hoje.day) < (n.month, n.day))


# ------------------------------------------------------------------ anonimização (feita NO ROMEO)
def anonimizar_texto(texto: str, p: dict) -> str:
    """Tira do relato tudo o que identifica o paciente ANTES de sair do ROMEO:
    o nome dele (e partes do nome), nomes próprios em geral, CPF e números
    longos, datas, telefone e endereço."""
    import anamnese_pdf
    import exportar_caso
    t = texto or ""
    # 1. o que o ROMEO sabe que é deste paciente: troca literal
    for campo, marca in (("cpf", "[número]"), ("telefone", "[telefone]"), ("endereco", "[endereço]")):
        if p.get(campo):
            t = t.replace(p[campo], marca)
    t = anamnese_pdf._limpar_pii(t, [p.get("nome", "")])          # nome e sobrenomes, datas, números longos
    # 2. regras gerais (outros nomes, telefones, endereços)
    return exportar_caso.desidentificar(t)


def pacote_anonimo(a: dict) -> dict:
    """O que a porta 1 entrega à CamIA por anamnese. Só isto atravessa."""
    return {"codigo": a["codigo"], "relato": anonimizar_texto(a["texto"], a),
            "idade": idade(a["nascimento"]), "sexo": a["sexo"] or "", "ficticio": True}


def _log(con, direcao: str, rota: str, codigo: str | None, corpo) -> None:
    con.execute("INSERT INTO api_log (quando, direcao, rota, codigo, corpo) VALUES (?,?,?,?,?)",
                (_agora(), direcao, rota, codigo, json.dumps(corpo, ensure_ascii=False)))


def _checar_no_ar(con):
    if fora_do_ar(con):
        raise ForaDoAr("sem resposta (queda simulada)")


# ------------------------------------------------------------------ as portas (API proposta)
def api_status(con=None) -> dict:
    con = con or conectar()
    _checar_no_ar(con)
    n = con.execute("SELECT COUNT(*) FROM anamneses WHERE estado='nova'").fetchone()[0]
    return {"sistema": "ROMEO (simulado)", "api": VERSAO_API, "anamneses_novas": n, "ficticio": True}


def api_anamneses_novas(limite: int = 10, con=None) -> list[dict]:
    """GET /camia/v1/anamneses-novas: anamneses ainda não entregues, já sem identificação."""
    con = con or conectar()
    _checar_no_ar(con)
    rows = con.execute("SELECT id FROM anamneses WHERE estado='nova' ORDER BY id LIMIT ?", (int(limite),)).fetchall()
    out = [pacote_anonimo(anamnese(r["id"], con)) for r in rows]
    for x in out:
        _log(con, "romeo->camia", "GET /camia/v1/anamneses-novas", x["codigo"], x)
    con.commit()
    return out


def api_confirmar_recebimento(codigo: str, con=None) -> dict:
    """POST /camia/v1/anamneses/{codigo}/recebida: a CamIA já pôs na fila."""
    con = con or conectar()
    _checar_no_ar(con)
    cur = con.execute("UPDATE anamneses SET estado='entregue', entregue_em=? WHERE codigo=? AND estado='nova'",
                      (_agora(), codigo))
    if not cur.rowcount and not con.execute("SELECT 1 FROM anamneses WHERE codigo=?", (codigo,)).fetchone():
        raise CodigoDesconhecido(codigo)
    _log(con, "camia->romeo", f"POST /camia/v1/anamneses/{codigo}/recebida", codigo, {"recebida": True})
    con.commit()
    return {"ok": True}


def api_receber_atendimento(codigo: str, payload: dict, con=None) -> dict:
    """POST /camia/v1/atendimentos/{codigo}: a CamIA devolve o que foi feito.
    O ROMEO junta pelo código e grava no prontuário. Idempotente: reenviar o
    mesmo atendimento substitui o anterior."""
    con = con or conectar()
    _checar_no_ar(con)
    r = con.execute("SELECT id FROM anamneses WHERE codigo=?", (codigo,)).fetchone()
    if not r:
        raise CodigoDesconhecido(codigo)
    con.execute("DELETE FROM atendimentos_camia WHERE codigo=?", (codigo,))
    con.execute("INSERT INTO atendimentos_camia (codigo, recebido_em, payload) VALUES (?,?,?)",
                (codigo, _agora(), json.dumps(payload, ensure_ascii=False)))
    con.execute("UPDATE anamneses SET estado='atendida', atendida_em=?, entregue_em=COALESCE(entregue_em, ?) "
                "WHERE codigo=?", (_agora(), _agora(), codigo))
    _log(con, "camia->romeo", f"POST /camia/v1/atendimentos/{codigo}", codigo, payload)
    con.commit()
    return {"ok": True, "codigo": codigo, "prontuario_atualizado": True}


# ------------------------------------------------------------------ prontuário consolidado (lado ROMEO)
def atendimento_devolvido(codigo: str, con=None) -> dict | None:
    con = con or conectar()
    r = con.execute("SELECT * FROM atendimentos_camia WHERE codigo=?", (codigo,)).fetchone()
    return {**dict(r), "payload": json.loads(r["payload"])} if r else None


def prontuario(paciente_id: int, con=None) -> dict:
    """O que o ROMEO mostra: paciente identificado + cada anamnese + o que a
    CamIA devolveu, juntados pelo código do caso."""
    con = con or conectar()
    p = paciente(paciente_id, con)
    eps = []
    for a in con.execute("SELECT id FROM anamneses WHERE paciente_id=? ORDER BY id DESC", (paciente_id,)):
        an = anamnese(a["id"], con)
        eps.append({**an, "devolvido": atendimento_devolvido(an["codigo"], con)})
    return {"paciente": p, "episodios": eps}


def registro_fronteira(con=None, limite: int = 30) -> list[dict]:
    con = con or conectar()
    return [{**dict(r), "corpo": json.loads(r["corpo"] or "null")}
            for r in con.execute("SELECT * FROM api_log ORDER BY id DESC LIMIT ?", (limite,))]
