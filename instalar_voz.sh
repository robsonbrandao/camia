#!/usr/bin/env bash
# Liga a transcrição por voz da CamIA no Mac. Rode dentro da pasta camia:
#     bash instalar_voz.sh
# 1) ffmpeg pelo Homebrew  2) openai-whisper no .venv  3) baixa o modelo de voz
set -e
cd "$(dirname "$0")"

# Homebrew pode estar fora do PATH (Terminal novo, Mac M1/M2/M3)
for p in /opt/homebrew/bin /usr/local/bin; do
  [ -x "$p/brew" ] && export PATH="$p:$PATH"
done

echo "== 1/3 ffmpeg =="
if command -v ffmpeg >/dev/null; then
  echo "ffmpeg já instalado: $(command -v ffmpeg)"
elif command -v brew >/dev/null; then
  brew install ffmpeg
else
  echo "Falta o Homebrew, que instala o ffmpeg."
  echo "  1. Abra https://brew.sh no navegador e copie o comando que aparece na página."
  echo "  2. Cole no Terminal, aperte Enter e siga as instruções (vai pedir a senha do Mac)."
  echo "  3. No fim, ele mostra 2 ou 3 linhas 'Next steps': copie e rode cada uma."
  echo "  4. Rode de novo:  bash instalar_voz.sh"
  exit 1
fi

echo "== 2/3 openai-whisper =="
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-mac.txt

echo "== 3/3 modelo de voz (${CAMIA_WHISPER_MODEL:-base}) =="
python -c "import whisper, os; whisper.load_model(os.environ.get('CAMIA_WHISPER_MODEL', 'base')); print('modelo pronto')"

echo
echo "Voz pronta. Feche a CamIA (Control + C no Terminal dela) e abra de novo:"
echo "  source .venv/bin/activate && streamlit run app.py"
