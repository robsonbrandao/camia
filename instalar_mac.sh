#!/usr/bin/env bash
# Instalação da CamIA num MacBook (Apple Silicon). Rode: bash instalar_mac.sh
set -e
RAM_GB=$(( $(sysctl -n hw.memsize) / 1073741824 ))
if   [ "$RAM_GB" -ge 32 ]; then MODELO="qwen3.5:27b"
elif [ "$RAM_GB" -ge 16 ]; then MODELO="qwen3.5:9b"
else MODELO="qwen3.5:4b"; fi
echo "RAM: ${RAM_GB} GB -> modelo ${MODELO}"
command -v ollama >/dev/null || { echo "Instale o Ollama: brew install ollama  (ou https://ollama.com/download)"; exit 1; }
pgrep -x ollama >/dev/null || (ollama serve >/tmp/ollama.log 2>&1 &) ; sleep 2
ollama pull "$MODELO"
ollama pull bge-m3
# ffmpeg: necessário para a transcrição por voz (Whisper)
for p in /opt/homebrew/bin /usr/local/bin; do [ -x "$p/brew" ] && export PATH="$p:$PATH"; done
if ! command -v ffmpeg >/dev/null; then
  if command -v brew >/dev/null; then brew install ffmpeg
  else echo "AVISO: sem Homebrew, o ffmpeg não foi instalado e a voz não vai funcionar."
       echo "       Instale o Homebrew (https://brew.sh) e rode: bash instalar_voz.sh"; fi
fi
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-mac.txt
[ -d documentos ] && ls documentos/*.pdf >/dev/null 2>&1 || python gerar_exemplos.py
CAMIA_LLM_MODEL="$MODELO" python ingest.py
echo
echo "Pronto. Para abrir:  source .venv/bin/activate && CAMIA_LLM_MODEL=$MODELO streamlit run app.py"
