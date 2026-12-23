# Padrão LWK Sistemas: Evolution API como ponte

Decisão de arquitetura aprovada em 15/12/2026. Vale para todos os aplicativos atuais (LWK Saúde, CRM Vendas, Clínica de Estética, Salão de Cabeleireiro) e para qualquer aplicativo ou integração com WhatsApp criada depois.

## Regra

A Evolution API é só infraestrutura de integração e transporte de mensagens entre o WhatsApp e os aplicativos da LWK. Ela não é repositório de conversas, mensagens ou mídias dos clientes.

- O servidor da Evolution não guarda histórico de texto enviado ou recebido, conversas individuais ou de grupo, áudio, foto, vídeo, documento, PDF nem histórico importado do celular.
- Quem precisa ler uma conversa usa o próprio WhatsApp do aparelho.
- Cada aplicativo guarda só o que a sua funcionalidade, a segurança, a auditoria e as obrigações legais exigem.
- O processamento temporário para transmitir uma mensagem é permitido. Ele não pode virar armazenamento permanente.
- Uma dependência técnica que exija guardar conteúdo de mensagem precisa de justificativa aprovada antes de ser implementada, com prazo máximo inicial de 24 horas.

## O que a Evolution precisa manter (não apagar)

Instâncias, sessões, pareamentos, credenciais, chaves criptográficas do protocolo (Signal), configuração de webhooks e instâncias, identificadores internos e o que for necessário para reconectar e processar recibos de entrega e leitura.

No nosso servidor:

| Onde | O quê | Observação |
|---|---|---|
| PostgreSQL `Instance`, `Session`, `Webhook`, `Setting` | instância, credenciais (`creds`), webhook e ajustes | permanente |
| Redis `evolution:instance:<id>` (hash, sem TTL) | chaves Signal de cada instância | permanente; apagar quebra a descriptografia |
| Redis `evolution:baileys:*` | ids de mensagem para controle de reenvio | TTL curto (minutos a ~12 h), sem conteúdo |
| PostgreSQL `IsOnWhatsapp` | cache telefone → jid/LID | técnico; a Evolution o considera vencido após 7 dias |

## Configuração obrigatória da Evolution

A imagem oficial traz um `/evolution/.env` com `DATABASE_SAVE_DATA_*=true`. Toda variável de armazenamento precisa estar explícita no `docker-compose.yml`:

```env
DATABASE_SAVE_DATA_INSTANCE=true
DATABASE_SAVE_DATA_NEW_MESSAGE=false
DATABASE_SAVE_MESSAGE_UPDATE=false
DATABASE_SAVE_DATA_HISTORIC=false
DATABASE_SAVE_DATA_CONTACTS=false
DATABASE_SAVE_DATA_CHATS=false
S3_ENABLED=false            # padrão da imagem; não ligar
```

Versão atual: `evoapicloud/evolution-api:v2.3.8`, fixada por digest em `deploy/evolution/docker-compose.yml`. Não atualizar para 2.4.x sem análise (licença com ativação obrigatória).

Com `DATABASE_SAVE_DATA_HISTORIC=true` e `NEW_MESSAGE=false`, a Evolution descarta os recibos de entrega e leitura ("Original message not found for update"). Por isso o HISTORIC fica desligado.

## Registros técnicos

- Registros operacionais (id da mensagem, instância, horário, situação, código de erro), sem conteúdo: até 72 horas quando forem necessários.
- Logs de diagnóstico: 7 dias com rotação automática, sem conteúdo sensível, credenciais ou tokens.
- `LOG_LEVEL=ERROR` sozinho não basta: o Baileys ainda despeja o objeto da mensagem. A saída do container passa por `mascarar-log.js`, que corta texto, nome, telefone, mídia e chave do protocolo antes do Docker gravar.
- Esses prazos não valem para os registros permanentes de sessão e configuração listados acima.

## Mensagens recebidas: validações comuns

Uma reentrega da fila do WhatsApp (depois de queda, atualização ou celular offline) pode trazer mensagens de dias atrás ou repetidas. Todo app que executa uma ação a partir de uma mensagem recebida usa `backend/whatsapp/mensagem_recebida.py`:

- `extrair(instancia, data, event)` devolve o id da mensagem, o horário original (`messageTimestamp`), o horário de recebimento, o id da mensagem citada (`contextInfo.stanzaId`) e o telefone real. Com endereçamento LID (`…@lid`), o telefone vem só de `remoteJidAlt`/`senderPn`; sem eles, o remetente não é identificado.
- `primeira_vez(msg, finalidade)` controla duplicidade (instância + id + finalidade no Redis por 72 h, sem conteúdo). Sem id ou sem cache, trata como repetida e não age.
- A instância precisa ser a configurada na loja (`WhatsAppConfig.evolution_instance_name`) e o webhook precisa estar autenticado (`EVOLUTION_API_KEY`).
- Cada app define o prazo de validade conforme a sua finalidade. Não aplicar um limite único a todas as mensagens e não bloquear mensagens comerciais legítimas.

### Confirmação de agendamento (Clínica de Estética e próximos apps de agenda)

`clinica_beleza.agenda_confirmacao_service.processar_resposta_whatsapp` só confirma ou cancela quando todas as condições abaixo valem:

1. horário original presente e confiável;
2. atraso entre o envio pelo paciente e a chegada no sistema de no máximo 6 h (`CONFIRMACAO_AGENDA_ATRASO_MAX_HORAS`). O tempo que o paciente levou para responder não conta;
3. mensagem ainda não processada;
4. instância da própria loja;
5. existe pedido de confirmação (`WhatsAppConfirmacaoPedido`) para esse telefone enviado antes da resposta;
6. o pedido é da geração atual do agendamento (o reagendamento invalida pedidos antigos);
7. o agendamento ainda está aguardando confirmação e não passou;
8. só um agendamento possível. Se a resposta cita a mensagem do pedido, vale aquele pedido. Sem citação, vale o último pedido recebido pelo paciente antes da resposta, e havendo dois agendamentos pendentes nada é alterado.

Em qualquer dúvida o agendamento fica aguardando e a secretária confirma pelo WhatsApp da clínica. Nenhuma resposta automática é enviada ao paciente por causa dessas mensagens. O motivo fica no log (`Confirmação WhatsApp não aplicada … motivo=…`) e no próprio pedido (`resultado`, `motivo`).

## O que cada app guarda

| App | Guarda |
|---|---|
| Clínica de Estética | agendamento, pedido de confirmação (id da mensagem, horário, geração, origem), resposta (ação, id, horário original e de recebimento, resultado) |
| Salão de Cabeleireiro | hoje só envia avisos (sem resposta automática); se ganhar confirmação, usa as mesmas validações |
| CRM Vendas | propostas, histórico de envio, ids das mensagens e situação (WhatsAppLog) |
| LWK Saúde | medições, ocorrências, alertas, mensagens de alerta geradas pelo sistema, tentativas, recibos, confirmações dos familiares, relatórios originais e auditoria |

Esses registros pertencem aos apps e não são afetados por limpezas da Evolution.
