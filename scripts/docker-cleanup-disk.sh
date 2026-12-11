#!/usr/bin/env bash
# Limpa cache de build e imagens Docker órfãs (containerd) sem derrubar containers.
#
# Uso:
#   bash scripts/docker-cleanup-disk.sh          # pós-deploy (mantém cache recente)
#   bash scripts/docker-cleanup-disk.sh hard     # cron / emergência (libera o máximo seguro)
#   KEEP_CACHE_HOURS=72 bash scripts/docker-cleanup-disk.sh
#
# Não remove volumes nem imagens em uso por containers.
set -uo pipefail

# O deploy exporta DOCKER_BUILDKIT=1 para o build. Com essa variável explícita, o
# `docker builder prune` exige o plugin buildx, que o docker.io do Ubuntu não traz.
# Sem ela, o CLI usa a API do daemon e a limpeza funciona (é o que o cron faz).
unset DOCKER_BUILDKIT COMPOSE_DOCKER_CLI_BUILD

MODO="${1:-soft}"
KEEP_CACHE_HOURS="${KEEP_CACHE_HOURS:-48}"
LOG_PREFIX="[docker-cleanup $(date -Is)]"
FALHAS=0

df_root() {
  df -h / | awk 'NR==2 {print $3" usados / "$2" ("$5") — livre "$4}'
}

# Um passo que falha não impede os outros; o código de saída final avisa.
passo() {
  if ! "$@"; then
    echo "$LOG_PREFIX falhou: $*"
    FALHAS=$((FALHAS + 1))
  fi
}

echo "$LOG_PREFIX modo=$MODO | antes: $(df_root)"

if [[ "$MODO" == "hard" ]]; then
  # Remove todo cache de build não referenciado + imagens sem container.
  passo docker builder prune -af
  passo docker image prune -af
else
  # Pós-deploy: mantém cache recente para o próximo rebuild rápido.
  passo docker builder prune -af --filter "until=${KEEP_CACHE_HOURS}h"
  passo docker image prune -f
fi

# Metadados órfãos do BuildKit, só se o plugin buildx existir.
if docker buildx version >/dev/null 2>&1; then
  passo docker buildx prune -af --filter "until=${KEEP_CACHE_HOURS}h"
fi

echo "$LOG_PREFIX depois: $(df_root)"
docker system df 2>/dev/null | head -10 || true

exit $(( FALHAS > 0 ? 1 : 0 ))
