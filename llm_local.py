"""
Cliente do LLM LOCAL (open source). Nenhum dado sai da máquina.

Dois backends, escolhidos por CAMIA_LLM_BACKEND:
  • ollama  → API nativa do Ollama (/api/chat). Desliga o modo "thinking"
              dos modelos que o têm (Qwen3.x), para respostas diretas.
  • openai  → qualquer servidor compatível com /v1/chat/completions
              (mlx_lm.server no Mac, llama.cpp server, LM Studio, vLLM no SUS).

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


def _post(url: str, payload: dict, timeout: float) -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise LLMIndisponivel(f"Não consegui falar com o LLM em {url}: {e}") from e


def _get(url: str, timeout: float = 3) -> dict:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def disponivel() -> bool:
    """True se o servidor responde E o modelo configurado está presente."""
    try:
        if config.LLM_BACKEND == "ollama":
            tags = _get(f"{config.LLM_URL}/api/tags")
            nomes = {m.get("name", "") for m in tags.get("models", [])}
            alvo = config.LLM_MODEL
            return alvo in nomes or f"{alvo}:latest" in nomes
        _get(f"{config.LLM_URL}/models")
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
        r = _post(f"{config.LLM_URL}/chat/completions", payload, config.LLM_TIMEOUT)
        texto = r["choices"][0]["message"]["content"]
    return _THINK.sub("", texto or "").strip()
