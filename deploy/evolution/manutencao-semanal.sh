#!/usr/bin/env bash
# Manutenção semanal da Evolution (cron: domingo 04:00 UTC, /etc/cron.d/evolution-manutencao).
#
# - Cache de números vencido (IsOnWhatsapp > 7 dias): a Evolution já o trata como vencido.
# - Backups com EXCLUIR-EM no passado são apagados, exceto os que têm o arquivo RETER (obrigação legal).
# - Confere se voltaram a ser gravadas conversas (Message, Chat, Contact, Label) e o crescimento do banco,
#   dos logs e dos volumes.
# Nunca toca Instance, Session, Webhook, Setting nem o Redis (chaves das sessões).
set -uo pipefail
LOG=/var/log/evolution-manutencao.log
ESTADO=/var/lib/evolution-manutencao.estado
BACKUPS=/opt/evolution-backups
log() { echo "$(date -u +%FT%TZ) $*" >> "$LOG"; }
PGU=$(docker exec evolution-postgres printenv POSTGRES_USER 2>/dev/null) || { log "ERRO postgres indisponível"; exit 1; }
PGD=$(docker exec evolution-postgres sh -c 'echo ${POSTGRES_DB:-$POSTGRES_USER}')
sql() { docker exec evolution-postgres psql -U "$PGU" -d "$PGD" -v ON_ERROR_STOP=1 -At -c "SET lock_timeout='3s'; SET statement_timeout='30s';" -c "$1" 2>&1 | tail -1; }
falhas=0

# 1. Cache de números vencido, em lotes.
apagados=0
while :; do
  n=$(sql 'WITH d AS (DELETE FROM "IsOnWhatsapp" WHERE id IN (SELECT id FROM "IsOnWhatsapp" WHERE "updatedAt" < now() - interval '"'"'7 days'"'"' LIMIT 2000) RETURNING 1) SELECT count(*) FROM d')
  [[ "$n" =~ ^[0-9]+$ ]] || { log "ERRO limpeza IsOnWhatsapp: $n"; falhas=$((falhas+1)); break; }
  apagados=$((apagados+n)); [ "$n" -eq 0 ] && break; sleep 1
done
log "IsOnWhatsapp vencidos excluídos: $apagados"

# 2. Backups vencidos.
hoje=$(date -u +%F)
for d in "$BACKUPS"/*/; do
  [ -f "$d/EXCLUIR-EM" ] || continue
  if [ -f "$d/RETER" ]; then log "backup $(basename "$d") retido (RETER)"; continue; fi
  quando=$(tr -d '[:space:]' < "$d/EXCLUIR-EM")
  if [[ "$quando" < "$hoje" || "$quando" == "$hoje" ]]; then
    if rm -rf -- "$d"; then log "backup $(basename "$d") excluído (prazo $quando)"; else log "ERRO ao excluir backup $(basename "$d")"; falhas=$((falhas+1)); fi
  fi
done

# 3. Conversas voltaram a ser gravadas?
contagem=$(sql 'SELECT (SELECT count(*) FROM "Message")||'"'"' '"'"'||(SELECT count(*) FROM "Chat")||'"'"' '"'"'||(SELECT count(*) FROM "Contact")||'"'"' '"'"'||(SELECT count(*) FROM "Label")')
read -r msg chat cont lab <<< "$contagem"
if [ "${msg:-x}${chat:-x}${cont:-x}${lab:-x}" != "0000" ]; then
  log "ALERTA armazenamento de conversas: Message=$msg Chat=$chat Contact=$cont Label=$lab"
  falhas=$((falhas+1))
else
  log "conversas armazenadas: nenhuma"
fi

# 4. Crescimento do banco, logs, volumes e Redis.
banco=$(sql 'SELECT pg_database_size(current_database())')
anterior=$(cat "$ESTADO" 2>/dev/null || echo "$banco")
echo "$banco" > "$ESTADO"
log "banco: $((banco/1024/1024)) MB (semana anterior $((anterior/1024/1024)) MB)"
[ "$banco" -gt $((anterior + 50*1024*1024)) ] && { log "ALERTA banco cresceu mais de 50 MB na semana"; falhas=$((falhas+1)); }
for c in evolution-api evolution-postgres evolution-redis evolution-host-metrics; do
  p=$(docker inspect -f '{{.LogPath}}' "$c" 2>/dev/null) || continue
  t=$(du -sm "$(dirname "$p")" 2>/dev/null | cut -f1)
  log "log $c: ${t} MB"
  [ "${t:-0}" -gt 150 ] && { log "ALERTA log $c acima de 150 MB"; falhas=$((falhas+1)); }
done
for v in evolution_evolution_pg evolution_evolution_redis evolution_evolution_instances; do
  mp=$(docker volume inspect -f '{{.Mountpoint}}' "$v" 2>/dev/null) && log "volume $v: $(du -sm "$mp" | cut -f1) MB"
done
mem=$(docker exec evolution-redis redis-cli INFO memory | tr -d '\r' | awk -F: '/^used_memory:/{u=$2} /^maxmemory:/{m=$2} END{printf "%d %d", u, m}')
read -r usado maximo <<< "$mem"
evict=$(docker exec evolution-redis redis-cli INFO stats | tr -d '\r' | awk -F: '/^evicted_keys:/{print $2}')
log "redis: $((usado/1024/1024)) MB de $((maximo/1024/1024)) MB, despejos=$evict"
[ "$maximo" -gt 0 ] && [ "$usado" -gt $((maximo*80/100)) ] && { log "ALERTA redis acima de 80% da memória"; falhas=$((falhas+1)); }
[ "${evict:-0}" -gt 0 ] && { log "ALERTA redis despejou chaves"; falhas=$((falhas+1)); }
df -h / | awk 'NR==2{print $5}' | xargs -I{} sh -c 'echo "$(date -u +%FT%TZ) disco: {} usado" >> '"$LOG"
log "fim (alertas/falhas: $falhas)"
exit 0
