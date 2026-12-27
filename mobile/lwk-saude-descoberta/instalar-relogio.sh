#!/usr/bin/env bash
# Instala o app LWK Saúde no Galaxy Watch pela Depuração por Wi-Fi.
# Uso: bash instalar-relogio.sh
# No relógio: Opções do desenvolvedor > Depuração ADB e Depuração por Wi-Fi ligadas.
set -u
ADB="$HOME/android-tools/sdk/platform-tools/adb"
RAIZ="$(cd "$(dirname "$0")" && pwd)"
APK_RELEASE="$RAIZ/relogio/build/outputs/apk/release/relogio-release.apk"
APK_DEBUG="$RAIZ/relogio/build/outputs/apk/debug/relogio-debug.apk"
if [ -f "$APK_RELEASE" ]; then APK="$APK_RELEASE"; else APK="$APK_DEBUG"; fi
PACOTE="br.com.lwksistemas.saude.descoberta"

servico() { "$ADB" mdns services 2>/dev/null | grep "$1" | awk '{print $3}' | tail -1; }
alcanca() { timeout 2 bash -c "cat < /dev/null > /dev/tcp/${1%:*}/${1#*:}" 2>/dev/null; }

echo "1) Procurando o relógio na rede (deixe a tela de Depuração por Wi-Fi aberta)..."
CONEXAO=""
for _ in $(seq 1 60); do
  CONEXAO="$(servico _adb-tls-connect)"
  if [ -n "$CONEXAO" ] && alcanca "$CONEXAO"; then break; fi
  CONEXAO=""
  sleep 2
done
if [ -z "$CONEXAO" ]; then
  echo "O computador não alcança o relógio. Confira se os dois estão no mesmo Wi-Fi,"
  echo "deixe o relógio no carregador com a tela ligada e desligue o Bluetooth do celular."
  exit 1
fi
echo "   Relógio encontrado em $CONEXAO"

if ! "$ADB" connect "$CONEXAO" 2>&1 | grep -q "connected"; then
  echo "2) No relógio, toque em 'Parear novo dispositivo' e digite o código aqui, rápido."
  read -r -p "   Código de 6 dígitos: " CODIGO
  PAREAR="$(servico _adb-tls-pairing)"
  if [ -z "$PAREAR" ]; then echo "Tela de pareamento não encontrada. Tente de novo."; exit 1; fi
  "$ADB" pair "$PAREAR" "$CODIGO" || exit 1
  sleep 2
  CONEXAO="$(servico _adb-tls-connect)"
  "$ADB" connect "$CONEXAO" || exit 1
fi

echo "3) Instalando o app no relógio..."
"$ADB" -s "$CONEXAO" install -r "$APK" || exit 1
"$ADB" -s "$CONEXAO" shell am start -n "$PACOTE/.RelogioActivity" >/dev/null
echo "Pronto. O app LWK Saúde abriu no relógio. Pode voltar a ligar o Bluetooth do celular."
