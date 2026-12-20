#!/usr/bin/env bash
# Funções de deploy recortado (frontend | backend | all | infra).
# Não rebuildar Evolution/mídia em bug de tela ou API.

lwk_deploy_usage() {
  cat <<'EOF'
Uso: TARGET [app ...]

  frontend              login, superadmin e o site geral
  frontend crm_vendas   só a tela do CRM
  frontend clinica_beleza  só a tela da clínica da beleza
  frontend salao_cabeleireiro  só a tela do salão de cabeleireiro
  frontend lwk_saude    só a tela do LWK Saúde
  frontend financeiro   só a tela do LWK Financeiro
  backend [app ...]     API + workers do recorte; migrate/ensure só desse app e só nas lojas desse tipo
                        sem app: API, worker geral e workers do Saúde
                        clinica_beleza, crm_vendas, salao_cabeleireiro, financeiro, whatsapp, nfse_integration:
                          API + worker geral (workers do Saúde ficam no ar)
                        lwk_saude: API + workers do Saúde (worker geral fica no ar)
  all [app ...]         frontend geral + o mesmo recorte de backend (sem Evolution/mídia)
  infra                 Evolution e mídia

Apps: clinica_beleza  crm_vendas  salao_cabeleireiro  lwk_saude  financeiro  whatsapp  nfse_integration

Exemplos:
  bash scripts/deploy-beta-isolated.sh frontend
  bash scripts/deploy-beta-isolated.sh backend clinica_beleza
  bash scripts/deploy-prod-magalu.sh backend clinica_beleza whatsapp

Etapa de schema (migrate/ensure):
  Por padrão, é PULADA quando o deploy só mudou código de aplicação (sem
  migration/ensure novo desde o último deploy) — deploy mais rápido.
  FORCE_SCHEMA=1  força rodar a etapa de schema.
  SKIP_SCHEMA=1   força pular a etapa de schema.
EOF
}

lwk_compose_up_build() {
  local compose_file="$1"
  shift
  # BuildKit acelera o rebuild reaproveitando camadas em cache (ex.: pip/npm install
  # quando só o código mudou). Separar build do restart reduz o tempo em que o
  # container fica indisponível: builda a imagem nova (com cache) e só então recria.
  export DOCKER_BUILDKIT="${DOCKER_BUILDKIT:-1}"
  export COMPOSE_DOCKER_CLI_BUILD="${COMPOSE_DOCKER_CLI_BUILD:-1}"
  docker compose -f "$compose_file" build "$@"
  docker compose -f "$compose_file" up -d --no-build "$@"
  # Cache de build acumula em /var/lib/containerd e enche o disco da VM.
  # Limpeza soft: remove cache antigo; mantém ~48h para o próximo deploy.
  if [[ "${SKIP_DOCKER_CLEANUP:-0}" != "1" ]]; then
    local cleanup_script
    cleanup_script="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/docker-cleanup-disk.sh"
    if [[ -x "$cleanup_script" ]] || [[ -f "$cleanup_script" ]]; then
      bash "$cleanup_script" soft || echo "  (aviso) limpeza Docker falhou — disco pode continuar alto"
    fi
  fi
}

# Arquivo onde gravamos o SHA do último deploy de backend bem-sucedido.
LWK_LAST_SHA_FILE="${LWK_LAST_SHA_FILE:-.last_deployed_backend_sha}"

# Padrões de caminho que, se mudarem entre o último deploy e o HEAD atual,
# exigem rodar a etapa de schema (migrations Django + ensures SQL idempotentes).
# Só código de aplicação (views, services, serializers, frontend) NÃO exige schema.
lwk_schema_paths_regex() {
  echo -E '(/migrations/|/management/commands/ensure_|/management/commands/normalizar_|/management/commands/migrate_all_lojas|/management/commands/deploy_app|superadmin/tenant_deploy\.py|management/commands/ensure_all\.py|services/database_schema_service\.py)'
}

# Decide se a etapa de schema (migrate_all_lojas/ensure_all/deploy_app) deve rodar.
# Retorna 0 (rodar) ou 1 (pular). Fail-safe: em qualquer dúvida, roda.
lwk_deve_rodar_schema() {
  # Override manual: FORCE_SCHEMA=1 sempre roda; SKIP_SCHEMA=1 sempre pula.
  if [[ "${FORCE_SCHEMA:-0}" == "1" ]]; then
    echo "  (FORCE_SCHEMA=1) schema será executado"
    return 0
  fi
  if [[ "${SKIP_SCHEMA:-0}" == "1" ]]; then
    echo "  (SKIP_SCHEMA=1) schema será pulado"
    return 1
  fi
  # Sem git disponível → roda por segurança.
  if ! command -v git >/dev/null 2>&1 || ! git rev-parse --git-dir >/dev/null 2>&1; then
    echo "  (git indisponível) schema será executado por segurança"
    return 0
  fi
  local head_sha last_sha
  head_sha="$(git rev-parse HEAD 2>/dev/null || echo '')"
  last_sha=""
  [[ -f "$LWK_LAST_SHA_FILE" ]] && last_sha="$(cat "$LWK_LAST_SHA_FILE" 2>/dev/null || echo '')"
  # Primeiro deploy (sem SHA salvo) ou SHA inválido → roda por segurança.
  if [[ -z "$last_sha" ]] || ! git cat-file -e "${last_sha}^{commit}" 2>/dev/null; then
    echo "  (sem SHA anterior confiável) schema será executado por segurança"
    return 0
  fi
  if [[ "$last_sha" == "$head_sha" ]]; then
    echo "  (nenhum commit novo desde o último deploy) schema será pulado"
    return 1
  fi
  # Há arquivos de schema no diff entre o último deploy e agora?
  if git diff --name-only "$last_sha" "$head_sha" 2>/dev/null | grep -Eq "$(lwk_schema_paths_regex)"; then
    echo "  (mudanças de migration/ensure detectadas) schema será executado"
    return 0
  fi
  echo "  (só código de aplicação desde $last_sha) schema será pulado — deploy rápido"
  return 1
}

# Grava o SHA atual como o último deploy de backend bem-sucedido.
lwk_gravar_sha_deploy() {
  if command -v git >/dev/null 2>&1 && git rev-parse --git-dir >/dev/null 2>&1; then
    git rev-parse HEAD > "$LWK_LAST_SHA_FILE" 2>/dev/null || true
  fi
}

lwk_backend_migrate() {
  local compose_file="$1"
  shift
  local apps=("$@")

  if ! lwk_deve_rodar_schema; then
    echo "=== Etapa de schema pulada (código puro). Use FORCE_SCHEMA=1 para forçar. ==="
    lwk_gravar_sha_deploy
    return 0
  fi

  docker compose -f "$compose_file" exec -T backend python manage.py migrate --noinput
  if [[ ${#apps[@]} -gt 0 ]]; then
    echo "=== Schema pontual: ${apps[*]} ==="
    docker compose -f "$compose_file" exec -T backend python manage.py deploy_app "${apps[@]}"
  else
    echo "=== Schema completo (todas as lojas / apps) ==="
    docker compose -f "$compose_file" exec -T backend python manage.py migrate_all_lojas
    docker compose -f "$compose_file" exec -T backend python manage.py ensure_all
  fi
  lwk_gravar_sha_deploy
}

# lwk_saude no recorte do deploy (aceita o nome com hífen, como no frontend).
lwk_app_e_saude() {
  case "$1" in
    lwk_saude|lwk-saude) return 0 ;;
    *) return 1 ;;
  esac
}

# Sem app: tudo. Com app: Saúde só se o recorte incluir lwk_saude.
lwk_backend_inclui_saude() {
  local app
  [[ $# -eq 0 ]] && return 0
  for app in "$@"; do
    lwk_app_e_saude "$app" && return 0
  done
  return 1
}

# Worker geral fica no ar num deploy só do Saúde, quando o compose tem os workers próprios.
# Sem esses workers (beta), o worker geral é o único e precisa da imagem nova.
lwk_backend_inclui_worker_geral() {
  local compose_file="$1"
  shift
  if [[ $# -eq 0 ]] || lwk_backend_tem_outro_app "$@"; then
    return 0
  fi
  if lwk_compose_tem_worker_saude "$compose_file"; then
    return 1
  fi
  return 0
}

# Há algum app no recorte que não é o Saúde?
lwk_backend_tem_outro_app() {
  local app
  [[ $# -eq 0 ]] && return 0
  for app in "$@"; do
    lwk_app_e_saude "$app" || return 0
  done
  return 1
}

lwk_compose_tem_worker_saude() {
  local compose_file="$1"
  local s
  for s in worker-saude-alertas worker-saude; do
    if docker compose -f "$compose_file" config --services 2>/dev/null | grep -qx "$s"; then
      return 0
    fi
  done
  return 1
}

# API sempre: o gunicorn atende todos os tipos. Workers conforme o recorte.
# Workers do Saúde só entram se o serviço existir neste compose.
lwk_backend_services() {
  local compose_file="$1"
  shift
  local svcs="backend"
  local s
  if lwk_backend_inclui_worker_geral "$compose_file" "$@"; then
    svcs="$svcs worker"
  fi
  if lwk_backend_inclui_saude "$@"; then
    for s in worker-saude-alertas worker-saude; do
      if docker compose -f "$compose_file" config --services 2>/dev/null | grep -qx "$s"; then
        svcs="$svcs $s"
      fi
    done
  fi
  echo "$svcs"
}

lwk_deploy_target() {
  local compose_file="$1"
  local target="$2"
  shift 2
  local apps=("$@")

  case "$target" in
    frontend)
      local fe_svc="frontend"
      local fe_app="${apps[0]:-}"
      case "$fe_app" in
        crm_vendas|crm-vendas) fe_svc="frontend-crm" ;;
        clinica_beleza|clinica-beleza) fe_svc="frontend-clinica" ;;
        salao_cabeleireiro|salao-cabeleireiro) fe_svc="frontend-salao" ;;
        lwk_saude|lwk-saude) fe_svc="frontend-saude" ;;
        financeiro) fe_svc="frontend-financeiro" ;;
      esac
      echo "=== Rebuild só ${fe_svc} ==="
      lwk_compose_up_build "$compose_file" "$fe_svc"
      ;;
    backend)
      # shellcheck disable=SC2207
      local be_svcs=($(lwk_backend_services "$compose_file" "${apps[@]}"))
      echo "=== Rebuild só ${be_svcs[*]} ==="
      lwk_compose_up_build "$compose_file" "${be_svcs[@]}"
      lwk_backend_migrate "$compose_file" "${apps[@]}"
      ;;
    all)
      echo "=== Rebuild frontend + backend + worker (sem infra) ==="
      # shellcheck disable=SC2207
      local all_svcs=($(lwk_backend_services "$compose_file" "${apps[@]}") frontend)
      lwk_compose_up_build "$compose_file" "${all_svcs[@]}"
      lwk_backend_migrate "$compose_file" "${apps[@]}"
      ;;
    infra)
      # shellcheck disable=SC2206
      local infra_svcs=(${INFRA_SERVICES:-evolution})
      echo "=== Rebuild infra: ${infra_svcs[*]} ==="
      lwk_compose_up_build "$compose_file" "${infra_svcs[@]}"
      ;;
    -h|--help|help)
      lwk_deploy_usage
      return 0
      ;;
    *)
      echo "Alvo inválido: $target" >&2
      lwk_deploy_usage >&2
      return 1
      ;;
  esac
}
