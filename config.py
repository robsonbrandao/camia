"""
Configuração central da CamIA (tudo por variável de ambiente, com padrões
pensados para o MacBook M3 de 64 GB da equipe rodando Ollama).

Principais variáveis:
  CAMIA_LLM_BACKEND   ollama (padrão) | openai   (openai = qualquer servidor
                      compatível: mlx_lm.server, llama.cpp, LM Studio, vLLM)
  CAMIA_LLM_URL       http://localhost:11434   (Ollama)  ou  http://localhost:8080/v1
  CAMIA_LLM_MODEL     qwen3.5:27b  (Mac de 64 GB; 16 GB: qwen3.5:9b; 8 GB: qwen3.5:4b)
  CAMIA_EMBED_BACKEND ollama (padrão) | hash (só para testes, sem semântica)
  CAMIA_EMBED_MODEL   bge-m3
  CAMIA_MIN_SIM       similaridade mínima (cosseno) para aceitar um trecho como evidência
  CAMIA_TOP_K         nº de trechos enviados ao modelo (padrão 6)
  CAMIA_DOCS_DIR      pasta com os PDFs internos          (padrão ./documentos)
  CAMIA_CASOS_DIR     pasta com os CSVs de casos          (padrão ./casos)
  CAMIA_INDEX_DIR     onde o índice é salvo               (padrão ./indice)
  CAMIA_INCLUIR_JSON  1 = também mostra as colas curadas do JSON antigo (padrão 0)

Versão online de avaliação (Streamlit Community Cloud + API de modelo open source):
  CAMIA_MODO          local (padrão) | nuvem   (nuvem = aviso de uso educacional,
                      sem envio de PDF de ficha real, textos "online" na tela)
  CAMIA_SENHA_ACESSO  se preenchida, pede esta senha antes de abrir o app
  CAMIA_LLM_API_KEY   chave do servidor compatível com OpenAI (ex.: Groq)
  CAMIA_LLM_REASONING_EFFORT  opcional; "none" desliga o modo "pensando" do Qwen na Groq
  CAMIA_VOZ_BACKEND   local (Whisper no Mac, padrão) | api (/audio/transcriptions)
  CAMIA_VOZ_MODELO    whisper-large-v3-turbo (quando CAMIA_VOZ_BACKEND=api)
  CAMIA_EMBED_BACKEND nenhum = não usa embeddings (só TF-IDF nos casos parecidos)
"""

from __future__ import annotations
import os
from pathlib import Path

BASE_DIR = Path(__file__).parent


def _env(nome: str, padrao: str) -> str:
    v = os.environ.get(nome)
    return v if v not in (None, "") else padrao


LLM_BACKEND = _env("CAMIA_LLM_BACKEND", "ollama")
LLM_URL = _env("CAMIA_LLM_URL", "http://localhost:11434").rstrip("/")
LLM_MODEL = _env("CAMIA_LLM_MODEL", "qwen3.5:27b")
LLM_TIMEOUT = float(_env("CAMIA_LLM_TIMEOUT", "180"))
LLM_NUM_CTX = int(_env("CAMIA_LLM_NUM_CTX", "16384"))
LLM_API_KEY = _env("CAMIA_LLM_API_KEY", "")
LLM_REASONING_EFFORT = _env("CAMIA_LLM_REASONING_EFFORT", "")

MODO = _env("CAMIA_MODO", "local").strip().lower()
NUVEM = MODO == "nuvem"
SENHA_ACESSO = _env("CAMIA_SENHA_ACESSO", "")

VOZ_BACKEND = _env("CAMIA_VOZ_BACKEND", "local").strip().lower()
VOZ_URL = _env("CAMIA_VOZ_URL", LLM_URL if LLM_BACKEND == "openai" else "").rstrip("/")
VOZ_API_KEY = _env("CAMIA_VOZ_API_KEY", LLM_API_KEY)
VOZ_MODELO = _env("CAMIA_VOZ_MODELO", "whisper-large-v3-turbo")

EMBED_BACKEND = _env("CAMIA_EMBED_BACKEND", "ollama")
EMBED_URL = _env("CAMIA_EMBED_URL", LLM_URL if LLM_BACKEND == "ollama" else "http://localhost:11434").rstrip("/")
EMBED_MODEL = _env("CAMIA_EMBED_MODEL", "bge-m3")

TOP_K = int(_env("CAMIA_TOP_K", "6"))
# Limiar padrão depende do embedder (o "hash" de teste tem outra escala).
MIN_SIM = float(_env("CAMIA_MIN_SIM", "0.45" if EMBED_BACKEND != "hash" else "0.05"))
# "nenhum": versão online sem servidor de embeddings (casos parecidos só por TF-IDF)
SEM_EMBEDDINGS = EMBED_BACKEND in ("nenhum", "none")

DOCS_DIR = Path(_env("CAMIA_DOCS_DIR", str(BASE_DIR / "documentos")))
CASOS_DIR = Path(_env("CAMIA_CASOS_DIR", str(BASE_DIR / "casos")))
INDEX_DIR = Path(_env("CAMIA_INDEX_DIR", str(BASE_DIR / "indice")))
# Conhecimento CURADO e versionado no Git (ex.: classificação de urgência por cores)
CONHECIMENTO_DIR = Path(_env("CAMIA_CONHECIMENTO_DIR", str(BASE_DIR / "conhecimento")))

INCLUIR_JSON = _env("CAMIA_INCLUIR_JSON", "0") == "1"

# Tamanho dos trechos (em caracteres). ~1200 chars ≈ 300 tokens em PT.
CHUNK_CHARS = int(_env("CAMIA_CHUNK_CHARS", "1200"))
CHUNK_OVERLAP = int(_env("CAMIA_CHUNK_OVERLAP", "200"))

# Colunas que NUNCA entram no índice, mesmo que apareçam num CSV
# (defesa extra além da anonimização já feita na origem — LGPD).
COLUNAS_PROIBIDAS = {
    "nome", "nome_paciente", "paciente_nome", "cpf", "rg", "cns", "cartao_sus",
    "telefone", "celular", "email", "e_mail", "endereco", "logradouro", "cep",
    "data_nascimento", "nascimento", "mae", "nome_mae", "pai", "nome_pai",
}
