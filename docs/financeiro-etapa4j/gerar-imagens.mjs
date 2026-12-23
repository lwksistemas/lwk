import { createRequire } from "node:module";
import { mkdirSync } from "node:fs";

const require = createRequire("/home/felix/Documentos/lwksistemas/frontend/package.json");
const playwright = require("playwright");
const chromium = playwright.chromium || playwright.default?.chromium;
const pasta = "/home/felix/Documentos/lwksistemas/docs/financeiro-etapa4j";
mkdirSync(pasta, { recursive: true });

const BASE = "http://localhost:3016";
const API_ROTAS = ["https://api.lwksistemas.com.br/**", "http://localhost:8000/**", "http://127.0.0.1:8000/**"];
const permissoes = {
  ver_dashboard: true, ver_saldos: true, ver_cartoes: true, ver_faturas: true, ver_lancamentos: true,
  ver_limites: true, gerenciar_cartoes: true, gerenciar_contas: true, gerenciar_categorias: true,
  ver_calendario: true, gerenciar_usuarios: true, acessar_configuracoes: true, gerenciar_adequacao: true,
  cadastrar_despesas: true, cadastrar_receitas: true, editar_lancamentos: true, confirmar_pagamentos: true,
  confirmar_recebimentos: true, transferir: true, gerenciar_series: true, ver_proprios: true, ver_outros: true,
  ver_compartilhados: true, ver_global: true, editar_outros: true, transferir_responsaveis: true,
};

function json(body) {
  return { status: 200, contentType: "application/json", body: JSON.stringify(body) };
}

const contas = [
  { id: 1, nome: "Itaú Pessoal", instituicao: "Itaú", instituicao_codigo: "itau", tipo: "corrente", saldo_atual: "8420.00", data_saldo: "2026-12-01" },
  { id: 2, nome: "Caixa Econômica", instituicao: "Caixa Econômica Federal", instituicao_codigo: "caixa", tipo: "corrente", saldo_atual: "4360.00", data_saldo: "2026-12-01" },
];

const transferencias = [
  {
    id: 11, numero: 11, tipo: "transferencia", tipo_rotulo: "Transferência", status: "realizado", situacao: "Transferido",
    descricao: "Apoio fictício", valor: "500.00", data_competencia: "2026-12-21", data_vencimento: "2026-12-21", data_pagamento: "2026-12-21",
    categoria: "", categoria_icone: "", categoria_cor: "", subcategoria: "", conta: "Itaú Pessoal", instituicao: "Itaú", instituicao_codigo: "itau",
    conta_id: 1, conta_destino_id: 2, categoria_id: null, subcategoria_id: null, conta_destino: "Caixa Econômica",
    instituicao_destino: "Caixa Econômica Federal", instituicao_destino_codigo: "caixa", forma: "", forma_rotulo: "", observacoes: "",
    altera_saldo: true, criado_em: "", responsavel_origem: "Felix", responsavel_destino: "Marina",
  },
];

async function mockar(page, usuario) {
  const atender = async (route) => {
    const url = new URL(route.request().url());
    const caminho = url.pathname.replace(/\/$/, "");
    if (caminho.endsWith("/superadmin/lojas/info_publica")) {
      return route.fulfill(json({ tipo_loja_nome: "LWK Financeiro", atalho: "lwk", nome: "Loja fictícia", perfil_financeiro: "familiar" }));
    }
    if (caminho.endsWith("/financeiro/eu")) {
      return route.fulfill(json({
        id: usuario.id, nome: usuario.nome, perfil: "Proprietário", iniciais: "FE", foto: null,
        gerenciar_usuarios: true, assinatura: true, permissoes,
        visao: {
          padrao: "minha", usuario_id: usuario.id,
          opcoes: [
            { id: "minha", rotulo: `Minha visão — ${usuario.nome}` },
            { id: usuario.id === 1 ? "outro:2" : "outro:1", rotulo: usuario.id === 1 ? "Marina" : "Felix" },
            { id: "global", rotulo: "Global — Todos" },
          ],
          responsaveis: [{ id: 1, nome: "Felix", ativo: true }, { id: 2, nome: "Marina", ativo: true }],
          permissoes,
        },
      }));
    }
    if (caminho.endsWith("/financeiro/avisos")) return route.fulfill(json({ preferencia: { ativo: false }, avisos: [] }));
    if (caminho.endsWith("/financeiro/painel")) {
      return route.fulfill(json({
        periodo: "mes_atual", inicio: "2026-12-01", fim: "2026-12-22", referencia: "2026-12-22", demonstracao: false,
        visao: { modo: "minha" }, receitas: "4200.00", despesas: "0.00", saldo: "8420.00", contas: 1, resultado: "4200.00",
        saldos: [{ id: 1, nome: "Itaú Pessoal", instituicao: "Itaú", instituicao_codigo: "itau", tipo: "corrente", saldo: "8420.00" }],
        evolucao: [{ mes: "2026-12", receitas: "4200.00", despesas: "0.00", resultado: "4200.00" }],
        composicao: [], aberto: { pagar: "0.00", receber: "0.00", cartao: "0.00", vencido: "0.00" }, vencimentos: [],
        fluxo: { periodo: "30", dias: 30, inicio: "2026-12-22", fim: "2027-01-21", saldo_atual: "8420.00", recebimentos: "0.00", pagamentos: "0.00", saldo_projetado: "8420.00", menor_saldo: "8420.00", pontos: [] },
      }));
    }
    if (caminho.endsWith("/financeiro/lancamentos")) {
      const tipo = url.searchParams.get("tipo") || "";
      return route.fulfill(json({
        periodo: { codigo: "mes_atual", inicio: "2026-12-01", fim: "2026-12-31" },
        indicadores: {
          receitas_realizadas: { valor: "4200.00", quantidade: 1, base: "Data efetiva." },
          despesas_realizadas: { valor: "0.00", quantidade: 0, base: "Data efetiva." },
          resultado: { valor: "4200.00", base: "Receitas menos despesas." },
          transferencias_realizadas: { valor: "500.00", quantidade: 1, base: "Data efetiva da transferência. Fica fora do resultado." },
          transferencias_programadas: { valor: "0.00", quantidade: 0, base: "Data prevista." },
          transferencias_canceladas: { valor: "0.00", quantidade: 0, base: "Data prevista da transferência cancelada, no período." },
          receitas_previstas: { valor: "0.00", quantidade: 0, base: "Vencimento." },
          despesas_previstas: { valor: "0.00", quantidade: 0, base: "Vencimento." },
        },
        obrigacoes: tipo === "despesa" || tipo === "receita" ? { a_vencer: "0.00", vence_hoje: "0.00", vencido: "0.00", parcial: "0.00", realizado_periodo: "150.00", base_aberto: "Em aberto.", base_realizado: "No período." } : null,
        lancamentos: tipo === "transferencia" || !tipo ? transferencias : [],
        contas,
        categorias: [],
      }));
    }
    if (caminho.endsWith("/financeiro/contas")) {
      return route.fulfill(json({ saldo_disponivel: "8420.00", contas_ativas: 1, saldo_investimentos: "0.00", patrimonio: "8420.00", contas: [] }));
    }
    if (caminho.endsWith("/financeiro/cartoes")) {
      return route.fulfill(json({
        indicadores: { limite_total: "0.00", limite_utilizado: "0.00", limite_disponivel: "0.00", faturas_mes: "0.00", faturas_aberto: "0.00", faturas_vencidas: "0.00" },
        cartoes: [], contas, principais: [], titulares: [{ id: 1, nome: "Felix" }, { id: 2, nome: "Marina" }],
        bandeiras: [{ id: "mastercard", rotulo: "Mastercard" }],
      }));
    }
    return route.fulfill(json({}));
  };
  for (const rota of API_ROTAS) await page.route(rota, atender);
}

async function abrir(page, caminho, usuario = { id: 1, nome: "Felix" }) {
  await mockar(page, usuario);
  await page.goto(`${BASE}${caminho}`, { waitUntil: "domcontentloaded" });
  await page.addStyleTag({ content: "nextjs-portal{display:none!important;pointer-events:none!important}" }).catch(() => {});
  await page.getByLabel("Visão financeira").waitFor({ timeout: 30000 });
}

const browser = await chromium.launch();

async function foto(nome, viewport, caminho, acao, usuario) {
  const page = await browser.newPage({ viewport, locale: "pt-BR" });
  await abrir(page, caminho, usuario);
  if (acao) await acao(page);
  await page.screenshot({ path: `${pasta}/${nome}`, fullPage: viewport.width >= 768 });
  await page.close();
}

await foto("menu-lateral.png", { width: 1440, height: 900 }, "/loja/lwk/financeiro", async (page) => {
  await page.getByRole("button", { name: "Relatórios" }).click();
});
await foto("transferencias-computador.png", { width: 1440, height: 900 }, "/loja/lwk/financeiro/transferencias", async (page) => {
  await page.getByRole("heading", { name: "Transferências" }).waitFor();
  await page.getByText("Apoio fictício").first().waitFor();
});
await foto("transferencias-tablet.png", { width: 768, height: 1024 }, "/loja/lwk/financeiro/transferencias", async (page) => {
  await page.getByRole("heading", { name: "Transferências" }).waitFor();
});
await foto("transferencias-celular.png", { width: 390, height: 844 }, "/loja/lwk/financeiro/transferencias", async (page) => {
  await page.getByRole("heading", { name: "Transferências" }).waitFor();
  await page.getByText("Apoio fictício").last().scrollIntoViewIfNeeded();
});
await foto("menu-inferior.png", { width: 390, height: 844 }, "/loja/lwk/financeiro", async (page) => {
  await page.getByRole("button", { name: /Receitas do período/ }).waitFor();
});
await foto("extrato-financeiro.png", { width: 1440, height: 900 }, "/loja/lwk/financeiro/lancamentos", async (page) => {
  await page.getByRole("heading", { name: "Extrato financeiro" }).waitFor();
});
await foto("responsavel-felix.png", { width: 1440, height: 900 }, "/loja/lwk/financeiro/contas", async (page) => {
  await page.getByRole("button", { name: "Nova conta" }).first().click();
  await page.getByLabel("Responsável financeiro").click();
}, { id: 1, nome: "Felix" });
await foto("responsavel-marina.png", { width: 1440, height: 900 }, "/loja/lwk/financeiro/contas", async (page) => {
  await page.getByRole("button", { name: "Nova conta" }).first().click();
  await page.getByLabel("Responsável financeiro").click();
}, { id: 2, nome: "Marina" });
await foto("nova-conta.png", { width: 1440, height: 900 }, "/loja/lwk/financeiro/contas", async (page) => {
  await page.getByRole("button", { name: "Nova conta" }).first().click();
  await page.getByLabel("Responsável financeiro").waitFor();
});
await foto("novo-cartao.png", { width: 1440, height: 900 }, "/loja/lwk/financeiro/cartoes", async (page) => {
  await page.getByRole("button", { name: "Novo cartão" }).click();
  await page.getByLabel("Responsável financeiro").waitFor();
  await page.getByLabel("Nome do titular").waitFor();
});
await foto("nova-receita.png", { width: 1440, height: 900 }, "/loja/lwk/financeiro/receber", async (page) => {
  await page.getByRole("button", { name: "Nova receita" }).click();
  await page.getByLabel("Responsável financeiro").waitFor();
});
await foto("nova-despesa.png", { width: 1440, height: 900 }, "/loja/lwk/financeiro/pagar", async (page) => {
  await page.getByRole("button", { name: "Nova despesa" }).click();
  await page.getByLabel("Responsável financeiro").waitFor();
});
await foto("titular-sugerido.png", { width: 1440, height: 900 }, "/loja/lwk/financeiro/contas", async (page) => {
  await page.getByRole("button", { name: "Nova conta" }).first().click();
  await page.getByLabel("Titular da conta").waitFor();
});

await browser.close();
console.log("imagens 4j geradas");
