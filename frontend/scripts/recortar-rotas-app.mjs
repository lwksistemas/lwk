/**
 * Dentro da imagem, tira as rotas do outro app antes do next build.
 * O repositório não é alterado. LWK_FRONTEND_APP=all não apaga nada.
 */
import fs from "node:fs";
import path from "node:path";

const app = (process.env.LWK_FRONTEND_APP || "all").trim();

const TIRAR_DO_CRM = [
  "app/(dashboard)/loja/[slug]/lwk-saude",
  "app/(dashboard)/loja/[slug]/clinica-beleza",
  "app/(dashboard)/loja/[slug]/clinica",
  "app/(dashboard)/loja/[slug]/salao-cabeleireiro",
  "app/(dashboard)/loja/[slug]/cabeleireiro",
  "app/(dashboard)/loja/[slug]/hotel",
  "app/(dashboard)/loja/[slug]/agenda",
  "app/(dashboard)/loja/[slug]/relatorios",
  "app/(dashboard)/loja/[slug]/dashboard",
  "app/(dashboard)/superadmin",
  "app/confirmar-agendamento",
  "app/enviar-foto",
  "app/assinar-consentimento",
  "app/assinar-recibo",
  "app/teleconsulta",
  "app/assinar-reserva",
  "app/loja/[slug]/agendamento-online",
];

const TIRAR_DA_CLINICA = [
  "app/(dashboard)/loja/[slug]/lwk-saude",
  "app/(dashboard)/loja/[slug]/crm-vendas",
  "app/(dashboard)/loja/[slug]/clinica",
  "app/(dashboard)/loja/[slug]/salao-cabeleireiro",
  "app/(dashboard)/loja/[slug]/cabeleireiro",
  "app/(dashboard)/loja/[slug]/hotel",
  "app/(dashboard)/superadmin",
  "app/relatorio-comissao",
  "app/assinar-reserva",
];

const TIRAR_DO_SALAO = [
  "app/(dashboard)/loja/[slug]/lwk-saude",
  "app/(dashboard)/loja/[slug]/clinica-beleza",
  "app/(dashboard)/loja/[slug]/clinica",
  "app/(dashboard)/loja/[slug]/crm-vendas",
  "app/(dashboard)/loja/[slug]/cabeleireiro",
  "app/(dashboard)/loja/[slug]/hotel",
  "app/(dashboard)/loja/[slug]/agenda",
  "app/(dashboard)/loja/[slug]/relatorios",
  "app/(dashboard)/loja/[slug]/dashboard",
  "app/(dashboard)/superadmin",
  "app/confirmar-agendamento",
  "app/enviar-foto",
  "app/assinar-consentimento",
  "app/assinar-recibo",
  "app/teleconsulta",
  "app/assinar-reserva",
  "app/relatorio-comissao",
  "app/loja/[slug]/agendamento-online",
];

const TIRAR_DO_SAUDE = [
  "app/(dashboard)/loja/[slug]/clinica-beleza",
  "app/(dashboard)/loja/[slug]/clinica",
  "app/(dashboard)/loja/[slug]/crm-vendas",
  "app/(dashboard)/loja/[slug]/salao-cabeleireiro",
  "app/(dashboard)/loja/[slug]/cabeleireiro",
  "app/(dashboard)/loja/[slug]/hotel",
  "app/(dashboard)/loja/[slug]/agenda",
  "app/(dashboard)/loja/[slug]/relatorios",
  "app/(dashboard)/loja/[slug]/dashboard",
  "app/(dashboard)/superadmin",
  "app/confirmar-agendamento",
  "app/enviar-foto",
  "app/assinar-consentimento",
  "app/assinar-recibo",
  "app/teleconsulta",
  "app/assinar-reserva",
  "app/relatorio-comissao",
  "app/loja/[slug]/agendamento-online",
];

const TIRAR_DO_FINANCEIRO = [
  "app/(dashboard)/loja/[slug]/lwk-saude",
  "app/(dashboard)/loja/[slug]/clinica-beleza",
  "app/(dashboard)/loja/[slug]/clinica",
  "app/(dashboard)/loja/[slug]/crm-vendas",
  "app/(dashboard)/loja/[slug]/salao-cabeleireiro",
  "app/(dashboard)/loja/[slug]/cabeleireiro",
  "app/(dashboard)/loja/[slug]/hotel",
  "app/(dashboard)/loja/[slug]/agenda",
  "app/(dashboard)/loja/[slug]/relatorios",
  "app/(dashboard)/loja/[slug]/dashboard",
  "app/(dashboard)/superadmin",
  "app/confirmar-agendamento",
  "app/enviar-foto",
  "app/assinar-consentimento",
  "app/assinar-recibo",
  "app/teleconsulta",
  "app/assinar-reserva",
  "app/relatorio-comissao",
  "app/loja/[slug]/agendamento-online",
];

const alvos =
  app === "crm-vendas"
    ? TIRAR_DO_CRM
    : app === "clinica-beleza"
      ? TIRAR_DA_CLINICA
      : app === "salao-cabeleireiro"
        ? TIRAR_DO_SALAO
        : app === "lwk-saude"
          ? TIRAR_DO_SAUDE
          : app === "financeiro"
            ? TIRAR_DO_FINANCEIRO
            : [];

if (alvos.length === 0) {
  console.log(`recortar-rotas: app=${app || "all"} — site completo`);
  process.exit(0);
}

const raiz = process.cwd();
for (const rel of alvos) {
  const alvo = path.join(raiz, rel);
  if (!fs.existsSync(alvo)) continue;
  fs.rmSync(alvo, { recursive: true, force: true });
  console.log(`recortar-rotas: removido ${rel}`);
}
console.log(`recortar-rotas: build só de ${app}`);
