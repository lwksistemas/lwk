# Controle de versões do LWK Saúde

Objetivo: impedir nova divergência entre código, APK, aparelho e Git.

## Situações obrigatórias

Cada linha do registro distingue:

| Situação | Significado |
|---|---|
| Desenvolvimento | Código atual, commitado ou ainda local |
| Compilada | APK ou AAB gerado, com data e SHA-256 |
| Instalada | Versão lida no aparelho por ADB ou pelo próprio app |
| Homologada | Versão aprovada depois dos testes combinados |
| Publicada comercialmente | Versão na loja, com a assinatura comercial |

Uma versão pode estar compilada e não instalada. Outra pode estar instalada e não ter código no Git. O registro precisa dizer isso.

## Campos de cada versão

- Número da versão (`versionName`)
- `versionCode`
- Commit correspondente, ou a declaração de que o código não foi commitado
- Data de compilação
- SHA-256 do APK ou AAB
- Ambiente: desenvolvimento, homologação ou produção
- Changelog
- Resultado dos testes
- Situação da distribuição
- Certificado de assinatura, quando o APK existir

## Procedimento

1. Alterar o código e subir `versionCode` e `versionName` juntos.
2. Commitar o código daquela versão antes de instalar no aparelho.
3. Compilar e registrar SHA-256, data e certificado.
4. Rodar os testes disponíveis e anotar o resultado.
5. Só então instalar, e só no ambiente autorizado.
6. Ler de novo a versão no aparelho e gravar a situação **instalada**.
7. Homologar e publicar são atos separados, com revisão.

O script `mobile/lwk-saude-descoberta/registrar-versao.sh` grava o registro local em `~/.lwk-saude-versoes/`, fora do Git. APK, AAB, keystore, senha e AAR da Samsung não entram no repositório.

## Registro atual — 27/12/2026

| Artefato | Versão | versionCode | Situação | Commit | Compilação | SHA-256 | Ambiente | Distribuição |
|---|---|---|---|---|---|---|---|---|
| Relógio no Git `main` antes desta branch | 0.4.1 | 16 | Desenvolvimento antigo | `40ca6e5f4` | Não há APK desta versão | — | Desenvolvimento | Não instalada |
| Relógio no SM-L340 | 0.4.14 | 30 | Instalada | `610b77393` | Atualização no aparelho em 27/12/2026 23:04:53 | debug `445410c2f53cb916e07eeb376905ed49eb07bc0919393d83677d5e6d4b76035d` | Aparelho de teste | Recuperação após atualização observada; watchdog automático ainda não homologado |
| Relógio local | 0.4.14 | 30 | Desenvolvimento e compilada | `610b77393` | 27/12/2026 22:54 debug; 22:58 release | debug `445410c2f53cb916e07eeb376905ed49eb07bc0919393d83677d5e6d4b76035d`; release `986bcdb18baddcf96f7da9c69ec57bba8c369941edb97c71e5c9ee35a2ff58f0` | Máquina local | Instalada em modo debug, não homologada |
| Relógio local | 0.4.10 | 25 | Compilada e preservada | `216c627ff` | 24/12/2026 22:31:35 | `bd062353e6c6645baaf2a8fdda903ed2f7b3be2b60fc4d3451ff2746a53fc38c` | Máquina local | Não instalada |
| Relógio local | 0.4.11 | 26 | Desenvolvimento e compilada | `0ed0afaa8` | 27/12/2026 11:04 | `b3e5f52adacfd254db8ea62909bcf6a68d395f767bb66f432a0f628182485104` | Máquina local | Não instalada, não homologada |
| Celular local | 0.4.7 | 13 | Desenvolvimento e compilada | `610b77393` | 27/12/2026 22:53 | `cdd8fe380db563fd88f8c1e4023222340ed05c90f29603a8e9521add4d696587` | Máquina local | Não instalada |
| Celular local | 0.4.6 | 12 | Desenvolvimento e compilada | `216c627ff` | 24/12/2026 22:30:36 | `bcd93ead6f5b98ec02f8ecd2624c5151c1b494aebd4b2f7c4258a19c0eba6b8e` | Máquina local | App de descoberta |
| Relógio debug antigo | 0.4.6 | 21 | Compilada | Sem código correspondente no Git | 19/12/2026 | `c62f8efe957996ca62b6ae6ad1a53b8b2466b39112a96ca7ddb87ebd55a62607` | Máquina local | Não instalada |
| Pacote comercial | — | — | Não compilado | — | — | — | — | Não publicado |
| Protótipo Sensor SDK | — | — | Desenvolvimento | `c7ac8400b` | Sem AAR, sem APK | — | Máquina local | Não instalado |

Assinatura da 0.4.10 compilada: certificado de depuração Android, SHA-256 `83278fb760d024c43777c1fa8211c0969cf958d9f3256997c644a658a659ed3e`. A chave comercial permanece fora deste fluxo.

Testes de 27/12/2026: `manage.py check` sem erro novo do LWK Saúde; 195 testes de `lwk_saude` aprovados; 13 testes JVM da política do watchdog da 0.4.14 aprovados. Backend de produção permanece `90a4a1d6f`.

## Diagnóstico técnico

Hoje o diagnóstico já devolve `versao_app` de cada aparelho. Ainda não devolve `versionCode`, commit, SHA-256 do APK, ambiente nem situação de distribuição.

Recomendação: incluir esses campos no diagnóstico depois da homologação, em etapa própria. Esta regularização não altera o diagnóstico de produção.

Campos sugeridos para a etapa seguinte:

- `versao_app` (já existe)
- `version_code`
- `commit_app`, se o app passar a enviar
- `ambiente`
- `situacao_distribuicao`

SHA-256 do APK e certificado ficam no registro de compilação, não no dado de saúde da pessoa.

## O que não entra no Git

- Keystore comercial e senhas
- APK e AAB
- `local.properties`
- AAR do Samsung Health Sensor SDK
- Dados pessoais de monitoramento
