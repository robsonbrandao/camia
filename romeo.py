"""
Conector CamIA <-> ROMEO (lado CamIA).

A CamIA conversa com o ROMEO só por duas portas (ver romeo_simulado.py):

    buscar_novas()   pega as anamneses novas (código do caso + relato sem
                     identificação), classifica e põe na fila, e avisa o ROMEO
                     que recebeu;
    devolver()       ao encerrar o paciente no box, manda de volta pelo código:
                     cor da IA, cor final e o ajuste (com motivo), procedimentos,
                     medicamentos, conduta, retorno e o pacote FHIR.

Se o ROMEO estiver fora do ar, a devolução fica na tabela romeo_envios
(PENDENTE) e é reenviada sozinha depois (sincronizar). A fila continua
funcionando pela pasta de anamneses (plano B).

Dois jeitos de falar com o ROMEO, mesmo contrato:
  - direto, com o ROMEO simulado deste computador (padrão da demo);
  - por HTTP, se CAMIA_ROMEO_URL estiver definido (ex.: o servidor de
    demonstração romeo_api.py, ou um dia o ROMEO de verdade). Token em
    CAMIA_ROMEO_TOKEN.

Pacientes marcados "ficticio" (os do ROMEO simulado) NÃO entram na base de
casos nem no treino: só passeiam pela fila e pelo atendimento.
"""

from __future__ import annotations

import datetime as dt
import json
import threading
import time
import urllib.error
import urllib.request

import base_casos
import config

ESQUEMA = """
CREATE TABLE IF NOT EXISTS romeo_envios (
    id INTEGER PRIMARY KEY,
    ticket_id INTEGER,
    codigo TEXT NOT NULL,
    criado_em TEXT NOT NULL,
    enviado_em TEXT,
    tentativas INTEGER NOT NULL DEFAULT 0,
    ultimo_erro TEXT,
    payload TEXT NOT NULL
);
"""

VERSAO_CAMIA = "Interface 4.2"


class RomeoErro(Exception):
    """O ROMEO não respondeu ou recusou (a CamIA guarda e tenta de novo)."""


# ------------------------------------------------------------------ conectores (mesmo contrato)
class ConectorLocal:
    """Fala direto com o ROMEO simulado deste computador."""
    nome = "ROMEO simulado (neste computador)"

    def _chamar(self, fn, *a):
        import romeo_simulado as rs
        try:
            return fn(*a)
        except rs.ForaDoAr as e:
            raise RomeoErro(str(e)) from e
        except rs.CodigoDesconhecido as e:
            raise RomeoErro(f"código desconhecido no ROMEO: {e}") from e

    def status(self) -> dict:
        import romeo_simulado as rs
        return self._chamar(rs.api_status)

    def anamneses_novas(self, limite: int) -> list[dict]:
        import romeo_simulado as rs
        return self._chamar(rs.api_anamneses_novas, limite)

    def confirmar_recebimento(self, codigo: str) -> dict:
        import romeo_simulado as rs
        return self._chamar(rs.api_confirmar_recebimento, codigo)

    def devolver_atendimento(self, codigo: str, payload: dict) -> dict:
        import romeo_simulado as rs
        return self._chamar(rs.api_receber_atendimento, codigo, payload)


class ConectorHTTP:
    """Fala com o ROMEO por HTTP (JSON). Mesmas rotas do romeo_api.py."""

    def __init__(self, url: str, token: str = "", timeout: float = 5):
        self.url, self.token, self.timeout = url.rstrip("/"), token, timeout
        self.nome = f"ROMEO por HTTP ({self.url})"

    def _req(self, metodo: str, rota: str, corpo: dict | None = None):
        dados = json.dumps(corpo, ensure_ascii=False).encode() if corpo is not None else None
        req = urllib.request.Request(self.url + rota, data=dados, method=metodo,
                                     headers={"Content-Type": "application/json",
                                              "Authorization": f"Bearer {self.token}"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read().decode() or "null")
        except urllib.error.HTTPError as e:
            raise RomeoErro(f"ROMEO respondeu {e.code}: {e.read().decode(errors='ignore')[:200]}") from e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise RomeoErro(f"ROMEO não respondeu ({e})") from e

    def status(self) -> dict:
        return self._req("GET", "/camia/v1/status")

    def anamneses_novas(self, limite: int) -> list[dict]:
        return self._req("GET", f"/camia/v1/anamneses-novas?limite={int(limite)}")

    def confirmar_recebimento(self, codigo: str) -> dict:
        return self._req("POST", f"/camia/v1/anamneses/{codigo}/recebida", {})

    def devolver_atendimento(self, codigo: str, payload: dict) -> dict:
        return self._req("POST", f"/camia/v1/atendimentos/{codigo}", payload)


def conector():
    url = config._env("CAMIA_ROMEO_URL", "")
    if url:
        return ConectorHTTP(url, config._env("CAMIA_ROMEO_TOKEN", "demo"))
    return ConectorLocal()


# ------------------------------------------------------------------ liga / desliga
def conectar(con=None):
    con = con or base_casos.conectar()
    con.executescript(ESQUEMA)
    return con


def ligado(con=None) -> bool:
    return base_casos.ajuste(conectar(con), "romeo_ligado", "0") == "1"


def ligar(valor: bool, con=None):
    con = conectar(con)
    base_casos.definir_ajuste(con, "romeo_ligado", "1" if valor else "0")
    base_casos._evento(con, "romeo", "ligado" if valor else "desligado")
    con.commit()


def status() -> dict:
    """{"no_ar": bool, "detalhe": str, "conector": str}"""
    c = conector()
    try:
        s = c.status()
        return {"no_ar": True, "detalhe": s, "conector": c.nome}
    except RomeoErro as e:
        return {"no_ar": False, "detalhe": str(e), "conector": c.nome}


# ------------------------------------------------------------------ porta 1: anamneses novas -> fila
def buscar_novas(triador, con=None, limite: int = 5, llm: bool | None = None) -> dict:
    """Pega as anamneses novas do ROMEO, classifica e põe na fila."""
    import fila
    con = fila.conectar(conectar(con))
    res = {"novos": [], "erro": ""}
    c = conector()
    try:
        novas = c.anamneses_novas(limite)
    except RomeoErro as e:
        res["erro"] = str(e)
        return res
    for a in novas:
        codigo = str(a.get("codigo") or "")
        relato = a.get("relato") or ""
        if not codigo or len(relato.split()) < 3:
            continue
        e = {"relato": relato, "texto_triagem": relato, "itens": None, "idade": a.get("idade"),
             "sexo": a.get("sexo") or "", "queixa": relato, "detalhes": "", "ref": f"romeo:{codigo}"}
        t = fila.triar_e_adicionar(triador, e, "romeo", llm=llm, con=con,
                                   extra_dados={"romeo_codigo": codigo, "ficticio": bool(a.get("ficticio"))})
        if t:
            res["novos"].append(t.senha)
        try:
            c.confirmar_recebimento(codigo)
        except RomeoErro as ex:            # fica na fila; o ROMEO entrega de novo e a ref repetida não duplica
            res["erro"] = str(ex)
    return res


# ------------------------------------------------------------------ porta 2: devolver o atendimento
def payload_devolucao(t, con=None) -> dict:
    """O que volta ao ROMEO quando o paciente é encerrado no box. Nada aqui
    identifica o paciente: o ROMEO junta pelo código."""
    import atendimento as at
    import exportar_sus
    import fila
    con = fila.conectar(conectar(con))
    ajustes = [{"de": r["de"], "para": r["para"], "motivo": r["motivo"], "box": r["box"], "quando": r["quando"]}
               for r in con.execute("SELECT * FROM fila_reclassificacoes WHERE ticket_id=? ORDER BY id", (t.id,))]
    d = t.dados
    p = {"codigo_caso": d.get("romeo_codigo", ""), "sistema": "CamIA", "versao": VERSAO_CAMIA,
         "enviado_em": dt.datetime.now().replace(microsecond=0).isoformat(),
         "desfecho": fila.FINAIS.get(t.estado, t.estado),
         "triagem": {"cor_ia": t.cor_ia, "cor_final": t.cor, "ajustada_no_box": bool(ajustes),
                     "ajustes": ajustes, "confianca_ia": d.get("confianca", ""),
                     "travas": d.get("travas", []), "sinais_alerta": d.get("sinais", []),
                     "pediu_ajuda_professora": fila.ja_pediu_ajuda(t.id, con)},
         "fila": {"senha": t.senha, "box": t.box, "atendido_por": t.clinico,
                  "chegada": t.chegada.isoformat() if t.chegada else None,
                  "chamado_em": t.chamado_em.isoformat() if t.chamado_em else None,
                  "fim_em": t.fim_em.isoformat() if t.fim_em else None},
         "atendimento": None, "fhir": None}
    a = at.carregar(t.atendimento_codigo, con) if t.atendimento_codigo else None
    if a is not None:
        p["atendimento"] = {
            "codigo": a.codigo, "situacao": a.situacao, "inicio": a.inicio, "fim": a.fim,
            "problemas": [{"codigo": x.split(":", 1)[1], "descricao": at.PROBLEMAS.get(x, x)} for x in a.problemas],
            "procedimentos": [{"sigtap": s, "descricao": at.PROCEDIMENTOS.get(s, ("", s))[1], "quantidade": q}
                              for s, q in a.procedimentos.items()],
            "dentes": a.dentes, "medicamentos": a.medicamentos,
            "posologia": exportar_caso_limpo(a.prescricao),
            "informacoes_clinicas": exportar_caso_limpo(a.informacoes_clinicas),
            "complicacao": exportar_sus._complicacao_txt(a) if a.complicacao else "",
            "conduta": [at.CONDUTA[c] for c in a.condutas_finais()],
            "retorno": ({"em_ate_dias": a.retorno_dias, "motivo": exportar_caso_limpo(a.retorno_motivo)}
                        if a.retorno else None)}
        b = exportar_sus.bundle_fhir(a)
        for e in b["entry"]:
            if e["resource"]["resourceType"] == "Patient":   # o ROMEO acha o paciente pelo código
                e["resource"]["identifier"] = [{"system": "urn:romeo:codigo-caso", "value": p["codigo_caso"]}]
        p["fhir"] = b
    return p


def exportar_caso_limpo(t: str) -> str:
    import exportar_caso
    return exportar_caso.desidentificar(t or "")


def devolver(tid: int, con=None) -> dict:
    """Monta a devolução do paciente encerrado, guarda e tenta enviar já.
    Devolve {"enviado": bool, "erro": str, "codigo": str}."""
    import fila
    con = fila.conectar(conectar(con))
    t = fila.carregar(tid, con)
    if t is None or not t.dados.get("romeo_codigo"):
        return {"enviado": False, "erro": "paciente não veio do ROMEO", "codigo": ""}
    payload = payload_devolucao(t, con)
    con.execute("DELETE FROM romeo_envios WHERE ticket_id=? AND enviado_em IS NULL", (tid,))
    cur = con.execute("INSERT INTO romeo_envios (ticket_id, codigo, criado_em, payload) VALUES (?,?,?,?)",
                      (tid, payload["codigo_caso"], payload["enviado_em"], json.dumps(payload, ensure_ascii=False)))
    con.commit()
    ok, erro = _tentar(con, cur.lastrowid)
    return {"enviado": ok, "erro": erro, "codigo": payload["codigo_caso"]}


def _tentar(con, envio_id: int) -> tuple[bool, str]:
    r = con.execute("SELECT * FROM romeo_envios WHERE id=?", (envio_id,)).fetchone()
    try:
        conector().devolver_atendimento(r["codigo"], json.loads(r["payload"]))
    except RomeoErro as e:
        con.execute("UPDATE romeo_envios SET tentativas=tentativas+1, ultimo_erro=? WHERE id=?", (str(e), envio_id))
        con.commit()
        return False, str(e)
    con.execute("UPDATE romeo_envios SET tentativas=tentativas+1, enviado_em=?, ultimo_erro=NULL WHERE id=?",
                (dt.datetime.now().replace(microsecond=0).isoformat(), envio_id))
    base_casos._evento(con, "romeo_devolvido", r["codigo"])
    con.commit()
    return True, ""


def pendentes(con=None) -> list[dict]:
    con = conectar(con)
    return [dict(r) for r in con.execute("SELECT id, ticket_id, codigo, criado_em, tentativas, ultimo_erro "
                                         "FROM romeo_envios WHERE enviado_em IS NULL ORDER BY id")]


def envios(con=None, limite: int = 30) -> list[dict]:
    con = conectar(con)
    return [dict(r) for r in con.execute("SELECT * FROM romeo_envios ORDER BY id DESC LIMIT ?", (limite,))]


def reenviar_pendentes(con=None) -> dict:
    con = conectar(con)
    ok = falha = 0
    for p in pendentes(con):
        enviado, _ = _tentar(con, p["id"])
        ok += enviado
        falha += not enviado
        if not enviado:          # ROMEO continua fora: não insiste nos outros agora
            break
    return {"enviados": ok, "falhas": falha, "restam": len(pendentes(con))}


# ------------------------------------------------------------------ rodada automática (tela Fila)
_RODANDO = threading.Lock()
_ULTIMA = {"t": 0.0}


def sincronizar(triador, con=None, limite: int = 5, llm: bool | None = None, intervalo_s: float = 6) -> dict | None:
    """Chamado pela tela Fila: busca anamneses novas e reenvia devoluções
    pendentes. Não faz nada se o ROMEO está desligado, se outra tela já está
    sincronizando ou se a última rodada foi há menos de `intervalo_s`."""
    if not ligado(con):
        return None
    if time.monotonic() - _ULTIMA["t"] < intervalo_s or not _RODANDO.acquire(blocking=False):
        return None
    try:
        _ULTIMA["t"] = time.monotonic()
        r = buscar_novas(triador, con, limite=limite, llm=llm)
        if not r["erro"] and pendentes(con):
            r["reenvio"] = reenviar_pendentes(con)
        return r
    finally:
        _RODANDO.release()


def recomecar_demo(con=None):
    """Apaga a demonstração do ROMEO dos dois lados: no ROMEO simulado
    (anamneses, devoluções, registro) e na CamIA (pacientes fictícios vindos
    do ROMEO na fila, seus atendimentos e envios). Pacientes reais não são tocados."""
    import atendimento as at
    import fila
    import romeo_simulado as rs
    con = fila.conectar(at.conectar(conectar(con)))
    ids = [r["id"] for r in con.execute("SELECT id, dados FROM fila WHERE origem='romeo'")
           if json.loads(r["dados"]).get("ficticio")]
    for tid in ids:
        t = fila.carregar(tid, con)
        if t.atendimento_codigo:
            con.execute("DELETE FROM atendimentos WHERE codigo=?", (t.atendimento_codigo,))
        con.execute("DELETE FROM fila_reclassificacoes WHERE ticket_id=?", (tid,))
        con.execute("DELETE FROM romeo_envios WHERE ticket_id=?", (tid,))
        con.execute("DELETE FROM fila WHERE id=?", (tid,))
    con.commit()
    rs.recomecar()
    return len(ids)
