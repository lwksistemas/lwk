# Domínio próprio — plano Completo

Dois hosts separados (não usar o `www` do site institucional):

| Uso | Exemplo Harmonis | Campo na Loja |
|---|---|---|
| Páginas públicas | `agenda.clinicaharmonis.com.br` | `dominio_customizado` |
| Login + ERP | `app.clinicaharmonis.com.br` | `dominio_app` |

## URLs públicas (`agenda`)

| Recurso | Path |
|---|---|
| Agendamento | `/agendamento-online` |
| Comprovante | `/agendamento-online?c={token}` |
| Confirmação | `/confirmar-agendamento/{token}` |
| Termo | `/assinar-consentimento/{token}` |
| Foto | `/enviar-foto?t={token}` |
| Recibo | `/assinar-recibo/{token}` |

## URLs do sistema (`app`)

| Recurso | Path |
|---|---|
| Login | `/login` |
| Painel | `/loja/{slug}/dashboard` (e demais rotas `/loja/{slug}/...`) |

## Checklist DNS (Insidesign / WHM)

Criar **dois** registros A no domínio da clínica:

1. `agenda` → `201.23.81.50`
2. `app` → `201.23.81.50`

Não alterar `www` (site W3Pixels).

## Checklist LWK

1. Plano com `tem_dominio_customizado=True`
2. Superadmin: preencher `dominio_customizado` e `dominio_app`
3. Nginx: ver `nginx-dominio-customizado.example.conf` (um `server` por host → `:3003`)
4. Certbot em cada host
5. Reiniciar backend se CORS em cache

## Ativar só depois do DNS

Enquanto o DNS não propagar, **não** gravar os campos na loja — senão short links do WhatsApp quebram.
