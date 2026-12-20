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

lwk_compose_build() {
  local compose_file="$1"
  shift
  export DOCKER_BUILDKIT="${DOCKER_BUILDKIT:-1}"
  export COMPOSE_DOCKER_CLI_BUILD="${COMPOSE_DOCKER_CLI_BUILD:-1}"
  docker compose -f "$compose_file" build "$@"
}

lwk_compose_recriar() {
  local compose_file="$1"
  shift
  docker compose -f "$compose_file" up -d --no-build "$@"
  if [[ "${SKIP_DOCKER_CLEANUP:-0}" != "1" ]]; then
    local cleanup_script
    cleanup_script="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/docker-cleanup-disk.sh"
    if [[ -x "$cleanup_script" ]] || [[ -f "$cleanup_script" ]]; then
      bash "$cleanup_script" soft || echo "  (aviso) limpeza Docker falhou — disco pode continuar alto"
    fi
  fi
}

lwk_compose_up_build() {
  # A tela pode trocar assim que a imagem fica pronta: não abre o banco.
  lwk_compose_build "$@"
  lwk_compose_recriar "$@"
}

# Guarda o id da imagem em execução para voltar se a API nova não responder.
lwk_guardar_imagens() {
  local compose_file="$1"
  local destino="$2"
  shift 2
  local svc cid
  : > "$destino"
  for svc in "$@"; do
    cid="$(docker compose -f "$compose_file" ps -q "$svc" 2>/dev/null || true)"
    if [[ -n "$cid" ]]; then
      docker inspect -f "$svc {{.Config.Image}} {{.Image}}" "$cid" >> "$destino"
    fi
  done
}

lwk_restaurar_imagens() {
  local compose_file="$1"
  local origem="$2"
  shift 2
  local svc nome antigo
  while read -r svc nome antigo; do
    [[ -z "${svc:-}" ]] && continue
    echo "  restaurando $svc"
    docker tag "$antigo" "$nome"
  done < "$origem"
  docker compose -f "$compose_file" up -d --no-build "$@"
}

# 401/403/404 significam que o processo subiu e a autenticação respondeu.
lwk_aguardar_api() {
  local i code
  for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
    code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 3 http://127.0.0.1:8080/api/financeiro/painel/ || true)"
    case "$code" in
      200|401|403|404)
        echo "  API saudável (HTTP $code)"
        return 0
        ;;
    esac
    sleep 2
  done
  echo "  API não ficou saudável"
  return 1
}

# Migrations rodam na imagem nova, com a API atual ainda atendendo.
# Campo removido, model removido ou renomeado exige janela: a versão no ar quebraria.
lwk_migrar_antes_de_subir() {
  local compose_file="$1"
  shift
  local apps=("$@")
  local plano
  if ! lwk_deve_rodar_schema; then
    echo "=== Etapa de schema pulada (código puro). Use FORCE_SCHEMA=1 para forçar. ==="
    return 0
  fi
  echo "=== Plano das migrations, com a API atual ainda no ar ==="
  plano="$(docker compose -f "$compose_file" run --rm --no-deps backend python manage.py migrate --plan 2>&1)"
  printf '%s\n' "$plano"
  if printf '%s\n' "$plano" | grep -Eq 'Remove field|Delete model|Rename field|Rename model'; then
    echo "Esta migration não convive com a API que está no ar."
    echo "Janela de manutenção: backup, parar a API, aplicar a migration, subir a versão nova e testar o retorno."
    return 1
  fi
  echo "=== Aplicando migrations antes de reiniciar a API ==="
  docker compose -f "$compose_file" run --rm --no-deps backend python manage.py migrate --noinput
  if [[ ${#apps[@]} -gt 0 ]]; then
    echo "=== Schema pontual: ${apps[*]} ==="
    docker compose -f "$compose_file" run --rm --no-deps backend python manage.py deploy_app "${apps[@]}"
  else
    echo "=== Schema completo (todas as lojas / apps) ==="
    docker compose -f "$compose_file" run --rm --no-deps backend python manage.py migrate_all_lojas
    docker compose -f "$compose_file" run --rm --no-deps backend python manage.py ensure_all
  fi
}

lwk_publicar_backend() {
  local compose_file="$1"
  shift
  local apps=("$@")
  local be_svcs mapa
  # shellcheck disable=SC2207
  be_svcs=($(lwk_backend_services "$compose_file" "${apps[@]}"))
  mapa="$(mktemp)"
  echo "=== Build de ${be_svcs[*]}, sem tirar a API do ar ==="
  lwk_guardar_imagens "$compose_file" "$mapa" "${be_svcs[@]}"
  lwk_compose_build "$compose_file" "${be_svcs[@]}"
  if ! lwk_migrar_antes_de_subir "$compose_file" "${apps[@]}"; then
    echo "Publicação interrompida. A API em execução não foi substituída."
    rm -f "$mapa"
    return 1
  fi
  echo "=== Trocando a API pela imagem nova ==="
  lwk_compose_recriar "$compose_file" "${be_svcs[@]}"
  if ! lwk_aguardar_api; then
    echo "A API nova não respondeu. Voltando às imagens anteriores."
    lwk_restaurar_imagens "$compose_file" "$mapa" "${be_svcs[@]}"
    rm -f "$mapa"
    return 1
  fi
  rm -f "$mapa"
  lwk_gravar_sha_deploy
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
      lwk_publicar_backend "$compose_file" "${apps[@]}"
      ;;
    all)
      echo "=== API primeiro; a tela geral entra depois que a API responde ==="
      lwk_publicar_backend "$compose_file" "${apps[@]}"
      lwk_compose_up_build "$compose_file" frontend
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
