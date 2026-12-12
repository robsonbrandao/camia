#!/usr/bin/env bash
# Liga a VOZ DA CAMIA (botão Ouvir). Rode dentro da pasta camia, com a CamIA fechada:
#     bash instalar_fala.sh
# 1) kokoro-onnx no .venv  2) modelo de voz Kokoro (~350 MB) em vozes/  3) teste
#
# Licenças: Kokoro-82M (pesos) Apache-2.0 · kokoro-onnx MIT · espeak-ng GPL-3.0.
# Modelo: https://github.com/thewh1teagle/kokoro-onnx/releases (model-files-v1.0)
set -e
cd "$(dirname "$0")"

echo "== 1/3 kokoro-onnx =="
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
python - <<'PY'
import sys
if not ((3, 10) <= sys.version_info[:2] <= (3, 13)):
    raise SystemExit(f"A voz precisa de Python 3.10 a 3.13; o .venv usa {sys.version.split()[0]}.")
PY
pip install -r requirements-fala.txt

echo "== 2/3 modelo de voz (~350 MB, só na primeira vez) =="
mkdir -p vozes
URL=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
for arq in kokoro-v1.0.onnx voices-v1.0.bin; do
  if [ -s "vozes/$arq" ]; then
    echo "  já existe: vozes/$arq"
  else
    echo "  baixando $arq ..."
    curl -fL --retry 3 -o "vozes/$arq.parcial" "$URL/$arq"
    mv "vozes/$arq.parcial" "vozes/$arq"
  fi
done

echo "== 3/3 teste =="
python -W ignore - <<'PY'
import time, fala
if not fala.disponivel():
    raise SystemExit("A voz não ficou pronta. Veja as mensagens acima.")
t = time.time()
wav = fala.sintetizar_wav("Olá! Eu sou a CamIA. Minha voz está pronta.")
open("vozes/teste.wav", "wb").write(wav)
print(f"  voz ok: vozes/teste.wav ({len(wav)//1024} KB, gerado em {time.time() - t:.1f} s)")
PY
[ "$(uname)" = "Darwin" ] && afplay vozes/teste.wav 2>/dev/null || true

echo
echo "Voz pronta. Abra a CamIA de novo (veja o manual) e clique em Ouvir."
