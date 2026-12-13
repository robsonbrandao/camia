"""
Perguntas sobre os DADOS da CamIA, respondidas na hora pelo Dentinho (a mascote).

Não há perguntas prontas e nada é decorado: cada pergunta vira um PLANO de
consulta (o que contar, de quando a quando, agrupado por quê) e a CamIA conta
no banco naquele instante. Por isso a resposta está sempre atualizada e não
precisa de retreino.

  • Com a IA local (Ollama), o modelo entende a pergunta e devolve o plano em
    JSON. O plano é conferido (só opções da lista abaixo) antes de rodar.
  • Sem IA local, ou se o plano vier errado, um leitor de palavras-chave monta
    o plano ("semana passada", "por box", "tempo médio"...).
  • Os números do texto saem SEMPRE da contagem, nunca do modelo: a IA só
    entende a pergunta; quem conta é o código.

Privacidade: só números agregados (contagens, médias, percentuais). Pergunta
sobre um paciente específico (senha, código do caso, nome, documento) é
recusada. Nada sai do computador.

Fonte: tabela `fila` (pacientes reais; na simulação, os da simulação, e a
resposta avisa), `fila_reclassificacoes`, `atendimentos` (medicamentos,
procedimentos, complicações) e `casos` (treino).
"""

from __future__ import annotations

import datetime as dt
import json
import re
import statistics
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

from triagem import CORES, GRAV, ROTULO

METRICAS = {
    "atendimentos": "pacientes atendidos (encerrados no box)",
    "chegadas": "pacientes que chegaram na fila",
    "tempo_atendimento": "tempo médio de atendimento no box (do início ao fim)",
    "espera": "espera média (da chegada até ser chamado ao box)",
    "reclassificacoes": "reclassificações de cor no box",
    "concordancia": "vezes em que o box manteve a cor da IA",
    "medicamentos": "medicamentos registrados nos atendimentos",
    "procedimentos": "procedimentos registrados nos atendimentos",
    "complicacoes": "atendimentos com complicação",
    "treino": "situação dos casos para o treino",
}
AGRUPAR = {
    "nenhum": "", "cor": "cor final", "cor_ia": "cor dada pela IA", "box": "box", "dia": "dia",
    "semana": "semana", "mes": "mês", "hora": "hora de chegada", "desfecho": "desfecho", "origem": "origem",
    "dia_semana": "dia da semana",
}
DIAS_SEMANA = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]
MESES_TELA = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
              "outubro", "novembro", "dezembro"]


@dataclass
class Plano:
    metrica: str = "atendimentos"
    agrupar: str = "nenhum"
    inicio: dt.date | None = None
    fim: dt.date | None = None
    cor: str | None = None
    box: int | None = None
    periodo_texto: str = "desde o começo"
    por: str = "palavras"            # palavras | llm

    def descricao(self) -> str:
        partes = [METRICAS[self.metrica]]
        if self.agrupar != "nenhum":
            partes.append(f"por {AGRUPAR[self.agrupar]}")
        if self.cor:
            partes.append(f"só {ROTULO[self.cor]}")
        if self.box:
            partes.append(f"só box {self.box}")
        partes.append(self.periodo_texto)
        return ", ".join(partes)


@dataclass
class RespostaDados:
    texto: str
    fonte: str
    plano: Plano | None = None
    tabela: list[dict] = field(default_factory=list)


# ------------------------------------------------------------------ texto
def normalizar(t: str) -> str:
    t = unicodedata.normalize("NFKD", (t or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9/:\- ]+", " ", t)).strip()


_PERGUNTA_NUM = re.compile(
    r"\b(quant[oa]s|quanto tempo medio|media|medio|mais (usad|comum|frequent|atendid)|menos usad|"
    r"estatistic|distribui|percentual|porcentagem|proporcao|total|ranking|frequencia|taxa|numero de|"
    r"qual box|que box|qual o box|(maior|menor) (espera|tempo|numero)|tivemos|fizemos|atendemos)", re.I)
_ASSUNTO = re.compile(
    r"\b(atendiment|atendid|paciente|box|cor|cores|classifica|caso|espera|esperar|reclassific|medicament|"
    r"remedio|analgesic|antibiotic|procediment|triag|fila|chegad|chegaram|vermelh|laranj|amarel|verde|azul|"
    r"complica|treino|treinar|desfecho|encaminhad)", re.I)
_INDIVIDUO = re.compile(
    r"(\bp\d{2,4}\b|\bc\d{4,6}\b|\bat-?\d{3,5}\b|\bsim-?\d+\b|\bnome\b|\bcpf\b|\bcns\b|\btelefone|\bendereco|"
    r"\bqual paciente\b|\bquem (foi|era|e|esta)\b|\bdo paciente\b|\bda paciente\b|\bdesse paciente\b|"
    r"\bdeste paciente\b|\bprontuario\b)", re.I)

RECUSA_INDIVIDUO = ("Eu só respondo **números do conjunto** (quantos, médias, percentuais), nunca sobre um "
                    "paciente específico. Para ver um paciente, use a Fila ou o Box.")


def eh_pergunta_de_dados(pergunta: str) -> bool:
    t = normalizar(pergunta)
    return bool(_PERGUNTA_NUM.search(t) and _ASSUNTO.search(t))


def sobre_individuo(pergunta: str) -> bool:
    return bool(_INDIVIDUO.search(normalizar(pergunta)))


# ------------------------------------------------------------------ período
def _semana(d: dt.date) -> dt.date:
    return d - dt.timedelta(days=d.weekday())


def _fim_mes(a: int, m: int) -> dt.date:
    return (dt.date(a + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1))


def _data(txt: str, hoje: dt.date) -> dt.date | None:
    p = [int(x) for x in re.split(r"[/-]", txt) if x]
    try:
        if len(p) == 3:
            a = p[2] + (2000 if p[2] < 100 else 0)
            return dt.date(a, p[1], p[0])
        if len(p) == 2:
            return dt.date(hoje.year, p[1], p[0])
    except ValueError:
        return None
    return None


def periodo(t: str, hoje: dt.date) -> tuple[dt.date | None, dt.date | None, str]:
    """(início, fim, texto) a partir da pergunta já normalizada."""
    f = lambda d: d.strftime("%d/%m/%Y")  # noqa: E731
    m = re.search(r"\b(?:de|entre|desde)?\s*(\d{1,2}/\d{1,2}(?:/\d{2,4})?)\s*(?:a|ate|e|-)\s*(\d{1,2}/\d{1,2}(?:/\d{2,4})?)", t)
    if m:
        a, b = _data(m.group(1), hoje), _data(m.group(2), hoje)
        if a and b:
            return a, b, f"de {f(a)} a {f(b)}"
    m = re.search(r"\b(?:ultim[oa]s|nos ultimos|nas ultimas)\s+(\d+)\s+(dia|semana|mes|mese)", t)
    if m:
        n = int(m.group(1))
        dias = n * {"dia": 1, "semana": 7, "mes": 30, "mese": 30}[m.group(2)]
        return hoje - dt.timedelta(days=dias - 1), hoje, f"nos últimos {n} {m.group(2).replace('mese', 'mes')}{'s' if n > 1 else ''}".replace("mess", "meses").replace("mes ", "mês ").replace("dias", "dias")
    if re.search(r"\bhoje\b", t):
        return hoje, hoje, f"hoje ({f(hoje)})"
    if re.search(r"\bontem\b", t):
        o = hoje - dt.timedelta(days=1)
        return o, o, f"ontem ({f(o)})"
    if re.search(r"semana passada|ultima semana|semana anterior", t):
        a = _semana(hoje) - dt.timedelta(days=7)
        return a, a + dt.timedelta(days=6), f"na semana passada ({f(a)} a {f(a + dt.timedelta(days=6))})"
    if re.search(r"(esta|nesta|essa|nessa) semana|semana atual|da semana\b", t):
        a = _semana(hoje)
        return a, hoje, f"nesta semana ({f(a)} a {f(hoje)})"
    if re.search(r"mes passado|ultimo mes|mes anterior", t):
        a = (hoje.replace(day=1) - dt.timedelta(days=1)).replace(day=1)
        b = _fim_mes(a.year, a.month)
        return a, b, f"em {MESES_TELA[a.month - 1]} de {a.year}"
    if re.search(r"(este|neste|esse|nesse) mes|mes atual|do mes\b", t):
        a = hoje.replace(day=1)
        return a, hoje, f"em {MESES_TELA[a.month - 1]} de {a.year} (até hoje)"
    if re.search(r"(este|neste|esse|nesse) ano|ano atual", t):
        a = dt.date(hoje.year, 1, 1)
        return a, hoje, f"em {hoje.year}"
    for i, nome in enumerate(MESES):
        m = re.search(rf"\b{nome}\b(?:\s+de\s+(\d{{4}}))?", t)
        if m:
            ano = int(m.group(1)) if m.group(1) else (hoje.year if i + 1 <= hoje.month else hoje.year - 1)
            a = dt.date(ano, i + 1, 1)
            return a, _fim_mes(ano, i + 1), f"em {MESES_TELA[i]} de {ano}"
    m = re.search(r"\b(?:dia|em|no dia)\s+(\d{1,2}/\d{1,2}(?:/\d{2,4})?)", t)
    if m and _data(m.group(1), hoje):
        d = _data(m.group(1), hoje)
        return d, d, f"em {f(d)}"
    return None, None, "desde o começo"


# ------------------------------------------------------------------ plano por palavras
_CORES_TXT = {"vermelh": "vermelho", "laranj": "laranja", "amarel": "amarelo", "verde": "verde", "azul": "azul"}


def plano_por_palavras(pergunta: str, hoje: dt.date | None = None) -> Plano:
    hoje = hoje or dt.date.today()
    t = normalizar(pergunta)
    p = Plano()
    if re.search(r"medicament|remedio|analgesic|antibiotic|antiinflamat|anti inflamat", t):
        p.metrica = "medicamentos"
    elif re.search(r"procediment", t):
        p.metrica = "procedimentos"
    elif re.search(r"complica|intercorr", t):
        p.metrica = "complicacoes"
    elif re.search(r"reclassific|mudou a cor|mudaram a cor|mudanca de cor|trocou a cor|corrigi", t):
        p.metrica = "reclassificacoes"
    elif re.search(r"concord|manteve a cor|acert|bateu|igual a ia|cor da ia", t):
        p.metrica = "concordancia"
    elif re.search(r"\btreino|treinar|checkout|gabarito|retrein", t):
        p.metrica = "treino"
    elif re.search(r"esper|aguard|demora(ram|m)? para ser chamad", t):
        p.metrica = "espera"
    elif re.search(r"tempo|dura(cao|ram|m)|demor|minutos", t):
        p.metrica = "tempo_atendimento"
    elif re.search(r"chegad|chegaram|entraram na fila|entrada", t):
        p.metrica = "chegadas"
    # agrupamento
    if re.search(r"\bbox(es)?\b", t) and not re.search(r"\bbox\s*\d", t):
        p.agrupar = "box"
    elif re.search(r"por cor|cada cor|classifica|cores|distribui|por urgencia|por risco", t):
        p.agrupar = "cor"
    elif re.search(r"\bia\b|inteligencia", t) and p.metrica not in ("concordancia",):
        p.agrupar = "cor_ia"
    elif re.search(r"por dia da semana|dia da semana|dias da semana", t):
        p.agrupar = "dia_semana"
    elif re.search(r"por dia|cada dia|diari|dia a dia", t):
        p.agrupar = "dia"
    elif re.search(r"por semana|cada semana|semanal", t):
        p.agrupar = "semana"
    elif re.search(r"por mes|cada mes|mensal", t):
        p.agrupar = "mes"
    elif re.search(r"horario|por hora|hora do dia|que horas", t):
        p.agrupar = "hora"
    elif re.search(r"desfecho|encaminhad|desisti", t):
        p.agrupar = "desfecho"
    elif re.search(r"origem|de onde vie", t):
        p.agrupar = "origem"
    # filtros
    m = re.search(r"\bbox\s*(\d)", t)
    if m:
        p.box = int(m.group(1))
    if p.agrupar not in ("cor", "cor_ia"):
        for raiz, cor in _CORES_TXT.items():
            if re.search(rf"\b{raiz}", t):
                p.cor = cor
                break
    if p.metrica in ("medicamentos", "procedimentos", "treino", "reclassificacoes") and p.agrupar == "box" \
            and p.metrica != "reclassificacoes":
        p.agrupar = "nenhum"
    p.inicio, p.fim, p.periodo_texto = periodo(t, hoje)
    return p


# ------------------------------------------------------------------ plano pela IA local
_SISTEMA_PLANO = """Você transforma perguntas sobre os dados de uma clínica de urgência odontológica em um plano de consulta JSON.
Responda SOMENTE com um objeto JSON, sem texto em volta, com as chaves:
  "metrica": uma de {metricas}
  "agrupar": uma de {agrupar}
  "inicio": "AAAA-MM-DD" ou null
  "fim": "AAAA-MM-DD" ou null
  "cor": uma de ["vermelho","laranja","amarelo","verde","azul"] ou null
  "box": número do box ou null
Hoje é {hoje} ({dia_semana}). Semana começa na segunda. Sem período na pergunta: inicio e fim null.
Pergunta sobre um paciente específico: responda {{"metrica": "recusar"}}.
Significado das métricas: {explica}"""


def _validar_plano(d: dict, base: Plano) -> Plano | None:
    if not isinstance(d, dict) or d.get("metrica") not in METRICAS:
        return None
    p = Plano(metrica=d["metrica"], agrupar=d.get("agrupar") if d.get("agrupar") in AGRUPAR else "nenhum", por="llm")
    try:
        p.inicio = dt.date.fromisoformat(d["inicio"]) if d.get("inicio") else None
        p.fim = dt.date.fromisoformat(d["fim"]) if d.get("fim") else None
    except (TypeError, ValueError):
        return None
    p.cor = d.get("cor") if d.get("cor") in CORES else None
    try:
        p.box = int(d["box"]) if d.get("box") not in (None, "", "null") else None
    except (TypeError, ValueError):
        p.box = None
    if p.inicio and p.fim and p.inicio > p.fim:
        p.inicio, p.fim = p.fim, p.inicio
    # texto do período: o do leitor de palavras se bateu; senão, as datas
    if (p.inicio, p.fim) == (base.inicio, base.fim):
        p.periodo_texto = base.periodo_texto
    elif p.inicio or p.fim:
        f = lambda x: x.strftime("%d/%m/%Y") if x else "…"  # noqa: E731
        p.periodo_texto = f"de {f(p.inicio)} a {f(p.fim)}"
    return p


def plano_com_llm(pergunta: str, hoje: dt.date, chat) -> Plano | None:
    base = plano_por_palavras(pergunta, hoje)
    sistema = _SISTEMA_PLANO.format(metricas=json.dumps(list(METRICAS)), agrupar=json.dumps(list(AGRUPAR)),
                                    hoje=hoje.isoformat(), dia_semana=DIAS_SEMANA[hoje.weekday()],
                                    explica="; ".join(f"{k} = {v}" for k, v in METRICAS.items()))
    try:
        saida = chat(sistema, pergunta.strip(), max_tokens=200)
        m = re.search(r"\{.*\}", saida or "", re.S)
        d = json.loads(m.group(0)) if m else None
    except Exception:
        return None
    if isinstance(d, dict) and d.get("metrica") == "recusar":
        return Plano(metrica="recusar")
    return _validar_plano(d, base)


# ------------------------------------------------------------------ dados
def _dt(s):
    return dt.datetime.fromisoformat(s) if s else None


def _min(a, b):
    return None if not a or not b else max(0.0, (b - a).total_seconds() / 60)


def _linhas_fila(con, simulacao: bool) -> list[dict]:
    import fila
    out = []
    for r in con.execute("SELECT * FROM fila WHERE simulacao=? AND estado != 'programado'", (int(simulacao),)):
        chegada, chamado, ini, fim = _dt(r["chegada"]), _dt(r["chamado_em"]), _dt(r["inicio_em"]), _dt(r["fim_em"])
        out.append({"id": r["id"], "chegada": chegada, "fim": fim, "box": r["box"], "cor": r["cor"],
                    "cor_ia": r["cor_ia"], "estado": r["estado"],
                    "desfecho": fila.ESTADOS.get(r["estado"], r["estado"]),
                    "origem": fila.ORIGENS.get(r["origem"], r["origem"]),
                    "espera": _min(chegada, chamado or ini), "duracao": _min(ini, fim) if fim else None})
    return out


def _linhas_atendimento(con) -> list[dict]:
    import atendimento
    out = []
    for a in atendimento.todos(con):
        out.append({"chegada": a.data_chegada() or a.data_inicio(), "cor": a.cor_triagem, "box": None,
                    "medicamentos": a.medicamentos, "complicacao": a.complicacao,
                    "procedimentos": [atendimento.PROCEDIMENTOS.get(k, ("", k))[1] for k in a.procedimentos]})
    return out


def _no_periodo(d: dt.datetime | None, p: Plano) -> bool:
    if d is None:
        return False
    if p.inicio and d.date() < p.inicio:
        return False
    if p.fim and d.date() > p.fim:
        return False
    return True


def _grupo(r: dict, agrupar: str):
    c = r.get("chegada")
    if agrupar == "cor":
        return ROTULO.get(r.get("cor"), "sem cor")
    if agrupar == "cor_ia":
        return ROTULO.get(r.get("cor_ia"), "sem cor")
    if agrupar == "box":
        return f"Box {r['box']}" if r.get("box") else "sem box"
    if agrupar == "dia":
        return c.strftime("%d/%m/%Y")
    if agrupar == "semana":
        return "semana de " + _semana(c.date()).strftime("%d/%m")
    if agrupar == "mes":
        return f"{MESES_TELA[c.month - 1]}/{c.year}"
    if agrupar == "hora":
        return f"{c.hour:02d}h"
    if agrupar == "dia_semana":
        return DIAS_SEMANA[c.weekday()]
    if agrupar in ("desfecho", "origem"):
        return r.get(agrupar) or "—"
    return "total"


def _ordem_grupo(agrupar: str, nome: str):
    if agrupar in ("cor", "cor_ia"):
        inv = {v: k for k, v in ROTULO.items()}
        return GRAV.get(inv.get(nome), 9)
    if agrupar == "dia_semana":
        return DIAS_SEMANA.index(nome) if nome in DIAS_SEMANA else 9
    return 0


def _fmt_min(x: float | None) -> str:
    if x is None:
        return "—"
    x = round(x)
    return f"{x // 60}h{x % 60:02d}" if x >= 60 else f"{x} min"


def _pct(a, b) -> str:
    return f"{a / b:.0%}" if b else "—"


def executar(p: Plano, con=None, agora: dt.datetime | None = None) -> RespostaDados:
    import consolidacao
    import fila
    con = consolidacao.conectar(con)
    sim = fila.simulando(con)
    quando = (agora or dt.datetime.now()).strftime("%d/%m %H:%M")
    origem_txt = "pacientes da **simulação** (a simulação está ligada)" if sim else "pacientes reais (sem a simulação)"

    if p.metrica == "treino":
        import base_casos
        r = base_casos.resumo(con)
        a = consolidacao.alerta(con)
        texto = (f"**{a['novos']}** atendimento(s) consolidado(s) desde o último treino (versão "
                 f"{a['ultima_versao'] or '—'}). Esperando o checkout da professora: **{a['sem_checkout']}**. "
                 f"Prontos para entrar no próximo treino: **{r['elegivel']}**.\n"
                 f"- No modelo ativo (versão {r['versao_ativa'] or '—'}): {r['treinado']} casos\n"
                 f"- Em carência: {r['carencia']}\n- Sem checkout: {r['sem_rotulo']}\n"
                 f"- Teste (nunca treina): {r['teste']}\n- Possível repetição: {r['suspeito']}")
        return RespostaDados(texto, f"contei agora ({quando}) na base de casos da CamIA", p)

    if p.metrica in ("medicamentos", "procedimentos", "complicacoes"):
        linhas = [r for r in _linhas_atendimento(con) if _no_periodo(r["chegada"], p)
                  and (not p.cor or r["cor"] == p.cor)]
        n = len(linhas)
        fonte = f"contei agora ({quando}) nas fichas de Atendimento ({n} atendimento(s), sem os de demonstração), {p.periodo_texto}"
        if not n:
            return RespostaDados(f"Não há atendimentos registrados {p.periodo_texto}.", fonte, p)
        if p.metrica == "complicacoes":
            k = sum(1 for r in linhas if r["complicacao"])
            return RespostaDados(f"**{k}** de {n} atendimentos tiveram complicação ({_pct(k, n)}), {p.periodo_texto}.",
                                 fonte, p, [{"grupo": "com complicação", "n": k}])
        campo = p.metrica
        c = Counter(x for r in linhas for x in r[campo] if x != "Nenhum medicamento")
        com = sum(1 for r in linhas if [x for x in r[campo] if x != "Nenhum medicamento"])
        if not c:
            return RespostaDados(f"Nenhum {campo[:-1]} registrado nos {n} atendimentos {p.periodo_texto}.", fonte, p)
        top, k = c.most_common(1)[0]
        nome = "medicamento" if campo == "medicamentos" else "procedimento"
        texto = (f"O {nome} mais registrado foi **{top}**: em {k} de {n} atendimentos ({_pct(k, n)}), "
                 f"{p.periodo_texto}. {com} atendimento(s) tiveram algum {nome}.\n"
                 + "\n".join(f"- {g}: {v} ({_pct(v, n)})" for g, v in c.most_common(8)))
        return RespostaDados(texto, fonte, p, [{"grupo": g, "n": v} for g, v in c.most_common()])

    if p.metrica == "reclassificacoes":
        rows = con.execute("SELECT r.*, f.chegada FROM fila_reclassificacoes r JOIN fila f ON f.id = r.ticket_id "
                           "WHERE r.simulacao = ?", (int(sim),)).fetchall()
        rows = [r for r in rows if _no_periodo(_dt(r["quando"]), p) and (not p.box or r["box"] == p.box)]
        atend = [r for r in _linhas_fila(con, sim) if r["estado"] in ("em_atendimento", "finalizado", "encaminhado")
                 and _no_periodo(r["chegada"], p)]
        fonte = (f"contei agora ({quando}) as reclassificações registradas no box ({origem_txt}), {p.periodo_texto}")
        if not rows:
            return RespostaDados(f"Nenhuma reclassificação no box {p.periodo_texto} "
                                 f"({len(atend)} paciente(s) atendidos).", fonte, p)
        subiu = sum(1 for r in rows if GRAV[r["para"]] < GRAV[r["de"]])
        pares = Counter(f"{ROTULO[r['de']]} → {ROTULO[r['para']]}" for r in rows)
        texto = (f"**{len(rows)}** reclassificação(ões) no box {p.periodo_texto}"
                 + (f", em {len(atend)} paciente(s) atendidos" if atend else "")
                 + f". Subiram a cor (mais grave): {subiu}; desceram: {len(rows) - subiu}.\n"
                 + "\n".join(f"- {g}: {v}" for g, v in pares.most_common(6)))
        return RespostaDados(texto, fonte, p, [{"grupo": g, "n": v} for g, v in pares.most_common()])

    # métricas da fila
    linhas = [r for r in _linhas_fila(con, sim) if _no_periodo(r["chegada"], p)
              and (not p.cor or r["cor"] == p.cor) and (not p.box or r["box"] == p.box)]
    if p.metrica in ("atendimentos", "tempo_atendimento", "concordancia"):
        linhas = [r for r in linhas if r["estado"] in ("finalizado", "encaminhado")
                  or (p.metrica == "concordancia" and r["estado"] == "em_atendimento")]
    filtro = "".join([f", só {ROTULO[p.cor]}" if p.cor else "", f", só box {p.box}" if p.box else ""])
    fonte = f"contei agora ({quando}) na fila da CamIA: {origem_txt}, {p.periodo_texto}{filtro}"
    n = len(linhas)
    vazio = {"atendimentos": "Nenhum paciente atendido", "chegadas": "Nenhum paciente chegou",
             "tempo_atendimento": "Nenhum atendimento encerrado", "espera": "Nenhum paciente chamado",
             "concordancia": "Nenhum paciente atendido"}
    if not n:
        return RespostaDados(f"{vazio[p.metrica]} {p.periodo_texto}{filtro}.", fonte, p)

    grupos: dict[str, list[dict]] = {}
    for r in linhas:
        if p.agrupar == "box" and not r.get("box"):
            continue
        grupos.setdefault(_grupo(r, p.agrupar), []).append(r)

    def valor(rs):
        if p.metrica in ("atendimentos", "chegadas"):
            return len(rs)
        if p.metrica == "concordancia":
            return sum(1 for r in rs if r["cor"] == r["cor_ia"])
        vals = [r["duracao" if p.metrica == "tempo_atendimento" else "espera"] for r in rs]
        vals = [v for v in vals if v is not None]
        return statistics.mean(vals) if vals else None

    tabela = [{"grupo": g, "n": len(rs), "valor": valor(rs)} for g, rs in grupos.items()]
    if p.metrica in ("atendimentos", "chegadas"):
        tabela.sort(key=lambda x: (-x["valor"], _ordem_grupo(p.agrupar, x["grupo"])) if p.agrupar in ("box", "origem", "desfecho", "hora")
                    else (_ordem_grupo(p.agrupar, x["grupo"]), x["grupo"]))
    else:
        tabela.sort(key=lambda x: (_ordem_grupo(p.agrupar, x["grupo"]), x["grupo"]))
    if p.agrupar in ("dia", "semana", "mes"):
        tabela.sort(key=lambda x: min(r["chegada"] for r in grupos[x["grupo"]]))

    # texto
    if p.metrica in ("atendimentos", "chegadas"):
        verbo = "atendido(s)" if p.metrica == "atendimentos" else "chegaram"
        if p.agrupar == "nenhum":
            texto = f"**{n}** paciente(s) {verbo} {p.periodo_texto}{filtro}."
        else:
            usados = sum(x["valor"] for x in tabela)
            top = max(tabela, key=lambda x: x["valor"])
            cabeca = (f"O mais usado foi o **{top['grupo']}**, com {top['valor']} de {usados} ({_pct(top['valor'], usados)})"
                      if p.agrupar == "box" else
                      f"**{n}** paciente(s) {verbo}. O grupo com mais foi **{top['grupo']}**: {top['valor']} ({_pct(top['valor'], n)})")
            texto = (f"{cabeca}, {p.periodo_texto}{filtro}.\n"
                     + "\n".join(f"- {x['grupo']}: {x['valor']} ({_pct(x['valor'], usados)})" for x in tabela))
    elif p.metrica == "concordancia":
        k = sum(x["valor"] for x in tabela)
        texto = (f"O box manteve a cor da IA em **{k} de {n}** pacientes ({_pct(k, n)}), {p.periodo_texto}{filtro}."
                 + ("\n" + "\n".join(f"- {x['grupo']}: {x['valor']} de {x['n']} ({_pct(x['valor'], x['n'])})"
                                     for x in tabela) if p.agrupar != "nenhum" else ""))
    else:
        nome = "Tempo médio de atendimento" if p.metrica == "tempo_atendimento" else "Espera média"
        geral = valor(linhas)
        vals = [r["duracao" if p.metrica == "tempo_atendimento" else "espera"] for r in linhas]
        vals = [v for v in vals if v is not None]
        mediana = statistics.median(vals) if vals else None
        texto = (f"{nome}: **{_fmt_min(geral)}** (mediana {_fmt_min(mediana)}), em {len(vals)} paciente(s), "
                 f"{p.periodo_texto}{filtro}."
                 + ("\n" + "\n".join(f"- {x['grupo']}: {_fmt_min(x['valor'])} ({x['n']} paciente(s))" for x in tabela)
                    if p.agrupar != "nenhum" else ""))
        if p.metrica == "espera" and p.agrupar in ("cor", "nenhum"):
            texto += "\n\nTempo máximo de cada cor: Laranja 10 min, Amarelo 60, Verde 120, Azul 240; Vermelho é imediato."
    return RespostaDados(texto, fonte, p, tabela)


# ------------------------------------------------------------------ entrada principal
def responder(pergunta: str, usar_llm: bool = True, chat=None, con=None,
              hoje: dt.date | None = None) -> RespostaDados:
    hoje = hoje or dt.date.today()
    if sobre_individuo(pergunta):
        return RespostaDados(RECUSA_INDIVIDUO, "privacidade: só números agregados")
    plano = None
    if usar_llm:
        if chat is None:
            import llm_local
            chat = llm_local.chat if llm_local.disponivel() else None
        if chat is not None:
            plano = plano_com_llm(pergunta, hoje, chat)
            if plano is not None and plano.metrica == "recusar":
                return RespostaDados(RECUSA_INDIVIDUO, "privacidade: só números agregados")
    plano = plano or plano_por_palavras(pergunta, hoje)
    r = executar(plano, con)
    r.texto += f"\n\n_Entendi: {plano.descricao()}._"
    return r
