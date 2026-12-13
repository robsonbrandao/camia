"""
Registro do atendimento: o que foi feito depois da triagem.

A triagem diz a cor (quanto tempo o paciente pode esperar). O atendimento
registra o que aconteceu na cadeira: informações clínicas, problema avaliado
(CID-10 ou CIAP-2), procedimentos (SIGTAP), se houve complicação, a conduta
e se o paciente precisa voltar.

Onde fica: tabela `atendimentos` no mesmo banco local da base de casos
(dados_triagem/base_casos.sqlite, fora do git). Os atendimentos NÃO entram no
treino da cor.

Privacidade: a CamIA não guarda nome, CPF, CNS nem data de nascimento do
paciente. Esses dados existem no PEC da unidade e são completados lá. O texto
livre das informações clínicas é mascarado na exportação (nomes, datas,
telefones, endereços, números longos).

As listas de códigos abaixo seguem o LEDI APS 8.7.5 (e-SUS APS, nov/2026),
Ficha de Atendimento Odontológico:
https://integracao.esusaps.bridge.ufsc.tech/ledi/documentacao/estrutura_arquivos/dicionario-fao.html
"""

from __future__ import annotations

import datetime as dt
import json
import re
from dataclasses import asdict, dataclass, field

import base_casos

# ------------------------------------------------------------------ listas do LEDI (códigos oficiais)
TIPO_ATENDIMENTO = {6: "Atendimento de urgência", 5: "Consulta no dia", 2: "Consulta agendada",
                    4: "Escuta inicial / orientação"}

LOCAL_ATENDIMENTO = {1: "UBS", 2: "Unidade móvel", 3: "Rua", 4: "Domicílio", 5: "Escola / creche", 6: "Outros",
                     7: "Polo (academia da saúde)", 8: "Instituição / abrigo", 9: "Unidade prisional",
                     10: "Unidade socioeducativa"}

VIGILANCIA = {3: "Dor de dente", 1: "Abscesso dentoalveolar", 6: "Traumatismo dentoalveolar",
              2: "Alteração em tecidos moles", 4: "Fendas / fissuras labiopalatais",
              5: "Fluorose dentária moderada / severa", 99: "Não identificado"}

# CondutaEncaminhamentoOdonto
CONDUTA = {16: "Retorno para consulta agendada", 17: "Alta do episódio", 15: "Tratamento concluído",
           12: "Agendamento para outros profissionais da AB", 18: "Agendamento para eMulti",
           14: "Agendamento para grupos", 3: "Encaminhar: Endodontia", 2: "Encaminhar: Cirurgia BMF",
           4: "Encaminhar: Estomatologia", 8: "Encaminhar: Periodontia", 6: "Encaminhar: Odontopediatria",
           1: "Encaminhar: Pacientes com necessidades especiais", 9: "Encaminhar: Prótese dentária",
           10: "Encaminhar: Radiologia", 7: "Encaminhar: Ortodontia / ortopedia",
           5: "Encaminhar: Implantodontia", 11: "Encaminhar: Outros"}
RETORNO = 16

FORNECIMENTO = {1: "Escova dental", 2: "Creme dental", 3: "Fio dental"}

SEXO_LEDI = {"M": 0, "F": 1, "": 4}

# Procedimentos da lista do LEDI mais comuns na urgência: SIGTAP (sem pontos) -> (código AB, descrição, por)
PROCEDIMENTOS = {
    "0307020010": ("ABPO001", "Acesso à polpa dentária e medicação", "dente"),
    "0307020029": ("ABPO008", "Curativo de demora com ou sem preparo biomecânico", "dente"),
    "0307020070": ("ABPO017", "Pulpotomia dentária", "dente"),
    "0307010015": ("ABPO006", "Capeamento pulpar", "dente"),
    "0401010031": ("ABPG008", "Drenagem de abscesso", ""),
    "0414020138": ("ABPO012", "Exodontia de dente permanente", "dente"),
    "0414020120": ("ABPO011", "Exodontia de dente decíduo", "dente"),
    "0414020383": ("ABPO026", "Tratamento de alveolite", ""),
    "0414020405": ("ABPO027", "Ulotomia / ulectomia", ""),
    "0101020090": ("ABPO025", "Selamento provisório de cavidade dentária", "dente"),
    "0307030059": ("ABPO019", "Raspagem, alisamento e polimento supragengivais", "sextante"),
    "0307030024": ("ABPO020", "Raspagem e alisamento subgengivais", "sextante"),
    "0307040135": ("ABPO007", "Cimentação de prótese dentária", ""),
    "0307040143": ("ABPO002", "Adaptação de prótese dentária", ""),
    "0101020104": ("ABPO015", "Orientação de higiene bucal", ""),
}
MAX_QTD = {"dente": 32, "sextante": 6, "arcada": 2, "": 1}

# Problemas/condições frequentes na urgência odontológica (CID-10 da OMS e CIAP-2)
PROBLEMAS = {
    "CID10:K040": "K04.0 Pulpite",
    "CID10:K041": "K04.1 Necrose da polpa",
    "CID10:K044": "K04.4 Periodontite apical aguda de origem pulpar",
    "CID10:K046": "K04.6 Abscesso periapical com fístula",
    "CID10:K047": "K04.7 Abscesso periapical sem fístula",
    "CID10:K052": "K05.2 Periodontite aguda (inclui pericoronarite aguda)",
    "CID10:K050": "K05.0 Gengivite aguda",
    "CID10:K103": "K10.3 Alveolite dos maxilares",
    "CID10:K122": "K12.2 Celulite e abscesso da boca",
    "CID10:K021": "K02.1 Cárie da dentina",
    "CID10:S025": "S02.5 Fratura de dente",
    "CID10:S032": "S03.2 Luxação de dente",
    "CID10:K076": "K07.6 Transtornos da articulação temporomandibular",
    "CIAP2:D19": "D19 (CIAP-2) Sinais/sintomas dos dentes ou gengivas",
    "CIAP2:D82": "D82 (CIAP-2) Doença dos dentes ou gengivas",
    "CIAP2:D20": "D20 (CIAP-2) Sinais/sintomas da boca, língua ou lábios",
    "CIAP2:D83": "D83 (CIAP-2) Doença da boca, língua ou lábios",
}

COMPLICACOES = ["Hemorragia / sangramento", "Alveolite", "Reação alérgica", "Lipotimia / síncope",
                "Fratura de dente ou raiz", "Parestesia", "Comunicação bucossinusal", "Enfisema",
                "Dor persistente", "Outra"]

CBO = {"223208": "Cirurgião-dentista clínico geral", "223293": "Cirurgião-dentista da Estratégia Saúde da Família",
       "223268": "Cirurgião-dentista traumatologista bucomaxilofacial", "223212": "Cirurgião-dentista endodontista"}

# Lista para escolher (vira estatística: "qual analgésico mais usado?"). Só o nome
# genérico; dose e posologia vão no texto livre. Lista inicial A VALIDAR pela
# professora; dá para digitar outro nome no campo.
MEDICAMENTOS = ["Dipirona", "Paracetamol", "Ibuprofeno", "Nimesulida", "Amoxicilina",
                "Amoxicilina + clavulanato", "Azitromicina", "Clindamicina", "Metronidazol",
                "Dexametasona", "Clorexidina 0,12% (bochecho)", "Nenhum medicamento"]

PAPEIS = {"estagiario": "Estagiário(a)", "professor": "Professor(a)/supervisor(a)"}

ESQUEMA = """
CREATE TABLE IF NOT EXISTS atendimentos (
    id INTEGER PRIMARY KEY,
    codigo TEXT UNIQUE,
    caso_codigo TEXT,                  -- caso da triagem (base de casos), se houver
    cor_triagem TEXT,
    situacao TEXT NOT NULL DEFAULT 'aberto',   -- aberto | finalizado
    demo INTEGER NOT NULL DEFAULT 0,
    aberto_em TEXT NOT NULL,
    atualizado_em TEXT NOT NULL,
    finalizado_em TEXT,
    dados TEXT NOT NULL                -- JSON do Atendimento
);
"""


@dataclass
class Atendimento:
    codigo: str = ""
    caso_codigo: str = ""
    cor_triagem: str | None = None
    demo: bool = False
    situacao: str = "aberto"
    chegada: str = ""                    # ISO: quando o paciente chegou (padrão: hora da triagem)
    inicio: str = ""                     # ISO, AAAA-MM-DDTHH:MM
    fim: str = ""
    tipo_atendimento: int = 6
    local: int = 1
    idade: int | None = None
    sexo: str = ""                       # F | M | ""
    gestante: bool = False
    necessidades_especiais: bool = False
    palavras_chave: list[str] = field(default_factory=list)
    destino_triagem: str = ""            # direcionamento sugerido na triagem
    hipoteses_triagem: list[str] = field(default_factory=list)   # hipóteses (não diagnóstico)
    perguntas_rapidas: list[str] = field(default_factory=list)   # dor 0-10, início... (campos_rapidos.linhas)
    informacoes_clinicas: str = ""
    problemas: list[str] = field(default_factory=list)           # chaves de PROBLEMAS
    vigilancia: list[int] = field(default_factory=list)
    procedimentos: dict[str, int] = field(default_factory=dict)   # SIGTAP -> quantidade
    dentes: str = ""                                              # ex.: "36, 37"
    medicamentos: list[str] = field(default_factory=list)       # escolhidos da lista MEDICAMENTOS (ou novos)
    prescricao: str = ""                                         # posologia e orientações (texto livre)
    complicacao: bool = False
    complicacao_tipos: list[str] = field(default_factory=list)
    complicacao_descricao: str = ""
    complicacao_conduta: str = ""
    conduta: list[int] = field(default_factory=list)
    retorno: bool = False
    retorno_dias: int = 7
    retorno_motivo: str = ""
    fornecimento: list[int] = field(default_factory=list)
    papel: str = "estagiario"
    cbo: str = "223208"
    observacoes: str = ""

    # ---- derivados
    def data_inicio(self) -> dt.datetime:
        return dt.datetime.fromisoformat(self.inicio) if self.inicio else dt.datetime.now()

    def data_chegada(self) -> dt.datetime | None:
        return dt.datetime.fromisoformat(self.chegada) if self.chegada else None

    def espera_min(self) -> int | None:
        """Minutos entre a chegada e o início do atendimento (None sem a hora de chegada)."""
        c = self.data_chegada()
        if c is None or not self.inicio:
            return None
        return max(0, round((self.data_inicio() - c).total_seconds() / 60))

    def data_fim(self) -> dt.datetime:
        return dt.datetime.fromisoformat(self.fim) if self.fim else self.data_inicio()

    def data_retorno(self) -> dt.date | None:
        return (self.data_inicio() + dt.timedelta(days=int(self.retorno_dias))).date() if self.retorno else None

    def condutas_finais(self) -> list[int]:
        """Conduta como o LEDI exige: retorno marcado vira o código 16."""
        c = [x for x in self.conduta if x in CONDUTA]
        if self.retorno and RETORNO not in c:
            c.insert(0, RETORNO)
        if not self.retorno and RETORNO in c:
            c.remove(RETORNO)
        return c

    def para_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def de_dict(cls, d: dict) -> "Atendimento":
        campos = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        a = cls(**campos)
        a.procedimentos = {str(k): int(v) for k, v in (a.procedimentos or {}).items()}
        return a


def _tem(t: str, palavras: tuple[str, ...]) -> bool:
    """Alguma palavra aparece sem negação logo antes ("sem inchaço", "não teve trauma")?"""
    for p in palavras:
        for m in re.finditer(re.escape(p), t):
            antes = t[max(0, m.start() - 25):m.start()]
            if not re.search(r"\b(sem|n[ãa]o|nega|nenhum[a]?)\b[^.,;]*$", antes):
                return True
    return False


def sugerir_vigilancia(texto: str) -> list[int]:
    """Pré-marca a vigilância em saúde bucal pelo relato (o clínico confere)."""
    t = (texto or "").lower()
    v = []
    if _tem(t, ("dor",)):
        v.append(3)
    if _tem(t, ("abscesso", "inchaço", "inchado", "inchou", "edema", "pus", "fístula", "fistula")):
        v.append(1)
    if _tem(t, ("trauma", "queda", "fratur", "pancada", "avuls", "batida", "caiu", "quebrou")):
        v.append(6)
    if _tem(t, ("afta", "lesão", "lesao", "ferida", "úlcera", "ulcera", "mancha")):
        v.append(2)
    return v


# ------------------------------------------------------------------ banco
def conectar(con=None):
    con = con or base_casos.conectar()
    con.executescript(ESQUEMA)
    return con


def _agora() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _novo_codigo(con) -> str:
    n = con.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM atendimentos").fetchone()[0]
    return f"AT-{n:04d}"


def abrir(a: Atendimento, con=None) -> Atendimento:
    con = conectar(con)
    if not a.inicio:
        a.inicio = dt.datetime.now().replace(second=0, microsecond=0).isoformat(timespec="minutes")
    a.codigo = _novo_codigo(con)
    agora = _agora()
    con.execute("INSERT INTO atendimentos (codigo, caso_codigo, cor_triagem, situacao, demo, aberto_em, "
                "atualizado_em, dados) VALUES (?,?,?,?,?,?,?,?)",
                (a.codigo, a.caso_codigo, a.cor_triagem, "aberto", int(a.demo), agora, agora,
                 json.dumps(a.para_dict(), ensure_ascii=False)))
    base_casos._evento(con, "atendimento_aberto", a.codigo)
    con.commit()
    return a


def salvar(a: Atendimento, finalizar: bool = False, con=None) -> Atendimento:
    con = conectar(con)
    agora = _agora()
    if finalizar:
        a.situacao = "finalizado"
        agora_min = dt.datetime.now().replace(second=0, microsecond=0)
        if not a.fim or (a.data_fim() <= a.data_inicio() and agora_min > a.data_inicio()):
            a.fim = agora_min.isoformat(timespec="minutes")   # fim ainda igual ao início: usa a hora atual
    con.execute("UPDATE atendimentos SET situacao=?, atualizado_em=?, finalizado_em=COALESCE(finalizado_em, ?), "
                "cor_triagem=?, dados=? WHERE codigo=?",
                (a.situacao, agora, agora if finalizar else None, a.cor_triagem,
                 json.dumps(a.para_dict(), ensure_ascii=False), a.codigo))
    if finalizar:
        base_casos._evento(con, "atendimento_finalizado", a.codigo)
    con.commit()
    if finalizar and not a.demo:
        import consolidacao
        consolidacao.reconsolidar_atendimento(a.codigo, con)
    return a


def reabrir(codigo: str, con=None):
    con = conectar(con)
    a = carregar(codigo, con)
    a.situacao = "aberto"
    con.execute("UPDATE atendimentos SET situacao='aberto', finalizado_em=NULL, dados=? WHERE codigo=?",
                (json.dumps(a.para_dict(), ensure_ascii=False), codigo))
    con.commit()
    return a


def carregar(codigo: str, con=None) -> Atendimento | None:
    con = conectar(con)
    r = con.execute("SELECT dados FROM atendimentos WHERE codigo=?", (codigo,)).fetchone()
    return Atendimento.de_dict(json.loads(r[0])) if r else None


def todos(con=None, incluir_demo: bool = False) -> list["Atendimento"]:
    """Todos os atendimentos (para o painel do gestor)."""
    con = conectar(con)
    q = "SELECT dados FROM atendimentos" + ("" if incluir_demo else " WHERE demo = 0") + " ORDER BY id"
    return [Atendimento.de_dict(json.loads(r[0])) for r in con.execute(q).fetchall()]


def listar(con=None, limite: int = 50) -> list[dict]:
    con = conectar(con)
    rows = con.execute("SELECT codigo, caso_codigo, cor_triagem, situacao, demo, aberto_em, finalizado_em, dados "
                       "FROM atendimentos ORDER BY id DESC LIMIT ?", (limite,)).fetchall()
    out = []
    for r in rows:
        d = json.loads(r["dados"])
        out.append({**{k: r[k] for k in r.keys() if k != "dados"},
                    "retorno": d.get("retorno"), "complicacao": d.get("complicacao")})
    return out
