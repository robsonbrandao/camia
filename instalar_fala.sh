#!/usr/bin/env bash
# OPCIONAL. A CamIA já fala sem isto, com a voz do navegador (no Mac: Luciana).
# Este script liga o Piper: a CamIA gera a própria voz feminina (Dii), igual em
# qualquer computador. Rode dentro da pasta camia:
#     bash instalar_fala.sh
# 1) piper-tts no .venv  2) voz feminina Dii  3) voz masculina Faber (pacientes homens)  4) teste
#
# Licenças:
#   piper-tts: GPL-3.0 (https://github.com/OHF-Voice/piper1-gpl)
#   Dii (feminina): CC BY-NC-ND 4.0, TigreGotico Lda. Só uso NÃO comercial,
#     com atribuição, sem modificar. https://huggingface.co/OpenVoiceOS/pipertts_pt-BR_dii
#   Faber (masculina): voz oficial do Piper. https://huggingface.co/rhasspy/piper-voices
set -e
cd "$(dirname "$0")"

baixar() {  # baixar URL ARQUIVO
  if [ -s "$2" ]; then echo "  já existe: $2"; return; fi
  echo "  baixando $(basename "$2") ..."
  curl -fL --retry 3 -o "$2.parcial" "$1" && mv "$2.parcial" "$2"
}

echo "== 1/4 piper-tts =="
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install "piper-tts>=1.3"

mkdir -p vozes
echo "== 2/4 voz feminina Dii (CC BY-NC-ND 4.0, uso não comercial) =="
DII=https://huggingface.co/OpenVoiceOS/pipertts_pt-BR_dii/resolve/main
baixar "$DII/dii_pt-BR.onnx" vozes/dii_pt-BR.onnx
baixar "$DII/dii_pt-BR.onnx.json" vozes/dii_pt-BR.onnx.json

echo "== 3/4 voz masculina Faber (pacientes homens) =="
FAB=https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/faber/medium
baixar "$FAB/pt_BR-faber-medium.onnx" vozes/pt_BR-faber-medium.onnx
baixar "$FAB/pt_BR-faber-medium.onnx.json" vozes/pt_BR-faber-medium.onnx.json

echo "== 4/4 teste =="
python -W ignore - <<'PY'
import fala
if not fala.piper_disponivel():
    raise SystemExit("O Piper não ficou pronto. Veja as mensagens acima.")
for sexo in ("F", "M"):
    if sexo in fala.vozes_piper():
        wav = fala.piper_wav("Olá! Eu sou a CamIA.", sexo)
        open(f"vozes/teste_{sexo}.wav", "wb").write(wav)
        print(f"  voz {'feminina' if sexo == 'F' else 'masculina'} ok: vozes/teste_{sexo}.wav ({len(wav)//1024} KB)")
PY
[ "$(uname)" = "Darwin" ] && afplay vozes/teste_F.wav 2>/dev/null || true

echo
echo "Piper pronto. Feche a CamIA (Control + C no Terminal dela) e abra de novo."
echo "Na barra lateral, em 'Voz da CamIA', escolha 'Piper (local)'."
echo "Ou já abra com o Piper ligado:  CAMIA_FALA_MOTOR=piper streamlit run app.py"
