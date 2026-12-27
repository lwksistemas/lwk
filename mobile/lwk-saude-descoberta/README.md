# LWK Saúde — aplicativo de descoberta

Pacote `br.com.lwksistemas.saude.descoberta` no celular e no relógio. O Wearable Data Layer exige o mesmo pacote e a mesma assinatura nos dois.

Este é o aplicativo de desenvolvimento em uso no Galaxy Watch. O pacote comercial aprovado é `br.com.lwksistemas.saude` e ainda não está instalado.

## O que o par faz hoje

- Relógio: Health Services lê frequência cardíaca, passos, calorias, distância, andares, elevação e queda, e envia à API `https://api.lwksistemas.com.br`.
- Sem Wi-Fi no relógio, frequência, posição e queda seguem pelo aplicativo do celular.
- Celular: Health Connect, pareamento por QR e ponte com o relógio.
- Localização só entra quando o responsável autoriza no painel.
- A versão do relógio em desenvolvimento local é 0.4.10 (`versionCode` 25). A versão instalada no SM-L340, na última leitura, é 0.4.8 (`versionCode` 23). Não atualizar o relógio antes de comparar as duas.

O changelog e o registro de versões estão em `docs/lwk-saude/`.

## Como gerar

Precisa de JDK 17 ou mais novo e do Android SDK 36.

```bash
./gradlew :relogio:assembleRelease
./gradlew :app:assembleDebug
bash registrar-versao.sh desenvolvimento
```

`local.properties`, APK, AAB e keystore ficam fora do Git.

## Instalação no relógio

`instalar-relogio.sh` usa a depuração por Wi-Fi. Não execute esse script enquanto a 0.4.8 instalada ainda não tiver sido extraída e comparada com a 0.4.10.
