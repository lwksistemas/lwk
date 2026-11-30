# Domínio próprio — páginas públicas (plano Completo)

## URLs (exemplo Harmonis)

Base: `https://agenda.clinicaharmonis.com.br`

| Recurso | Path |
|---|---|
| Agendamento online | `/agendamento-online` |
| Comprovante | `/agendamento-online?c={token}` |
| Confirmação (lembrete) | `/confirmar-agendamento/{token}` |
| Termo de consentimento | `/assinar-consentimento/{token}` |
| Enviar foto | `/enviar-foto?t={token}` |
| Assinar recibo | `/assinar-recibo/{token}` |

Login e ERP continuam em `https://lwksistemas.com.br/loja/{slug}/...`.

## Checklist nova clínica

1. Plano com `tem_dominio_customizado=True` (Completo).
2. DNS: `CNAME agenda` (ou o host escolhido) → servidor LWK (`201.23.81.50`) **ou** A record.
3. Superadmin: `Loja.dominio_customizado` = `agenda.exemplo.com.br` (só o host).
4. Nginx: copiar [`nginx-dominio-customizado.example.conf`](nginx-dominio-customizado.example.conf), ajustar `server_name`.
5. SSL: `sudo certbot --nginx -d agenda.exemplo.com.br`
6. `nginx -t && sudo systemctl reload nginx`
7. Reiniciar backend se CORS em memória estiver defasado (`docker compose ... restart backend`).
8. Testar as URLs da tabela e o QR em Página e Acesso.

## Site institucional

Se a clínica já tem site em `www` (ex.: W3Pixels), **não** apontar o apex/`www` para o LWK — usar subdomínio (`agenda`).
