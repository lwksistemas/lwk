#!/usr/bin/env bash
# Vigia dos serviços Evolution desta VM (cron a cada minuto; verifica a cada 15 s durante o minuto).
# Grava /var/lib/evolution-vigia/servicos.json (lido pelo host-metrics → Superadmin, página Capacidade).
# Só dados técnicos: contagens, tempos e situação. Nenhum nome de instância, telefone ou conteúdo.
#
# Serviços: "comercial" (/opt/evolution, porta 8080) e "saude" (/opt/evolution-saude, porta 8090).
set -uo pipefail
DIR=/var/lib/evolution-vigia; mkdir -p "$DIR"
VIGIA_REDIS=/opt/evolution/vigia-redis.sh

servico() {  # id pasta porta prefixo_container redis_nome min_sessoes
  local id=$1 pasta=$2 porta=$3 pref=$4 rnome=$5 minsess=$6
  [ -d "$pasta" ] || { printf '{"id":"%s","instalado":false}' "$id"; return; }
  local chave; chave=$(grep -E '^EVOLUTION_API_KEY=' "$pasta/.env" | cut -d= -f2-)
  local api="$pref-api"; [ "$id" = comercial ] && api=evolution-api
  local pg="$pref-postgres" rd="$pref-redis"
  local t0 t1 raiz versao ms ok=false
  t0=$(date +%s%N); raiz=$(curl -s -m 5 "127.0.0.1:$porta/" 2>/dev/null); t1=$(date +%s%N)
  ms=$(( (t1 - t0) / 1000000 ))
  versao=$(echo "$raiz" | grep -o '"version":"[^"]*"' | cut -d'"' -f4)
  [ -n "$versao" ] && ok=true
  local inst abertas=0 fechadas=0 total=0
  inst=$(curl -s -m 5 -H "apikey: $chave" "127.0.0.1:$porta/instance/fetchInstances" 2>/dev/null)
  abertas=$(echo "$inst" | grep -o '"connectionStatus":"open"' | wc -l)
  total=$(echo "$inst" | grep -o '"connectionStatus":"[a-z]*"' | wc -l)
  fechadas=$((total - abertas))
  local pg_ok=false pg_mb=null conversas=null
  if docker exec "$pg" pg_isready -U evolution -q 2>/dev/null; then
    pg_ok=true
    pg_mb=$(docker exec "$pg" psql -U evolution -d evolution -Atc "select pg_database_size(current_database())/1048576" 2>/dev/null || echo null)
    conversas=$(docker exec "$pg" psql -U evolution -d evolution -Atc 'select (select count(*) from "Message")+(select count(*) from "Chat")+(select count(*) from "Contact")' 2>/dev/null || echo null)
  fi
  "$VIGIA_REDIS" "$rd" "$rnome" "$minsess" >/dev/null 2>&1
  local redis; redis=$(cat "$DIR/$rnome.json" 2>/dev/null || echo null)
  local stats cpu mem
  stats=$(docker stats --no-stream --format '{{.CPUPerc}} {{.MemUsage}}' "$api" 2>/dev/null)
  cpu=$(echo "$stats" | awk '{gsub("%","",$1); print $1+0}'); mem=$(echo "$stats" | awk '{print $2}')
  local log_mb; log_mb=$(du -sm "$(dirname "$(docker inspect -f '{{.LogPath}}' "$api" 2>/dev/null)")" 2>/dev/null | cut -f1)
  printf '{"id":"%s","instalado":true,"disponivel":%s,"versao":"%s","resposta_ms":%d,"cpu_pct":%s,"memoria":"%s","instancias_conectadas":%d,"instancias_desconectadas":%d,"postgres_ok":%s,"postgres_mb":%s,"conversas_gravadas":%s,"redis":%s,"log_mb":%s}' \
    "$id" "$ok" "${versao:-}" "$ms" "${cpu:-null}" "${mem:-}" "$abertas" "$fechadas" "$pg_ok" "${pg_mb:-null}" "${conversas:-null}" "$redis" "${log_mb:-null}"
}

# Mínimo de sessões da Evolution Saúde: 0 até a migração, depois 1 (arquivo de ajuste).
MIN_SAUDE=$(cat "$DIR/saude.min_sessoes" 2>/dev/null || echo 0)
for i in 1 2 3 4; do
  inicio=$(date +%s)
  corpo=$(printf '{"em":"%s","servidor":"whatsappnova","servicos":[%s,%s]}' \
    "$(date -u +%FT%TZ)" \
    "$(servico comercial /opt/evolution 8080 evolution redis 1)" \
    "$(servico saude /opt/evolution-saude 8090 evolution-saude redis-saude "$MIN_SAUDE")")
  echo "$corpo" > "$DIR/servicos.json.tmp" && mv "$DIR/servicos.json.tmp" "$DIR/servicos.json"
  chmod 644 "$DIR/servicos.json"
  if [ "$i" -eq 4 ]; then
    # Batimento externo (healthchecks): sem sinal = VM ou vigia parados; /fail = algum serviço com problema.
    PING=$(grep -E '^HEALTHCHECKS_PING_URL=' /opt/evolution/.vigia.env 2>/dev/null | cut -d= -f2-)
    if [ -n "$PING" ]; then
      if echo "$corpo" | grep -q '"disponivel":false\|"postgres_ok":false\|"nivel":"critico"'; then
        curl -fsS -m 8 --data-raw "$corpo" "$PING/fail" >/dev/null 2>&1
      else
        curl -fsS -m 8 "$PING" >/dev/null 2>&1
      fi
    fi
  fi
  [ "$i" -lt 4 ] && sleep $(( 15 - ($(date +%s) - inicio) > 0 ? 15 - ($(date +%s) - inicio) : 1 ))
done
