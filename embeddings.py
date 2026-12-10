"""
Embeddings locais.

  • ollama (padrão): modelo de embedding rodando no Ollama (ex.: bge-m3,
    embeddinggemma, qwen3-embedding:0.6b). Tudo local.
  • hash: embedder determinístico SEM semântica, só para testar o pipeline
    em máquinas sem Ollama (CI, Colab sem GPU). Não use em produção.
"""

from __future__ import annotations
import hashlib
import json
import re
import unicodedata
import urllib.request

import numpy as np

import config


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


_TOKEN = re.compile(r"[a-z0-9]+")


def tokens(texto: str) -> list[str]:
    return [t for t in _TOKEN.findall(normalizar(texto)) if len(t) > 1]


class Embedder:
    nome: str = ""

    def embed(self, textos: list[str]) -> np.ndarray:
        raise NotImplementedError


class OllamaEmbedder(Embedder):
    def __init__(self, modelo: str, url: str):
        self.modelo, self.url = modelo, url
        self.nome = f"ollama:{modelo}"

    def embed(self, textos: list[str], lote: int = 32) -> np.ndarray:
        saida = []
        for i in range(0, len(textos), lote):
            payload = {"model": self.modelo, "input": textos[i:i + lote]}
            req = urllib.request.Request(
                f"{self.url}/api/embed", data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=300) as r:
                saida.extend(json.loads(r.read())["embeddings"])
        v = np.asarray(saida, dtype=np.float32)
        return _norm(v)


class HashEmbedder(Embedder):
    """Bag-of-words com hashing (1024 dims). Só para testes."""
    nome = "hash:1024"

    def embed(self, textos: list[str]) -> np.ndarray:
        v = np.zeros((len(textos), 1024), dtype=np.float32)
        for i, t in enumerate(textos):
            for tok in tokens(t):
                h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
                v[i, h % 1024] += 1.0
        return _norm(v)


def _norm(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return v / n


def obter_embedder() -> Embedder:
    if config.EMBED_BACKEND == "hash":
        return HashEmbedder()
    return OllamaEmbedder(config.EMBED_MODEL, config.EMBED_URL)
