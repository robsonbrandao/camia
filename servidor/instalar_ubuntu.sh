#!/usr/bin/env bash
# Prepara o computador Linux (Ubuntu) para rodar a CamIA em Docker com a placa NVIDIA.
# Rode dentro da pasta camia:   bash servidor/instalar_ubuntu.sh
# Pede a senha do Linux (sudo). Se instalar o driver da NVIDIA, pede para reiniciar;
# depois de reiniciar, rode o mesmo comando de novo que ele continua de onde parou.
set -e
cd "$(dirname "$0")/.."

echo "== 1/4 Driver da placa NVIDIA =="
if command -v nvidia-smi >/dev/null && nvidia-smi >/dev/null 2>&1; then
  nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
else
  echo "Driver da NVIDIA não encontrado. Instalando o driver recomendado..."
  sudo apt-get update
  sudo apt-get install -y ubuntu-drivers-common
  sudo ubuntu-drivers install
  echo
  echo ">>> Driver instalado. REINICIE o computador:  sudo reboot"
  echo ">>> Depois, abra o Terminal, entre na pasta camia e rode de novo:"
  echo ">>>     bash servidor/instalar_ubuntu.sh"
  exit 0
fi

echo "== 2/4 Docker =="
if command -v docker >/dev/null && docker compose version >/dev/null 2>&1; then
  docker --version
else
  sudo apt-get update
  sudo apt-get install -y ca-certificates curl
  curl -fsSL https://get.docker.com | sudo sh
fi
# Deixa seu usuário usar o Docker sem "sudo" (vale depois de sair e entrar de novo)
if ! id -nG "$USER" | grep -qw docker; then
  sudo usermod -aG docker "$USER"
  PRECISA_RELOGAR=1
fi
sudo systemctl enable --now docker

echo "== 3/4 NVIDIA Container Toolkit (deixa o Docker usar a placa) =="
if ! command -v nvidia-ctk >/dev/null; then
  sudo apt-get install -y --no-install-recommends ca-certificates curl gnupg2
  curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \
    | sudo gpg --dearmor --yes -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
  curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
    | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
    | sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list >/dev/null
  sudo apt-get update
  sudo apt-get install -y nvidia-container-toolkit
fi
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker

echo "== 4/4 Teste: o Docker enxerga a placa? =="
if sudo docker run --rm --gpus all ubuntu nvidia-smi -L; then
  echo "OK: o Docker usa a placa NVIDIA."
else
  echo "ERRO: o Docker não enxergou a placa. Mande a saída acima para o Claude."
  exit 1
fi

# Firewall do Ubuntu (se estiver ligado): libera só a entrada do site
if sudo ufw status 2>/dev/null | grep -q "Status: active"; then
  sudo ufw allow 80/tcp
  sudo ufw allow 443/tcp
  sudo ufw allow 443/udp
  echo "Firewall: portas 80 e 443 liberadas."
fi

echo
echo "Tudo pronto. Próximo passo:  bash servidor/configurar.sh"
if [ -n "$PRECISA_RELOGAR" ]; then
  echo "ANTES: saia da sua conta do Linux e entre de novo (ou reinicie), para usar o Docker sem sudo."
fi
