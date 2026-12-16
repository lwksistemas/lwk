# Pendências técnicas

Registro de problemas conhecidos de ferramenta ou infraestrutura que ainda não têm correção. Não contornar desabilitando validações nem trocando versões sem aprovação.

| Data | Item | Situação | Impacto | Próximo passo |
|---|---|---|---|---|
| 16/12/2026 | ESLint do frontend não roda com TypeScript 7 | Aberta | `npx eslint` encerra com "typescript-eslint does not support TS 7.0". A checagem de tipos (`npx tsc --noEmit -p .`) continua funcionando e é usada como validação até a correção. | Acompanhar o suporte do typescript-eslint ao TS 7 ([issue 10940](https://github.com/typescript-eslint/typescript-eslint/issues/10940)). Quando houver versão compatível, atualizar com aprovação e rodar o ESLint em todo o frontend. Não desabilitar regras nem rebaixar o TypeScript só para contornar. |
