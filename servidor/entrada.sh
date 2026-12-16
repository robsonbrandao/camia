#!/bin/sh
# Prepara a pasta de dados e abre a CamIA (roda dentro do contêiner).
set -e
mkdir -p /dados/dados_triagem /dados/documentos /dados/casos /dados/indice /dados/persona
# Persona real da professora: só se você colocar o arquivo em dados/persona/
if [ -f /dados/persona/persona_local.json ]; then
  export CAMIA_PERSONA=/dados/persona/persona_local.json
fi
exec "$@"
