#!/usr/bin/env bash
# Copia os DADOS da CamIA do Mac para o servidor Linux (opcional; ver SERVIDOR.md, passo 7).
# Rode NO MAC, dentro da pasta camia:
#     bash servidor/enviar_do_mac.sh usuario@IP-do-servidor
# Exemplo:  bash servidor/enviar_do_mac.sh robson@192.168.0.50
# Copia: dados_triagem/ (planilha dos casos, banco, anamneses, treino), as pastas
# escolhidas na Administração (se forem outras), documentos/, casos/, indice/
# e a persona real (persona/persona_local.json). Nada vai para o GitHub.
# No servidor, os dados ficam em ~/camia/dados/ (pode mudar com o 2º argumento).
set -e
cd "$(dirname "$0")/.."
DESTINO="$1"
PASTA_REMOTA="${2:-camia/dados}"
[ -n "$DESTINO" ] || { echo "Use: bash servidor/enviar_do_mac.sh usuario@IP-do-servidor"; exit 1; }

PY=python3; [ -x .venv/bin/python ] && PY=.venv/bin/python
# Onde estão as 3 pastas (Administração > Pastas) neste Mac
eval "$($PY - <<'FIM'
import pastas
for k in ("anamneses", "treino", "banco"):
    print(f'{k.upper()}="{pastas.obter(k)}"')
FIM
)"
echo "Pastas deste Mac:"
echo "  anamneses: $ANAMNESES"
echo "  treino:    $TREINO"
echo "  banco:     $BANCO"
echo
ssh "$DESTINO" "mkdir -p $PASTA_REMOTA/dados_triagem/anamneses $PASTA_REMOTA/dados_triagem/treino $PASTA_REMOTA/persona"

copiar() {  # copiar <pasta local> <pasta no servidor>
  [ -d "$1" ] || return 0
  echo "-> $1  =>  $2"
  rsync -av --exclude '.DS_Store' "$1/" "$DESTINO:$PASTA_REMOTA/$2/"
}
copiar dados_triagem dados_triagem
# No servidor, as 3 pastas são as padrão, dentro de dados_triagem/
case "$ANAMNESES" in "$PWD/dados_triagem/"*) ;; *) copiar "$ANAMNESES" dados_triagem/anamneses ;; esac
case "$TREINO"    in "$PWD/dados_triagem/"*) ;; *) copiar "$TREINO" dados_triagem/treino ;; esac
[ "$BANCO" != "$PWD/dados_triagem" ] && copiar "$BANCO" dados_triagem
copiar documentos documentos
copiar casos casos
copiar indice indice
if [ -f persona/persona_local.json ]; then
  rsync -av persona/persona_local.json "$DESTINO:$PASTA_REMOTA/persona/"
fi
echo
echo "Pronto. No servidor, reinicie a CamIA para ler os dados:  docker compose restart camia"
