# Changelog do LWK Saúde

Este arquivo registra o que dá para comprovar no Git, nos APKs locais e na última leitura do relógio. Versões intermediárias que nunca foram commitadas não têm código-fonte recuperável.

Pacote de desenvolvimento: `br.com.lwksistemas.saude.descoberta`.
Pacote comercial aprovado: `br.com.lwksistemas.saude` (ainda não instalado).

## Como ler as situações

- **Desenvolvimento**: código no repositório ou na árvore local.
- **Compilada**: APK gerado, com data e SHA-256.
- **Instalada**: versão vista no aparelho.
- **Homologada**: versão aprovada depois dos testes combinados.
- **Publicada comercialmente**: versão na loja, com a assinatura comercial.

Nenhuma versão do LWK Saúde está homologada nem publicada comercialmente nesta data.

## Relógio

### 0.4.14 — versionCode 30 — desenvolvimento e compilada

- Commit `610b77393`.
- Watchdog periódico independente do callback, com ciclo mínimo de 15 min do WorkManager. O Wear OS pode atrasar esse ciclo.
- Recuperação oficial: flush, cancelamento, novo registro e conferência de medições. Registro bem-sucedido não comprova frequência cardíaca.
- Não reinscreve o listener a cada `EnvioWorker`.
- Comandos ADB de depuração: `TESTE_FLUSH`, `TESTE_CANCELAR`, `TESTE_REGISTRAR`, `TESTE_RECUPERAR`. Ausentes no APK release.
- Bluetooth envia diagnóstico, `versionCode`, pulso, carga, watchdog e fila mesmo sem medição pendente.
- Horário efetivo do sensor de uso vem do `SensorEvent.timestamp`.
- Testes JVM da política: 13 aprovados.
- APK debug SHA-256: `445410c2f53cb916e07eeb376905ed49eb07bc0919393d83677d5e6d4b76035d`.
- APK release SHA-256: `986bcdb18baddcf96f7da9c69ec57bba8c369941edb97c71e5c9ee35a2ff58f0`.
- Backend de produção permanece `90a4a1d6f` até a publicação dos critérios de validade.
- Instalada no SM-L340 em 27/12/2026 às 23:04:53 com `adb install -r`. `firstInstallTime` permaneceu 14/12/2026 08:37:20. Pareamento, limites 40–125 e identificação foram preservados.
- A atualização restabeleceu callbacks e o envio de medições atrasadas. Isso conta como recuperação após a atualização, não como recuperação automática após a carga.
- A recuperação manual por ADB não foi disparada. A homologação do watchdog automático ainda não começou.
- Celular permanece 0.4.6. Backend de produção permanece `90a4a1d6f`.

### 0.4.13 — versionCode 29 — desenvolvimento e compilada

- APK gerado em 27/12/2026 após a correção do reenvio de localização.
- SHA-256 release: `5260f1c85b5b230f074da819e51f244e6ba7099707aa35dbdbe252e7e3af27f6`.
- SHA-256 debug: `4f78abca350d7b1e3946f6bb65b225a360605d09a7f4c854a3b38e667a574089`.
- Certificado de depuração Android, SHA-256 `83278fb760d024c43777c1fa8211c0969cf958d9f3256997c644a658a659ed3e`.
- Cópias em `~/.lwk-saude-versoes/relogio-0.4.13-release.apk` e `relogio-0.4.13-debug.apk`.
- A versionCode 28 foi instalada às 15:28 sobre a 0.4.12, com pareamento e dados locais preservados. A versionCode 29 ainda depende do relógio voltar ao ADB.
- O envio periódico e o envio de medições deixam de mandar de novo a posição já confirmada.
- Fila de 3.000 linhas descarta primeiro medição normal; frequência fora do limite fica em fila própria.
- HTTP 429 respeita Retry-After persistido.
- Tenta `/celular/prioridade/` e, no servidor atual, volta para `/celular/medicoes/`.
- Registra horário e qualidade da mínima e da máxima quando o sensor informa.
- Valor zero continua fora da frequência cardíaca.
- Testes: 166 testes de `lwk_saude` aprovados.
- Backend de produção permanece `9b293abd1`. As rotas novas de prioridade, deduplicação no servidor e diagnóstico ampliado não foram publicadas.

### 0.4.12 — versionCode 27 — instalada antes da 0.4.13

- Sincronização local dos limites cardíacos, Retry-After e diagnóstico de fila.
- APK release SHA-256 `b87ba7229f148335be443e54c0883aa9f6dadc4c4156718d670716f0158862c3`.
- O servidor publicado devolve mínima e máxima, sem versão da configuração.

### 0.4.11 — versionCode 26 — desenvolvimento e compilada, não instalada

- Código no commit `0ed0afaa8`. Correção do alerta no commit `98bf9e54a`.
- APK gerado em 27/12/2026 11:04.
- SHA-256: `b3e5f52adacfd254db8ea62909bcf6a68d395f767bb66f432a0f628182485104`.
- Certificado de depuração Android, SHA-256 `83278fb760d024c43777c1fa8211c0969cf958d9f3256997c644a658a659ed3e`.
- Cópia em `~/.lwk-saude-versoes/relogio-0.4.11-release.apk`.
- Correção em desenvolvimento: o servidor passa a avaliar mínima e máxima válidas do minuto, além do valor representativo.
- Qualidade oficial segue em cada medição do relógio, sem percentual de confiança clínica.
- Qualidade sem contato não confirma a medição.
- O relógio envia versionCode, fabricante e sistema para o diagnóstico em desenvolvimento.
- Testes: 153 testes de `lwk_saude` aprovados.
- Homologação: não homologada. O relógio instalado continua em 0.4.8. A 0.4.10 compilada permanece preservada.

### 0.4.10 — versionCode 25 — desenvolvimento e compilada, não instalada

- Código preservado no commit `216c627ff` da branch `seguranca/lwk-saude-versoes-20261227`.
- APK `relogio-release.apk` gerado em 24/12/2026 22:31:35.
- SHA-256: `bd062353e6c6645baaf2a8fdda903ed2f7b3be2b60fc4d3451ff2746a53fc38c`.
- Assinatura: certificado de depuração Android (`CN=Android Debug`), SHA-256 `83278fb760d024c43777c1fa8211c0969cf958d9f3256997c644a658a659ed3e`.
- Cópia preservada fora do Git em `~/.lwk-saude-versoes/relogio-0.4.10-release.apk`.
- Não está no relógio. A instalação fica bloqueada até apresentar a diferença em relação à 0.4.8.

Alterações acumuladas em relação à 0.4.1 commitada (o Git não guarda um corte por versão intermediária):

- Uma frequência cardíaca por minuto, com mínima e máxima do minuto e chave estável.
- Fila local reduzida e enxugada para caber dois dias nesse ritmo.
- Leitura da qualidade oficial `HeartRateAccuracy` e envio de `diagnostico_fc`.
- Religa os sensores se a frequência ficar parada por 10 minutos.
- Sem Wi-Fi no relógio, frequência, posição e queda seguem pelo aplicativo do celular.
- Confirmação do celular pelos caminhos `/lwk-saude/queda-ok` e `/lwk-saude/envio-ok`.
- Fora da cerca, o envio de posição permanece prioritário; sem GPS novo, não reenvia a última posição guardada.
- HTTP 429 passa a ser tratado como limite de envio, sem nova tentativa imediata na cerca.
- Assinatura de atualização do relógio usa o keystore de depuração, para coincidir com o app já instalado.

### 0.4.9 — sem artefato

Não há código, APK nem registro de instalação desta versão.

### 0.4.8 — versionCode 23 — instalada no SM-L340

- Última leitura ADB: 24/12/2026 20:16:51, Galaxy Watch9 SM-L340.
- Primeira instalação do pacote: 14/12/2026 08:37:20.
- Hash de assinatura visto no `dumpsys`: `7327440c`.
- O código-fonte desta versão nunca entrou no Git.
- Não há APK 0.4.8 guardado. A extração pelo ADB parou em 44% quando o relógio saiu da rede.
- O servidor ainda descreve a 0.4.8 como versão que não grava `HEART_RATE_STATUS` nem `HeartRateAccuracy`.
- Reconstrução a partir do Git: impossível hoje. A 0.4.1 commitada é anterior; a árvore local já é 0.4.10.
- Quando o relógio voltar ao ADB: extrair o APK, guardar cópia, registrar SHA-256 e certificado, e comparar com a 0.4.10. Não atualizar o aplicativo antes dessa comparação.

### 0.4.7 — sem artefato

Não há código, APK nem registro de instalação desta versão.

### 0.4.6 — versionCode 21 — compilada em modo debug, não é a instalada

- APK `relogio-debug.apk` de 19/12/2026.
- SHA-256: `c62f8efe957996ca62b6ae6ad1a53b8b2466b39112a96ca7ddb87ebd55a62607`.
- Não substitui a 0.4.8 instalada.

### 0.4.2 a 0.4.5 — sem artefato

Não há código, APK nem registro de instalação destas versões.

### 0.4.1 — versionCode 16 — última versão do relógio no Git `main` antes desta regularização

- Commit `40ca6e5f4` de 18/12/2026: o relógio e o Samsung Health passam a enviar a atividade do dia.
- Só o módulo do relógio estava rastreado. Celular, ponte e wrapper Gradle ficaram fora do Git.

## Celular

### 0.4.7 — versionCode 13 — desenvolvimento e compilada

- Commit `610b77393`.
- Encaminha o diagnóstico Bluetooth sem substituir o horário original do relógio.
- Acrescenta `relogio_enviado_em`, `celular_recebido_em` e `celular_encaminhado_em`.
- APK debug gerado em 27/12/2026.
- SHA-256: `cdd8fe380db563fd88f8c1e4023222340ed05c90f29603a8e9521add4d696587`.
- Ainda não instalada no celular de desenvolvimento.

### 0.4.6 — versionCode 12 — desenvolvimento e compilada

- Código local do aplicativo do celular, antes fora do Git.
- APK `app-debug.apk` gerado em 24/12/2026 22:30:36.
- SHA-256: `bcd93ead6f5b98ec02f8ecd2624c5151c1b494aebd4b2f7c4258a19c0eba6b8e`.
- Cópia preservada fora do Git em `~/.lwk-saude-versoes/celular-0.4.6-debug.apk`.
- Funções atuais: Health Connect, pareamento, ponte com o relógio, relatório e privacidade local do teste.

## Servidor

Commits já em `main` depois da 0.4.1 do relógio:

- `206a6d7b0` o resumo deixa de tratar o relógio fora do pulso como em dia.
- `839589e87` não apaga batimento que encerrou uma ocorrência.
- `72386519b` guarda uma frequência cardíaca por minuto.
- `49aa9ce4a` módulo de frequência cardíaca com relatório para o médico.
- `2b4b7c3b5` um valor por minuto na série de frequência cardíaca.
- `993e980d7` relatório médico de frequência cardíaca.
- `d03a6ba33` ajustes funcionais do monitoramento cardíaco.
- `50c1c5a38` botão no WhatsApp de teste, com volta ao texto se o envio falhar.
- `f392191d7` botão em todos os alertas do WhatsApp.

Alteração commitada na branch de segurança, ainda não publicada:

- Commit `5e35c67ad`: avisos `sem_localizacao` e `localizacao_ok` passam a levar o último local conhecido.
- O link de localização no WhatsApp também entra em `voltou_area`, `sem_localizacao` e `localizacao_ok`.

## Protótipo Sensor SDK

- Pacote isolado `br.com.lwksistemas.saude.sensor.prototipo`.
- Código no commit `c7ac8400b`, sem o AAR oficial e sem instalação no relógio.
- Não envia alerta e não fala com a API.

## O que esta regularização não faz

- Não atualiza o relógio.
- Não publica páginas legais.
- Não gera chave comercial nova.
- Não altera produção, limites cardíacos, alertas, históricos nem relatórios.
