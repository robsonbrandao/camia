"""
Palavras-chave do caso: o que importa do paciente, em poucas palavras.

    41 anos · diabético · dor intensa · há 3 dias · inchaço

Regra de privacidade: as palavras vêm SEMPRE de um vocabulário fixo deste
arquivo (nunca se copia texto livre do relato). Assim nome, endereço,
documento ou qualquer outro dado que identifique o paciente não tem como
virar palavra-chave. Os únicos números usados são a idade e a duração da
queixa.

Cada palavra-chave é um dict {"rotulo", "tipo"}; o tipo agrupa e ordena:
perfil (idade, gestante), saude (doenças), alergia, queixa (dor, duração,
sinais), remedio (o que já tomou) e habito (fumo, álcool, drogas).
"""

from __future__ import annotations

import re

import triagem

ORDEM = ["perfil", "saude", "alergia", "queixa", "remedio", "habito"]
NOME_TIPO = {"perfil": "Perfil", "saude": "Saúde geral", "alergia": "Alergia", "queixa": "Queixa",
             "remedio": "Já tomou", "habito": "Hábitos"}

# Item da anamnese -> (masculino, feminino, sem sexo conhecido)
_SAUDE = {
    "Diabetes": ("diabético", "diabética", "diabetes"),
    "Hipertensão": ("hipertenso", "hipertensa", "hipertensão"),
    "Cardiopatia": ("cardiopata", "cardiopata", "cardiopatia"),
    "Doença respiratória": ("doença respiratória",) * 3,
    "Distúrbio renal": ("doença renal",) * 3,
    "Desordem da tireoide": ("tireoide",) * 3,
    "Epilepsia ou convulsão": ("epilepsia/convulsão",) * 3,
    "Desmaios": ("desmaios",) * 3,
    "Hemorragia": ("risco de sangramento",) * 3,
    "Hepatite ou distúrbio hepático": ("doença do fígado",) * 3,
    "Doença gástrica": ("doença gástrica",) * 3,
    "Distúrbio psicológico": ("saúde mental",) * 3,
    "Tuberculose": ("tuberculose",) * 3,
    "DST": ("IST",) * 3,
    "Em tratamento médico": ("em tratamento médico",) * 3,
    "Perda ou ganho de peso acima de 5 kg": ("variação de peso",) * 3,
    "Tosse": ("tosse",) * 3,
}
_HABITO = {"Tabagismo": "fumante", "Etilismo": "consome álcool", "Drogas ilícitas": "drogas ilícitas"}

# Sinais das regras fixas (sinais_alerta.json) -> rótulo curto
_SINAL_CURTO = {
    "via_aerea": "dificuldade para respirar", "edema_espaco_profundo": "inchaço no pescoço/olho",
    "nao_engole_saliva": "não engole saliva", "hemorragia_ativa": "sangramento ativo",
    "consciencia": "alteração de consciência", "anafilaxia": "reação alérgica grave",
    "trauma_grave": "trauma de face grave", "dor_peito": "dor no peito", "inchaco_face": "inchaço",
    "febre": "febre", "trismo": "trismo", "disfagia": "dificuldade para engolir", "pus": "pus",
}

# Tudo em texto normalizado (minúsculo, sem acento)
_DOR = re.compile(r"\bdor(es)?\b|\bdoi\b|\bdoendo\b|odontalgia|\blateja")
_DOR_INTENSA = re.compile(r"(dor|doi|doendo)\w*\s+(\w+\s+){0,2}(intensa|forte|muito forte|insuportave|"
                          r"excruciante|aguda|terrive)|muita dor|dor de (\d+ de )?10|"
                          r"\b(nota|escala|eva)\s*(de\s*)?(7|8|9|10)\b|\b(7|8|9|10)\s*/\s*10\b")
_DOR_MODERADA = re.compile(r"(dor|doi)\w*\s+(\w+\s+){0,2}moderad|\b(nota|escala|eva)\s*(de\s*)?(4|5|6)\b|"
                           r"\b(4|5|6)\s*/\s*10\b")
_DOR_LEVE = re.compile(r"(dor|doi)\w*\s+(\w+\s+){0,2}(leve|fraca)|\b(nota|escala|eva)\s*(de\s*)?(1|2|3)\b|"
                       r"\b(1|2|3)\s*/\s*10\b|incomodo")
_DOR_TIPO = [
    (re.compile(r"latej|pulsa"), "dor latejante"),
    (re.compile(r"(a|de|durante a|pela) noite|noturn|acorda|nao (consegue|conseguiu) dormir"), "dor noturna"),
    (re.compile(r"espontane"), "dor espontânea"),
    (re.compile(r"(ao|com|quando)\s+(\w+\s+){0,2}(mastig|morde|comer)"), "dor ao mastigar"),
    (re.compile(r"(ao|com)\s+(\w+\s+){0,1}(frio|gelad)"), "dor ao frio"),
    (re.compile(r"(ao|com)\s+(\w+\s+){0,1}(quente|calor)"), "dor ao quente"),
]
_OUTRAS_QUEIXAS = [
    (re.compile(r"fratur|quebr|lasc|trinc"), "dente fraturado"),
    (re.compile(r"dente\s+(\w+\s+)?(mole|amolecid)|mobilidade"), "dente com mobilidade"),
    (re.compile(r"\b(queda|caiu|bateu|pancada|trauma|acidente|avulsi)"), "trauma"),
    (re.compile(r"sangr(a|ou|amento)"), "sangramento"),
    (re.compile(r"\bafta|ulcera|ferida|lesao|mancha|caroco|nodulo"), "lesão na boca"),
    (re.compile(r"restauracao|obturacao|protese|aparelho|implante|coroa"), "prótese/restauração"),
]

_NUM = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6,
        "sete": 7, "oito": 8, "nove": 9, "dez": 10, "quinze": 15}
_DURACAO = re.compile(r"\b(ha|faz|desde|a)\s+(mais de\s+|cerca de\s+|mais ou menos\s+|aproximadamente\s+|uns\s+|umas\s+)?(\d{1,3}|"
                      + "|".join(_NUM) + r")\s+(hora|dia|semana|mes|meses|ano)s?\b")
_DURACAO_PALAVRA = [(re.compile(r"\bdesde ontem\b|\bontem\b"), "desde ontem"),
                    (re.compile(r"\bhoje\b|\bnesta manha\b|\bhoje cedo\b"), "começou hoje")]
_UNIDADE = {"hora": ("hora", "horas"), "dia": ("dia", "dias"), "semana": ("semana", "semanas"),
            "mes": ("mês", "meses"), "meses": ("mês", "meses"), "ano": ("ano", "anos")}

_REMEDIOS = ["dipirona", "paracetamol", "ibuprofeno", "nimesulida", "diclofenaco", "cetoprofeno",
             "amoxicilina", "azitromicina", "clindamicina", "metronidazol", "cefalexina", "dorflex",
             "tylenol", "novalgina", "torsilax", "codeina", "tramadol"]
_REMEDIO_RX = re.compile(r"\b(" + "|".join(_REMEDIOS) + r")\b")
_ANALGESICO = re.compile(r"analgesic|anti-?inflamat|tomou (algum )?(remedio|medica)|automedic")
_ANTIBIOTICO = re.compile(r"antibiotic")
_ANTICOAG = re.compile(r"anticoagul|xarelto|varfarina|marevan|rivaroxabana|apixabana|\baas\b|clopidogrel")

_ALERGIA = re.compile(r"alergi\w*|alergic\w*")
_ALERGENOS = [("penicilina", "penicilina"), ("amoxicilina", "amoxicilina"), ("dipirona", "dipirona"),
              ("aas|aspirina|acido acetil", "AAS"), ("anestesi", "anestésico"), ("latex", "látex"),
              ("ibuprofeno|anti-?inflamat", "anti-inflamatório"), ("sulfa", "sulfa"), ("iodo", "iodo"),
              ("cefalosporina|cefalexina", "cefalosporina"), ("clindamicina", "clindamicina")]
_ALERGIA_NEGA = re.compile(r"(nega|sem|nao (tem|possui|relata|refere)|nenhuma)\s+(\w+\s+){0,2}alergi")

_FEM = re.compile(r"\b(sexo feminino|feminino|mulher|senhora|gestante|gravida|a paciente|paciente do sexo f)\b")
_MASC = re.compile(r"\b(sexo masculino|masculino|homem|senhor|o paciente|paciente do sexo m)\b")


def _achou(rx: re.Pattern, t: str) -> bool:
    """Casa em algum lugar do texto sem estar negado ("nega febre")."""
    return any(not triagem._negado(t, m.start()) for m in rx.finditer(t))


_IDADE = re.compile(r"(?<!\bha )(?<!\bfaz )(?<!\bdesde )(?<!\bpor )\b(\d{1,3})\s*anos\b(?!\s+(atras|antes))")


def _idade_no_texto(t: str) -> int | None:
    """'41 anos', mas não 'há 2 anos' (isso é duração)."""
    m = re.search(r"\bidade\D{0,5}(\d{1,3})\b", t) or _IDADE.search(t)
    return int(m.group(1)) if m and 0 < int(m.group(1)) < 110 else None


def _sexo(t: str, sexo: str) -> str:
    s = (sexo or "").strip().upper()[:1]
    if s in ("F", "M"):
        return s
    if _FEM.search(t):
        return "F"
    if _MASC.search(t):
        return "M"
    return ""


_NAO_E_QUEIXA = re.compile(r"cirurg|cesar|parto|operou|operad|diagnost|descobriu|fuma|beb|usa |toma |"
                           r"tratamento|internad|hospitaliz|extrai|tirou|protese|aparelho")


def _duracao(t: str) -> str:
    """Há quanto tempo é a queixa (ignora 'cesárea há 26 anos', 'fuma há 10 anos'...)."""
    m = None
    for f in re.split(r"[.;|\n]", t):
        m = None if _NAO_E_QUEIXA.search(f) else _DURACAO.search(f)
        if m:
            break
    if m:
        n = m.group(3)
        n = int(n) if n.isdigit() else _NUM.get(n, 0)
        if n:
            sing, plur = _UNIDADE[m.group(4)]
            mais = "mais de " if (m.group(2) or "").startswith("mais de") else ""
            return f"há {mais}{n} {sing if n == 1 else plur}"
    for rx, rot in _DURACAO_PALAVRA:
        if rx.search(t):
            return rot
    return ""


def _intensidade(t: str) -> str:
    if _achou(_DOR_INTENSA, t):
        return "dor intensa"
    if _achou(_DOR_MODERADA, t):
        return "dor moderada"
    if _achou(_DOR_LEVE, t):
        return "dor leve"
    return "dor" if _achou(_DOR, t) else ""


def _alergias(t: str) -> list[str]:
    achadas = []
    for m in _ALERGIA.finditer(t):
        if triagem._negado(t, m.start()) or _ALERGIA_NEGA.search(t[max(0, m.start() - 40):m.end()]):
            continue
        janela = t[m.end():m.end() + 60]
        for rx, rot in _ALERGENOS:
            if re.search(rx, janela) and f"alergia a {rot}" not in achadas:
                achadas.append(f"alergia a {rot}")
        if not achadas:
            achadas.append("alergia (ver relato)")
    return achadas


def extrair(texto: str, idade=None, sexo: str = "", itens: dict | None = None) -> list[dict]:
    """Palavras-chave do caso, sem nada que identifique o paciente.

    `itens` (da ficha em PDF) completa o que o relato não diz; o relato
    completa a ficha (vale o que aparecer em qualquer um dos dois)."""
    t = triagem.norm(texto or "")
    saida: list[dict] = []

    def add(rotulo: str, tipo: str):
        if rotulo and all(rotulo != x["rotulo"] for x in saida):
            saida.append({"rotulo": rotulo, "tipo": tipo, "nome_tipo": NOME_TIPO[tipo]})

    # perfil
    if idade in (None, "", 0):
        idade = _idade_no_texto(t)
    if idade:
        idade = int(float(idade))
        add(f"{idade} ano{'s' if idade != 1 else ''}", "perfil")
    sx = _sexo(t, sexo)
    # Com a ficha (itens Sim/Não), ela manda nos itens da anamnese; sem ficha,
    # eles saem do próprio relato (voz ou digitação).
    fonte_itens = itens if itens else triagem.extrair_itens(t)
    marcados = {k for k, v in fonte_itens.items() if v}
    if "Grávida" in marcados:
        add("gestante", "perfil")

    # saúde geral
    for item, (m, f, neutro) in _SAUDE.items():
        if item in marcados:
            # a forma que o próprio relato usou ("hipertensa") vale mais que o sexo
            if m != f and re.search(rf"\b{triagem.norm(f)}\b", t):
                add(f, "saude")
            elif m != f and re.search(rf"\b{triagem.norm(m)}\b", t):
                add(m, "saude")
            else:
                add({"M": m, "F": f}.get(sx, neutro), "saude")
    if _achou(_ANTICOAG, t):
        add("usa anticoagulante", "saude")

    # alergias
    for a in _alergias(t):
        add(a, "alergia")

    # queixa: dor, duração, sinais e outras queixas
    intens = _intensidade(t)
    # o tipo da dor só vale na mesma frase da dor ("febre à noite" não é dor noturna)
    frases_dor = [f for f in re.split(r"[.;!?\n]", t) if _achou(_DOR, f)]
    tipos = [rot for rx, rot in _DOR_TIPO if any(_achou(rx, f) for f in frases_dor)]
    if intens != "dor" or not tipos:
        add(intens, "queixa")
    for rot in tipos:
        add(rot, "queixa")
    add(_duracao(t), "queixa")
    for s in triagem.detectar_sinais(texto or ""):
        add(_SINAL_CURTO.get(s["id"], s["descricao"].split("(")[0].strip().lower()), "queixa")
    if any(x["rotulo"] == "inchaço no pescoço/olho" for x in saida):
        saida[:] = [x for x in saida if x["rotulo"] != "inchaço"]
    for rx, rot in _OUTRAS_QUEIXAS:
        if _achou(rx, t) and not any(rot.split()[0] in x["rotulo"] for x in saida if x["tipo"] == "queixa"):
            add(rot, "queixa")

    # o que já tomou
    remedios = []
    for m in _REMEDIO_RX.finditer(t):
        if not triagem._negado(t, m.start()) and m.group(1) not in remedios \
                and not re.search(r"alergi", t[max(0, m.start() - 30):m.start()]):
            remedios.append(m.group(1))
    for r in remedios[:3]:
        add(f"tomou {r}", "remedio")
    if not remedios:
        if _achou(_ANTIBIOTICO, t):
            add("tomou antibiótico", "remedio")
        if (itens or {}).get("Toma remédio para dor de dente") or _achou(_ANALGESICO, t):
            add("tomou analgésico", "remedio")

    # hábitos
    for item, rot in _HABITO.items():
        if item in marcados:
            add(rot, "habito")

    return sorted(saida, key=lambda x: ORDEM.index(x["tipo"]))


def em_linha(chaves: list[dict], sep: str = " · ") -> str:
    """'41 anos · diabético · dor intensa'"""
    return sep.join(x["rotulo"] for x in chaves)
