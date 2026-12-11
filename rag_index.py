"""
Índice RAG local da CamIA: PDFs internos + CSVs de casos anonimizados.

Por que sem banco vetorial externo? Para centenas de PDFs (dezenas de
milhares de trechos) uma matriz numpy em disco + BM25 em memória busca em
milissegundos num MacBook, sem servidor, sem dependência extra e com o
índice inteiro auditável (chunks.jsonl legível). Para o SUS, a mesma
interface (Indice.buscar) pode ser reimplementada sobre pgvector/Qdrant.

Busca HÍBRIDA: semântica (embeddings) + lexical (BM25), fundidas por RRF.
A lexical é essencial em saúde: nomes de fármacos, siglas (ASA, PA, ATM) e
números (doses) que o embedding "borra".

Rastreabilidade: cada trecho carrega doc, página (PDF) ou ID do caso (CSV),
hash do arquivo e, se houver, metadados do manifesto fontes.csv.
"""

from __future__ import annotations
import csv
import hashlib
import json
import math
import re
import datetime as dt
from collections import Counter
from dataclasses import dataclass, asdict, field
from pathlib import Path

import numpy as np

import config
from embeddings import obter_embedder, tokens

STOP = set("""
a o e de da do das dos em no na nos nas um uma uns umas para por com sem que se
ao aos as os ou mais menos como quando onde qual quais ser estar ter foi sao eh
nao sim pelo pela pelos pelas este esta isso esse essa sua seu suas seus muito
""".split())


@dataclass
class Trecho:
    id: str
    texto: str
    doc: str                  # nome do arquivo
    tipo_fonte: str           # pdf | caso | curado
    pagina: int | None = None # PDF: página (1-based)
    caso_id: str | None = None
    sha: str = ""             # hash do arquivo de origem
    meta: dict = field(default_factory=dict)  # título, tipo, ano, validado_por...

    def citacao(self) -> str:
        titulo = self.meta.get("titulo") or self.doc
        if self.tipo_fonte == "pdf":
            return f"{titulo}, p. {self.pagina}"
        if self.tipo_fonte == "curado":
            return f"{titulo}, item {self.caso_id}"
        return f"{titulo}, caso {self.caso_id}"


# --------------------------------------------------------------------------
# Leitura das fontes
# --------------------------------------------------------------------------
def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:16]


def _limpar(t: str) -> str:
    t = t.replace("­", "")
    t = re.sub(r"-\n(\w)", r"\1", t)          # hifenização de fim de linha
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def _fatiar(texto: str, n: int, sobra: int) -> list[str]:
    """Fatia por parágrafos/frases respeitando ~n caracteres, com sobreposição."""
    if len(texto) <= n:
        return [texto] if texto.strip() else []
    partes, atual = [], ""
    for frase in re.split(r"(?<=[.!?;:])\s+|\n\n", texto):
        if len(atual) + len(frase) + 1 > n and atual:
            partes.append(atual.strip())
            atual = atual[-sobra:] + " " + frase
        else:
            atual = (atual + " " + frase) if atual else frase
    if atual.strip():
        partes.append(atual.strip())
    return partes


def carregar_manifesto(pasta: Path) -> dict[str, dict]:
    """fontes.csv opcional: arquivo,titulo,tipo,ano,validado_por,ativo"""
    m = pasta / "fontes.csv"
    if not m.exists():
        return {}
    with open(m, encoding="utf-8-sig") as f:
        return {r["arquivo"].strip(): {k: (v or "").strip() for k, v in r.items()}
                for r in csv.DictReader(f) if r.get("arquivo")}


def ler_pdf(path: Path, meta: dict) -> tuple[list[Trecho], list[str]]:
    from pypdf import PdfReader
    avisos, trechos = [], []
    sha = _sha(path)
    try:
        leitor = PdfReader(str(path))
    except Exception as e:
        return [], [f"{path.name}: não abriu ({e})"]
    paginas_vazias = 0
    for p, pagina in enumerate(leitor.pages, start=1):
        try:
            txt = _limpar(pagina.extract_text() or "")
        except Exception:
            txt = ""
        if len(txt) < 30:
            paginas_vazias += 1
            continue
        for j, pedaco in enumerate(_fatiar(txt, config.CHUNK_CHARS, config.CHUNK_OVERLAP)):
            trechos.append(Trecho(id=f"{sha}:p{p}:{j}", texto=pedaco, doc=path.name,
                                  tipo_fonte="pdf", pagina=p, sha=sha, meta=meta))
    if paginas_vazias and not trechos:
        avisos.append(f"{path.name}: sem texto extraível (PDF escaneado? precisa de OCR)")
    elif paginas_vazias:
        avisos.append(f"{path.name}: {paginas_vazias} página(s) sem texto (imagem?)")
    return trechos, avisos


def _col_id(cabecalho: list[str]) -> str | None:
    for c in cabecalho:
        if re.fullmatch(r"(id|id_caso|caso|caso_id|codigo|cod|registro|protocolo)", c.strip().lower()):
            return c
    return None


def ler_csv(path: Path, meta: dict) -> tuple[list[Trecho], list[str]]:
    sha = _sha(path)
    avisos, trechos = [], []
    with open(path, encoding="utf-8-sig", newline="") as f:
        amostra = f.read(4096)
        f.seek(0)
        try:
            dialeto = csv.Sniffer().sniff(amostra, delimiters=",;\t|")
        except csv.Error:
            dialeto = csv.excel
        leitor = csv.DictReader(f, dialect=dialeto)
        cab = leitor.fieldnames or []
        proibidas = [c for c in cab if c.strip().lower() in config.COLUNAS_PROIBIDAS]
        if proibidas:
            avisos.append(f"{path.name}: colunas ignoradas por privacidade: {', '.join(proibidas)}")
        cid = _col_id(cab)
        for i, linha in enumerate(leitor, start=1):
            caso = (linha.get(cid) or "").strip() if cid else str(i)
            campos = [f"{k}: {v.strip()}" for k, v in linha.items()
                      if k and k not in proibidas and k != cid and v and v.strip()]
            if not campos:
                continue
            texto = f"Caso {caso} ({path.stem}). " + "; ".join(campos)
            trechos.append(Trecho(id=f"{sha}:c{caso}", texto=texto, doc=path.name,
                                  tipo_fonte="caso", caso_id=caso, sha=sha, meta=meta))
    return trechos, avisos


def ler_json_curado(path: Path) -> tuple[list[Trecho], list[str]]:
    """conhecimento/*.json: {titulo, fonte, tipo, validado_por, itens:[{id, rotulo?, definicao|texto}]}"""
    sha = _sha(path)
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        return [], [f"{path.name}: JSON inválido ({e})"]
    meta = {"titulo": d.get("titulo", path.stem), "tipo": d.get("tipo", "curado"),
            "fonte": d.get("fonte", ""), "validado_por": d.get("validado_por", "")}
    trechos = []
    for it in d.get("itens", []):
        corpo = it.get("definicao") or it.get("texto") or ""
        extra = f" (cor {it['cor']})" if it.get("cor") else ""
        texto = f"{meta['titulo']} — {it.get('rotulo', it['id'])}{extra}. {corpo}"
        if it.get("tempo_texto"):
            texto += f" Tempo máximo para atendimento: {it['tempo_texto'].lower()}"
            if it.get("definicao_protocolo"):
                texto += f" (Protocolo de Classificação de Risco, SMS Aparecida de Goiânia, 2025: \"{it['definicao_protocolo']}\")"
            texto += "."
        trechos.append(Trecho(id=f"{sha}:k{it['id']}", texto=texto, doc=path.name,
                              tipo_fonte="curado", caso_id=it.get("rotulo", it["id"]),
                              sha=sha, meta=meta))
    return trechos, []


# --------------------------------------------------------------------------
# BM25 simples (sem dependência)
# --------------------------------------------------------------------------
class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tf = [Counter(d) for d in docs]
        self.len = np.array([len(d) for d in docs], dtype=np.float32)
        self.avg = float(self.len.mean()) if len(docs) else 1.0
        df = Counter(t for d in self.tf for t in d)
        n = len(docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        self.inv: dict[str, list[int]] = {}
        for i, d in enumerate(self.tf):
            for t in d:
                self.inv.setdefault(t, []).append(i)

    def scores(self, consulta: list[str]) -> np.ndarray:
        s = np.zeros(len(self.tf), dtype=np.float32)
        for t in set(consulta):
            if t not in self.idf:
                continue
            idf = self.idf[t]
            for i in self.inv[t]:
                f = self.tf[i][t]
                s[i] += idf * f * (self.k1 + 1) / (
                    f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
        return s


def _tok_bm25(texto: str) -> list[str]:
    return [t for t in tokens(texto) if t not in STOP]


# --------------------------------------------------------------------------
# Índice
# --------------------------------------------------------------------------
class Indice:
    def __init__(self, pasta: Path | None = None):
        self.pasta = Path(pasta or config.INDEX_DIR)
        self.trechos: list[Trecho] = []
        self.vetores = np.zeros((0, 1), dtype=np.float32)
        self.meta: dict = {}
        self._bm25: BM25 | None = None
        self._embedder = None

    # ---------- persistência ----------
    def existe(self) -> bool:
        return (self.pasta / "chunks.jsonl").exists()

    def carregar(self) -> "Indice":
        self.meta = json.loads((self.pasta / "meta.json").read_text(encoding="utf-8"))
        with open(self.pasta / "chunks.jsonl", encoding="utf-8") as f:
            self.trechos = [Trecho(**json.loads(l)) for l in f if l.strip()]
        self.vetores = np.load(self.pasta / "vetores.npy")
        self._bm25 = BM25([_tok_bm25(t.texto) for t in self.trechos])
        return self

    def salvar(self):
        self.pasta.mkdir(parents=True, exist_ok=True)
        with open(self.pasta / "chunks.jsonl", "w", encoding="utf-8") as f:
            for t in self.trechos:
                f.write(json.dumps(asdict(t), ensure_ascii=False) + "\n")
        np.save(self.pasta / "vetores.npy", self.vetores)
        (self.pasta / "meta.json").write_text(
            json.dumps(self.meta, ensure_ascii=False, indent=2), encoding="utf-8")

    @property
    def embedder(self):
        if self._embedder is None:
            self._embedder = obter_embedder()
        return self._embedder

    # ---------- construção (incremental por hash de arquivo) ----------
    def construir(self, docs_dir: Path | None = None, casos_dir: Path | None = None,
                  progresso=print) -> dict:
        docs_dir = Path(docs_dir or config.DOCS_DIR)
        casos_dir = Path(casos_dir or config.CASOS_DIR)
        antigo: dict[str, tuple[list[Trecho], np.ndarray]] = {}
        if self.existe():
            try:
                self.carregar()
                if self.meta.get("embedder") == self.embedder.nome:
                    por_sha: dict[str, list[int]] = {}
                    for i, t in enumerate(self.trechos):
                        por_sha.setdefault(t.sha, []).append(i)
                    for sha, idx in por_sha.items():
                        antigo[sha] = ([self.trechos[i] for i in idx], self.vetores[idx])
            except Exception:
                antigo = {}

        avisos, novos_tr, novos_vec = [], [], []
        arquivos = []
        man_docs = carregar_manifesto(docs_dir)
        man_casos = carregar_manifesto(casos_dir)
        if docs_dir.exists():
            arquivos += [(p, "pdf", man_docs.get(p.name, {})) for p in sorted(docs_dir.rglob("*.pdf"))]
        if config.CONHECIMENTO_DIR.exists():
            arquivos += [(p, "json", {}) for p in sorted(config.CONHECIMENTO_DIR.glob("*.json"))]
        if casos_dir.exists():
            arquivos += [(p, "csv", man_casos.get(p.name, {})) for p in sorted(casos_dir.rglob("*.csv"))
                         if p.name != "fontes.csv"]

        reaproveitados = 0
        for n, (p, tipo, meta) in enumerate(arquivos, start=1):
            if tipo != "json" and meta.get("ativo", "1").lower() in ("0", "nao", "não", "false"):
                avisos.append(f"{p.name}: marcado como inativo no fontes.csv")
                continue
            sha = _sha(p)
            if sha in antigo:
                tr, vec = antigo[sha]
                if tipo != "json":
                    for t in tr:
                        t.meta = meta
                novos_tr += tr
                novos_vec.append(vec)
                reaproveitados += 1
                continue
            progresso(f"[{n}/{len(arquivos)}] lendo {p.name}")
            if tipo == "json":
                tr, av = ler_json_curado(p)
            else:
                tr, av = (ler_pdf if tipo == "pdf" else ler_csv)(p, meta)
            avisos += av
            if tr:
                vec = self.embedder.embed([t.texto for t in tr])
                novos_tr += tr
                novos_vec.append(vec)

        self.trechos = novos_tr
        self.vetores = (np.vstack(novos_vec) if novos_vec
                        else np.zeros((0, 1), dtype=np.float32))
        self.meta = {
            "embedder": self.embedder.nome,
            "construido_em": dt.datetime.now().isoformat(timespec="seconds"),
            "n_trechos": len(self.trechos),
            "n_arquivos": len({t.doc for t in self.trechos}),
            "avisos": avisos,
        }
        self.salvar()
        self._bm25 = BM25([_tok_bm25(t.texto) for t in self.trechos])
        return {**self.meta, "reaproveitados": reaproveitados}

    # ---------- busca ----------
    def fontes(self) -> list[dict]:
        vistos: dict[str, dict] = {}
        for t in self.trechos:
            d = vistos.setdefault(t.doc, {"doc": t.doc, "tipo": t.tipo_fonte,
                                          "titulo": t.meta.get("titulo") or t.doc,
                                          "validado_por": t.meta.get("validado_por", ""),
                                          "trechos": 0})
            d["trechos"] += 1
        return list(vistos.values())

    def buscar(self, consulta: str, k: int | None = None,
               min_sim: float | None = None, tipos: set[str] | None = None) -> list[dict]:
        """Retorna até k trechos RELEVANTES (vazio se nada passar do limiar)."""
        k = k or config.TOP_K
        min_sim = config.MIN_SIM if min_sim is None else min_sim
        if not self.trechos:
            return []
        q = self.embedder.embed([consulta])[0]
        sim = self.vetores @ q
        bm = self._bm25.scores(_tok_bm25(consulta)) if self._bm25 else np.zeros_like(sim)
        mascara = np.ones(len(self.trechos), dtype=bool)
        if tipos:
            mascara = np.array([t.tipo_fonte in tipos for t in self.trechos])
        n = 40
        ord_d = [i for i in np.argsort(-sim) if mascara[i]][:n]
        ord_l = [i for i in np.argsort(-bm) if mascara[i] and bm[i] > 0][:n]
        rrf: dict[int, float] = {}
        for rank, i in enumerate(ord_d):
            rrf[i] = rrf.get(i, 0) + 1 / (60 + rank)
        for rank, i in enumerate(ord_l):
            rrf[i] = rrf.get(i, 0) + 1 / (60 + rank)
        candidatos = sorted(rrf, key=lambda i: -rrf[i])
        saida = []
        for i in candidatos:
            # PORTÃO DE EVIDÊNCIA: abaixo do limiar semântico, não é evidência.
            if sim[i] < min_sim:
                continue
            t = self.trechos[i]
            saida.append({**asdict(t), "citacao": t.citacao(),
                          "sim": float(sim[i]), "bm25": float(bm[i]), "rrf": rrf[i]})
            if len(saida) >= k:
                break
        return saida


_INDICE: Indice | None = None


def indice_global(recarregar: bool = False) -> Indice | None:
    global _INDICE
    if _INDICE is None or recarregar:
        ind = Indice()
        _INDICE = ind.carregar() if ind.existe() else None
    return _INDICE
