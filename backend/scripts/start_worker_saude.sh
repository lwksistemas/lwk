#!/usr/bin/env bash
# Processos das filas do LWK Saúde (core.q_cluster_settings.filas_lwk_saude).
# LWK_Q_FILAS="saude_alertas" ou "saude_whatsapp saude_email saude_tecnico saude_relatorios".
# Cada fila é um qcluster próprio. Se um deles parar, o container sai e o Docker reinicia tudo.
set -euo pipefail

FILAS="${LWK_Q_FILAS:?defina LWK_Q_FILAS}"
PIDS=()
for fila in $FILAS; do
  echo ">> qcluster ${fila}"
  Q_CLUSTER_NAME="$fila" python manage.py qcluster &
  PIDS+=("$!")
done

parar() { kill "${PIDS[@]}" 2>/dev/null || true; wait || true; }
trap parar INT TERM

set +e
wait -n "${PIDS[@]}"
codigo=$?
echo ">> um qcluster terminou (código ${codigo}); encerrando para o Docker reiniciar"
parar
exit 1
