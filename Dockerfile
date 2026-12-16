# CamIA em Docker (servidor Linux). Guia completo: SERVIDOR.md
#   docker compose build   (feito pelo "docker compose up -d --build")
#
# A imagem leva SÓ o código. Dados (casos, banco, anamneses, persona real)
# ficam na pasta dados/ do servidor, montada em /dados (fora da imagem e do git).
FROM python:3.12-slim

# 1 = instala a voz (Whisper + ffmpeg, ~1 GB a mais). 0 = sem voz (imagem menor).
ARG COM_VOZ=1
# Modelo de voz baixado já na imagem: tiny | base | small | medium
ARG WHISPER_MODELO=small
# PyTorch só de CPU (a GPU fica toda para o Ollama; o Whisper em CPU dá conta).
ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN if [ "$COM_VOZ" = "1" ]; then \
        apt-get update && apt-get install -y --no-install-recommends ffmpeg \
        && rm -rf /var/lib/apt/lists/* ; \
    fi

WORKDIR /app
COPY requirements.txt .
RUN if [ "$COM_VOZ" = "1" ]; then \
        pip install torch --index-url "$TORCH_INDEX" && pip install -r requirements.txt ; \
    else \
        grep -v -i whisper requirements.txt > /tmp/req.txt && pip install -r /tmp/req.txt ; \
    fi

ENV CAMIA_WHISPER_DIR=/opt/whisper \
    CAMIA_WHISPER_MODEL=${WHISPER_MODELO}
RUN if [ "$COM_VOZ" = "1" ]; then \
        python -c "import whisper; whisper.load_model('${WHISPER_MODELO}', download_root='/opt/whisper', device='cpu')" ; \
    fi

COPY . .

# Ícone da aba = logo da CamIA (assets/marca). O app já troca o ícone ao abrir;
# isto troca também o ícone padrão do Streamlit, que aparece no primeiro segundo.
RUN cp assets/marca/camia_icone_64.png \
    "$(python -c 'import os, streamlit; print(os.path.join(os.path.dirname(streamlit.__file__), "static", "favicon.png"))')" \
    || echo "aviso: não troquei o favicon padrão do Streamlit"

# Tudo o que a CamIA grava vai para /dados (volume). Ver docker-compose.yml.
ENV CAMIA_TRIAGEM_DIR=/dados/dados_triagem \
    CAMIA_PASTAS_ARQUIVO=/dados/camia_pastas.json \
    CAMIA_DOCS_DIR=/dados/documentos \
    CAMIA_CASOS_DIR=/dados/casos \
    CAMIA_INDEX_DIR=/dados/indice \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_SERVER_PORT=8501 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

RUN useradd --create-home --uid 1000 camia \
 && mkdir -p /dados && chown -R camia:camia /dados /app
USER camia

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8501/_stcore/health', timeout=4)" || exit 1

COPY --chown=camia:camia servidor/entrada.sh /usr/local/bin/camia-entrada
ENTRYPOINT ["sh", "/usr/local/bin/camia-entrada"]
CMD ["streamlit", "run", "app.py"]
