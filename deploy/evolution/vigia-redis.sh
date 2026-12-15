#!/usr/bin/env bash
# Verificação contínua do Redis da Evolution (cron a cada minuto, /etc/cron.d/evolution-vigia-redis).
# Níveis de memória: 70% atenção, 80% alerta, 90% crítico. Também: gravação (AOF/RDB), OOM, despejos,
# chaves das sessões presentes e disco. Grava o estado em /var/lib/evolution-vigia/redis.json (lido pelo
# host-metrics) e registra em /var/log/evolution-vigia.log só quando algo não está normal ou muda de nível.
set -uo pipefail
DIR=/var/lib/evolution-vigia; LOG=/var/log/evolution-vigia.log
mkdir -p "$DIR"
R() { docker exec evolution-redis redis-cli "$@" 2>/dev/null | tr -d '\r'; }
agora=$(date -u +%FT%TZ)
if ! [ "$(R PING)" = "PONG" ]; then
  nivel=critico; motivo="redis_indisponivel"
  printf '{"em":"%s","nivel":"%s","motivo":"%s"}\n' "$agora" "$nivel" "$motivo" > "$DIR/redis.json"
  echo "$agora CRITICO redis indisponível" >> "$LOG"; exit 0
fi
mem=$(R INFO memory); per=$(R INFO persistence); st=$(R INFO stats)
v() { echo "$1" | awk -F: -v k="$2" '$1==k{print $2}'; }
usado=$(v "$mem" used_memory); maximo=$(v "$mem" maxmemory)
pct=$(( maximo > 0 ? usado * 100 / maximo : 0 ))
aof=$(v "$per" aof_last_write_status); rdb=$(v "$per" rdb_last_bgsave_status); bgrew=$(v "$per" aof_last_bgrewrite_status)
evict=$(v "$st" evicted_keys); oom=$(v "$(R INFO errorstats)" errorstat_OOM | grep -o 'count=[0-9]*' | cut -d= -f2)
sessoes=$(R -n 1 --scan --pattern 'evolution:instance:*' | wc -l)
disco=$(df --output=pcent / | tail -1 | tr -dc '0-9')
nivel=normal; motivos=()
[ "$pct" -ge 70 ] && nivel=atencao && motivos+=("memoria_${pct}pct")
[ "$pct" -ge 80 ] && nivel=alerta
[ "$pct" -ge 90 ] && nivel=critico
[ "$disco" -ge 85 ] && { [ "$nivel" = normal ] && nivel=alerta; motivos+=("disco_${disco}pct"); }
for s in "aof:$aof" "rdb:$rdb" "aof_rewrite:$bgrew"; do
  [ "${s#*:}" = ok ] || { nivel=critico; motivos+=("gravacao_${s}"); }
done
[ "${oom:-0}" -gt 0 ] && { nivel=critico; motivos+=("oom_${oom}"); }
[ "${evict:-0}" -gt 0 ] && motivos+=("despejos_${evict}")
[ "$sessoes" -eq 0 ] && { nivel=critico; motivos+=("sem_chaves_de_sessao"); }
m=$(IFS=,; echo "${motivos[*]:-}")
printf '{"em":"%s","nivel":"%s","memoria_pct":%d,"usado_mb":%d,"maximo_mb":%d,"aof":"%s","rdb":"%s","oom":%d,"despejos":%d,"chaves_sessao":%d,"disco_pct":%d,"motivos":"%s"}\n' \
  "$agora" "$nivel" "$pct" $((usado/1048576)) $((maximo/1048576)) "$aof" "$rdb" "${oom:-0}" "${evict:-0}" "$sessoes" "$disco" "$m" > "$DIR/redis.json.tmp" \
  && mv "$DIR/redis.json.tmp" "$DIR/redis.json"
anterior=$(cat "$DIR/redis.nivel" 2>/dev/null || echo normal); echo "$nivel" > "$DIR/redis.nivel"
if [ "$nivel" != normal ] || [ "$nivel" != "$anterior" ]; then
  echo "$agora $(echo "$nivel" | tr a-z A-Z) memoria=${pct}% disco=${disco}% aof=$aof rdb=$rdb oom=${oom:-0} despejos=${evict:-0} sessoes=$sessoes $m" >> "$LOG"
fi
