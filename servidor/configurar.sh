#!/usr/bin/env bash
# Configura a CamIA no servidor (rode UMA vez, dentro da pasta camia):
#     bash servidor/configurar.sh
# Pergunta o jeito de publicar, o domínio e as senhas, e grava:
#   .env                  (configurações; fica fora do git)
#   servidor/senha.caddy  (senha de acesso ao site, já embaralhada; fora do git)
# Pode rodar de novo quando quiser trocar alguma coisa.
set -e
cd "$(dirname "$0")/.."

echo
echo "=== Configuração da CamIA no servidor ==="
echo
echo "Como o site vai ser aberto pela internet?"
echo "  1) Domínio apontando direto para o IP público deste computador"
echo "     (precisa de IP público e das portas 80 e 443 liberadas no roteador)"
echo "  2) Cloudflare Tunnel (sem IP público, sem mexer no roteador; ex.: rede da USP)"
echo "  3) Só na rede local, sem domínio (teste: http://IP-deste-computador)"
read -rp "Digite 1, 2 ou 3 e aperte Enter: " MODO

TOKEN=""
PORTA_HTTP='80'; PORTA_HTTPS='443'
case "$MODO" in
  1) read -rp "Endereço do site (ex.: camia.app.br): " DOMINIO
     DOMINIO=$(echo "$DOMINIO" | sed -E 's#^https?://##; s#/.*$##' | tr 'A-Z' 'a-z')
     [ -n "$DOMINIO" ] || { echo "Faltou o endereço."; exit 1; }
     ENDERECO="$DOMINIO" ;;
  2) ENDERECO=":80"
     # O túnel chega por dentro do Docker: não ocupa as portas 80/443 do servidor.
     PORTA_HTTP='127.0.0.1:8580'; PORTA_HTTPS='127.0.0.1:8543'
     echo "Cole o token do túnel (o texto longo que a Cloudflare mostra depois de --token):"
     read -r TOKEN
     TOKEN=$(echo "$TOKEN" | sed -E 's/.*--token[ =]+//' | tr -d '[:space:]')
     [ -n "$TOKEN" ] || { echo "Faltou o token."; exit 1; } ;;
  3) ENDERECO=":80"
     read -rp "Porta na rede local (Enter = 8580; use 80 só se ninguém mais usa): " PORTA_HTTP
     PORTA_HTTP=${PORTA_HTTP:-8580}; PORTA_HTTPS='127.0.0.1:8543' ;;
  *) echo "Opção inválida."; exit 1 ;;
esac

echo
echo "Senha de ACESSO ao site (o navegador pede antes de abrir a CamIA)."
read -rp "Nome de usuário (ex.: demo): " USUARIO
USUARIO=${USUARIO:-demo}
while true; do
  read -rsp "Senha de acesso (não aparece ao digitar): " SENHA; echo
  read -rsp "Repita a senha: " SENHA2; echo
  [ "$SENHA" = "$SENHA2" ] && [ ${#SENHA} -ge 8 ] && break
  echo "As senhas não batem ou têm menos de 8 caracteres. Tente de novo."
done

echo
echo "Senha da página Administração da CamIA (pode ser outra)."
while true; do
  read -rsp "Senha da Administração: " ADMIN; echo
  [ ${#ADMIN} -ge 8 ] && break
  echo "Use pelo menos 8 caracteres."
done

echo
echo "Embaralhando a senha de acesso (baixa o Caddy na 1ª vez)..."
HASH=$(docker run --rm caddy:2 caddy hash-password --plaintext "$SENHA")
[ -n "$HASH" ] || { echo "Não consegui gerar a senha. O Docker está instalado?"; exit 1; }
printf 'basic_auth {\n\t%s %s\n}\n' "$USUARIO" "$HASH" > servidor/senha.caddy

mkdir -p dados
[ -f .env ] && cp .env .env.anterior
# Aspas simples: o Docker não mexe em caracteres especiais das senhas.
esc() { printf "%s" "$1" | sed "s/'/'\\\\''/g"; }
cat > .env <<FIM
# Gerado por servidor/configurar.sh em $(date '+%d/%m/%Y %H:%M'). Fora do git.
CAMIA_ENDERECO='$ENDERECO'
CAMIA_TUNEL_TOKEN='$(esc "$TOKEN")'
CAMIA_ADMIN_SENHA='$(esc "$ADMIN")'
CAMIA_LLM_MODEL='qwen3.5:27b'
CAMIA_EMBED_MODEL='bge-m3'
CAMIA_WHISPER_MODEL='small'
CAMIA_COM_VOZ='1'
CAMIA_DADOS='./dados'
CAMIA_PORTA_HTTP='$PORTA_HTTP'
CAMIA_PORTA_HTTPS='$PORTA_HTTPS'
# Tempo que o modelo fica na placa depois da última pergunta (10m libera a placa
# para os outros sistemas). No dia da demo, troque para '24h'.
CAMIA_OLLAMA_KEEP_ALIVE='10m'
CAMIA_UID='$(id -u)'
CAMIA_GID='$(id -g)'
FIM
chmod 600 .env servidor/senha.caddy
chmod 644 servidor/senha.caddy   # o Caddy (outro usuário) precisa ler

echo
echo "Pronto. Configuração gravada em .env e servidor/senha.caddy."
echo
if [ "$MODO" = "2" ]; then
  echo "Para ligar:   docker compose --profile tunel up -d --build"
else
  echo "Para ligar:   docker compose up -d --build"
fi
case "$MODO" in
  1) echo "Depois abra: https://$ENDERECO" ;;
  2) echo "Depois abra o endereço que você escolheu na Cloudflare (https://...)" ;;
  3) echo "Depois abra: http://$(hostname -I 2>/dev/null | awk '{print $1}'):$PORTA_HTTP  (a voz pelo microfone só funciona com https)" ;;
esac
echo "Usuário: $USUARIO   (a senha é a que você digitou)"
