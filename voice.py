"""
Captura de voz para a anamnese.

Transcreve áudio (fala do paciente) com Whisper e organiza o texto bruto
nos campos estruturados da anamnese por heurística de palavras-chave.

Design de fallback (importante para a PoC):
  • Se 'openai-whisper' não estiver instalado, transcrever() levanta
    WhisperIndisponivel — o app captura e segue só com digitação.
  • A estruturação é puramente local (sem rede) e conservadora: o que não
    casar com nenhuma seção cai em "outros". Nada é inventado.

Instalação do Whisper (opcional):
    pip install openai-whisper
    # requer ffmpeg no sistema (apt-get install ffmpeg / brew install ffmpeg)
"""

from __future__ import annotations
import os
import re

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


def whisper_disponivel() -> bool:
    try:
        import whisper  # noqa: F401
        return True
    except Exception:
        return False


def _carregar_modelo():
    global _MODELO
    if _MODELO is not None:
        return _MODELO

    try:
        import whisper
    except Exception as e:
        raise WhisperIndisponivel(
            "Whisper não está instalado. Rode: pip install openai-whisper "
            "(e instale o ffmpeg no sistema)."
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
