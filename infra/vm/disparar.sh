#!/usr/bin/env bash
# Dispara uma rodada na VM, desacoplada do SSH (setsid + nohup), com teto de 5 h.
# Uso (na VM, a partir da pasta do projeto): infra/vm/disparar.sh <perfil> [cargas] [git] [sujo]
set -euo pipefail
perfil=${1:?perfil}
cargas=${2:-}
mkdir -p resultados
export COMPOSE_FILE=compose.yaml:compose.vm.yaml LRBENCH_CPUS_OHA=3 LRBENCH_CPUSET_OHA=4-6 \
  LRBENCH_PAUSA=60 LRBENCH_AMBIENTE=vm-benchmarks LRBENCH_GIT=${3:-} LRBENCH_GIT_SUJO=${4:-0}
if pgrep -f "[p]ython3 bench/executar.py" >/dev/null; then
  echo "já há uma rodada em andamento" >&2
  exit 1
fi
setsid nohup timeout 5h python3 bench/executar.py --perfil "$perfil" ${cargas:+--cargas "$cargas"} \
  > resultados/ultima-execucao.log 2>&1 < /dev/null &
echo "disparado (pid $!); log em resultados/ultima-execucao.log"
