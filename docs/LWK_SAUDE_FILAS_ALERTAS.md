# LWK Saúde: filas e processos dos alertas

Requisito do projeto: velocidade e confiabilidade da comunicação dos alertas aos familiares.

## Caminho de um alerta

1. O relógio/celular envia o evento (`celular/evento/`, `celular/medicoes/`).
2. A requisição grava a ocorrência, o alerta e uma tarefa por contato e canal (`EnvioNotificacao`) e põe cada tarefa na fila na hora (`entrega_service.despachar`). A requisição responde em ~0,1–0,5 s.
3. Os processos da fila mandam ao provedor em paralelo: WhatsApp e e-mail ao mesmo tempo, um contato não espera o outro.
4. O recibo do WhatsApp (entregue/lido) chega pelo webhook `messages.update`.

Sem fila (dev) ou com o Redis fora do ar, o envio acontece na própria requisição, um depois do outro.

## Filas (core/q_cluster_settings.py → `filas_lwk_saude`)

| Fila | Container | Processos | O quê |
|---|---|---|---|
| `saude_alertas` | worker-saude-alertas | 20 | WhatsApp dos prioritários (queda, FC, SpO2, PA), verificação imediata das medições, rodada de 1 min, recuperação dos prioritários |
| `saude_alertas_email` | worker-saude-alertas | 8 | e-mail dos prioritários |
| `saude_whatsapp` | worker-saude | 2 | WhatsApp dos avisos comuns |
| `saude_email` | worker-saude | 2 | e-mail dos avisos comuns |
| `saude_tecnico` | worker-saude | 2 | avisos técnicos dos aparelhos (bateria, sem sinal) e recuperação dos não prioritários |
| `saude_relatorios` | worker-saude | 1 | relatórios automáticos (PDF) |

Os outros apps (clínica, CRM, NFS-e, lembretes, backups) continuam no `worker` geral e não usam estas filas.

## Novas tentativas

| Situação | Estado | O que acontece |
|---|---|---|
| Provedor aceitou | `enviado` (aceito) | não reenvia; aguarda o recibo |
| Recibo do WhatsApp | `entregue`, `lido` | só pelo webhook |
| Falha confirmada (sem conexão, HTTP de erro, instância desconectada) | `aguardando` | prioritários: 15 s, 30 s, 1, 2, 5, 10 min; comuns: 1, 5, 15 min |
| Tempo esgotado depois do pedido sair | `incerto` | não reenvia sozinho (pode duplicar); reenvio manual com confirmação |
| Processo caiu no meio do envio | `incerto` após 5 min | idem |
| Erro definitivo (número inválido, plano) | `falhou` | não insiste |
| Prazo do tipo excedido | `expirado` | não envia mensagem velha |

A rodada `recuperar_prioritarios` olha a cada 5 s as tarefas prioritárias vencidas ou perdidas. Ela é rede de segurança: o envio começa na hora, sem depender dela.

## Monitoramento

`GET /api/lwk-saude/monitoramento-entrega/?horas=24` (administrador da conta): pendentes, mais antigo, prioritários atrasados (>60 s), falhas, incertos, expirados, instância do WhatsApp, tempos (aparelho→servidor, alerta→aceite, aceite→entrega, entrega→confirmação do familiar) e, por fila, tamanho e batimento (processos vivos).

"Aceito" não é entrega ao destinatário.

## Teste de capacidade

`python manage.py lwk_saude_teste_capacidade --loja <id> --ocorrencias 50 --contatos 3` cria pessoas e contatos [TESTE] inativos, usa provedor simulado (nada sai), mede e apaga tudo. Opções: `--latencia-whatsapp`, `--latencia-email`, `--falha-whatsapp`, `--indisponivel email`.

## Limites de processamento (técnicos, não clínicos)

Tempo de um alerta prioritário **aguardando o início do envio**: até 10 s meta · acima de 10 s atenção · acima de 30 s crítico (`LWK_SAUDE_ATRASO_ATENCAO_S`, `LWK_SAUDE_ATRASO_CRITICO_S`). Separado de "aguardando provedor" (pedido saiu, sem resposta) e de "aceito sem recibo".

Medido em produção (provedor simulado): 10 ocorrências p95 2 s até o aceite; 100 ocorrências p95 9,7 s.

## Vigia técnico e avisos externos

- `lwk_saude_vigia_envios` (cron do servidor, todo minuto): contingência se a fila parar + laço de 5 s (`lwk_saude/vigia_service.py`): Redis, processos prioritários, prioritários sem início >30 s, Evolutions (15 s).
- Telegram (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`): só quando um problema surge ou se resolve; só texto técnico.
- Batimento externo (`HEALTHCHECKS_PING_URL` no `.env` do servidor e em `/opt/evolution/.vigia.env` na VM): sem sinal por mais que o prazo de tolerância, o serviço externo avisa sozinho.

## Evolution do LWK Saúde

`EVOLUTION_SAUDE_API_URL`, `EVOLUTION_SAUDE_API_KEY`, `EVOLUTION_SAUDE_LOJAS` ("todas" ou ids). Vazio: tudo na Evolution comercial. O webhook só processa eventos vindos da Evolution que atende a conta.
