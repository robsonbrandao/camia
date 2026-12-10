"""
Conversor do PDF de anamnese (sistema da FOUSP, "Impressão de Anamnese")
em um relato clínico narrativo, como o clínico escreveria no prontuário.

Tudo é DETERMINÍSTICO: o PDF vira texto (pypdf), as perguntas numeradas são
reconhecidas pelo enunciado (não pelo número, que muda entre versões da ficha)
e o texto sai de um template fixo. Nada é inventado: o que não está no PDF não
aparece no texto, e item sem resposta é dito como "sem resposta registrada".
O LLM local pode, opcionalmente, só polir a redação (ver `polir_com_llm`).

Privacidade: nome, RG, CNS, registro, prontuário, datas e dados do operador
são lidos só para serem DESCARTADOS (e apagados se aparecerem no texto livre).
Do cabeçalho ficam apenas sexo e idade em anos, que a triagem usa.

Uso:
    python anamnese_pdf.py ficha.pdf            # imprime o relato
    python anamnese_pdf.py ficha.pdf --json     # campos extraídos + itens
    python anamnese_pdf.py ficha.pdf --llm      # relato polido pelo LLM local
"""

from __future__ import annotations

import io
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path


# ----------------------------------------------------------------- utilidades
def _n(t: str) -> str:
    """minúsculas sem acento, preservando o comprimento (1 char -> 1 char)."""
    out = []
    for c in str(t or ""):
        d = unicodedata.normalize("NFKD", c)
        base = "".join(x for x in d if not unicodedata.combining(x)) or c
        out.append((base[0] if base else c).lower())
    return "".join(out)


def _lista(itens: list[str], conj: str = "e") -> str:
    itens = [i for i in itens if i]
    if len(itens) <= 1:
        return "".join(itens)
    return ", ".join(itens[:-1]) + f" {conj} " + itens[-1]


def _frase(t: str) -> str:
    t = re.sub(r"\s+", " ", t or "").strip()
    if not t:
        return ""
    t = t[0].upper() + t[1:]
    return t if t[-1] in ".!?" else t + "."


def _min(t: str) -> str:
    """'Dipirona' -> 'dipirona' (só palavra com maiúscula inicial, não siglas)."""
    return re.sub(r"\b([A-ZÀ-Ý])([a-zà-ÿ]+)", lambda m: m.group(1).lower() + m.group(2), t or "")


def _cita(partes: list[str]) -> str:
    """Detalhe livre da ficha entre aspas, para não parecer interpretação."""
    return "; ".join(f"“{p.rstrip('. ')}”" for p in partes if p)


def _limpa_resp(t: str) -> str:
    return re.sub(r"\s+", " ", t or "").strip(" :-–\t")


# -------------------------------------------------------- texto bruto do PDF
def texto_do_pdf(origem) -> str:
    """Extrai o texto de um PDF (caminho, bytes ou arquivo aberto)."""
    from pypdf import PdfReader

    if isinstance(origem, (str, Path)):
        leitor = PdfReader(str(origem))
    else:
        dados = origem if isinstance(origem, (bytes, bytearray)) else origem.read()
        leitor = PdfReader(io.BytesIO(dados))
    return "\n".join((p.extract_text() or "") for p in leitor.pages)


# ------------------------------------------------------- perguntas da ficha
# (chave, regex do enunciado já normalizado). A ordem importa só para empates.
PRINCIPAIS = [
    ("queixa", r"queixa principal( odontologica)?"),
    ("med_dor", r"esta tomando algum remedio para dor de dente"),
    ("gravidez", r"voce esta gravida"),
    ("tratamento", r"esta em tratamento medico( atualmente)?"),
    ("alergia_medicamento", r"alergia a medicamentos?"),
    ("alergia_anestesia", r"alergia a anestesi(a|co)s?"),
    ("alergia_alimento", r"alergia a alimentos?"),
    ("alergia_outro", r"alergia a algum outro produto"),
    ("cirurgia", r"voce ja foi submetid[oa](\(a\))? a alguma cirurgia"),
    ("hospitalizacao", r"ja esteve hospitalizad[oa](\(a\))?"),
    ("transfusao", r"transfusao de sangue"),
    ("doacao", r"doou sangue"),
    ("hipertensao", r"hipertensao( arterial)?"),
    ("cardiaca", r"(doenca )?cardiaca|cardiopatia"),
    ("tosse", r"tosse"),
    ("respiratoria", r"tem alguma doenca respiratoria[^?]*"),
    ("renal", r"disturbios? renais?|doenca renal"),
    ("diabetes", r"diabetes"),
    ("tireoide", r"desordem da tireoide|tireoide"),
    ("desmaios", r"desmaios?"),
    ("gastrica", r"tem alguma doenca gastrica[^?]*"),
    ("epilepsia", r"epilepsia ?/ ?convulsao|epilepsia|convulsao"),
    ("psicologico", r"disturbio psicologico"),
    ("hemorragia", r"hemorragia"),
    ("hepatite", r"hepatite( ou disturbio hepatico)?"),
    ("tuberculose", r"tuberculose"),
    ("dst", r"dst|ist"),
    ("peso", r"voce apresenta perda ou ganho de peso[^?]*"),
    ("outro_sintoma", r"voce tem ou teve algum outro sintoma"),
    ("tabagismo", r"tabagismo"),
    ("etilismo", r"etilismo"),
    ("drogas", r"drogas ilicitas"),
    ("observacoes", r"observac(oes|ao)"),
]
_PRINC = [(k, re.compile(r"^(" + p + r")\s*[?:]?\s*")) for k, p in PRINCIPAIS]

# Perguntas de detalhe: pertencem à última pergunta principal.
DETALHES = [
    ("medicamento", r"qual\(is\) os medicamentos utilizados para dor de dente\s*\??"),
    ("medicamento", r"em caso positivo,? qual medicamento utiliza\s*\??"),
    ("meses", r"quant[oa]s? meses\s*\??"),
    ("qual", r"qual\(is\) (os? |o\(s\) )?(medicamento|anestesico|alimento|produto)\(s\) e qual foi a reacao\s*\??"),
    ("qual", r"qual\(is\) e quando\s*\??"),
    ("quando", r"por que e quando\s*\??"),
    ("qual", r"qual\(is\) sintoma\(s\) e qual\(is\) medicamento\(s\)\s*\??"),
    ("qual", r"qual\(is\)\s*\?"),
    ("frequencia", r"em caso afirmativo,? utiliza mais que um tipo\?.*?ha quanto tempo\s*\??"),
    ("ex", r"no caso de ex-? ?fumante,? ha quanto tempo deixou de fumar\s*\??"),
    ("frequencia", r"em caso de etilista cronico:? ?qual a quantidade[^?]*\?"),
    ("ex", r"em caso de ex-? ?etilista:? ?ha quanto tempo parou de beber\s*\??"),
    ("frequencia", r"em caso de usuario:? ?qual\(is\)[^?]*\?"),
    ("ex", r"em caso de ex-? ?usuario de drogas?:? ?ha quanto tempo parou de usar\s*\??"),
]
_DET = [(k, re.compile(r"^(" + p + r")\s*")) for k, p in DETALHES]

# Linhas que não fazem parte das respostas (cabeçalho, rodapé, subtítulos).
_RUIDO = re.compile(
    r"^(cns|registro|anamnese|realizacao|impressao|cod\. unid|usuario|nome|rg|disciplina|"
    r"operador|responsavel|cns do responsavel|tipo|assinatura|pagina|qual\(is\) deste sintoma)\b"
)
_NUM = re.compile(r"^\s*(\d{1,3})\)\s*(.*)$")


@dataclass
class Item:
    chave: str
    resposta: str = ""                       # texto como está no PDF
    detalhes: list[tuple[str, str]] = field(default_factory=list)  # (tipo, texto)

    @property
    def sim(self) -> bool | None:
        r = _n(self.resposta).strip()
        if re.match(r"^sim\b", r):
            return True
        if re.match(r"^(nao|n)\b", r):
            return False
        return None

    @property
    def extra(self) -> str:
        """Texto depois do Sim/Não na própria resposta (ex.: 'Sim, losartana')."""
        r = re.sub(r"^\s*(sim|n[aã]o)\b[\s,.;:-]*", "", self.resposta, flags=re.I)
        return _limpa_resp(r)

    def det(self, *tipos: str) -> list[str]:
        out = [t for k, t in self.detalhes if (not tipos or k in tipos) and t]
        if self.extra and self.sim is not None:
            out.insert(0, self.extra)
        return out


@dataclass
class Anamnese:
    itens: dict[str, Item]
    sexo: str = ""            # "F" / "M" / ""
    idade: int | None = None
    nao_reconhecidas: list[str] = field(default_factory=list)

    def get(self, k: str) -> Item:
        return self.itens.get(k) or Item(k)


# ------------------------------------------------------------- leitura
def _cabecalho(texto: str) -> tuple[str, int | None, list[str]]:
    t = _n(texto)
    sexo = ""
    m = re.search(r"sexo:\s*(feminino|masculino)", t)
    if m:
        sexo = "F" if m.group(1) == "feminino" else "M"
    idade = None
    m = re.search(r"idade:\s*(\d{1,3})\s*anos?", t)
    if m:
        idade = int(m.group(1))
    elif re.search(r"idade:\s*\d{1,2}\s*(mes|meses|dias?)\b", t):
        idade = 0
    # Nomes que precisam ser apagados se aparecerem no texto livre.
    nomes = []
    for rot in ("nome", "operador", "responsavel"):
        for m in re.finditer(rf"(?m)^{rot}:\s*(.+?)(\s+(sexo|reg\.?):|$)", t):
            nome = re.sub(r"^(prof[a-z]*\.? )?(dr[a-z]*\.? )?", "", m.group(1).strip())
            nomes.append(nome)
    return sexo, idade, [n for n in nomes if len(n) >= 3]


def ler_anamnese(texto: str) -> Anamnese:
    """Reconhece as perguntas numeradas e suas respostas no texto do PDF."""
    sexo, idade, nomes = _cabecalho(texto)

    # 1) junta cada pergunta numerada com as linhas de continuação
    blocos: list[str] = []
    inicio = False
    for linha in texto.splitlines():
        s = linha.strip()
        if not s:
            continue
        m = _NUM.match(s)
        if m:
            inicio = True
            blocos.append(m.group(2))
        elif inicio and not _RUIDO.match(_n(s)):
            blocos[-1] += " " + s
    # 2) classifica cada bloco
    itens: dict[str, Item] = {}
    atual: Item | None = None
    nao_rec: list[str] = []
    for b in blocos:
        b = re.sub(r"\s+", " ", b).strip()
        nb = _n(b)
        achou = False
        for chave, rx in _PRINC:
            m = rx.match(nb)
            if m and chave not in itens:
                atual = itens[chave] = Item(chave, _limpa_resp(b[m.end():]))
                achou = True
                break
        if achou:
            continue
        for tipo, rx in _DET:
            m = rx.match(nb)
            if m:
                if atual is not None:
                    atual.detalhes.append((tipo, _limpa_resp(b[m.end():])))
                achou = True
                break
        if not achou:
            nao_rec.append(b[:80])
            if atual is not None and "?" in b:       # pergunta de detalhe desconhecida
                atual.detalhes.append(("qual", _limpa_resp(b.split("?", 1)[1])))
    an = Anamnese(itens, sexo, idade, nao_rec)
    _anonimizar(an, nomes)
    return an


_DATA = re.compile(r"\b\d{1,2}/\d{1,2}(/\d{2,4})?\b")
_LONGO = re.compile(r"\b\d[\d.\-/]{6,}\d\b")        # CPF, RG, CNS, prontuário...


def _limpar_pii(t: str, nomes: list[str]) -> str:
    t = _LONGO.sub("[número]", _DATA.sub("[data]", t))
    for nome in nomes:
        partes = [p for p in nome.split() if len(p) >= 3 and p not in ("dos", "das", "de", "da", "do")]
        for p in [nome] + partes:
            nt = _n(t)
            i = nt.find(p)
            while i >= 0:
                antes = i == 0 or not nt[i - 1].isalnum()
                depois = i + len(p) >= len(nt) or not nt[i + len(p)].isalnum()
                if antes and depois:
                    t = t[:i] + "[nome]" + t[i + len(p):]
                    nt = _n(t)
                    i = nt.find(p, i + 6)
                else:
                    i = nt.find(p, i + 1)
    return re.sub(r"(\[nome\]\s*){2,}", "[nome] ", t)


def _anonimizar(an: Anamnese, nomes: list[str]) -> None:
    for it in an.itens.values():
        it.resposta = _limpar_pii(it.resposta, nomes)
        it.detalhes = [(k, _limpar_pii(v, nomes)) for k, v in it.detalhes]


def ler_pdf(origem) -> Anamnese:
    return ler_anamnese(texto_do_pdf(origem))


# -------------------------------------------------- itens Sim/Não da triagem
_MAPA_TRIAGEM = {
    "Toma remédio para dor de dente": "med_dor", "Grávida": "gravidez",
    "Em tratamento médico": "tratamento", "Cirurgia": "cirurgia",
    "Hipertensão": "hipertensao", "Cardiopatia": "cardiaca", "Tosse": "tosse",
    "Doença respiratória": "respiratoria", "Distúrbio renal": "renal",
    "Diabetes": "diabetes", "Desordem da tireoide": "tireoide", "Desmaios": "desmaios",
    "Doença gástrica": "gastrica", "Epilepsia ou convulsão": "epilepsia",
    "Distúrbio psicológico": "psicologico", "Hemorragia": "hemorragia",
    "Hepatite ou distúrbio hepático": "hepatite", "Tuberculose": "tuberculose",
    "DST": "dst", "Perda ou ganho de peso acima de 5 kg": "peso",
    "Outro sintoma": "outro_sintoma",
}


def habito(chave: str, resposta: str) -> str:
    """Classifica a resposta livre de hábito: nunca / nao / ex / passivo / social / sim / ''."""
    r = _n(resposta).strip()
    if not r:
        return ""
    if re.search(r"\bex[- ]?(fumante|etilista|usuari|tabagista)|\bparou\b|deixou de", r):
        return "ex"
    if "passivo" in r:
        return "passivo"
    if re.search(r"\bnunca\b", r):
        return "nunca"
    if re.match(r"^(nao|n|nega)\b", r):
        return "nao"
    if chave == "etilismo" and re.search(r"social|esporadic|ocasion|festa", r):
        return "social"
    return "sim"


def itens_triagem(an: Anamnese) -> dict[str, bool]:
    """Itens Sim/Não no formato da planilha de casos (triagem.ITENS).

    Hábitos seguem a codificação da planilha da professora: fumante atual,
    bebe socialmente ou usa drogas = Sim; ex-fumante/ex-etilista e fumante
    passivo = Não.
    """
    out = {k: bool(an.get(c).sim) for k, c in _MAPA_TRIAGEM.items()}
    for k, c in (("Tabagismo", "tabagismo"), ("Etilismo", "etilismo"), ("Drogas ilícitas", "drogas")):
        out[k] = habito(c, an.get(c).resposta) in ("sim", "social")
    return out


# ------------------------------------------------------- texto narrativo
SISTEMICOS = [
    ("hipertensao", "hipertensão arterial"), ("cardiaca", "cardiopatias"), ("tosse", "tosse"),
    ("respiratoria", "doenças respiratórias"),
    ("renal", "distúrbios renais"), ("diabetes", "diabetes mellitus"),
    ("tireoide", "alterações da tireoide"), ("desmaios", "desmaios"),
    ("gastrica", "doenças gástricas"), ("epilepsia", "epilepsia ou convulsões"),
    ("psicologico", "distúrbios psicológicos"), ("hemorragia", "hemorragias"),
    ("hepatite", "hepatite ou outros distúrbios hepáticos"), ("tuberculose", "tuberculose"),
    ("dst", "doenças sexualmente transmissíveis"),
]
ALERGIAS = [("alergia_medicamento", "medicamentos", "medicamento"),
            ("alergia_anestesia", "anestésicos", "anestésico"),
            ("alergia_alimento", "alimentos", "alimento"),
            ("alergia_outro", "outros produtos", "outro produto")]


def _com_det(rotulo: str, it: Item) -> str:
    meds = [t for k, t in it.detalhes if k == "medicamento" and t]
    quais = [d for k, d in it.detalhes if k in ("qual", "quando", "meses", "frequencia") and d]
    if it.extra and it.sim is not None:
        quais.insert(0, it.extra)
    partes = list(quais)
    if meds:
        partes.append("em uso de " + _lista([_min(m) for m in meds]))
    return f"{rotulo} ({'; '.join(partes)})" if partes else rotulo


def gerar_relato(an: Anamnese) -> str:
    """Relato narrativo determinístico, no estilo do prontuário da urgência."""
    pars: list[str] = []
    sem_resposta: list[str] = []

    # 1. Queixa e medicação para dor
    q = an.get("queixa").resposta
    p1 = ["Paciente compareceu ao setor de urgência odontológica"
          + (f" com a seguinte queixa principal: “{q.rstrip('. ')}”." if q else
             ". Queixa principal não registrada na ficha.")]
    md = an.get("med_dor")
    meds = md.det("medicamento")
    if md.sim:
        p1.append(f"Refere uso de {_lista([_min(m) for m in meds]) if meds else 'medicação'} para controle da dor odontológica.")
    elif md.sim is False:
        p1.append("Nega uso de medicação para a dor odontológica.")
    pars.append(" ".join(p1))

    # 2. Gestação, tratamento, alergias, cirurgia, hospitalização, sangue
    nega, relata = [], []
    gv = an.get("gravidez")
    gest_aplica = an.sexo != "M" and (an.idade is None or an.idade >= 10)
    if gv.sim:
        meses = gv.det("meses")
        relata.append(f"Relata gestação{f' ({meses[0]} meses)' if meses else ''}.")
    elif gv.sim is False and gest_aplica:
        nega.append("gestação")
    tr = an.get("tratamento")
    if tr.sim:
        relata.append(f"Relata estar em {_com_det('tratamento médico atual', tr)}.")
    elif tr.sim is False:
        nega.append("tratamento médico atual")
    al_neg = []
    for k, plural, sing in ALERGIAS:
        it = an.get(k)
        if it.sim:
            det = it.det("qual")
            relata.append(f"Relata alergia a {sing}" + (f" ({_min(_lista(det))})." if det else "."))
        elif it.sim is False:
            al_neg.append(plural)
        else:
            sem_resposta.append(f"alergia a {plural}")
    if al_neg:
        nega.append("alergias a " + _lista(al_neg, "ou"))
    frases2 = []
    if nega:
        frases2.append(f"Nega {_lista(nega)}.")
    frases2 += relata

    ci, ho = an.get("cirurgia"), an.get("hospitalizacao")
    hist = []
    if ci.sim:
        d = ci.det("qual", "quando")
        hist.append("procedimento cirúrgico" + (f", descrito na ficha como {_cita(d)}," if d else ""))
    if ho.sim:
        d = ho.det("quando", "qual")
        hist.append("hospitalização" + (f", descrita na ficha como {_cita(d)}," if d else ""))
    if hist:
        frases2.append(re.sub(r",\.$", ".", f"Apresenta histórico de {_lista(hist)}."))
    neg_h = [n for it, n in ((ci, "cirurgias"), (ho, "hospitalizações")) if it.sim is False]
    if neg_h:
        frases2.append(f"Nega {_lista(neg_h)} prévias." if hist == [] else f"Nega {_lista(neg_h)}.")

    tf, do = an.get("transfusao"), an.get("doacao")
    td = {True: [], False: []}
    for it, rot in ((tf, "transfusão sanguínea"), (do, "doação de sangue")):
        if it.sim is not None:
            d = it.det("quando", "qual")
            td[it.sim].append(rot + (f" ({_cita(d)})" if it.sim and d else ""))
    if td[False] and td[True]:
        frases2.append(f"Nega {td[False][0]}, porém relata já ter realizado {td[True][0]}.")
    elif td[False]:
        frases2.append(f"Nega {_lista(td[False])}.")
    elif td[True]:
        frases2.append(f"Relata já ter realizado {_lista(td[True])}.")
    if frases2:
        pars.append(" ".join(frases2))

    # 3. Antecedentes sistêmicos
    pos, neg = [], []
    for k, rot in SISTEMICOS:
        it = an.get(k)
        if it.sim:
            pos.append(_com_det(rot, it))
        elif it.sim is False:
            neg.append(rot)
        elif k in an.itens:
            sem_resposta.append(rot)
    p3 = []
    if pos:
        p3.append(f"Quanto aos antecedentes sistêmicos, refere histórico de {_lista(pos)}.")
        if neg:
            p3.append(f"Nega {_lista(neg)}.")
    elif neg:
        p3.append(f"Quanto aos antecedentes sistêmicos, nega {_lista(neg)}.")
    pe, ou = an.get("peso"), an.get("outro_sintoma")
    neg_o = []
    if pe.sim:
        p3.append("Relata perda ou ganho de peso superior a cinco quilogramas.")
    elif pe.sim is False:
        neg_o.append("perda ou ganho de peso superior a cinco quilogramas")
    if ou.sim:
        d = ou.det("qual", "medicamento")
        p3.append("Relata outros sintomas" + (f": {'; '.join(d)}." if d else "."))
    elif ou.sim is False:
        neg_o.append("outros sintomas associados")
    if neg_o:
        p3.append(f"Nega {_lista(neg_o)}.")
    if p3:
        pars.append(" ".join(p3))

    # 4. Hábitos
    hab = []
    for k in ("tabagismo", "etilismo", "drogas"):
        it = an.get(k)
        if it.resposta or it.detalhes:
            hab.append(_frase_habito(k, it))
    if hab:
        pars.append(f"Em relação aos hábitos de vida, relata {_lista(hab)}.")

    obs = an.get("observacoes").resposta
    if obs:
        pars.append(f"Observações da ficha: {_frase(obs)}")
    if sem_resposta:
        pars.append(f"Sem resposta registrada na ficha para: {_lista(sem_resposta)}.")
    return "\n\n".join(pars)


_HAB = {
    "tabagismo": {"nunca": "nunca ter fumado", "nao": "não fumar", "ex": "ser ex-fumante",
                  "passivo": "não fumar (fumante passivo)", "sim": "ser fumante"},
    "etilismo": {"nunca": "nunca ter consumido bebidas alcoólicas",
                 "nao": "não consumir bebidas alcoólicas", "ex": "ser ex-etilista",
                 "social": "consumir bebidas alcoólicas socialmente",
                 "sim": "consumir bebidas alcoólicas"},
    "drogas": {"nunca": "nunca ter utilizado drogas ilícitas",
               "nao": "não utilizar drogas ilícitas",
               "ex": "ser ex-usuário de drogas ilícitas", "sim": "utilizar drogas ilícitas"},
}
_HAB_NOME = {"tabagismo": "tabagismo", "etilismo": "consumo de álcool", "drogas": "drogas ilícitas"}


def _frase_habito(chave: str, it: Item) -> str:
    tipo = habito(chave, it.resposta)
    base = _HAB[chave].get(tipo)
    det = [d for _, d in it.detalhes if d]
    if not base:                          # só detalhe, sem resposta principal
        return f"{_HAB_NOME[chave]}: {'; '.join(det)}"
    # Mantém a resposta original quando ela traz informação além da categoria.
    r = _n(it.resposta)
    generica = re.fullmatch(r"(sim|nao|n|nunca|nunca (fumou|bebeu|usou( drogas)?)|nao (fuma|bebe|usa( drogas)?)"
                            r"|(bebe )?socialmente|social|ex[- ]?(fumante|etilista|usuario))\.?", r.strip())
    if not generica and tipo not in ("nunca", "nao"):
        det.insert(0, it.resposta)
    return base + (f" ({'; '.join(det)})" if det else "")


# ------------------------------------------- texto compacto para a triagem
def detalhes_para_triagem(an: Anamnese) -> str:
    """Detalhes no formato da coluna "Observações e detalhes da ficha" da planilha."""
    obs = []
    for nome, chave in _MAPA_TRIAGEM.items():
        it = an.get(chave)
        if it.sim:
            d = it.det()
            if d:
                obs.append(f"{nome}: {', '.join(d)}")
    for k, plural, sing in ALERGIAS:
        it = an.get(k)
        if it.sim:
            obs.append(f"Alergia a {sing}: {', '.join(it.det()) or 'sim'}")
    for nome, chave in (("Tabagismo", "tabagismo"), ("Etilismo", "etilismo"), ("Drogas ilícitas", "drogas")):
        it = an.get(chave)
        if habito(chave, it.resposta) not in ("", "nunca", "nao"):
            obs.append(f"{nome}: {', '.join([it.resposta] + [d for _, d in it.detalhes if d])}")
    o = an.get("observacoes").resposta
    if o:
        obs.append(o)
    return " | ".join(obs)


def texto_para_triagem(an: Anamnese) -> str:
    """Mesmo formato dos casos de referência (triagem.texto_entrada), para que a
    comparação com os casos da professora seja justa."""
    import triagem

    itens = itens_triagem(an)
    return triagem.texto_entrada(an.get("queixa").resposta, detalhes_para_triagem(an), an.idade,
                                 triagem.faixa_de_idade(an.idade), an.sexo,
                                 [k for k, v in itens.items() if v])


@dataclass
class Conversao:
    relato: str               # narrativo, para a caixa de texto
    texto_triagem: str        # compacto, no formato dos casos de referência
    itens: dict               # item da planilha -> bool
    idade: int | None
    sexo: str
    avisos: list[str]
    queixa: str = ""          # só a queixa (para registrar a confirmação como caso)
    detalhes: str = ""        # detalhes da ficha, no formato da planilha


def converter(origem) -> Conversao:
    an = ler_pdf(origem) if not isinstance(origem, Anamnese) else origem
    avisos = []
    if "queixa" not in an.itens:
        avisos.append("Não encontrei a queixa principal: confira se o PDF é a 'Impressão de Anamnese'.")
    if len(an.itens) < 10:
        avisos.append(f"Só {len(an.itens)} perguntas reconhecidas: o formato da ficha pode ser outro.")
    return Conversao(gerar_relato(an), texto_para_triagem(an), itens_triagem(an),
                     an.idade, an.sexo, avisos, an.get("queixa").resposta,
                     detalhes_para_triagem(an))


# ------------------------------------------------- polimento opcional (LLM)
_SISTEMA = (
    "Você revisa a redação de anamneses odontológicas em português do Brasil. "
    "Reescreva o texto em linguagem clínica corrida, como um cirurgião-dentista escreveria no "
    "prontuário. Regras obrigatórias: não acrescente NENHUMA informação, diagnóstico, hipótese, "
    "número, medicamento ou doença que não esteja no texto; não remova nenhuma informação, "
    "inclusive as negativas; mantenha os quatro parágrafos na mesma ordem; converta citações "
    "entre aspas para discurso indireto sem mudar o sentido; não use nomes de pessoas. "
    "Responda só com o texto revisado."
)
_PALAVRAS = re.compile(r"[a-z]{4,}")
_NEUTRAS = set("""paciente relata refere relatando referindo informa informando apresenta
apresentando nega negando historico quanto aos anteriores previo previa previos previas atual
atualmente durante pelo pela pelos pelas sobre entre ainda tambem porem contudo entretanto
seguinte seguintes motivo queixa principal sendo esta estar estao tendo teve tido possui possuir
houve havia vezes caso casos ocasiao ocasioes ultimo ultima mesmo mesma desde sido como onde
qual quais cujo cuja respeito relacao habitos vida setor urgencia odontologica odontologico
compareceu comparece procurou procura atendimento devido decorrente associado associados
associada associadas outros outras outro outra algum alguma alguns algumas qualquer nenhum
nenhuma registro registrada registrado ficha""".split())


def polir_com_llm(relato: str) -> tuple[str, list[str]]:
    """Pede ao LLM local só para melhorar a redação e confere o resultado.

    Retorna (texto, palavras_novas). Se o LLM trouxer número novo, o polimento
    é recusado (exceção). Palavras de conteúdo que não estavam no original são
    devolvidas para o clínico conferir antes de usar.
    """
    import llm_local

    novo = llm_local.chat(_SISTEMA, relato, max_tokens=1500).strip()
    if not novo:
        raise ValueError("O LLM não devolveu texto.")
    num_orig = set(re.findall(r"\d+", relato))
    num_novo = set(re.findall(r"\d+", novo)) - num_orig
    if num_novo:
        raise ValueError(f"O LLM acrescentou números que não estão na ficha: {', '.join(sorted(num_novo))}.")
    base = {w[:5] for w in _PALAVRAS.findall(_n(relato))}
    novas = sorted({w for w in _PALAVRAS.findall(_n(novo))
                    if w[:5] not in base and w not in _NEUTRAS})
    return novo, novas


# ------------------------------------------------------------------- CLI
if __name__ == "__main__":
    import argparse
    import json
    import sys

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf")
    ap.add_argument("--json", action="store_true", help="mostra campos extraídos e itens da triagem")
    ap.add_argument("--llm", action="store_true", help="pede ao LLM local para polir a redação")
    a = ap.parse_args()
    an = ler_pdf(a.pdf)
    c = converter(an)
    if a.json:
        json.dump({"sexo": an.sexo, "idade": an.idade,
                   "campos": {k: {"resposta": v.resposta, "detalhes": v.detalhes}
                              for k, v in an.itens.items()},
                   "itens_triagem": c.itens, "texto_triagem": c.texto_triagem,
                   "nao_reconhecidas": an.nao_reconhecidas, "avisos": c.avisos},
                  sys.stdout, ensure_ascii=False, indent=2)
        print()
    texto = c.relato
    if a.llm:
        texto, novas = polir_com_llm(texto)
        if novas:
            print("ATENÇÃO, palavras que não estavam no texto original:", ", ".join(novas), file=sys.stderr)
    print(texto)
