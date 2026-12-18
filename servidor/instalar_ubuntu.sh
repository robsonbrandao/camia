#!/usr/bin/env bash
# Prepara o computador Linux (Ubuntu) para rodar a CamIA em Docker com a placa NVIDIA.
# Rode dentro da pasta camia:   bash servidor/instalar_ubuntu.sh
#
# Servidor COMPARTILHADO: o script só instala o que falta e não mexe no que já
# funciona. Driver da NVIDIA que já existe fica como está; Docker que já existe
# fica como está. Se precisar reiniciar o Docker (o que reinicia os contêineres
# de outros projetos), ele PERGUNTA antes. Não mexe em firewall nem em portas.
set -e
cd "$(dirname "$0")/.."

echo "== 1/4 Driver da placa NVIDIA =="
if command -v nvidia-smi >/dev/null && nvidia-smi >/dev/null 2>&1; then
  nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
else
  echo "O driver da NVIDIA não respondeu (o comando nvidia-smi falhou)."
  echo "Como o servidor é usado por outros sistemas, este script NÃO instala driver."
  echo "Mande esta tela para o Claude antes de seguir."
  exit 1
fi

echo "== 2/4 Docker Engine (o Docker comum, que usa a placa) =="
# O Docker Desktop (se houver) não usa a placa NVIDIA no Linux. A CamIA usa o
# Docker Engine, que convive com o Desktop: nada do Desktop é desinstalado.
if systemctl list-unit-files docker.service 2>/dev/null | grep -q '^docker.service'; then
  echo "Docker Engine já instalado (não vou mexer)."
  if ! sudo docker compose version >/dev/null 2>&1; then
    sudo apt-get update && sudo apt-get install -y docker-compose-plugin
  fi
else
  echo "Instalando o Docker Engine (repositório oficial do Docker)..."
  if ! ls /etc/apt/sources.list.d/ 2>/dev/null | grep -qi docker; then
    sudo apt-get update
    sudo apt-get install -y ca-certificates curl
    sudo install -m 0755 -d /etc/apt/keyrings
    sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
    sudo chmod a+r /etc/apt/keyrings/docker.asc
    . /etc/os-release
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${UBUNTU_CODENAME:-$VERSION_CODENAME} stable" \
      | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  fi
  sudo apt-get update
  sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
# Deixa seu usuário usar o Docker sem "sudo" (vale depois de sair e entrar de novo)
if ! id -nG "$USER" | grep -qw docker; then
  sudo usermod -aG docker "$USER"
  PRECISA_RELOGAR=1
fi
sudo systemctl enable --now docker
# Se o Docker Desktop estiver instalado, o comando "docker" aponta para ele.
# Volta para o Docker Engine (só muda a escolha do seu usuário; o Desktop fica).
if docker context ls --format '{{.Name}}' 2>/dev/null | grep -qx desktop-linux; then
  docker context use default >/dev/null
  echo "O comando docker agora usa o Docker Engine (contexto default)."
fi

echo "== 3/4 NVIDIA Container Toolkit (deixa o Docker usar a placa) =="
if sudo docker run --rm --gpus all ubuntu nvidia-smi -L >/dev/null 2>&1; then
  echo "O Docker já usa a placa (outro projeto já configurou): nada a mudar."
  JA_PRONTO=1
fi
if [ -z "$JA_PRONTO" ] && ! command -v nvidia-ctk >/dev/null; then
  sudo apt-get install -y --no-install-recommends ca-certificates curl gnupg2
  curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \
    | sudo gpg --dearmor --yes -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
  curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
    | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
    | sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list >/dev/null
  sudo apt-get update
  sudo apt-get install -y nvidia-container-toolkit
fi
if [ -n "$JA_PRONTO" ]; then
  :
elif sudo docker info 2>/dev/null | grep -qi 'runtimes:.*nvidia'; then
  echo "O Docker já está configurado para a placa: nada a mudar."
else
  echo
  echo "Falta avisar o Docker sobre a placa. Isso acrescenta uma linha na configuração"
  echo "do Docker e REINICIA o Docker: os contêineres de outros projetos param por"
  echo "alguns segundos e voltam sozinhos (se estiverem com reinício automático)."
  read -rp "Pode fazer agora? Digite s e Enter para sim: " OK
  if [ "$OK" != "s" ] && [ "$OK" != "S" ]; then
    echo "Tudo bem. Rode o script de novo num horário em que possa reiniciar o Docker."
    exit 0
  fi
  sudo nvidia-ctk runtime configure --runtime=docker
  sudo systemctl restart docker
fi

echo "== 4/4 Teste: o Docker enxerga a placa? =="
if sudo docker run --rm --gpus all ubuntu nvidia-smi -L; then
  echo "OK: o Docker usa a placa NVIDIA."
else
  echo "ERRO: o Docker não enxergou a placa. Mande a saída acima para o Claude."
  exit 1
fi

echo
echo "Tudo pronto. Próximo passo:  bash servidor/configurar.sh"
if [ -n "$PRECISA_RELOGAR" ]; then
  echo "ANTES: saia da sua conta do Linux e entre de novo (ou reinicie), para usar o Docker sem sudo."
fi
