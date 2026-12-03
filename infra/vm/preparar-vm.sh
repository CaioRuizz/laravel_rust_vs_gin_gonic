#!/usr/bin/env bash
# Prepara a VM de benchmark (Ubuntu 26.04, amd64). Idempotente: pode rodar de novo.
# Uso, a partir do Mac: ssh <vm> 'bash -s' < infra/vm/preparar-vm.sh
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

# Versões fixadas dos pacotes do Ubuntu 26.04 (conferidas em 03/12/2026).
PACOTES=(
  docker.io=29.1.3-0ubuntu4.1
  docker-compose-v2=2.40.3+ds1-0ubuntu1
  docker-buildx=0.30.1-0ubuntu1
  make
  git
  python3
)

sudo apt-get update -qq
sudo apt-get install -y -qq --no-install-recommends "${PACOTES[@]}" >/dev/null
sudo apt-mark hold docker.io docker-compose-v2 docker-buildx >/dev/null
sudo usermod -aG docker "$USER"
sudo systemctl enable --now docker >/dev/null

# Serviços que acordam periodicamente (apt, man-db, motd) atrapalham a medição.
sudo systemctl disable --now unattended-upgrades.service apt-daily.timer apt-daily-upgrade.timer \
  motd-news.timer man-db.timer 2>/dev/null || true

docker --version
docker compose version
docker buildx version
