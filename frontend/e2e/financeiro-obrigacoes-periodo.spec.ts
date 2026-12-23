import { expect, test, type Page } from "@playwright/test";

const BASE = process.env.FINANCEIRO_E2E_BASE || "http://localhost:3016";
const API_ROTAS = ["https://api.lwksistemas.com.br/**", "http://localhost:8000/**", "http://127.0.0.1:8000/**"];
const SLUG = "lwk";

const permissoes = {
  ver_dashboard: true, ver_saldos: true, ver_cartoes: true, ver_faturas: true, ver_lancamentos: true,
  ver_limites: true, gerenciar_cartoes: true, gerenciar_contas: true, gerenciar_categorias: true,
  ver_calendario: true, gerenciar_usuarios: true, acessar_configuracoes: true, gerenciar_adequacao: true,
  cadastrar_despesas: true, cadastrar_receitas: true, editar_lancamentos: true, confirmar_pagamentos: true,
  confirmar_recebimentos: true, transferir: true, gerenciar_series: true, ver_proprios: true, ver_outros: true,
  ver_compartilhados: true, ver_global: true, editar_outros: true, transferir_responsaveis: true,
};

function json(body: unknown, status = 200) {
  return { status, contentType: "application/json", body: JSON.stringify(body) };
}

const parcelas = [
  { id: 21, numero: 21, descricao: "Notebook fictício", vencimento: "2027-01-10", valor: "1000.00" },
  { id: 22, numero: 22, descricao: "Notebook fictício", vencimento: "2027-02-10", valor: "1000.00" },
  { id: 23, numero: 23, descricao: "Notebook fictício", vencimento: "2027-03-10", valor: "1000.00" },
];

function linha(item: (typeof parcelas)[number], tipo: "despesa" | "receita") {
  return {
    id: item.id, numero: item.numero, tipo, tipo_rotulo: tipo === "despesa" ? "Despesa" : "Receita",
    status: "previsto", situacao: "Previsto", descricao: item.descricao, valor: item.valor, valor_pago: "0.00",
    data_competencia: item.vencimento.slice(0, 8) + "01", data_vencimento: item.vencimento, data_pagamento: "",
    categoria: "Casa", categoria_icone: "", categoria_cor: "", subcategoria: "", conta: "Conta fictícia",
    instituicao: "", instituicao_codigo: "", conta_id: 1, conta_destino_id: null, categoria_id: 1, subcategoria_id: null,
    conta_destino: "", instituicao_destino: "", instituicao_destino_codigo: "", forma: "boleto", forma_rotulo: "Boleto bancário",
    observacoes: "", altera_saldo: false, criado_em: "", parcelas: 3, ocorrencia: item.id - 20, serie_id: 9,
  };
}

function noPeriodo(vencimento: string, periodo: string, inicio: string, fim: string) {
  if (periodo === "todos") return true;
  if (periodo === "mes_atual") return vencimento.startsWith("2026-12");
  if (periodo === "proximo_mes" || (periodo === "mes" && inicio.startsWith("2027-01"))) return vencimento.startsWith("2027-01");
  if (periodo === "personalizado") return vencimento >= inicio && vencimento <= fim;
  if (periodo === "ano_atual") return vencimento.startsWith("2026");
  return vencimento >= (inicio || "2026-12-01") && vencimento <= (fim || "2026-12-31");
}

async function mockar(page: Page) {
  const atender = async (route: Parameters<Parameters<Page["route"]>[1]>[0]) => {
    const url = new URL(route.request().url());
    const caminho = url.pathname.replace(/\/$/, "");
    if (caminho.endsWith("/superadmin/lojas/info_publica")) {
      return route.fulfill(json({ tipo_loja_nome: "LWK Financeiro", atalho: "lwk", nome: "Loja fictícia", perfil_financeiro: "familiar" }));
    }
    if (caminho.endsWith("/financeiro/eu")) {
      return route.fulfill(json({
        id: 1, nome: "Felix", perfil: "Proprietário", iniciais: "FE", foto: null,
        gerenciar_usuarios: true, assinatura: true, permissoes,
        visao: {
          padrao: "minha", usuario_id: 1,
          opcoes: [
            { id: "minha", rotulo: "Minha visão — Felix" },
            { id: "compartilhada", rotulo: "Compartilhada — Família" },
            { id: "global", rotulo: "Global — Todos" },
          ],
          responsaveis: [{ id: 1, nome: "Felix", ativo: true }],
          permissoes,
        },
      }));
    }
    if (caminho.endsWith("/financeiro/avisos")) {
      return route.fulfill(json({ preferencia: { ativo: false, no_dia: false, um_dia: false, tres_dias: false }, avisos: [] }));
    }
    if (caminho.endsWith("/financeiro/lancamentos")) {
      const tipo = url.searchParams.get("tipo") === "receita" ? "receita" : "despesa";
      const periodo = url.searchParams.get("periodo") || "mes_atual";
      const inicio = url.searchParams.get("inicio") || "";
      const fim = url.searchParams.get("fim") || "";
      const obrigacao = url.searchParams.get("obrigacao") || "";
      const visao = url.searchParams.get("visao") || "minha";
      const fator = visao === "global" ? 1 : visao === "compartilhada" ? 0 : 1;
      const itens = parcelas.filter((item) => noPeriodo(item.vencimento, periodo, inicio, fim));
      const aberto = (itens.reduce((soma, item) => soma + Number(item.valor), 0) * fator).toFixed(2);
      const lista = obrigacao && obrigacao !== "a_vencer" && obrigacao !== "aberto" ? [] : itens.map((item) => linha(item, tipo));
      return route.fulfill(json({
        periodo: { codigo: periodo, inicio: inicio || "2026-12-01", fim: fim || (periodo === "todos" ? "2100-12-31" : "2026-12-31") },
        indicadores: {},
        obrigacoes: {
          a_vencer: aberto, vence_hoje: "0.00", vencido: "0.00", parcial: "0.00", total_aberto: aberto,
          realizado_periodo: "0.00",
          base_aberto: "Saldo em aberto com vencimento no período selecionado.",
          base_realizado: "Pagamentos integrais e parciais com data efetiva no período selecionado, sem estornos.",
          base_vencimento: "Obrigações em aberto usam a data de vencimento.",
          base_efetiva: tipo === "receita" ? "Recebimentos realizados usam a data efetiva." : "Pagamentos realizados usam a data efetiva.",
        },
        lancamentos: fator ? lista : [],
        contas: [{ id: 1, nome: "Conta fictícia", instituicao: "", instituicao_codigo: "", tipo: "corrente", saldo_atual: "1000.00", data_saldo: "2026-12-01" }],
        categorias: [],
      }));
    }
    if (caminho.endsWith("/financeiro/painel")) {
      return route.fulfill(json({
        periodo: "mes_atual", inicio: "2026-12-01", fim: "2026-12-23", referencia: "2026-12-23", demonstracao: false,
        visao: { modo: "minha" }, receitas: "0.00", despesas: "0.00", saldo: "1000.00", contas: 1, resultado: "0.00",
        saldos: [], evolucao: [], composicao: [], aberto: { pagar: "3000.00", receber: "0.00", cartao: "0.00", vencido: "0.00" },
        vencimentos: [], fluxo: { periodo: "30", dias: 30, inicio: "2026-12-23", fim: "2027-01-22", saldo_atual: "1000.00", recebimentos: "0.00", pagamentos: "0.00", saldo_projetado: "1000.00", menor_saldo: "1000.00", pontos: [] },
      }));
    }
    return route.fulfill(json({}));
  };
  for (const rota of API_ROTAS) await page.route(rota, atender);
}

async function abrir(page: Page, caminho: string) {
  await mockar(page);
  await page.goto(`${BASE}${caminho}`, { waitUntil: "domcontentloaded" });
  await page.addStyleTag({ content: "nextjs-portal{display:none!important;pointer-events:none!important}" }).catch(() => {});
}

test.describe("LWK Financeiro — filtros de contas a pagar e a receber", () => {
  test.use({ baseURL: BASE, locale: "pt-BR" });
  test.describe.configure({ timeout: 60000 });

  test("mês atual não soma parcelas futuras e todos os vencimentos mostra o total", async ({ page }) => {
    await abrir(page, `/loja/${SLUG}/financeiro/pagar`);
    await expect(page.getByRole("heading", { name: "Contas a pagar" })).toBeVisible({ timeout: 30000 });
    await expect(page.getByText("Obrigações em aberto usam a data de vencimento.")).toBeVisible();
    await expect(page.getByRole("button", { name: /A vencer/ })).toContainText("R$ 0,00");
    await expect(page.getByRole("button", { name: /Total em aberto/ })).toContainText("R$ 0,00");
    await expect(page.getByText("Notebook fictício")).toHaveCount(0);
    await page.getByRole("button", { name: "Período", exact: true }).click();
    await page.getByRole("option", { name: "Todos os vencimentos" }).click();
    await expect(page.getByRole("button", { name: /A vencer/ })).toContainText("R$ 3.000,00");
    await expect(page.getByText("Notebook fictício").first()).toBeVisible();
  });

  test("setas mudam o mês e o indicador filtra a listagem", async ({ page }) => {
    await abrir(page, `/loja/${SLUG}/financeiro/pagar`);
    await expect(page.getByText("Dezembro 2026")).toBeVisible({ timeout: 30000 });
    await page.getByRole("button", { name: "Próximo mês" }).click();
    await expect(page.getByText("Janeiro 2027")).toBeVisible();
    await expect(page.getByRole("button", { name: /A vencer/ })).toContainText("R$ 1.000,00");
    await page.getByRole("button", { name: /A vencer/ }).click();
    await expect(page.getByText("Filtro ativo: A vencer")).toBeVisible();
    await page.getByRole("button", { name: "Limpar filtros" }).click();
    await expect(page.getByText("Dezembro 2026")).toBeVisible();
  });

  test("contas a receber usa o mesmo recorte de período", async ({ page }) => {
    await abrir(page, `/loja/${SLUG}/financeiro/receber`);
    await expect(page.getByRole("heading", { name: "Contas a receber" })).toBeVisible({ timeout: 30000 });
    await expect(page.getByRole("button", { name: /Recebido no período/ })).toBeVisible();
    await page.getByRole("button", { name: "Período", exact: true }).click();
    await page.getByRole("option", { name: "Próximo mês" }).click();
    await expect(page.getByRole("button", { name: /A vencer/ })).toContainText("R$ 1.000,00");
  });
});
