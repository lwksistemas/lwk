# Manual: criar o servidor da Evolution API

Este manual explica como a LWK usa a Evolution API, por que ela fica em um servidor separado e como criar esse servidor do zero. A versão em PDF é [Manual-criar-servidor-evolution.pdf](Manual-criar-servidor-evolution.pdf).

Público: quem opera a infraestrutura da LWK. O uso do WhatsApp na loja (QR Code, envio, confirmação) continua em [WHATSAPP_EVOLUTION.md](../WHATSAPP_EVOLUTION.md). A regra de não guardar conversas está em [PADRAO_EVOLUTION_API.md](../PADRAO_EVOLUTION_API.md).

## 1. O que a Evolution faz na LWK

A Evolution API é a ponte entre o WhatsApp do celular da loja e os aplicativos da LWK. Ela fala o protocolo do WhatsApp Web (Baileys), mantém a sessão pareada e entrega eventos para a API.

Ela **não** é o ERP, **não** é o banco das lojas e **não** é o arquivo das conversas.

| Peça | Onde fica | Função |
|---|---|---|
| Site e apps | `lwksistemas.com.br` | Telas da clínica, CRM, saúde e financeiro |
| API LWK | `api.lwksistemas.com.br` | Regras de negócio, envio, webhook |
| Evolution comercial | `evolution.lwksistemas.com.br` | WhatsApp das lojas (clínica, CRM e demais apps comerciais) |
| Evolution Saúde | `evolution.lwksistemas.com.br/saude/` | WhatsApp exclusivo do LWK Saúde |
| Celular da loja | WhatsApp → Aparelhos conectados | Dono da conversa; o histórico permanece no aparelho |

Cada loja tem uma instância própria, no formato `lwk_loja_{id}`. Se o nome travar, o sistema pode criar `lwk_loja_{id}_{sufixo}`. Um número de WhatsApp atende uma loja.

### Fluxo de uma mensagem

```
Loja pede envio
    → API LWK (Django)
        → Evolution (HTTPS + chave)
            → WhatsApp
                → celular do destinatário

Celular responde
    → WhatsApp
        → Evolution
            → POST https://api.lwksistemas.com.br/api/whatsapp/evolution/webhook/
                → API valida a chave, a instância, o horário e a duplicidade
                    → o app da loja aplica só a regra dele
```

O envio sai da API. A resposta volta pelo webhook. A Evolution só transporta.

### O que acontece quando a loja conecta o WhatsApp

1. Na tela **Configurações → WhatsApp**, a loja escolhe WhatsApp Web (QR).
2. A API cria ou reabre a instância `lwk_loja_{id}` na Evolution.
3. A Evolution devolve o QR Code.
4. A pessoa lê o QR no celular: WhatsApp → Dispositivos conectados.
5. A Evolution avisa a API que a sessão abriu (`CONNECTION_UPDATE`).
6. A API grava o webhook da instância, apontando para a API pública.
7. A loja marca o WhatsApp como ativo e salva.

Sem o webhook, o envio pode funcionar e a confirmação de agenda deixa de chegar.

## 2. Por que o servidor precisa ser separado

A Evolution começou no mesmo servidor do ERP, usando o Postgres e o Redis da LWK. Isso misturava dois trabalhos diferentes na mesma máquina e nos mesmos bancos.

Hoje a produção usa a VM **whatsappnova** (`BV2-4-100`, 2 vCPU, 4 GB, 100 GB), IP `169.150.0.111`, domínio `evolution.lwksistemas.com.br`. O ERP continua em `lwksistemas-nova` (`201.23.81.50`). A mídia já seguia o mesmo critério, em servidor próprio.

O servidor separado existe por estes motivos:

### 2.1 Carga contínua, diferente da API

A API da LWK atende pedidos e devolve a resposta. A Evolution mantém uma sessão viva por loja: WebSocket com o WhatsApp, reconexão, QR, recibo de entrega e criptografia Signal. Essa carga fica ligada o dia inteiro, mesmo sem ninguém usando a tela.

Se essa carga divide CPU e memória com Gunicorn, Postgres do ERP, Redis, workers e os frontends, um pico de WhatsApp atrasa o login, a agenda e o financeiro.

### 2.2 Falha do WhatsApp não pode derrubar o ERP

Queda de sessão, loop de reconexão, log excessivo ou disco cheio na Evolution são problemas de WhatsApp. No servidor compartilhado, o mesmo disco, a mesma memória e o mesmo Docker atendem o ERP. Separar a VM faz a falha ficar no WhatsApp.

O caminho inverso também vale: publicar a API, rebuildar frontend ou reiniciar o Postgres do ERP não pode derrubar as sessões das lojas. Por isso o deploy de produção (`deploy-prod-magalu.sh`) não recria a Evolution. Evolution se publica com o alvo `infra`, e só quando a mudança é dela.

### 2.3 Banco e Redis próprios

A Evolution precisa guardar instância, credencial, webhook e chaves Signal. Essas chaves no Redis **não têm prazo**. Se o Redis for o mesmo do ERP, com política de cache LRU, uma chave de sessão pode ser descartada. Aí o WhatsApp deixa de descriptografar e a loja precisa ler o QR de novo.

No servidor separado:

- Postgres 18 só da Evolution
- Redis 7.4 só da Evolution, com `volatile-lru` (só chave com prazo pode sair) e AOF
- volume próprio das sessões Baileys (`/evolution/instances`)

O ERP continua com o Postgres e o Redis dele. Os dois lados não compartilham senha, volume nem conexão.

### 2.4 Superfície de segurança menor

A chave da Evolution (`AUTHENTICATION_API_KEY` / `EVOLUTION_API_KEY`) abre todas as instâncias daquele serviço. No servidor dedicado, as portas 8080, 5432 e 6379 ficam só em `127.0.0.1`. Na internet entram apenas 22, 80 e 443, com nginx e TLS.

O webhook da API só aceita evento com a chave certa. Sem chave, a resposta é 401.

### 2.5 Ambientes e produtos não se misturam

O nome da instância depende do id da loja. Produção e beta com a mesma Evolution misturam `lwk_loja_{id}` e uma limpeza pode apagar o WhatsApp do ambiente errado.

Por isso:

- produção usa `evolution.lwksistemas.com.br`
- beta usa a Evolution do próprio servidor beta (`201.54.18.213`)
- `EVOLUTION_DEDICATED=true` nos dois ambientes

Na mesma VM de produção existem **dois serviços**, ainda separados entre si:

| Serviço | Pasta | Porta local | URL | Uso |
|---|---|---|---|---|
| Evolution 01 comercial | `/opt/evolution` | 8080 | `https://evolution.lwksistemas.com.br` | Lojas comerciais |
| Evolution 02 Saúde | `/opt/evolution-saude` | 8090 | `https://evolution.lwksistemas.com.br/saude/` | LWK Saúde |

Cada um tem Compose, Postgres, Redis, volume, chave e webhook próprios. O nginx só encaminha `/saude/` para a 8090. Um alerta de saúde não disputa a mesma fila, o mesmo banco nem a mesma chave das lojas comerciais.

### 2.6 A comunicação já é por HTTPS público

A API chama a Evolution pela URL pública. A Evolution devolve o evento para a API pública. Separar a VM não exige rede Docker comum. O backend só precisa de:

```env
EVOLUTION_API_URL=https://evolution.lwksistemas.com.br
EVOLUTION_API_KEY=<mesma AUTHENTICATION_API_KEY da Evolution comercial>
EVOLUTION_DEDICATED=true
EVOLUTION_SAUDE_API_URL=https://evolution.lwksistemas.com.br/saude
EVOLUTION_SAUDE_API_KEY=<chave da Evolution Saúde>
```

A URL do webhook **não** usa o site `lwksistemas.com.br`. Usa a API: `https://api.lwksistemas.com.br/api/whatsapp/evolution/webhook/`.

## 3. Situação atual (produção)

Conferido em 23/12/2026:

| Item | Valor |
|---|---|
| DNS `evolution.lwksistemas.com.br` | `169.150.0.111` |
| Evolution comercial | versão `2.3.8`, `clientName=evolution` |
| Evolution Saúde | versão `2.3.8`, `clientName=evolution_saude` |
| API e site | `201.23.81.50` |
| Imagem | `evoapicloud/evolution-api:v2.3.8`, fixada por digest |
| Compose comercial | `deploy/evolution/docker-compose.yml` |
| Compose Saúde | `deploy/evolution-saude/docker-compose.yml` |

Não atualizar para 2.4.x sem análise: a licença passa a exigir ativação.

No `docker-compose.prod.yml` o serviço antigo da Evolution permanece comentado, para um deploy do ERP não recriar a instância que compartilhava o banco da LWK.

## 4. O que o servidor novo precisa ter

### 4.1 Máquina

Para a Evolution comercial da LWK, a referência atual é:

- Ubuntu 24.04 LTS
- 2 vCPU, 4 GB RAM, 100 GB disco
- IP público
- Docker Engine + plugin Compose
- nginx + Certbot
- firewall: 22, 80 e 443 abertos; 8080, 5432, 6379 e 8090 fechados para fora

A VM de 4 GB comporta dezenas de instâncias. Cada sessão conectada consome memória o tempo todo.

### 4.2 Arquivos do repositório

| Arquivo | Uso |
|---|---|
| `deploy/evolution/01-setup-vm.sh` | Docker, nginx, Certbot, firewall |
| `deploy/evolution/docker-compose.yml` | Evolution + Postgres + Redis + host-metrics |
| `deploy/evolution/mascarar-log.js` | Filtro do log: corta texto, nome, telefone, mídia e chave |
| `deploy/evolution/.env.example` | Modelo do `.env` |
| `deploy/evolution/nginx-evolution.conf` | Proxy TLS, WebSocket, `/saude/`, métricas |
| `deploy/evolution/02-migrar-dados.sh` | Só quando já existem sessões no servidor antigo |
| `deploy/evolution/vigia-evolution.sh` | Situação a cada 15 s |
| `deploy/evolution/vigia-redis.sh` | Memória, AOF e chaves de sessão |
| `deploy/evolution/manutencao-semanal.sh` | Cache vencido, conversas gravadas, crescimento |
| `deploy/evolution-saude/` | Segundo serviço, só LWK Saúde |

### 4.3 Variáveis obrigatórias da Evolution

A imagem oficial grava conversa se as variáveis ficarem no padrão. No Compose da LWK elas já vêm explícitas:

```env
DATABASE_SAVE_DATA_INSTANCE=true
DATABASE_SAVE_DATA_NEW_MESSAGE=false
DATABASE_SAVE_MESSAGE_UPDATE=false
DATABASE_SAVE_DATA_HISTORIC=false
DATABASE_SAVE_DATA_CONTACTS=false
DATABASE_SAVE_DATA_CHATS=false
DATABASE_SAVE_DATA_LABELS=false
```

`DATABASE_SAVE_DATA_INSTANCE=true` mantém a sessão. As demais ficam `false` para a Evolution continuar só como ponte.

Redis da Evolution comercial: `maxmemory 256mb`, política `volatile-lru`, AOF a cada segundo. As chaves `evolution:instance:*` não podem ser apagadas.

## 5. Criar o servidor comercial do zero

Use este roteiro para uma VM nova, ainda sem loja conectada. Se já existem sessões em outro servidor, depois do passo 6 siga a migração da seção 7.

Faça em horário de pouco movimento. Não use produção para teste de WhatsApp do beta.

### 5.1 Preparar a VM

No computador de quem opera, a partir do repositório:

```bash
scp -r deploy/evolution/* ubuntu@IP_DA_VM:/tmp/evolution/
ssh ubuntu@IP_DA_VM
sudo mkdir -p /opt/evolution
sudo chown ubuntu:ubuntu /opt/evolution
cp /tmp/evolution/* /opt/evolution/
cd /opt/evolution
bash 01-setup-vm.sh
```

Saia e entre de novo no SSH para o grupo `docker` valer.

O script instala Docker, nginx, Certbot e o firewall. Não abra 8080, 5432 nem 6379 no UFW.

### 5.2 Preencher o `.env`

```bash
cd /opt/evolution
cp .env.example .env
openssl rand -base64 24   # use como PG_PASS
nano .env
```

Preencha:

- `EVOLUTION_API_KEY` — chave forte. Na primeira instalação, gere uma nova. Se estiver substituindo o servidor atual, use **exatamente** a mesma chave que já está em `/opt/lwk-erp/.env` no servidor da API (`EVOLUTION_API_KEY`).
- `PG_PASS` — senha nova do Postgres desta VM. Não reutilize a senha do banco do ERP.

O `.env` real não entra no Git.

### 5.3 DNS, nginx e HTTPS

1. Crie o registro A de `evolution.lwksistemas.com.br` (ou do domínio novo) apontando para o IP público da VM.
2. Instale o site:

```bash
sudo cp /opt/evolution/nginx-evolution.conf /etc/nginx/sites-available/evolution
sudo ln -sf /etc/nginx/sites-available/evolution /etc/nginx/sites-enabled/evolution
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d evolution.lwksistemas.com.br
```

O nginx encaminha `/` para `127.0.0.1:8080` e mantém o WebSocket com tempo longo (3600 s). Sem isso, a sessão do WhatsApp cai.

### 5.4 Subir os containers

```bash
cd /opt/evolution
docker compose up -d
docker compose ps
```

Espere Postgres e Redis `healthy` e a Evolution `Up`.

Teste local na VM:

```bash
curl -s http://127.0.0.1:8080/
```

A resposta deve trazer `"version":"2.3.8"` e a mensagem de que a Evolution está no ar.

Teste público, sem chave:

```bash
curl -s https://evolution.lwksistemas.com.br/
```

A mesma versão precisa aparecer. Chamada com chave (não cole a chave em chamado, print ou log):

```bash
curl -s -H "apikey: $EVOLUTION_API_KEY" https://evolution.lwksistemas.com.br/instance/fetchInstances
```

Num servidor novo a lista vem vazia. Isso é o esperado.

### 5.5 Ligar a API da LWK

No servidor da API (`/opt/lwk-erp/.env`):

```env
EVOLUTION_API_URL=https://evolution.lwksistemas.com.br
EVOLUTION_API_KEY=<a mesma chave da Evolution>
EVOLUTION_WEBHOOK_URL=https://api.lwksistemas.com.br/api/whatsapp/evolution/webhook/
EVOLUTION_DEDICATED=true
```

Reinicie só o necessário para a API ler o ambiente (deploy de backend pelo script oficial). Não recrie a Evolution nesse passo.

Depois, registre os webhooks das lojas já existentes:

```bash
ssh deploy@201.23.81.50 'docker exec lwk-erp-backend-1 python manage.py ensure_evolution_webhooks'
```

### 5.6 Primeira loja

1. Abra a loja de teste combinada, nunca uma loja real de cliente para o primeiro pareamento.
2. Vá em **Configurações → WhatsApp**.
3. Escolha WhatsApp Web (QR) e gere o QR.
4. Leia no celular.
5. Confirme status conectado.
6. Envie uma mensagem de teste.
7. Se o app recebe resposta (confirmação de agenda, alerta), peça uma resposta e confira o webhook.

Cada loja nova repete esse pareamento. O servidor em si não se recria a cada loja: cria-se só a instância `lwk_loja_{id}`.

## 6. Criar o segundo serviço (LWK Saúde)

A Evolution Saúde mora na **mesma VM**, em outro Compose. Não reutilize o Postgres, o Redis, o volume nem a chave da Evolution comercial.

```bash
sudo mkdir -p /opt/evolution-saude
# copiar deploy/evolution-saude/* para /opt/evolution-saude
cd /opt/evolution-saude
# criar .env próprio: EVOLUTION_API_KEY e PG_PASS diferentes dos da comercial
docker compose -p evolution-saude up -d
curl -s http://127.0.0.1:8090/
curl -s https://evolution.lwksistemas.com.br/saude/
```

A resposta pública deve trazer `clientName=evolution_saude`.

No `.env` da API:

```env
EVOLUTION_SAUDE_API_URL=https://evolution.lwksistemas.com.br/saude
EVOLUTION_SAUDE_API_KEY=<chave da Evolution Saúde>
EVOLUTION_SAUDE_LOJAS=todas
```

`EVOLUTION_SAUDE_LOJAS` vazio deixa todas as contas na Evolution comercial. `"todas"` ou uma lista de ids manda o LWK Saúde para o serviço 02.

O nginx já tem `location /saude/` apontando para `127.0.0.1:8090`. O webhook continua o mesmo endereço da API; a chave recebida diz se o evento veio da comercial ou da Saúde. Evento da Evolution errada para aquela conta é ignorado.

## 7. Trocar de servidor sem pedir QR de novo

Quando já existem lojas conectadas, copiam-se **três** coisas. Faltar uma delas obriga a ler o QR outra vez.

1. Banco Postgres `evolution` (instâncias e credenciais)
2. Volume `/evolution/instances` (sessão Baileys)
3. Redis com as chaves `evolution:instance:*` (chaves Signal)

O script `deploy/evolution/02-migrar-dados.sh` cobre banco e volume de instâncias. Ele foi escrito para a troca do ERP (`201.23.81.50`) para a VM `169.150.0.111`. Antes de usar de novo, ajuste origem, destino e nomes dos containers. Rode na máquina que já entra por SSH nos dois servidores.

O Redis também precisa ir junto. Sem as chaves Signal, a sessão até “conecta” e a mensagem falha na descriptografia.

Ordem segura:

1. Subir a VM nova (seção 5), ainda sem virar o DNS se o domínio for o mesmo.
2. Copiar banco, sessões e Redis.
3. Conferir instâncias e `connectionStatus`.
4. Só então apontar o DNS.
5. Regravar webhooks (`ensure_evolution_webhooks`).
6. Manter o servidor antigo no ar até haver confiança. O rollback é voltar o DNS.

Não desligue o servidor antigo no mesmo minuto da troca.

## 8. O que conferir depois de criar

| Checagem | Resultado esperado |
|---|---|
| `GET https://evolution.lwksistemas.com.br/` | 200, versão `2.3.8` |
| `GET https://evolution.lwksistemas.com.br/saude/` | 200, `clientName=evolution_saude` |
| DNS | IP da VM da Evolution, não o IP da API |
| Portas 8080/5432/6379/8090 na internet | fechadas |
| Postgres e Redis da Evolution | containers próprios, healthy |
| `DATABASE_SAVE_DATA_NEW_MESSAGE` e chats | `false` |
| Tabelas `Message`, `Chat`, `Contact` | vazias |
| API `EVOLUTION_API_URL` | URL pública da Evolution |
| Webhook | `https://api.lwksistemas.com.br/api/whatsapp/evolution/webhook/` |
| Webhook sem chave | 401 |
| Loja de teste | QR, conectado, envio, webhook |
| Superadmin → Capacidade | VM `whatsappnova` com métricas |

No Superadmin, a página de capacidade lê `host-metrics` e o vigia da VM. Para isso, `CAPACIDADE_HOST_TOKEN` no `.env` da Evolution precisa ser o mesmo token usado pela API.

## 9. Operação do dia a dia

- Recriar só a Evolution comercial: `docker compose up -d --no-deps evolution` em `/opt/evolution`.
- Recriar só a Evolution Saúde: `docker compose -p evolution-saude up -d --no-deps evolution` em `/opt/evolution-saude`.
- Logs: teto de 100 MB por container (5 × 20 MB). A saída passa por `mascarar-log.js`; `LOG_LEVEL=ERROR` sozinho ainda deixa texto de mensagem no log.
- Vigia: cron a cada minuto; o script confere a cada 15 s e grava `/var/lib/evolution-vigia/servicos.json`.
- Manutenção: domingo 04:00 UTC. Limpa cache `IsOnWhatsapp` com mais de 7 dias e alerta se voltar a gravar conversa.
- Backup: `pg_dump` do banco `evolution`, cópia do volume de instâncias e do Redis. Sem os três, o restore pede QR de novo.
- Não apague `Instance`, `Session`, `Webhook`, `Setting` nem as chaves Redis da sessão.
- Não compartilhe esta Evolution com o beta.
- Não aponte a Evolution para o Postgres ou o Redis do ERP.
- Não ligue `S3` nem volte `DATABASE_SAVE_DATA_*` de conversa para `true`.

## 10. Problemas comuns

| Sintoma | Causa frequente | O que fazer |
|---|---|---|
| QR não aparece (`{count:0}`) | Evolution ainda iniciando, ou versão antiga 2.2.3 | Esperar 10–15 s e gerar de novo; manter 2.3.8 |
| Loja desconecta sozinha | Sessão no celular removida, Redis sem chave Signal, disco cheio | Conferir aparelhos conectados, Redis e disco; se preciso, novo QR |
| Envio ok, resposta não chega | Webhook ausente ou `SITE_URL` no lugar da API | `ensure_evolution_webhooks`; URL da API pública |
| Webhook 401 | Chave diferente entre Evolution e API | Igualar `EVOLUTION_API_KEY` |
| Evento ignorado no log | Conta da Saúde recebida na chave comercial, ou o contrário | Conferir `EVOLUTION_SAUDE_LOJAS` e a chave do serviço |
| Bad Request / `@lid` | Versão do WhatsApp Web | Ajustar `CONFIG_SESSION_PHONE_VERSION` conforme `whatsappWebVersion` em `GET /` |
| Beta e produção misturados | Mesma Evolution nos dois ambientes | Separar; `EVOLUTION_DEDICATED=true` |
| ERP lento junto com WhatsApp | Evolution ainda no servidor da API | Tirar a Evolution da VM do ERP |

## 11. O que este manual não autoriza

- Recriar a Evolution dentro do `docker-compose.prod.yml` da API
- Usar o banco ou o Redis da LWK para a Evolution
- Guardar conversa, áudio, foto ou PDF na Evolution
- Publicar Evolution de produção a partir de um bug só de tela ou só de API
- Testar WhatsApp de produção no beta, ou o contrário
- Atualizar a imagem para 2.4.x sem análise

A criação do servidor termina quando a URL pública responde, a API aponta para ela, o webhook autentica e uma loja de teste conecta, envia e recebe. Cada loja seguinte só cria a própria instância e lê o próprio QR.
