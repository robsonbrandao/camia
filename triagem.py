"""
Sugestão de classificação de urgência (5 cores) a partir do relato do paciente.

Como a CamIA "aprende" com os casos tabulados, SEM fine-tuning:
  1. Sinais de alerta (regra fixa, conhecimento/sinais_alerta.json):
     um sinal vermelho força Vermelho; um sinal "piso_laranja" não deixa
     a sugestão ficar abaixo de Laranja. Os casos não têm nenhum Vermelho,
     então essa cor só pode vir de regra.
  2. Casos parecidos (kNN): o relato é comparado com cada caso classificado
     pela professora (TF-IDF local; + embeddings bge-m3 se o Ollama estiver
     ligado). Os vizinhos votam, ponderados pela similaridade.
  3. Classificador simples (regressão logística em numpy) sobre os itens
     Sim/Não da anamnese, faixa etária, sinais e palavras da queixa.
  4. LLM local (opcional): recebe as definições das cores, os sinais e os
     casos mais parecidos COM a cor dada pela professora (few-shot) e devolve
     cor + justificativa em JSON.
  5. Combinação + "na dúvida, a mais grave": se a 2ª cor mais provável for
     mais grave e estiver perto da 1ª, a sugestão sobe para ela.

A saída é uma SUGESTÃO. O clínico confirma ou troca, e o atendimento vai para
a base local (base_casos.py). Só a cor dada por professor/supervisor vira
gabarito, e o caso só entra no modelo num retreino, depois da carência.

Privacidade: as planilhas reais ficam em dados_triagem/ (fora do git).
Datas de nascimento/atendimento, registro e ID original são descartados na
leitura; só ficam idade, faixa, sexo, queixa, itens Sim/Não e observações
(com datas mascaradas). O repositório traz só exemplos fictícios.
"""

from __future__ import annotations

import csv
import json
import math
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

import config
import classificacao

# ------------------------------------------------------------------ cores
CORES = ["vermelho", "laranja", "amarelo", "verde", "azul"]   # do mais grave ao menos
GRAV = {c: i for i, c in enumerate(CORES)}                     # 0 = mais grave
ROTULO = {"vermelho": "Vermelho", "laranja": "Laranja", "amarelo": "Amarelo",
          "verde": "Verde", "azul": "Azul"}

DADOS_DIR = Path(config._env("CAMIA_TRIAGEM_DIR", str(config.BASE_DIR / "dados_triagem")))
EXEMPLO = config.BASE_DIR / "exemplos" / "casos_triagem_exemplo.csv"
CONFIRMACOES = DADOS_DIR / "confirmacoes.csv"
SINAIS_JSON = config.CONHECIMENTO_DIR / "sinais_alerta.json"

# Itens Sim/Não da ficha de anamnese (aba "Casos", colunas K a AH)
ITENS = [
    "Toma remédio para dor de dente", "Grávida", "Em tratamento médico", "Cirurgia",
    "Hipertensão", "Cardiopatia", "Tosse", "Doença respiratória", "Distúrbio renal",
    "Diabetes", "Desordem da tireoide", "Desmaios", "Doença gástrica",
    "Epilepsia ou convulsão", "Distúrbio psicológico", "Hemorragia",
    "Hepatite ou distúrbio hepático", "Tuberculose", "DST",
    "Perda ou ganho de peso acima de 5 kg", "Outro sintoma", "Tabagismo",
    "Etilismo", "Drogas ilícitas",
]
FAIXAS = ["Criança", "Adolescente", "Adulto", "Idoso"]


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", str(t or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


_DATA = re.compile(r"\b\d{1,2}/\d{1,2}(/\d{2,4})?\b")


def mascarar_datas(t: str) -> str:
    return _DATA.sub("[data]", t or "")


def cor_de(valor) -> str | None:
    v = norm(valor).strip()
    for c in CORES:
        if v.startswith(c):
            return c
    return None


def faixa_de_idade(idade: float | None) -> str:
    if idade is None:
        return ""
    if idade < 12:
        return "Criança"
    if idade < 18:
        return "Adolescente"
    if idade < 60:
        return "Adulto"
    return "Idoso"


# ------------------------------------------------------------------ casos
@dataclass
class Caso:
    id: str
    cor: str                       # desfecho (gabarito) — nunca é entrada
    queixa: str
    sexo: str = ""
    idade: float | None = None
    faixa: str = ""
    itens: dict = field(default_factory=dict)   # item -> bool
    obs: str = ""
    origem: str = ""

    def texto(self) -> str:
        """Relato do caso como o clínico escreveria (sem o desfecho)."""
        return texto_entrada(self.queixa, self.obs, self.idade, self.faixa, self.sexo,
                             [k for k, v in self.itens.items() if v])

    def resumo(self, n: int = 160) -> str:
        q = self.queixa.strip()
        return q if len(q) <= n else q[:n - 1].rstrip() + "…"


def texto_entrada(queixa: str, obs: str = "", idade=None, faixa: str = "", sexo: str = "",
                  positivos: list[str] | None = None) -> str:
    partes = []
    pac = ", ".join(p for p in [faixa, f"{int(idade)} anos" if idade is not None else "",
                                {"F": "sexo feminino", "M": "sexo masculino"}.get(sexo, "")] if p)
    if pac:
        partes.append(f"Paciente: {pac}.")
    partes.append(f"Queixa: {queixa.strip()}")
    if positivos:
        partes.append("Anamnese positiva para: " + ", ".join(positivos) + ".")
    if obs and norm(obs).strip() not in ("", "nenhuma", "nan"):
        partes.append(f"Detalhes: {mascarar_datas(obs).strip()}")
    return "\n".join(partes)


def _sim(v) -> bool:
    return norm(v).strip().startswith("sim")


def _num(v):
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _linhas_planilha(caminho: Path) -> list[dict]:
    if caminho.suffix.lower() in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(caminho, read_only=True, data_only=True)
        ws = wb["Casos"] if "Casos" in wb.sheetnames else wb.worksheets[0]
        linhas = list(ws.iter_rows(values_only=True))
        if not linhas:
            return []
        cab, vistos = [], {}
        for h in linhas[0]:
            h = str(h or "").strip()
            if h in vistos:            # colunas duplicadas (Grávida, Toma remédio) -> ".1"
                vistos[h] += 1
                h = f"{h}.{vistos[h]}"
            else:
                vistos[h] = 0
            cab.append(h)
        return [dict(zip(cab, l)) for l in linhas[1:] if any(x not in (None, "") for x in l)]
    with open(caminho, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _achar(colunas: list[str], *chaves: str, evitar: tuple = ()) -> str | None:
    for c in colunas:
        n = norm(c)
        if all(k in n for k in chaves) and not any(e in n for e in evitar):
            return c
    return None


def ler_planilha(caminho: Path, origem: str = "") -> list[Caso]:
    """Lê a tabulação (xlsx da aba Casos ou CSV no mesmo formato).
    Descarta datas, registro e o ID original; o desfecho vai só para .cor."""
    linhas = _linhas_planilha(caminho)
    if not linhas:
        return []
    cols = list(linhas[0].keys())
    c_cor = _achar(cols, "risco") or _achar(cols, "cor") or _achar(cols, "classifica")
    c_q = _achar(cols, "queixa")
    c_obs = _achar(cols, "observa")
    c_sexo = _achar(cols, "sexo")
    c_idade = _achar(cols, "idade")
    c_faixa = _achar(cols, "faixa")
    c_itens = {}
    for item in ITENS:
        # Preferir a coluna binária duplicada (".1"), se houver
        dup = next((c for c in cols if norm(c) == norm(item) + ".1"), None)
        c_itens[item] = dup or next((c for c in cols if norm(c) == norm(item)), None)
    casos = []
    for i, l in enumerate(linhas, 1):
        cor = cor_de(l.get(c_cor)) if c_cor else None
        q = str(l.get(c_q) or "").strip() if c_q else ""
        if not cor or not q:
            continue
        idade = _num(l.get(c_idade)) if c_idade else None
        faixa = str(l.get(c_faixa) or "").strip() if c_faixa else ""
        casos.append(Caso(
            id=f"{origem or caminho.stem}#{i:02d}", cor=cor, queixa=mascarar_datas(q),
            sexo=str(l.get(c_sexo) or "").strip().upper()[:1] if c_sexo else "",
            idade=idade, faixa=faixa or faixa_de_idade(idade),
            itens={k: _sim(l.get(c)) if c else False for k, c in c_itens.items()},
            obs=mascarar_datas(str(l.get(c_obs) or "")) if c_obs else "",
            origem=origem or caminho.name))
    return casos


def carregar_casos(incluir_confirmacoes: bool = True) -> tuple[list[Caso], bool]:
    """Casos de referência. Com a base local (base_casos.py) e um modelo
    ativo, são os casos daquela versão: só gabarito do professor, com a
    carência cumprida e fora do conjunto de teste. Sem base, lê as planilhas
    de dados_triagem/ e, sem elas, o exemplo fictício. Devolve (casos, e_exemplo)."""
    try:
        import base_casos
        casos = base_casos.casos_do_modelo()
        if casos:
            return casos, False
    except Exception:
        pass
    casos: list[Caso] = []
    if DADOS_DIR.exists():
        for p in sorted(DADOS_DIR.glob("*")):
            if p.name.startswith(("~$", ".")) or p.name.startswith("confirmacoes"):
                continue
            if p.suffix.lower() in (".xlsx", ".xlsm", ".csv"):
                casos += ler_planilha(p, origem=p.stem)
    exemplo = not casos
    if exemplo and EXEMPLO.exists():
        casos = ler_planilha(EXEMPLO, origem="exemplo")
    return casos, exemplo


# ------------------------------------------------------- sinais (regras fixas)
_SINAIS = json.loads(SINAIS_JSON.read_text(encoding="utf-8"))
_REGRAS = [{**r, "_re": [re.compile(p) for p in r["padroes"]]} for r in _SINAIS["regras"]]
FONTE_SINAIS = _SINAIS["fonte"]
_NEG = re.compile(r"\b(nao|nega|negou|sem|nunca)\b")


_NEGA_LISTA = re.compile(r"\b(nega|negou|negam)\b")
_QUEBRA = re.compile(r"\b(porem|mas|contudo|entretanto|relata|refere|apresenta|informa|com)\b")


def _negado(t: str, ini: int) -> bool:
    antes = t[max(0, ini - 50):ini]
    if _NEG.search(re.split(r"[.,;:|\n]", antes)[-1]):     # só a mesma oração
        return True
    # "Nega febre, trismo e disfagia": o "nega" vale para a lista inteira,
    # até o fim da frase ou um "porém/relata/refere...".
    frase = re.split(r"[.;:|\n]", t[max(0, ini - 400):ini])[-1]
    m = None
    for m in _NEGA_LISTA.finditer(frase):
        pass
    return bool(m) and not _QUEBRA.search(frase[m.end():])


def sinais_negados(texto: str) -> set[str]:
    """Ids das regras citadas no relato só de forma negada ("sem febre", "nega
    inchaço"): o clínico perguntou e o paciente disse que não."""
    t = norm(texto)
    achados = {s["id"] for s in detectar_sinais(texto)}
    return {r["id"] for r in _REGRAS if r["id"] not in achados
            and any(rx.search(t) for rx in r["_re"])}


def regras() -> list[dict]:
    """As regras fixas (sem os regex compilados), na ordem do arquivo."""
    return [{k: v for k, v in r.items() if k != "_re"} for r in _REGRAS]


def detectar_sinais(texto: str) -> list[dict]:
    t = norm(texto)
    achados = []
    for r in _REGRAS:
        for rx in r["_re"]:
            m = next((m for m in rx.finditer(t) if not _negado(t, m.start())), None)
            if m:
                ini, fim = m.start(), m.end()
                while ini > 0 and t[ini - 1].isalnum():
                    ini -= 1
                while fim < len(t) and t[fim].isalnum():
                    fim += 1
                fonte = texto if len(texto) == len(t) else t
                achados.append({"id": r["id"], "nivel": r["nivel"], "descricao": r["descricao"],
                                "trecho": fonte[ini:fim]})
                break
    return achados


# --------------------------------------- itens da anamnese a partir do texto
_ITENS_RX = {
    "Toma remédio para dor de dente": r"dipirona|ibuprofeno|paracetamol|nimesulida|novalgina|dorflex|diclofenaco|spidufen|analgesic|anti-?inflamat|tomou (remedio|medica)|toma (remedio|medica)",
    "Grávida": r"gravida|gestante|gestacao",
    "Em tratamento médico": r"tratamento medico|acompanhamento medico|em tratamento",
    "Cirurgia": r"cirurgi|operou|operad|cesar|exodontia",
    "Hipertensão": r"hipertens|pressao alta|losartana|enalapril|atenolol|anlodipino|hidroclorotiazida",
    "Cardiopatia": r"cardiopat|cardiac|infarto|enfarto|arritmia|marca-?passo|safena|fibrilacao|\bf\.?a\b",
    "Tosse": r"\btosse",
    "Doença respiratória": r"asma|bronquite|rinite|bombinha|respirator|dpoc|sinusite|enfisema",
    "Distúrbio renal": r"\brena(l|is)\b|\brins?\b|dialise",
    "Diabetes": r"diabet|insulina|metformina|glifage",
    "Desordem da tireoide": r"tireoid|tiroxina|puran|hipotireo|hipertireo",
    "Desmaios": r"desmai|sincope",
    "Doença gástrica": r"gastri|refluxo|ulcera gastr|omeprazol|pantoprazol",
    "Epilepsia ou convulsão": r"epilep|convuls",
    "Distúrbio psicológico": r"ansiedade|depress|psiquiatr|psicolog|autis|bipolar|sertralina|fluoxetina|esquizofren",
    "Hemorragia": r"hemorragi|anticoagul|xarelto|varfarina|marevan",
    "Hepatite ou distúrbio hepático": r"hepat|figado|cirrose",
    "Tuberculose": r"tuberculose",
    "DST": r"\bdst\b|\bist\b|\bhiv\b|sifilis",
    "Perda ou ganho de peso acima de 5 kg": r"(perd|ganh|emagrec)\w* .{0,20}(peso|quilos|kg)",
    "Outro sintoma": r"$^",
    "Tabagismo": r"\bfum(a|o|ante)\b|cigarr|tabag|narguil",
    "Etilismo": r"\bbeb(e|o)\b|alcool|etilis|cerveja",
    "Drogas ilícitas": r"maconha|cocaina|crack|drogas",
}
_ITENS_RE = {k: re.compile(v) for k, v in _ITENS_RX.items()}


def extrair_itens(texto: str) -> dict:
    """Marca os itens Sim/Não da anamnese citados no relato (com negação simples)."""
    t = norm(texto)
    return {k: any(not _negado(t, m.start()) for m in rx.finditer(t)) for k, rx in _ITENS_RE.items()}


# ------------------------------------------- grifo: o que pesou no relato
_PRIORIDADE = {"alerta": 0, "atencao": 1, "negado": 2, "anamnese": 3, "palavra": 4}
_NAO_GRIFAR = {"nao", "nega", "negou", "sem", "nunca"}


def _norm_com_mapa(texto: str) -> tuple[str, list[int]]:
    """norm() do texto + para cada caractere normalizado, a posição no original
    (o grifo é feito no texto como o clínico escreveu, com acentos)."""
    out, mapa = [], []
    for i, ch in enumerate(texto or ""):
        for c in unicodedata.normalize("NFKD", ch.lower()):
            if not unicodedata.combining(c):
                out.append(c)
                mapa.append(i)
    mapa.append(len(texto or ""))
    return "".join(out), mapa


def _palavra_inteira(t: str, ini: int, fim: int) -> tuple[int, int]:
    while ini > 0 and t[ini - 1].isalnum():
        ini -= 1
    while fim < len(t) and t[fim].isalnum():
        fim += 1
    return ini, fim


def trechos_que_pesaram(texto: str, palavras_modelo: list[str] | None = None) -> list[dict]:
    """Trechos do relato que pesaram na cor, com a posição no texto ORIGINAL.

    tipo:  alerta   sinal de emergência (regra fixa, força Vermelho)
           atencao  sinal que não deixa ficar abaixo de Laranja
           anamnese item da anamnese reconhecido (doença, remédio, hábito)
           palavra  palavra que o classificador associa à cor sugerida
           negado   sinal citado mas negado ("sem febre"): NÃO pesou
    Trechos sobrepostos: fica o de maior prioridade (alerta > ... > negado).
    """
    t, mapa = _norm_com_mapa(texto)
    brutos = []
    for r in _REGRAS:
        tipo = "alerta" if r["nivel"] == "vermelho" else "atencao"
        for rx in r["_re"]:
            for m in rx.finditer(t):
                ini, fim = _palavra_inteira(t, m.start(), m.end())
                neg = _negado(t, m.start())
                brutos.append((ini, fim, "negado" if neg else tipo,
                               ("Citado com negação: " if neg else "") + r["descricao"]))
    for item, rx in _ITENS_RE.items():
        for m in rx.finditer(t):
            if m.end() > m.start() and not _negado(t, m.start()):
                ini, fim = _palavra_inteira(t, m.start(), m.end())
                brutos.append((ini, fim, "anamnese", f"Anamnese: {item}"))
    if palavras_modelo:
        alvo = set(palavras_modelo)
        for m in _TOK.finditer(t):
            w = m.group(0)
            if (len(w) > 2 and w not in _STOP and w not in _NAO_GRIFAR and w[:6] in alvo
                    and not _negado(t, m.start())):
                brutos.append((m.start(), m.end(), "palavra", "Palavra que o classificador associa a esta cor"))
    brutos.sort(key=lambda x: (_PRIORIDADE[x[2]], x[0]))
    ocupado, saida = [], []
    for ini, fim, tipo, rot in brutos:
        if any(ini < b and a < fim for a, b in ocupado):
            continue
        ocupado.append((ini, fim))
        saida.append({"ini": mapa[ini], "fim": mapa[fim] if fim < len(mapa) else len(texto),
                      "tipo": tipo, "rotulo": rot, "trecho": texto[mapa[ini]:mapa[fim]]})
    return sorted(saida, key=lambda x: x["ini"])


_IDADE = re.compile(r"(\d{1,3})\s*(anos|a\b)")


def extrair_idade(texto: str) -> float | None:
    m = _IDADE.search(norm(texto))
    return float(m.group(1)) if m and 0 < int(m.group(1)) < 110 else None


# ------------------------------------------------------------ texto -> vetor
_TOK = re.compile(r"[a-z0-9]+")
_STOP = set("""a o as os de da do das dos e em no na nos nas um uma uns umas para pra por com
sem que se ao aos ou mas mais muito muita ja ha ter tem tinha foi esta esta estava ele ela
paciente relata refere sente diz dia dias desde quando como sua seu sobre""".split())


def termos(texto: str) -> list[str]:
    toks = [w for w in _TOK.findall(norm(texto)) if len(w) > 2 and w not in _STOP]
    return [w[:6] for w in toks]          # "radical" simples p/ português


class TfIdf:
    def __init__(self, docs: list[str]):
        ds = [set(termos(d)) for d in docs]
        vocab = sorted(set().union(*ds)) if ds else []
        self.idx = {w: i for i, w in enumerate(vocab)}
        df = np.zeros(len(vocab))
        for s in ds:
            for w in s:
                df[self.idx[w]] += 1
        self.idf = np.log((1 + len(docs)) / (1 + df)) + 1

    def __call__(self, textos: list[str]) -> np.ndarray:
        m = np.zeros((len(textos), len(self.idx)), dtype=np.float32)
        for i, t in enumerate(textos):
            for w in termos(t):
                j = self.idx.get(w)
                if j is not None:
                    m[i, j] += 1
        m = np.log1p(m) * self.idf
        n = np.linalg.norm(m, axis=1, keepdims=True)
        n[n == 0] = 1
        return m / n


# ----------------------------------------------------------- classificadores
def _feat_estrut(itens: dict, idade, faixa: str, sinais: list[dict]) -> np.ndarray:
    v = [1.0 if itens.get(k) else 0.0 for k in ITENS]
    fx = faixa or faixa_de_idade(idade)
    v += [1.0 if fx == f else 0.0 for f in FAIXAS]
    v += [min(idade or 40, 90) / 90]
    ids = {s["id"] for s in sinais}
    v += [1.0 if r["id"] in ids else 0.0 for r in _REGRAS]
    return np.array(v, dtype=np.float32)


def _softmax(z):
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


class Logistica:
    """Regressão logística multinomial com L2 (gradiente), só numpy."""

    def __init__(self, l2: float = 1.0, iters: int = 400, lr: float = 0.5):
        self.l2, self.iters, self.lr = l2, iters, lr

    def fit(self, X, y, k):
        n, d = X.shape
        self.W = np.zeros((d, k)); self.b = np.zeros(k)
        Y = np.eye(k)[y]
        # prior das classes no viés (ajuda quando a classe não aparece)
        self.b = np.log((Y.sum(0) + 0.5) / (n + 0.5 * k))
        for _ in range(self.iters):
            P = _softmax(X @ self.W + self.b)
            G = P - Y
            self.W -= self.lr * (X.T @ G / n + self.l2 * self.W / n)
            self.b -= self.lr * G.mean(0)
        return self

    def proba(self, X):
        return _softmax(X @ self.W + self.b)


@dataclass
class Sugestao:
    cor: str
    probs: dict
    confianca: str
    sinais: list
    alerta_vermelho: bool
    similares: list
    justificativa: str
    metodo: str
    escalado_de: str | None = None
    cor_modelo: str | None = None
    itens: dict = field(default_factory=dict)
    # Para o grau de confiança (confianca.py): o que cada parte achou sozinha
    cor_casos: str | None = None          # voto dos casos parecidos
    cor_classificador: str | None = None  # classificador sozinho
    cor_llm: str | None = None            # LLM local (se usado)
    cor_antes_regras: str | None = None   # depois da "dúvida -> mais grave", antes dos pisos
    vizinhos: list = field(default_factory=list)   # [{"cor", "sim"}] dos k casos mais parecidos
    palavras_relato: int = 0
    confianca_detalhe: dict = field(default_factory=dict)

    def nivel(self) -> dict:
        return classificacao.nivel_por_cor(self.cor)

    def como_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items()}


class Triador:
    def __init__(self, casos: list[Caso], k: int = 7, peso_knn: float = 0.5,
                 margem: float = 0.10, usar_embeddings: bool | None = None,
                 usar_llm: bool | None = None):
        self.casos = casos
        self.k, self.peso_knn, self.margem = k, peso_knn, margem
        self.textos = [c.texto() for c in casos]
        self.y = np.array([GRAV[c.cor] for c in casos])
        self.tfidf = TfIdf(self.textos)
        self.M = self.tfidf(self.textos)
        self.Mq = TfIdf([c.queixa for c in casos])
        Xs = np.stack([_feat_estrut(c.itens, c.idade, c.faixa, detectar_sinais(t))
                       for c, t in zip(casos, self.textos)])
        Xq = self.Mq([c.queixa for c in casos])
        self.log = Logistica().fit(np.hstack([Xs, Xq]), self.y, len(CORES))
        self.emb = None
        self.E = None
        if usar_embeddings is None:
            usar_embeddings = config.EMBED_BACKEND != "hash"
        if usar_embeddings:
            try:
                import embeddings
                self.emb = embeddings.obter_embedder()
                self.E = self.emb.embed(self.textos)
            except Exception:
                self.emb, self.E = None, None
        self.usar_llm = usar_llm

    # -------------------------------------------------- casos parecidos
    def similaridades(self, texto: str) -> np.ndarray:
        s = (self.M @ self.tfidf([texto])[0])
        if self.E is not None:
            try:
                e = self.emb.embed([texto])[0]
                s = 0.4 * s + 0.6 * (self.E @ e)
            except Exception:
                pass
        return s

    def knn(self, sims: np.ndarray, excluir: int | None = None):
        ordem = [i for i in np.argsort(-sims) if i != excluir][: self.k]
        p = np.full(len(CORES), 1e-3)
        for i in ordem:
            p[self.y[i]] += max(sims[i], 0) + 1e-3
        return p / p.sum(), ordem

    # -------------------------------------------------- previsão
    def sugerir(self, texto: str, idade=None, faixa: str = "", itens: dict | None = None,
                excluir: int | None = None, llm: bool | None = None, campos=None) -> Sugestao:
        """`campos`: perguntas rápidas (campos_rapidos.CamposRapidos), opcionais.
        Em branco (ou None), a sugestão é exatamente a mesma de antes."""
        import campos_rapidos
        extra = campos_rapidos.frase(campos)
        if extra:
            texto = f"{texto.rstrip()}\n{extra}"
        sinais = detectar_sinais(texto)
        sinais_campos = campos_rapidos.sinais(campos, texto)
        sinais = sinais + [x for x in sinais_campos if x["id"] not in {y["id"] for y in sinais}]
        if itens is None:
            itens = extrair_itens(texto)
        if idade is None:
            idade = extrair_idade(texto)
        sims = self.similaridades(texto)
        p_knn, viz = self.knn(sims, excluir)
        xs = _feat_estrut(itens, idade, faixa, sinais)
        xq = self.Mq([texto])[0]
        p_log = self.log.proba(np.hstack([xs, xq])[None, :])[0]
        p = self.peso_knn * p_knn + (1 - self.peso_knn) * p_log
        metodo = "casos parecidos + classificador"

        justificativa = ""
        cor_llm = None
        usar_llm = self.usar_llm if llm is None else llm
        if usar_llm is None:
            import llm_local
            usar_llm = llm_local.disponivel()
        if usar_llm:
            r = self._llm(texto, sinais, viz, sims)
            if r:
                one = np.full(len(CORES), 0.02)
                one[GRAV[r["cor"]]] = 1.0
                p = 0.5 * p + 0.5 * one / one.sum()
                cor_llm = r["cor"]
                justificativa = r.get("justificativa", "")
                metodo = "LLM local (few-shot com casos parecidos) + casos + classificador"

        p = p / p.sum()
        ordem = list(np.argsort(-p))
        cor = CORES[ordem[0]]
        cor_modelo = cor
        escalado_de = None
        # Na dúvida, a mais grave: 2ª opção mais grave e próxima da 1ª
        seg = ordem[1]
        if seg < ordem[0] and p[ordem[0]] - p[seg] <= self.margem:
            escalado_de, cor = cor, CORES[seg]
        cor_antes_regras = cor
        # Regras fixas
        if any(s["nivel"] == "vermelho" for s in sinais):
            if cor != "vermelho":
                escalado_de = escalado_de or cor
            cor = "vermelho"
        elif any(s["nivel"] == "piso_laranja" for s in sinais) and GRAV[cor] > GRAV["laranja"]:
            escalado_de = escalado_de or cor
            cor = "laranja"
        elif any(s["nivel"] == "piso_amarelo" for s in sinais) and GRAV[cor] > GRAV["amarelo"]:
            escalado_de = escalado_de or cor
            cor = "amarelo"

        similares = [{"id": self.casos[i].id, "cor": self.casos[i].cor,
                      "resumo": self.casos[i].resumo(), "sim": round(float(sims[i]), 2),
                      "origem": self.casos[i].origem} for i in viz[:3]]
        if not justificativa:
            justificativa = self._justificar(cor, sinais, itens, similares)
        sug = Sugestao(cor=cor, probs={CORES[i]: round(float(p[i]), 3) for i in range(len(CORES))},
                       confianca="", sinais=sinais,
                       alerta_vermelho=any(s["nivel"] == "vermelho" for s in sinais),
                       similares=similares, justificativa=justificativa, metodo=metodo,
                       escalado_de=escalado_de, cor_modelo=cor_modelo,
                       itens={k: v for k, v in itens.items() if v},
                       cor_casos=CORES[int(np.argmax(p_knn))], cor_classificador=CORES[int(np.argmax(p_log))],
                       cor_llm=cor_llm, cor_antes_regras=cor_antes_regras,
                       vizinhos=[{"cor": self.casos[i].cor, "sim": round(float(sims[i]), 3)} for i in viz],
                       palavras_relato=len(termos(texto)))
        import confianca
        sug.confianca_detalhe = confianca.avaliar(sug)
        sug.confianca = sug.confianca_detalhe["nivel"]
        return sug

    def palavras_que_pesaram(self, texto: str, cor: str, n: int = 5) -> list[str]:
        """Radicais da queixa que mais empurram o classificador para `cor`
        (peso da cor menos a média dos pesos das outras cores)."""
        d0 = len(ITENS) + len(FAIXAS) + 1 + len(_REGRAS)
        xq = self.Mq([texto])[0]
        W = self.log.W[d0:]
        if W.shape[0] != len(xq) or not xq.any():
            return []
        j = GRAV[cor]
        contrib = xq * (W[:, j] - W.mean(axis=1))
        vocab = {i: w for w, i in self.Mq.idx.items()}
        ordem = [i for i in np.argsort(-contrib) if contrib[i] > 1e-3 and vocab[i] not in _NAO_GRIFAR][:n]
        return [vocab[i] for i in ordem]

    def _justificar(self, cor, sinais, itens, similares) -> str:
        partes = []
        do_relato = [s for s in sinais if not s.get("origem")]
        das_perguntas = [s for s in sinais if s.get("origem")]
        if do_relato:
            partes.append("Sinais no relato: " + "; ".join(s["descricao"].lower() for s in do_relato) + ".")
        if das_perguntas:
            partes.append("Perguntas rápidas: " + "; ".join(s["descricao"].lower() for s in das_perguntas) + ".")
        pos = [k for k, v in itens.items() if v]
        if pos:
            partes.append("Anamnese: " + ", ".join(pos) + ".")
        if similares:
            contagem = {}
            for s in similares:
                contagem[s["cor"]] = contagem.get(s["cor"], 0) + 1
            partes.append("Casos mais parecidos: " + ", ".join(
                f"{n} {ROTULO[c]}" for c, n in sorted(contagem.items(), key=lambda x: GRAV[x[0]])) + ".")
        return " ".join(partes) or "Pouca informação no relato; confirme com o supervisor."

    # -------------------------------------------------- LLM local few-shot
    def _llm(self, texto, sinais, viz, sims, n_exemplos: int = 8) -> dict | None:
        import llm_local
        defs = "\n".join(f"- {ROTULO[n['cor']]}: {n['definicao']}" for n in classificacao.NIVEIS)
        exemplos = "\n\n".join(
            f"[Caso {j+1}] Cor dada pela professora: {ROTULO[self.casos[i].cor]}\n{self.textos[i]}"
            for j, i in enumerate(viz[:n_exemplos]))
        sin = "; ".join(s["descricao"] for s in sinais) or "nenhum detectado automaticamente"
        sistema = (
            "Você ajuda estagiários de odontologia a classificar a urgência de pacientes no "
            "pronto-atendimento em 5 cores. Use SOMENTE as definições e os casos de referência "
            "abaixo (classificados pela professora responsável). Não invente fatos que não estão "
            "no relato. Na dúvida entre duas cores, escolha a mais grave. Responda só com JSON: "
            '{"cor": "vermelho|laranja|amarelo|verde|azul", "sinais": ["..."], '
            '"justificativa": "1 a 3 frases citando o relato e os casos parecidos"}')
        usuario = (f"Definições das cores:\n{defs}\n\nCasos de referência parecidos:\n{exemplos}\n\n"
                   f"Sinais de alerta detectados por regra: {sin}\n\n"
                   f"Relato do paciente a classificar:\n{texto}\n\nJSON:")
        try:
            resp = llm_local.chat(sistema, usuario, max_tokens=400)
            m = re.search(r"\{.*\}", resp, re.S)
            d = json.loads(m.group(0)) if m else {}
            c = cor_de(d.get("cor", ""))
            if not c:
                return None
            return {"cor": c, "justificativa": str(d.get("justificativa", "")).strip(),
                    "sinais": d.get("sinais", [])}
        except Exception:
            return None


# ------------------------------------------------ confirmação do clínico
def registrar_confirmacao(texto: str, sug: Sugestao, cor_final: str, comentario: str = "",
                          idade=None, faixa: str = "", sexo: str = "",
                          itens: dict | None = None, detalhes: str = "",
                          papel: str = "estagiario", texto_pdf: str | None = None) -> str:
    """Grava o atendimento na base local (base_casos.py) e devolve o código do caso.

    A cor só vira gabarito de treino se `papel` for "professor" e, mesmo
    assim, o caso só entra no modelo no próximo retreino, depois da carência.
    Vindo do PDF da anamnese, `itens` e `detalhes` são os da ficha e `texto`
    é só a queixa; vindo da voz/digitação, os itens são extraídos do texto.
    """
    import base_casos
    return base_casos.registrar_atendimento(
        queixa=texto, itens=itens, idade=idade, sexo=sexo, detalhes=detalhes,
        cor_sugerida=sug.cor if sug else None, cor=cor_final, papel=papel,
        comentario=comentario, texto_pdf=texto_pdf)
