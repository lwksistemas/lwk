# Protótipo isolado — Samsung Health Sensor SDK

Pacote `br.com.lwksistemas.saude.sensor.prototipo`. Instala ao lado de `br.com.lwksistemas.saude.descoberta`. Não envia alerta, não fala com a API LWK e não altera o app atual.

O AAR oficial não entra no Git. Baixe o Samsung Health Sensor SDK 1.4.1 com a conta Samsung Developer, aceite a licença e copie o arquivo para:

`app/libs/samsung-health-sensor-api.aar`

No relógio, o modo desenvolvedor do Health Sensor Service precisa estar ligado. Esse modo é só para este teste.

O relógio precisa estar na mesma rede, com depuração por Wi-Fi aberta, para o `adb` instalar o APK.
