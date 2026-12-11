"""
Cliente do LLM LOCAL (open source). Nenhum dado sai da máquina.

Dois backends, escolhidos por CAMIA_LLM_BACKEND:
  • ollama  → API nativa do Ollama (/api/chat). Desliga o modo "thinking"
              dos modelos que o têm (Qwen3.x), para respostas diretas.
  • openai  → qualquer servidor compatível com /v1/chat/completions
              (mlx_lm.server no Mac, llama.cpp server, LM Studio, vLLM no SUS).

Na versão online de avaliação (CAMIA_MODO=nuvem) o backend "openai" aponta
para uma API que serve modelos open source (ex.: Groq, com Qwen), usando a
chave CAMIA_LLM_API_KEY. Aí o texto digitado SAI da máquina: por isso a
versão online é só com casos fictícios.

Só usa a biblioteca padrão (urllib) — nada de SDK de nuvem.
"""

from __future__ import annotations
import json
import re
import urllib.request
import urllib.error

import config


class LLMIndisponivel(RuntimeError):
    pass


class RequisicaoRecusada(LLMIndisponivel):
    """O servidor respondeu com erro HTTP 400/422 (parâmetro não aceito)."""


def _cabecalhos() -> dict:
    h = {"Content-Type": "application/json", "User-Agent": "camia"}
    if config.LLM_API_KEY:
        h["Authorization"] = f"Bearer {config.LLM_API_KEY}"
    return h


def _post(url: str, payload: dict, timeout: float) -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers=_cabecalhos(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        corpo = ""
        try:
            corpo = e.read().decode("utf-8", "replace")[:300]
        except Exception:
            pass
        cls = RequisicaoRecusada if e.code in (400, 422) else LLMIndisponivel
        raise cls(f"O LLM em {url} respondeu erro {e.code}: {corpo}") from e
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise LLMIndisponivel(f"Não consegui falar com o LLM em {url}: {e}") from e


def _get(url: str, timeout: float = 5) -> dict:
    req = urllib.request.Request(url, headers=_cabecalhos())
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def disponivel() -> bool:
    """True se o servidor responde E o modelo configurado está presente."""
    try:
        if config.LLM_BACKEND == "ollama":
            tags = _get(f"{config.LLM_URL}/api/tags")
            nomes = {m.get("name", "") for m in tags.get("models", [])}
            alvo = config.LLM_MODEL
            return alvo in nomes or f"{alvo}:latest" in nomes
        modelos = _get(f"{config.LLM_URL}/models").get("data")
        if isinstance(modelos, list) and modelos:
            return config.LLM_MODEL in {m.get("id", "") for m in modelos}
        return True
    except Exception:
        return False


def descricao() -> str:
    return f"{config.LLM_MODEL} via {config.LLM_BACKEND} ({config.LLM_URL})"


_THINK = re.compile(r"<think>.*?</think>", re.S)


def chat(sistema: str, usuario: str, max_tokens: int = 900,
         temperatura: float = 0.0) -> str:
    """Uma chamada de chat. Temperatura 0 = respostas estáveis e auditáveis."""
    if config.LLM_BACKEND == "ollama":
        payload = {
            "model": config.LLM_MODEL,
            "messages": [{"role": "system", "content": sistema},
                         {"role": "user", "content": usuario}],
            "stream": False,
            "think": False,
            "options": {"temperature": temperatura, "num_predict": max_tokens,
                        "num_ctx": config.LLM_NUM_CTX, "seed": 42},
        }
        try:
            r = _post(f"{config.LLM_URL}/api/chat", payload, config.LLM_TIMEOUT)
        except LLMIndisponivel:
            raise
        except Exception:
            # Versões antigas do Ollama não aceitam "think": tenta sem.
            payload.pop("think", None)
            r = _post(f"{config.LLM_URL}/api/chat", payload, config.LLM_TIMEOUT)
        texto = r.get("message", {}).get("content", "")
    else:
        payload = {
            "model": config.LLM_MODEL,
            "messages": [{"role": "system", "content": sistema},
                         {"role": "user", "content": usuario}],
            "temperature": temperatura, "max_tokens": max_tokens, "seed": 42,
        }
        if config.LLM_REASONING_EFFORT:
            payload["reasoning_effort"] = config.LLM_REASONING_EFFORT
        try:
            r = _post(f"{config.LLM_URL}/chat/completions", payload, config.LLM_TIMEOUT)
        except RequisicaoRecusada:
            # Modelo que não aceita reasoning_effort ou seed: tenta sem eles.
            payload.pop("reasoning_effort", None)
            payload.pop("seed", None)
            r = _post(f"{config.LLM_URL}/chat/completions", payload, config.LLM_TIMEOUT)
        texto = r["choices"][0]["message"]["content"]
    return _THINK.sub("", texto or "").strip()
