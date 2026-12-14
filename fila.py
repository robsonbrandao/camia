"""
Fila virtual de atendimento com 5 boxes.

Cada paciente vira um TICKET que passa por estados:

    aguardando     chegou, a IA já classificou, está na fila
    chamado        um box chamou (fica travado para aquele box)
    em_atendimento o atendente do box começou o atendimento
    finalizado | encaminhado | desistiu   (fim)
    programado     só no modo simulação: paciente que ainda vai "chegar"

Quem decide a fila é a IA, sem esperar a professora. O humano entra no box:
confirma a cor, reclassifica (com motivo, registrado) ou pede ajuda à
professora (a fila não para).

Ordem da fila: Vermelho fura a fila. Os outros são ordenados pelo TEMPO QUE
FALTA até estourar o tempo máximo da cor (Laranja 10, Amarelo 60, Verde 120,
Azul 240 min). Assim quem espera há muito tempo sobe sozinho, e um Verde não
fica para sempre atrás dos Amarelos.

Travas automáticas (não dependem de ninguém):
  1. sinais de alerta sobem a cor por regra fixa (triagem.Triador já faz);
  2. confiança baixa -> entra com a cor MAIS GRAVE das duas possíveis e um
     selo "conferir no box";
  3. espera estourada -> o painel avisa para reavaliar o paciente.

Onde fica: tabelas `fila` e `fila_reclassificacoes` no mesmo banco local
(dados_triagem/base_casos.sqlite, fora do git). Guarda só o texto
desidentificado, como a base de casos.

Pasta de anamneses (Administração > Pastas): cada PDF que cai lá é lido,
classificado e posto na fila sozinho (ler_pasta_anamneses, chamado pela tela
Fila a cada 10 s). Repetido ou ilegível vai para com_problema/ e não entra
duas vezes (mesmo hash de conteúdo da base de casos).

Ao encerrar um paciente real, tudo o que foi feito vai para a pasta de treino
(consolidacao.py).

Modo simulação (demo): pacientes chegam sozinhos a cada poucos segundos, com
o relógio acelerado. Usa os PDFs da pasta de anamneses (os soltos e os de
lidos/), sem mover nada. Sem PDFs lá, usa os casos fictícios de
exemplos/casos_demo.json. Durante a simulação a leitura automática pausa.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import threading
from dataclasses import dataclass, field
from pathlib import Path

import base_casos
import classificacao
import config
import pastas
import triagem
from triagem import CORES, GRAV, ROTULO

N_BOXES = int(config._env("CAMIA_BOXES", "5"))
# Box reservado para emergência: fica FECHADO e só abre quando chega um
# paciente Vermelho e todos os outros boxes estão ocupados (regra da equipe).
BOX_EMERGENCIA = int(config._env("CAMIA_BOX_EMERGENCIA", "1"))
CORES_EMERGENCIA = {"vermelho"}
DEMO = Path(__file__).parent / "exemplos" / "casos_demo.json"

ATIVOS = ("aguardando", "chamado", "em_atendimento")
NO_BOX = ("chamado", "em_atendimento")
FINAIS = {"finalizado": "Finalizado", "encaminhado": "Encaminhado", "desistiu": "Desistiu / foi embora"}
ESTADOS = {"programado": "Vai chegar", "aguardando": "Na fila", "chamado": "Chamado",
           "em_atendimento": "Em atendimento", **FINAIS}
ORIGENS = {"lote": "Lote de anamneses", "pasta": "Pasta de anamneses", "recepcao": "Recepção",
           "clinico": "Clínico", "simulacao": "Simulação", "romeo": "ROMEO"}

ESQUEMA = """
CREATE TABLE IF NOT EXISTS fila (
    id INTEGER PRIMARY KEY,
    senha TEXT NOT NULL,
    simulacao INTEGER NOT NULL DEFAULT 0,
    estado TEXT NOT NULL,
    origem TEXT NOT NULL,
    ref TEXT UNIQUE,                 -- evita o mesmo PDF duas vezes na fila
    chegada TEXT,                    -- ISO (no modo simulação, no relógio da simulação)
    cor_ia TEXT,                     -- cor que a IA deu (já com as travas)
    cor TEXT,                        -- cor atual (muda se o box reclassificar)
    conferir INTEGER NOT NULL DEFAULT 0,
    confirmado INTEGER NOT NULL DEFAULT 0,
    box INTEGER,
    chamado_em TEXT, inicio_em TEXT, fim_em TEXT,
    ajuda INTEGER NOT NULL DEFAULT 0, ajuda_em TEXT,
    caso_codigo TEXT, atendimento_codigo TEXT,
    ordem_sim INTEGER,
    dados TEXT NOT NULL              -- relato, itens, idade, sexo, travas, justificativa...
);
CREATE INDEX IF NOT EXISTS ix_fila_estado ON fila(simulacao, estado);
CREATE TABLE IF NOT EXISTS equipe (       -- cadastro na Administração: nomes iguais nos relatórios
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL UNIQUE COLLATE NOCASE,
    papel TEXT NOT NULL DEFAULT 'estagiario',   -- estagiario | professor
    ativo INTEGER NOT NULL DEFAULT 1,
    criado_em TEXT
);
CREATE TABLE IF NOT EXISTS fila_reclassificacoes (
    id INTEGER PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES fila(id),
    quando TEXT NOT NULL,
    box INTEGER,
    de TEXT, para TEXT,
    motivo TEXT NOT NULL,
    simulacao INTEGER NOT NULL DEFAULT 0
);
"""


def conectar(con=None):
    con = con or base_casos.conectar()
    con.executescript(ESQUEMA)
    if "clinico" not in {r[1] for r in con.execute("PRAGMA table_info(fila)")}:
        con.execute("ALTER TABLE fila ADD COLUMN clinico TEXT")     # quem pegou o paciente no box
        con.commit()
    return con


def _iso(d: dt.datetime) -> str:
    return d.replace(microsecond=0).isoformat()


def _de_iso(s: str | None) -> dt.datetime | None:
    return dt.datetime.fromisoformat(s) if s else None


# ------------------------------------------------------------------ relógio
def config_sim(con) -> dict:
    try:
        return json.loads(base_casos.ajuste(con, "fila_sim", "") or "{}")
    except ValueError:
        return {}


def _salvar_sim(con, c: dict):
    con.execute("INSERT INTO ajustes VALUES ('fila_sim', ?) ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor",
                (json.dumps(c),))
    con.commit()


def simulando(con) -> bool:
    return bool(config_sim(con).get("ativo"))


def agora(con=None, real: dt.datetime | None = None) -> dt.datetime:
    """Hora da fila. No modo simulação o relógio anda `fator` vezes mais rápido."""
    real = real or dt.datetime.now()
    c = config_sim(conectar(con))
    if not c.get("ativo"):
        return real.replace(microsecond=0)
    ini = _de_iso(c["inicio_real"])
    return (ini + (real - ini) * float(c.get("fator", 1))).replace(microsecond=0)


def para_real(con, d: dt.datetime, real: dt.datetime | None = None) -> dt.datetime:
    """Converte uma hora da simulação na hora real equivalente (para o Atendimento):
    mantém a ESPERA simulada até agora."""
    real = real or dt.datetime.now()
    return (real - (agora(con, real) - d)).replace(microsecond=0)


# ------------------------------------------------------------------ ticket
@dataclass
class Ticket:
    id: int
    senha: str
    simulacao: bool
    estado: str
    origem: str
    chegada: dt.datetime
    cor_ia: str
    cor: str
    conferir: bool
    confirmado: bool
    box: int | None
    chamado_em: dt.datetime | None
    inicio_em: dt.datetime | None
    fim_em: dt.datetime | None
    ajuda: bool
    ajuda_em: dt.datetime | None
    caso_codigo: str
    atendimento_codigo: str
    dados: dict = field(default_factory=dict)
    clinico: str = ""

    @classmethod
    def da_linha(cls, r) -> "Ticket":
        return cls(id=r["id"], senha=r["senha"], simulacao=bool(r["simulacao"]), estado=r["estado"],
                   origem=r["origem"], chegada=_de_iso(r["chegada"]), cor_ia=r["cor_ia"], cor=r["cor"],
                   conferir=bool(r["conferir"]), confirmado=bool(r["confirmado"]), box=r["box"],
                   chamado_em=_de_iso(r["chamado_em"]), inicio_em=_de_iso(r["inicio_em"]),
                   fim_em=_de_iso(r["fim_em"]), ajuda=bool(r["ajuda"]), ajuda_em=_de_iso(r["ajuda_em"]),
                   caso_codigo=r["caso_codigo"] or "", atendimento_codigo=r["atendimento_codigo"] or "",
                   dados=json.loads(r["dados"]), clinico=(r["clinico"] if "clinico" in r.keys() else "") or "")

    # ---- tempos
    def limite_min(self) -> int:
        return int(classificacao.nivel_por_cor(self.cor).get("tempo_max_min") or 0)

    def espera_min(self, ag: dt.datetime) -> float:
        fim = self.chamado_em if self.estado != "aguardando" and self.chamado_em else ag
        return max(0.0, (fim - self.chegada).total_seconds() / 60)

    def restante_min(self, ag: dt.datetime) -> float:
        """Minutos até estourar o tempo máximo da cor (negativo = estourou)."""
        return self.limite_min() - self.espera_min(ag)

    def estourou(self, ag: dt.datetime) -> bool:
        if self.cor == "vermelho":
            return self.estado == "aguardando" and self.espera_min(ag) >= 1
        return self.restante_min(ag) < 0

    def resumo(self, n: int = 120) -> str:
        t = (self.dados.get("queixa") or self.dados.get("relato") or "").strip().replace("\n", " ")
        return t if len(t) <= n else t[: n - 1].rstrip() + "…"

    def relato(self) -> str:
        return self.dados.get("relato", "")

    @property
    def so_demonstracao(self) -> bool:
        """Simulação ou paciente fictício (ex.: os do ROMEO simulado): passa
        pela fila e pelo atendimento, mas não entra na base de casos nem no treino."""
        return self.simulacao or bool(self.dados.get("ficticio"))

    @property
    def romeo_codigo(self) -> str:
        """Código do caso no ROMEO (só nos pacientes que vieram de lá)."""
        return self.dados.get("romeo_codigo", "")


def chave_ordem(t: Ticket, ag: dt.datetime) -> tuple:
    """Vermelho fura a fila; depois, quem tem menos tempo até estourar; empate: mais grave, quem chegou antes."""
    return (0 if t.cor == "vermelho" else 1, round(t.restante_min(ag), 3), GRAV[t.cor], t.chegada, t.id)


# ------------------------------------------------------------------ travas
def aplicar_travas(s: triagem.Sugestao) -> dict:
    """A partir da sugestão da triagem, decide a cor com que o paciente entra
    na fila e se leva o selo "conferir no box"."""
    cor, travas, conferir = s.cor, [], False
    if s.alerta_vermelho:
        travas.append("Sinal de emergência no relato: Vermelho por regra fixa ("
                      + "; ".join(x["descricao"] for x in s.sinais if x["nivel"] == "vermelho") + ").")
        conferir = True
    elif s.escalado_de and s.cor != s.cor_antes_regras:
        travas.append(f"Sinal de alerta: subiu de {ROTULO[s.escalado_de]} para {ROTULO[s.cor]} por regra fixa.")
    elif s.escalado_de:
        travas.append(f"Na dúvida entre {ROTULO[s.escalado_de]} e {ROTULO[s.cor]}, ficou a mais grave.")
    if s.confianca == "baixa":
        conferir = True
        ordem = sorted(s.probs, key=lambda c: -s.probs[c])
        outra = next((c for c in ordem if c != cor), None)
        if outra and GRAV[outra] < GRAV[cor]:
            travas.append(f"Confiança baixa: ficou entre {ROTULO[cor]} e {ROTULO[outra]} e entrou com a mais "
                          f"grave ({ROTULO[outra]}).")
            cor = outra
        else:
            travas.append("Confiança baixa: conferir a cor no box.")
    return {"cor": cor, "conferir": conferir, "travas": travas}


def _sugestao_json(s: triagem.Sugestao) -> dict:
    """A sugestão inteira, para a página Box mostrar a mesma ficha da Triagem."""
    return json.loads(json.dumps(s.como_dict(), ensure_ascii=False, default=float))


def _resumo_sugestao(s: triagem.Sugestao) -> dict:
    return {"cor_sugerida": s.cor, "confianca": s.confianca, "justificativa": s.justificativa,
            "metodo": s.metodo, "sinais": [x["descricao"] for x in s.sinais],
            "alerta_vermelho": bool(s.alerta_vermelho),
            "motivos_confianca": [m["texto"] for m in (s.confianca_detalhe or {}).get("motivos", [])][:4]}


# ------------------------------------------------------------------ entrada
def _senha(con, simulacao: bool, quando: dt.datetime) -> str:
    if simulacao:
        n = con.execute("SELECT COUNT(*) FROM fila WHERE simulacao=1").fetchone()[0] + 1
        return f"S{n:02d}"
    dia = quando.date().isoformat()
    n = con.execute("SELECT COUNT(*) FROM fila WHERE simulacao=0 AND substr(chegada,1,10)=?", (dia,)).fetchone()[0] + 1
    return f"P{n:03d}"


def adicionar(sug: triagem.Sugestao, *, relato: str, origem: str, queixa: str = "", detalhes: str = "",
              itens: dict | None = None, idade=None, sexo: str = "", texto_triagem: str = "",
              ref: str | None = None, simulacao: bool | None = None, estado: str = "aguardando",
              ordem_sim: int | None = None, perguntas_rapidas: list[str] | None = None,
              extra_dados: dict | None = None, con=None) -> Ticket | None:
    """Põe o paciente na fila já classificado. Devolve None se `ref` já estava na fila."""
    con = conectar(con)
    sim = simulando(con) if simulacao is None else simulacao
    ag = agora(con)
    trava = aplicar_travas(sug)
    dados = {"relato": base_casos.desidentificar(relato), "queixa": base_casos.desidentificar(queixa or relato),
             "detalhes": base_casos.desidentificar(detalhes), "itens": itens or {}, "idade": idade, "sexo": sexo,
             "texto_triagem": base_casos.desidentificar(texto_triagem), "travas": trava["travas"],
             "perguntas_rapidas": perguntas_rapidas or [], **_resumo_sugestao(sug),
             "sugestao": _sugestao_json(sug), **(extra_dados or {})}
    try:
        cur = con.execute(
            "INSERT INTO fila (senha, simulacao, estado, origem, ref, chegada, cor_ia, cor, conferir, ordem_sim, dados) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (_senha(con, sim, ag), int(sim), estado, origem, ref, _iso(ag) if estado == "aguardando" else None,
             trava["cor"], trava["cor"], int(trava["conferir"]), ordem_sim, json.dumps(dados, ensure_ascii=False)))
    except Exception as e:      # ref repetida
        if "UNIQUE" in str(e):
            return None
        raise
    base_casos._evento(con, "fila_chegada", f"{cur.lastrowid} {origem}")
    con.commit()
    return carregar(cur.lastrowid, con)


def ref_pdf(texto_pdf: str) -> str:
    return "pdf:" + base_casos.hash_documento(texto_pdf)


def ref_texto(texto: str) -> str:
    return "txt:" + hashlib.sha256(f"{dt.datetime.now().isoformat()}|{texto}".encode()).hexdigest()[:24]


def entrada_do_pdf(dados_pdf: bytes) -> dict:
    """PDF da anamnese -> o que a triagem precisa (lido só em memória)."""
    import anamnese_pdf
    bruto = anamnese_pdf.texto_do_pdf(dados_pdf)
    conv = anamnese_pdf.converter(anamnese_pdf.ler_anamnese(bruto))
    if not conv.queixa.strip():
        raise ValueError("queixa principal não encontrada (é a 'Impressão de Anamnese'?)")
    return {"relato": conv.relato, "texto_triagem": conv.texto_triagem, "itens": conv.itens, "idade": conv.idade,
            "sexo": conv.sexo, "queixa": conv.queixa, "detalhes": conv.detalhes, "ref": ref_pdf(bruto)}


def triar_e_adicionar(triador, e: dict, origem: str, llm: bool | None = None, con=None, **extra) -> Ticket | None:
    sug = triador.sugerir(e["texto_triagem"] or e["relato"], idade=e.get("idade"), itens=e.get("itens") or None,
                          faixa=triagem.faixa_de_idade(e.get("idade")) if e.get("itens") else "", llm=llm)
    return adicionar(sug, relato=e["relato"], origem=origem, queixa=e.get("queixa", ""),
                     detalhes=e.get("detalhes", ""), itens=e.get("itens"), idade=e.get("idade"),
                     sexo=e.get("sexo", ""), texto_triagem=e.get("texto_triagem", ""), ref=e.get("ref"),
                     con=con, **extra)


_LENDO = threading.Lock()


def ler_pasta_anamneses(triador, pasta: Path | None = None, con=None, limite: int | None = None,
                        llm: bool | None = None) -> dict:
    """Põe na fila cada PDF solto na pasta de anamneses. Lido -> lidos/;
    repetido (já esteve na fila) ou ilegível -> com_problema/. Se outra tela já
    está lendo a pasta, não faz nada (devolve ocupado=True)."""
    res = {"novos": [], "repetidos": [], "problemas": [], "ocupado": False}
    if not _LENDO.acquire(blocking=False):
        res["ocupado"] = True
        return res
    try:
        con = conectar(con)
        pasta = Path(pasta or pastas.obter("anamneses"))
        pasta.mkdir(parents=True, exist_ok=True)
        for pdf in pastas.pdfs(pasta)[:limite]:
            try:
                e = entrada_do_pdf(pdf.read_bytes())
            except Exception as ex:
                base_casos._mover(pdf, pasta / pastas.COM_PROBLEMA)
                res["problemas"].append(f"{pdf.name}: não consegui ler ({ex})")
                continue
            t = triar_e_adicionar(triador, e, "pasta", llm=llm, con=con)
            if t:
                base_casos._mover(pdf, pasta / pastas.LIDOS)
                res["novos"].append(t.senha)
            else:
                _mover_repetido(pdf, pasta / pastas.COM_PROBLEMA)
                res["repetidos"].append(pdf.name)
        if res["problemas"] or res["repetidos"]:
            base_casos._evento(con, "pasta_anamneses",
                               f"{len(res['novos'])} na fila, {len(res['repetidos'])} repetidos, "
                               f"{len(res['problemas'])} ilegíveis")
            con.commit()
        return res
    finally:
        _LENDO.release()


def ler_pasta_chegadas(triador, pasta: Path | None = None, con=None) -> dict:
    """Nome antigo (versões até a Interface 3.9)."""
    return ler_pasta_anamneses(triador, pasta, con)


def _mover_repetido(pdf: Path, destino: Path):
    destino.mkdir(parents=True, exist_ok=True)
    novo = pdf.with_name(f"REPETIDO - {pdf.name}")
    pdf.rename(novo)
    base_casos._mover(novo, destino)


# ------------------------------------------------------------------ leitura
def carregar(tid: int, con=None) -> Ticket | None:
    r = conectar(con).execute("SELECT * FROM fila WHERE id=?", (tid,)).fetchone()
    return Ticket.da_linha(r) if r else None


def tickets(con=None, estados=ATIVOS, simulacao: bool | None = None) -> list[Ticket]:
    con = conectar(con)
    sim = simulando(con) if simulacao is None else simulacao
    q = f"SELECT * FROM fila WHERE simulacao=? AND estado IN ({','.join('?' * len(estados))}) ORDER BY id"
    return [Ticket.da_linha(r) for r in con.execute(q, (int(sim), *estados)).fetchall()]


def fila_ordenada(con=None, ag: dt.datetime | None = None) -> list[Ticket]:
    con = conectar(con)
    ag = ag or agora(con)
    return sorted(tickets(con, ("aguardando",)), key=lambda t: chave_ordem(t, ag))


def boxes(con=None) -> dict[int, Ticket | None]:
    no_box = {t.box: t for t in tickets(con, NO_BOX)}
    return {b: no_box.get(b) for b in range(1, N_BOXES + 1)}


def finalizados_hoje(con=None) -> list[Ticket]:
    con = conectar(con)
    dia = agora(con).date().isoformat()
    return [t for t in tickets(con, tuple(FINAIS)) if t.fim_em and t.fim_em.date().isoformat() == dia]


# ------------------------------------------------------------------ ações do box
class FilaErro(Exception):
    pass


def box_emergencia_aberto(con=None, bx: dict | None = None, ordem: list | None = None) -> bool:
    """O box de emergência abre quando há um Vermelho esperando e todos os
    outros boxes estão ocupados."""
    con = conectar(con)
    bx = bx if bx is not None else boxes(con)
    outros_ocupados = all(t is not None for b, t in bx.items() if b != BOX_EMERGENCIA)
    ordem = ordem if ordem is not None else fila_ordenada(con)
    return outros_ocupados and any(t.cor in CORES_EMERGENCIA for t in ordem)


def _pode_no_box(con, box: int, t: "Ticket") -> None:
    if box != BOX_EMERGENCIA:
        return
    if t.cor not in CORES_EMERGENCIA:
        raise FilaErro(f"O box {BOX_EMERGENCIA} é reservado para emergência (Vermelho).")
    if not all(x is not None for b, x in boxes(con).items() if b != BOX_EMERGENCIA):
        raise FilaErro(f"O box {BOX_EMERGENCIA} só abre quando todos os outros boxes estão ocupados. "
                       "Há box livre: chame a emergência por ele.")


def _set(con, tid: int, **campos):
    sets = ", ".join(f"{k}=?" for k in campos)
    con.execute(f"UPDATE fila SET {sets} WHERE id=?", (*campos.values(), tid))


def chamar_proximo(box: int, con=None) -> Ticket | None:
    """Chama o primeiro da fila para o box. O ticket fica travado: dois boxes
    nunca chamam o mesmo paciente (a troca de estado é condicional)."""
    con = conectar(con)
    if boxes(con).get(box):
        raise FilaErro(f"O box {box} já está com um paciente. Encerre ou devolva antes de chamar outro.")
    ag = agora(con)
    candidatos = fila_ordenada(con, ag)
    if box == BOX_EMERGENCIA:
        if not box_emergencia_aberto(con, ordem=candidatos):
            raise FilaErro(f"O box {BOX_EMERGENCIA} é reservado para emergência: só abre quando chega um Vermelho "
                           "e todos os outros boxes estão ocupados.")
        candidatos = [t for t in candidatos if t.cor in CORES_EMERGENCIA]
    for t in candidatos:
        cur = con.execute("UPDATE fila SET estado='chamado', box=?, chamado_em=? WHERE id=? AND estado='aguardando'",
                          (box, _iso(ag), t.id))
        if cur.rowcount == 1:
            base_casos._evento(con, "fila_chamado", f"{t.id} box {box}")
            con.commit()
            return carregar(t.id, con)
    return None


def chamar(tid: int, box: int, con=None) -> Ticket:
    """Chama um paciente específico (ex.: Vermelho que chegou andando até o box)."""
    con = conectar(con)
    if boxes(con).get(box):
        raise FilaErro(f"O box {box} já está com um paciente.")
    alvo = carregar(tid, con)
    if alvo is not None:
        _pode_no_box(con, box, alvo)
    cur = con.execute("UPDATE fila SET estado='chamado', box=?, chamado_em=? WHERE id=? AND estado='aguardando'",
                      (box, _iso(agora(con)), tid))
    if cur.rowcount != 1:
        raise FilaErro("Esse paciente já foi chamado por outro box.")
    con.commit()
    return carregar(tid, con)


def _do_box(con, tid: int, box: int | None) -> Ticket:
    t = carregar(tid, con)
    if t is None or t.estado not in NO_BOX or (box is not None and t.box != box):
        raise FilaErro("Este paciente não está mais neste box.")
    return t


def reclassificar(tid: int, cor: str, motivo: str, box: int | None = None, con=None) -> Ticket:
    """O atendente muda a cor no box. Motivo curto é obrigatório e fica registrado."""
    con = conectar(con)
    motivo = (motivo or "").strip()
    if cor not in CORES:
        raise FilaErro("Cor inválida.")
    if len(motivo) < 3:
        raise FilaErro("Escreva o motivo da mudança (uma frase curta, sem o nome do paciente).")
    t = _do_box(con, tid, box)
    if cor == t.cor:
        raise FilaErro("Essa já é a cor atual.")
    con.execute("INSERT INTO fila_reclassificacoes (ticket_id, quando, box, de, para, motivo, simulacao) "
                "VALUES (?,?,?,?,?,?,?)", (tid, _iso(dt.datetime.now()), t.box, t.cor, cor,
                                           base_casos.desidentificar(motivo), int(t.simulacao)))
    _set(con, tid, cor=cor, confirmado=1, conferir=0)
    if t.caso_codigo and not t.so_demonstracao:
        base_casos.rotular(t.caso_codigo, cor, "estagiario", motivo, con=con)
    con.commit()
    return carregar(tid, con)


def confirmar(tid: int, box: int | None = None, con=None) -> Ticket:
    con = conectar(con)
    _do_box(con, tid, box)
    _set(con, tid, confirmado=1, conferir=0)
    con.commit()
    return carregar(tid, con)


def iniciar(tid: int, box: int | None = None, con=None) -> Ticket:
    """Começa o atendimento. Registra o caso na base (cor do atendente, que só
    treina depois que o professor confirmar, como na Triagem)."""
    con = conectar(con)
    t = _do_box(con, tid, box)
    if t.estado == "em_atendimento":
        return t
    campos = {"estado": "em_atendimento", "inicio_em": _iso(agora(con)), "confirmado": 1}
    if not t.so_demonstracao and not t.caso_codigo:
        d = t.dados
        motivo = _ultimo_motivo(con, tid)
        campos["caso_codigo"] = base_casos.registrar_atendimento(
            queixa=d.get("queixa") or d.get("relato", ""), itens=d.get("itens") or None, idade=d.get("idade"),
            sexo=d.get("sexo", ""), detalhes=d.get("detalhes", ""), cor_sugerida=t.cor_ia, cor=t.cor,
            papel="estagiario", comentario=f"Fila {t.senha}" + (f": {motivo}" if motivo else ""), con=con)
    _set(con, tid, **campos)
    base_casos._evento(con, "fila_inicio", f"{tid} box {t.box}")
    con.commit()
    return carregar(tid, con)


def _ultimo_motivo(con, tid: int) -> str:
    r = con.execute("SELECT motivo FROM fila_reclassificacoes WHERE ticket_id=? ORDER BY id DESC LIMIT 1",
                    (tid,)).fetchone()
    return r[0] if r else ""


def pedir_ajuda(tid: int, box: int | None = None, con=None, sugerido_pela_ia: bool = False) -> Ticket:
    """Avisa a professora. `sugerido_pela_ia`: o pedido veio do aviso de
    confiança baixa (fica no registro para contar quantas vezes a IA chamou)."""
    con = conectar(con)
    _do_box(con, tid, box)
    _set(con, tid, ajuda=1, ajuda_em=_iso(dt.datetime.now()))
    base_casos._evento(con, "fila_ajuda", f"{tid} confianca_baixa" if sugerido_pela_ia else str(tid))
    con.commit()
    return carregar(tid, con)


def definir_clinico(tid: int, nome: str, con=None) -> Ticket:
    """Quem pegou o paciente no box (para acompanhar o desempenho de cada
    estagiário). Fica só no banco local."""
    con = conectar(con)
    nome = " ".join((nome or "").split())[:60]
    if len(nome) < 2:
        raise FilaErro("Escreva o seu nome.")
    _set(con, tid, clinico=nome)
    con.commit()
    return carregar(tid, con)


PAPEIS_EQUIPE = {"estagiario": "Estagiário(a)", "professor": "Professor(a)/supervisor(a)"}


def equipe(con=None, so_ativos: bool = True) -> list[dict]:
    """A equipe cadastrada na Administração (o box escolhe o nome daqui)."""
    con = conectar(con)
    q = "SELECT * FROM equipe" + (" WHERE ativo=1" if so_ativos else "") + " ORDER BY nome COLLATE NOCASE"
    return [dict(r) for r in con.execute(q)]


def cadastrar(nome: str, papel: str = "estagiario", con=None) -> str:
    """Novo nome na equipe. O mesmo nome (sem diferenciar maiúsculas) não entra duas vezes."""
    con = conectar(con)
    nome = " ".join((nome or "").split())[:60]
    if len(nome) < 3:
        raise FilaErro("Escreva o nome completo (pelo menos 3 letras).")
    if papel not in PAPEIS_EQUIPE:
        raise FilaErro("Papel inválido.")
    r = con.execute("SELECT id, ativo FROM equipe WHERE nome=?", (nome,)).fetchone()
    if r:
        if r["ativo"]:
            raise FilaErro(f"{nome} já está na equipe.")
        con.execute("UPDATE equipe SET ativo=1, papel=? WHERE id=?", (papel, r["id"]))
    else:
        con.execute("INSERT INTO equipe (nome, papel, criado_em) VALUES (?,?,?)",
                    (nome, papel, _iso(dt.datetime.now())))
    base_casos._evento(con, "equipe", f"+ {papel}")
    con.commit()
    return nome


def desativar(membro_id: int, con=None):
    """Sai da lista do box; o histórico (relatórios) continua com o nome."""
    con = conectar(con)
    con.execute("UPDATE equipe SET ativo=0 WHERE id=?", (membro_id,))
    con.commit()


def clinicos(con=None) -> list[str]:
    """Nomes para o box: a equipe ativa cadastrada na Administração."""
    return [m["nome"] for m in equipe(con)]


def ajuda_atendida(tid: int, con=None) -> Ticket:
    con = conectar(con)
    _set(con, tid, ajuda=0)
    con.commit()
    return carregar(tid, con)


def devolver(tid: int, box: int | None = None, con=None) -> Ticket:
    """Paciente não veio ao box: volta para a fila no mesmo lugar (a chegada não muda)."""
    con = conectar(con)
    _do_box(con, tid, box)
    _set(con, tid, estado="aguardando", box=None, chamado_em=None, inicio_em=None, ajuda=0)
    con.commit()
    return carregar(tid, con)


def encerrar(tid: int, desfecho: str = "finalizado", box: int | None = None, con=None) -> Ticket:
    if desfecho not in FINAIS:
        raise FilaErro("Desfecho inválido.")
    con = conectar(con)
    t = carregar(tid, con)
    if t is None or t.estado not in ATIVOS or (box is not None and t.box != box):
        raise FilaErro("Este paciente não está mais ativo.")
    _set(con, tid, estado=desfecho, fim_em=_iso(agora(con)), ajuda=0)
    base_casos._evento(con, "fila_fim", f"{tid} {desfecho}")
    con.commit()
    if not t.so_demonstracao:
        # Tudo o que foi feito com este paciente vai para a pasta de treino.
        import consolidacao
        consolidacao.consolidar(tid, con)
    if t.romeo_codigo:
        # Veio do ROMEO: devolve o que foi feito pelo código do caso. Se o ROMEO
        # estiver fora do ar, fica pendente e é reenviado depois (romeo.sincronizar).
        import romeo
        try:
            r = romeo.devolver(tid, con)
        except Exception as ex:          # nunca impede de liberar o box
            r = {"enviado": False, "erro": str(ex), "codigo": t.romeo_codigo}
        base_casos._evento(con, "romeo_encerrar", f"{tid} {'enviado' if r['enviado'] else 'pendente'}")
        con.commit()
    return carregar(tid, con)


def ligar_atendimento(tid: int, codigo: str, con=None):
    con = conectar(con)
    _set(con, tid, atendimento_codigo=codigo)
    con.commit()


def origem_atendimento(t: Ticket, con=None) -> dict:
    """Dados para a página Atendimento (mesmo formato que a Triagem manda).
    A chegada é a da fila: o Painel do gestor mede a espera real."""
    con = conectar(con)
    chegada = para_real(con, t.chegada) if t.simulacao else t.chegada
    return {"chave": f"fila|{t.id}", "caso_codigo": t.caso_codigo, "cor": t.cor, "demo": t.so_demonstracao,
            "papel": "estagiario", "idade": t.dados.get("idade"), "sexo": t.dados.get("sexo", ""),
            "relato": t.relato(), "perguntas_rapidas": t.dados.get("perguntas_rapidas", []),
            "chegada": chegada.isoformat(timespec="minutes"), "palavras_chave": [],
            "destino": "", "hipoteses": [], "fila_ticket": t.id}


# ------------------------------------------------------------------ relatório
# Pacientes fictícios (ROMEO simulado) ficam fora dos números reais, como a simulação.
SEM_FICTICIO = "COALESCE(json_extract(dados, '$.ficticio'), 0) = 0"

def reclassificacoes(con=None, incluir_simulacao: bool = False) -> list[dict]:
    con = conectar(con)
    q = ("SELECT r.*, f.senha, f.cor_ia FROM fila_reclassificacoes r JOIN fila f ON f.id = r.ticket_id"
         + ("" if incluir_simulacao else " WHERE r.simulacao = 0 AND " + SEM_FICTICIO.replace("dados", "f.dados"))
         + " ORDER BY r.id DESC")
    return [dict(r) for r in con.execute(q).fetchall()]


def concordancia(con=None, incluir_simulacao: bool = False) -> dict:
    """Quantos pacientes atendidos no box ficaram com a cor da IA."""
    con = conectar(con)
    q = ("SELECT cor_ia, cor FROM fila WHERE estado IN ('em_atendimento','finalizado','encaminhado') "
         + ("" if incluir_simulacao else "AND simulacao = 0 AND " + SEM_FICTICIO))
    rows = con.execute(q).fetchall()
    n = len(rows)
    iguais = sum(1 for r in rows if r["cor_ia"] == r["cor"])
    subiu = sum(1 for r in rows if GRAV[r["cor"]] < GRAV[r["cor_ia"]])
    desceu = sum(1 for r in rows if GRAV[r["cor"]] > GRAV[r["cor_ia"]])
    return {"n": n, "iguais": iguais, "subiu": subiu, "desceu": desceu,
            "taxa": (iguais / n) if n else None}


def ja_pediu_ajuda(tid: int, con=None) -> bool:
    """O box já pediu ajuda para este paciente alguma vez (mesmo que a
    professora já tenha vindo)."""
    con = conectar(con)
    return any((r["detalhe"] or "").split()[:1] == [str(tid)]
               for r in con.execute("SELECT detalhe FROM eventos WHERE acao='fila_ajuda'"))


def pedidos_de_ajuda(con=None, incluir_simulacao: bool = False) -> dict:
    """Quantas vezes o box pediu ajuda à professora, e quantas dessas vieram
    do aviso de confiança baixa da CamIA."""
    con = conectar(con)
    sim = {r["id"]: r["simulacao"] for r in con.execute("SELECT id, simulacao FROM fila")}
    total = pela_ia = 0
    for r in con.execute("SELECT detalhe FROM eventos WHERE acao='fila_ajuda'"):
        partes = (r["detalhe"] or "").split()
        try:
            tid = int(partes[0])
        except (IndexError, ValueError):
            continue
        if tid not in sim or (sim[tid] and not incluir_simulacao):
            continue
        total += 1
        pela_ia += "confianca_baixa" in partes
    return {"total": total, "pela_ia": pela_ia}


# ------------------------------------------------------------------ simulação
def fontes_simulacao(pasta: Path | None = None) -> dict:
    """PDFs da simulação: os da pasta de anamneses (lidos/ primeiro, depois os
    soltos), por nome. Nada é movido."""
    pasta = Path(pasta or pastas.obter("anamneses"))
    pdfs = pastas.pdfs(pasta / pastas.LIDOS) + pastas.pdfs(pasta) if pasta.exists() else []
    return {"pasta": pasta, "pdfs": pdfs, "usa_pdfs": bool(pdfs)}


def _entradas_simulacao(pasta: Path | None = None, limite: int = 30) -> tuple[list[dict], list[str]]:
    f = fontes_simulacao(pasta)
    entradas, problemas = [], []
    if f["usa_pdfs"]:
        for p in f["pdfs"][:limite]:
            try:
                entradas.append(entrada_do_pdf(p.read_bytes()))
            except Exception as ex:
                problemas.append(f"{p.name}: {ex}")
    else:
        casos = json.loads(DEMO.read_text(encoding="utf-8"))["casos"]
        for c in casos:
            entradas.append({"relato": c["relato"], "texto_triagem": c["relato"], "itens": None,
                             "idade": c.get("idade"), "sexo": "", "queixa": c["relato"], "detalhes": ""})
    return entradas, problemas


def iniciar_simulacao(triador, *, intervalo_seg: int = 8, fator: float = 10, boxes_auto: int = 3,
                      pasta: Path | None = None, limite: int = 30, con=None) -> dict:
    """Prepara os pacientes da simulação (já classificados, sem a IA local para
    ser rápido) e liga o relógio acelerado. Apaga a simulação anterior."""
    con = conectar(con)
    limpar_simulacao(con)
    entradas, problemas = _entradas_simulacao(pasta, limite)
    agora_real = dt.datetime.now()
    _salvar_sim(con, {"ativo": False})
    for i, e in enumerate(entradas):
        sug = triador.sugerir(e["texto_triagem"] or e["relato"], idade=e.get("idade"), itens=e.get("itens") or None,
                              faixa=triagem.faixa_de_idade(e.get("idade")) if e.get("itens") else "", llm=False)
        adicionar(sug, relato=e["relato"], origem="simulacao", queixa=e.get("queixa", ""),
                  detalhes=e.get("detalhes", ""), itens=e.get("itens"), idade=e.get("idade"), sexo=e.get("sexo", ""),
                  texto_triagem=e.get("texto_triagem", ""), ref=f"sim:{i}", simulacao=True, estado="programado",
                  ordem_sim=i, con=con)
    _salvar_sim(con, {"ativo": True, "inicio_real": _iso(agora_real), "fator": float(fator),
                      "intervalo_seg": int(intervalo_seg), "boxes_auto": int(boxes_auto),
                      "ultima_chegada_real": None, "total": len(entradas),
                      "fonte": "pdfs" if fontes_simulacao(pasta)["usa_pdfs"] else "exemplo"})
    return {"n": len(entradas), "problemas": problemas}


def limpar_simulacao(con=None):
    con = conectar(con)
    con.execute("DELETE FROM fila_reclassificacoes WHERE simulacao=1")
    con.execute("DELETE FROM fila WHERE simulacao=1")
    _salvar_sim(con, {"ativo": False})


def _duracao_auto(t: Ticket) -> int:
    """Duração (min da simulação) de um atendimento feito por box automático."""
    return 15 + (t.id * 7) % 21


def passo_simulacao(con=None, real: dt.datetime | None = None) -> list[str]:
    """Um 'tique' da simulação: chega o próximo paciente na hora, e os boxes
    automáticos chamam e encerram pacientes. Devolve o que aconteceu."""
    con = conectar(con)
    c = config_sim(con)
    if not c.get("ativo"):
        return []
    real = real or dt.datetime.now()
    ag = agora(con, real)
    feito = []
    ult = _de_iso(c.get("ultima_chegada_real"))
    if ult is None or (real - ult).total_seconds() >= c.get("intervalo_seg", 8):
        r = con.execute("SELECT id FROM fila WHERE simulacao=1 AND estado='programado' ORDER BY ordem_sim LIMIT 1").fetchone()
        if r:
            cur = con.execute("UPDATE fila SET estado='aguardando', chegada=? WHERE id=? AND estado='programado'",
                              (_iso(ag), r["id"]))
            if cur.rowcount:
                c["ultima_chegada_real"] = _iso(real)
                _salvar_sim(con, c)
                feito.append(f"chegou {carregar(r['id'], con).senha}")
    # Boxes automáticos: os últimos `boxes_auto` boxes + o box de emergência (que só
    # chama quando abre). O box 2 fica com quem apresenta.
    auto = boxes_automaticos(con)
    bx = boxes(con)
    for b in auto:
        if b == BOX_EMERGENCIA and bx.get(b) is None and not box_emergencia_aberto(con, bx):
            continue
        t = bx.get(b)
        if t and t.estado == "em_atendimento" and (ag - t.inicio_em).total_seconds() / 60 >= _duracao_auto(t):
            encerrar(t.id, "finalizado", con=con)
            feito.append(f"box {b} liberou {t.senha}")
            t = None
        elif t and t.estado == "chamado":
            iniciar(t.id, con=con)
            continue
        if t is None:
            try:
                nt = chamar_proximo(b, con)
            except FilaErro:
                nt = None
            if nt:
                iniciar(nt.id, con=con)
                feito.append(f"box {b} chamou {nt.senha}")
    con.commit()
    return feito


def boxes_automaticos(con=None) -> list[int]:
    """Na simulação: o box de emergência (abre sozinho numa emergência) e os
    últimos `boxes_auto` boxes. Quem apresenta usa o primeiro box comum (box 2)."""
    c = config_sim(conectar(con))
    if not c.get("ativo"):
        return []
    comuns = [b for b in range(1, N_BOXES + 1) if b != BOX_EMERGENCIA]
    n = max(0, min(int(c.get("boxes_auto", 0)), len(comuns) - 1))
    return sorted({BOX_EMERGENCIA, *comuns[len(comuns) - n:]})


def box_apresentacao() -> int:
    return next(b for b in range(1, N_BOXES + 1) if b != BOX_EMERGENCIA)


def restam_chegar(con=None) -> int:
    return conectar(con).execute("SELECT COUNT(*) FROM fila WHERE simulacao=1 AND estado='programado'").fetchone()[0]


# ------------------------------------------------------------------ texto para a tela
def texto_tempo(t: Ticket, ag: dt.datetime) -> str:
    if t.cor == "vermelho":
        return "imediato"
    r = t.restante_min(ag)
    if r < 0:
        return f"estourou há {int(-r) + (1 if -r % 1 else 0)} min"
    return f"faltam {int(r)} min"


def texto_espera(t: Ticket, ag: dt.datetime) -> str:
    m = int(t.espera_min(ag))
    return f"{m // 60}h{m % 60:02d}" if m >= 60 else f"{m} min"
