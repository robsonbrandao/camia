"""
Captura de voz para a anamnese.

Transcreve áudio (fala do paciente) com Whisper e organiza o texto bruto
nos campos estruturados da anamnese por heurística de palavras-chave.

Design de fallback (importante para a PoC):
  • Se 'openai-whisper' não estiver instalado, transcrever() levanta
    WhisperIndisponivel — o app captura e segue só com digitação.
  • A estruturação é puramente local (sem rede) e conservadora: o que não
    casar com nenhuma seção cai em "outros". Nada é inventado.

Instalação da voz no Mac (uma vez, dentro da pasta camia):
    bash instalar_voz.sh
O que ele faz: instala o ffmpeg pelo Homebrew (brew install ffmpeg), instala
o openai-whisper no .venv (está no requirements-mac.txt) e baixa o modelo.
diagnostico() diz o que falta; a Triagem e a Administração > Sistema mostram.
"""

from __future__ import annotations
import os
import re
import shutil
import json
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import config

# Modelo carregado uma vez (lazy)
_MODELO = None
# Nome do modelo (tiny|base|small|medium|large) — configurável por env
_MODELO_NOME = os.environ.get("CAMIA_WHISPER_MODEL", "base")
# Caminho para um arquivo .pt local (evita QUALQUER download). Ex.:
#   export CAMIA_WHISPER_PATH=/caminho/base.pt
_MODELO_PATH = os.environ.get("CAMIA_WHISPER_PATH", "")
# Diretório de cache dos modelos (padrao ~/.cache/whisper)
_DOWNLOAD_DIR = os.environ.get("CAMIA_WHISPER_DIR", "")


class WhisperIndisponivel(RuntimeError):
    pass


class ModeloIndisponivel(RuntimeError):
    """Whisper está instalado, mas o modelo não pôde ser carregado/baixado."""
    pass


class FfmpegIndisponivel(WhisperIndisponivel):
    """Whisper instalado, mas o programa ffmpeg (que lê o áudio) não foi achado."""
    pass


# Onde o Homebrew instala no Mac (Apple Silicon e Intel). Se o Streamlit foi
# aberto sem esses caminhos no PATH, o ffmpeg instalado não seria achado.
_PASTAS_BREW = ["/opt/homebrew/bin", "/usr/local/bin"]


def achar_ffmpeg() -> str | None:
    """Caminho do ffmpeg. Se estiver numa pasta do Homebrew fora do PATH,
    a pasta é acrescentada ao PATH (o Whisper chama 'ffmpeg' pelo nome)."""
    achado = shutil.which("ffmpeg")
    if achado:
        return achado
    for pasta in _PASTAS_BREW:
        alvo = Path(pasta) / "ffmpeg"
        if alvo.exists():
            os.environ["PATH"] = pasta + os.pathsep + os.environ.get("PATH", "")
            return str(alvo)
    return None


def _pacote_whisper() -> tuple[bool, str]:
    try:
        import whisper  # noqa: F401
        return True, ""
    except Exception as e:      # não instalado, ou instalado com erro (ex.: torch)
        return False, f"{type(e).__name__}: {e}"


def _brew() -> str | None:
    return shutil.which("brew") or next((str(Path(p) / "brew") for p in _PASTAS_BREW
                                         if (Path(p) / "brew").exists()), None)


def _modelo_em_cache() -> bool:
    if _MODELO_PATH and os.path.exists(_MODELO_PATH):
        return True
    pasta = Path(_DOWNLOAD_DIR or Path.home() / ".cache" / "whisper")
    return (pasta / f"{_MODELO_NOME}.pt").exists()


def usa_api() -> bool:
    """True na versão online: a voz vai para uma API de transcrição (Whisper
    open source hospedado, ex.: Groq) em vez do Whisper instalado no Mac."""
    return config.VOZ_BACKEND == "api"


def _diagnostico_api() -> list[dict]:
    return [
        {"item": "Endereço da API de transcrição", "ok": bool(config.VOZ_URL), "obrigatorio": True,
         "detalhe": config.VOZ_URL or "vazio",
         "como_resolver": "Nos segredos do app, preencha CAMIA_LLM_URL (ou CAMIA_VOZ_URL)."},
        {"item": "Chave da API de transcrição", "ok": bool(config.VOZ_API_KEY), "obrigatorio": True,
         "detalhe": "preenchida" if config.VOZ_API_KEY else "vazia",
         "como_resolver": "Nos segredos do app, preencha CAMIA_LLM_API_KEY (ou CAMIA_VOZ_API_KEY)."},
    ]


def transcrever_api(caminho_audio: str, idioma: str = "pt") -> str:
    """POST multipart em {VOZ_URL}/audio/transcriptions (formato OpenAI/Groq)."""
    fronteira = uuid.uuid4().hex
    dados = Path(caminho_audio).read_bytes()
    partes = []
    for nome, valor in (("model", config.VOZ_MODELO), ("language", idioma),
                        ("response_format", "json"), ("temperature", "0")):
        partes.append(f'--{fronteira}\r\nContent-Disposition: form-data; name="{nome}"\r\n\r\n'
                      f'{valor}\r\n'.encode())
    partes.append(f'--{fronteira}\r\nContent-Disposition: form-data; name="file"; '
                  f'filename="{Path(caminho_audio).name}"\r\nContent-Type: audio/wav\r\n\r\n'.encode()
                  + dados + b"\r\n")
    partes.append(f"--{fronteira}--\r\n".encode())
    req = urllib.request.Request(
        f"{config.VOZ_URL}/audio/transcriptions", data=b"".join(partes), method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={fronteira}",
                 "Authorization": f"Bearer {config.VOZ_API_KEY}", "User-Agent": "camia"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return (json.loads(r.read().decode("utf-8")).get("text") or "").strip()
    except urllib.error.HTTPError as e:
        corpo = e.read().decode("utf-8", "replace")[:300]
        raise ModeloIndisponivel(f"A API de transcrição respondeu erro {e.code}: {corpo}") from e
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise ModeloIndisponivel(f"Não consegui falar com a API de transcrição: {e}") from e


def diagnostico() -> list[dict]:
    """O que a transcrição por voz precisa, item por item:
    [{"item", "ok", "obrigatorio", "detalhe", "como_resolver"}]."""
    if usa_api():
        return _diagnostico_api()
    ok_pac, erro_pac = _pacote_whisper()
    ffmpeg = achar_ffmpeg()
    brew = _brew()
    instrucao_ffmpeg = ("No Terminal: brew install ffmpeg" if brew else
                        "Instale o Homebrew (https://brew.sh: copie o comando da página no Terminal) e "
                        "depois rode no Terminal: brew install ffmpeg")
    return [
        {"item": "Programa ffmpeg (lê o áudio gravado)", "ok": bool(ffmpeg), "obrigatorio": True,
         "detalhe": ffmpeg or "não encontrado", "como_resolver": instrucao_ffmpeg},
        {"item": "Pacote openai-whisper (transcreve a fala)", "ok": ok_pac, "obrigatorio": True,
         "detalhe": "instalado" if ok_pac else erro_pac,
         "como_resolver": "No Terminal, dentro da pasta camia: source .venv/bin/activate e depois "
                          "pip install -r requirements-mac.txt"},
        {"item": f"Modelo de voz '{_MODELO_NOME}' baixado", "ok": _modelo_em_cache(), "obrigatorio": False,
         "detalhe": "já está no Mac" if _modelo_em_cache() else "será baixado na 1ª transcrição (cerca de 140 MB)",
         "como_resolver": "Opcional: bash instalar_voz.sh já baixa o modelo antes da apresentação."},
    ]


def faltando() -> list[dict]:
    """Itens obrigatórios que faltam (lista vazia = voz pronta)."""
    return [d for d in diagnostico() if d["obrigatorio"] and not d["ok"]]


def whisper_disponivel() -> bool:
    return not faltando()


def _carregar_modelo():
    global _MODELO
    if _MODELO is not None:
        return _MODELO

    try:
        import whisper
    except Exception as e:
        raise WhisperIndisponivel(
            "O pacote openai-whisper não está instalado. No Terminal, dentro da pasta camia: "
            "source .venv/bin/activate e depois pip install -r requirements-mac.txt"
        ) from e

    # 1) Caminho explícito para um .pt local -> nunca baixa nada.
    if _MODELO_PATH and os.path.exists(_MODELO_PATH):
        _MODELO = whisper.load_model(_MODELO_PATH)
        return _MODELO

    # 2) Carrega pelo nome (usa cache local; só baixa se ainda não existir).
    try:
        kwargs = {}
        if _DOWNLOAD_DIR:
            kwargs["download_root"] = _DOWNLOAD_DIR
        _MODELO = whisper.load_model(_MODELO_NOME, **kwargs)
        return _MODELO
    except Exception as e:
        msg = str(e).lower()
        if "certificate" in msg or "ssl" in msg or "urlopen" in msg:
            raise ModeloIndisponivel(
                "Falha ao baixar o modelo do Whisper por erro de certificado/SSL "
                "(comum em redes com proxy). O modelo NÃO foi baixado.\n\n"
                "Soluções:\n"
                "  1) Pré-baixe em outra rede:  python -c \"import whisper; "
                "whisper.load_model('" + _MODELO_NOME + "')\"\n"
                "  2) Corrija os certificados:  pip install --upgrade certifi  "
                "(no macOS rode também 'Install Certificates.command')\n"
                "  3) Use um modelo local:  export CAMIA_WHISPER_PATH=/caminho/" + _MODELO_NOME + ".pt\n"
                "  4) Aponte o certificado do proxy:  export SSL_CERT_FILE=/caminho/cert.pem"
            ) from e
        raise ModeloIndisponivel(
            f"Não foi possível carregar o modelo Whisper '{_MODELO_NOME}': {e}"
        ) from e


def transcrever(caminho_audio: str, idioma: str = "pt") -> str:
    """Transcreve o áudio e retorna o texto.

    Levanta WhisperIndisponivel se o pacote faltar, ou ModeloIndisponivel se o
    modelo não puder ser carregado (ex.: erro de SSL no download).
    """
    if usa_api():
        return transcrever_api(caminho_audio, idioma)
    if not achar_ffmpeg():
        raise FfmpegIndisponivel(
            "O programa ffmpeg não foi encontrado; sem ele o Whisper não consegue ler o áudio. "
            + next(d["como_resolver"] for d in diagnostico() if d["item"].startswith("Programa ffmpeg")))
    modelo = _carregar_modelo()
    resultado = modelo.transcribe(caminho_audio, language=idioma, fp16=False)
    return (resultado.get("text") or "").strip()


# --------------------------------------------------------------------------
# Estruturação heurística da fala em campos da anamnese
# --------------------------------------------------------------------------
# Cada campo tem gatilhos; a frase é atribuída ao primeiro campo cujo gatilho
# apareça. Conservador: sem casar -> "outros". Não inventa conteúdo.
_GATILHOS = {
    "queixa":       ["dor", "doi", "dói", "incomod", "queixa", "machuca", "sangr", "inch",
                     "quebr", "caiu", "trauma", "sensibilidade"],
    "alergias":     ["alergi", "alérgic", "alergic"],
    "medicacoes":   ["tomo", "tomando", "uso de", "remédio", "remedio", "medicament",
                     "medicaç", "comprimido", "losartana", "anticoagul"],
    "comorbidades": ["diabet", "hipertens", "pressão alta", "pressao alta", "gestante",
                     "grávida", "gravida", "fumo", "fumante", "bebo", "álcool", "alcool",
                     "cardíac", "cardiac", "asma"],
    "historico":    ["já tive", "ja tive", "histórico", "historico", "antes", "anterior",
                     "tratei", "extra", "canal", "cirurgia", "operei"],
    "sinais":       ["febre", "edema", "inchaço", "inchaco", "vermelh", "pus", "secreç",
                     "secrec", "noite", "ao mastigar", "ao morder", "frio", "quente"],
}

_SECOES = ["queixa", "historico", "sinais", "alergias", "medicacoes", "comorbidades", "outros"]


def estruturar_anamnese(texto: str) -> dict:
    """
    Divide o texto transcrito em frases e distribui pelos campos da anamnese.
    Retorna dict com as mesmas chaves usadas pelo app.
    """
    out = {k: "" for k in _SECOES}
    if not texto or not texto.strip():
        return out

    # Quebra em frases por pontuação ou conjunções simples
    frases = re.split(r"[.;\n]| e tamb[ée]m | mas ", texto)
    frases = [f.strip() for f in frases if f and f.strip()]

    for frase in frases:
        low = frase.lower()
        destino = "outros"
        for campo, gatilhos in _GATILHOS.items():
            if any(g in low for g in gatilhos):
                destino = campo
                break
        sep = " " if out[destino] else ""
        out[destino] = (out[destino] + sep + frase).strip()

    # Primeira frase costuma ser a queixa, se nada foi para lá
    if not out["queixa"] and frases:
        out["queixa"] = frases[0]

    return out
