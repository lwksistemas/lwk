#!/usr/bin/env bash
# Registra versão, versionCode, commit, data, SHA-256 e ambiente.
# Não copia keystore, senha nem APK para o Git.
set -euo pipefail
RAIZ="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$RAIZ/../.." && pwd)"
DEST="${LWK_SAUDE_VERSOES:-$HOME/.lwk-saude-versoes}"
mkdir -p "$DEST"
AMBIENTE="${1:-desenvolvimento}"
REGISTRO="$DEST/registro.jsonl"

versao_gradle() {
  local arquivo="$1"
  local nome codigo
  nome="$(awk -F'"' '/versionName/{print $2; exit}' "$arquivo")"
  codigo="$(awk '/versionCode/{gsub(/[^0-9]/, "", $3); print $3; exit}' "$arquivo")"
  printf '%s %s\n' "$nome" "$codigo"
}

sha_apk() {
  local apk="$1"
  if [ -f "$apk" ]; then sha256sum "$apk" | awk '{print $1}'; else printf ''; fi
}

data_apk() {
  local apk="$1"
  if [ -f "$apk" ]; then date -r "$apk" '+%Y-%m-%d %H:%M:%S'; else printf ''; fi
}

AGORA="$(date '+%Y-%m-%d %H:%M:%S')"

registrar() {
  local artefato="$1" gradle="$2" apk="$3" situacao="$4"
  local nome codigo sha data commit
  read -r nome codigo <<<"$(versao_gradle "$gradle")"
  sha="$(sha_apk "$apk")"
  data="$(data_apk "$apk")"
  commit="$(git -C "$REPO" log -1 --format=%h -- "$gradle" 2>/dev/null || true)"
  commit="${commit:-sem-commit}"
  printf '{"quando":"%s","artefato":"%s","versao":"%s","versionCode":"%s","commit":"%s","compilado_em":"%s","sha256":"%s","ambiente":"%s","situacao":"%s"}\n' \
    "$AGORA" "$artefato" "$nome" "$codigo" "$commit" "$data" "$sha" "$AMBIENTE" "$situacao" >> "$REGISTRO"
  echo "$artefato $nome ($codigo) commit=$commit situacao=$situacao sha256=${sha:-sem-apk}"
}

registrar "relogio" "$RAIZ/relogio/build.gradle.kts" \
  "$RAIZ/relogio/build/outputs/apk/release/relogio-release.apk" "compilada"
registrar "celular" "$RAIZ/app/build.gradle.kts" \
  "$RAIZ/app/build/outputs/apk/debug/app-debug.apk" "compilada"

echo "Registro em $REGISTRO"
