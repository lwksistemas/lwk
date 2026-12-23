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
  {
    id: 12, numero: 12, tipo: "transferencia", tipo_rotulo: "Transferência", status: "previsto", situacao: "Programada",
    descricao: "Reserva fictícia", valor: "80.00", data_competencia: "2026-12-28", data_vencimento: "2026-12-28", data_pagamento: "",
    categoria: "", categoria_icone: "", categoria_cor: "", subcategoria: "", conta: "Itaú Pessoal", instituicao: "Itaú", instituicao_codigo: "itau",
    conta_id: 1, conta_destino_id: 2, categoria_id: null, subcategoria_id: null, conta_destino: "Caixa Econômica",
    instituicao_destino: "Caixa Econômica Federal", instituicao_destino_codigo: "caixa", forma: "", forma_rotulo: "", observacoes: "",
    altera_saldo: false, criado_em: "", responsavel_origem: "Felix", responsavel_destino: "Marina",
  },
];

async function mockar(page: Page, usuario: { id: number; nome: string }) {
  const atender = async (route: Parameters<Parameters<Page["route"]>[1]>[0]) => {
    const url = new URL(route.request().url());
    const caminho = url.pathname.replace(/\/$/, "");
    const metodo = route.request().method();
    if (caminho.endsWith("/superadmin/lojas/info_publica")) {
      return route.fulfill(json({ tipo_loja_nome: "LWK Financeiro", atalho: "lwk", nome: "CONTROLE LN", perfil_financeiro: "familiar" }));
    }
    if (caminho.endsWith("/financeiro/eu")) {
      return route.fulfill(json({
        id: usuario.id, nome: usuario.nome, perfil: "Proprietário", iniciais: "FE", foto: null,
        gerenciar_usuarios: true, assinatura: true, permissoes,
        visao: {
          padrao: "minha", usuario_id: usuario.id,
          opcoes: [
            { id: "minha", rotulo: `Minha visão — ${usuario.nome}` },
            { id: usuario.id === 1 ? "outro:2" : "outro:1", rotulo: usuario.id === 1 ? "Marina" : "Felix", responsavel_id: usuario.id === 1 ? 2 : 1 },
            { id: "global", rotulo: "Global — Todos" },
          ],
          responsaveis: [{ id: 1, nome: "Felix", ativo: true }, { id: 2, nome: "Marina", ativo: true }],
          permissoes,
        },
      }));
    }
    if (caminho.endsWith("/financeiro/avisos")) {
      return route.fulfill(json({ preferencia: { ativo: false, no_dia: false, um_dia: false, tres_dias: false }, avisos: [] }));
    }
    if (caminho.endsWith("/financeiro/painel")) {
      return route.fulfill(json({
        periodo: "mes_atual", inicio: "2026-12-01", fim: "2026-12-22", referencia: "2026-12-22", demonstracao: false,
        visao: { modo: "minha" }, receitas: "4200.00", receitas_variacao: null, despesas: "0.00", despesas_variacao: null,
        saldo: "8420.00", contas: 1, resultado: "4200.00", margem: "100.0",
        saldos: [{ id: 1, nome: "Itaú Pessoal", instituicao: "Itaú", instituicao_codigo: "itau", tipo: "corrente", saldo: "8420.00", responsavel: "Felix" }],
        evolucao: [{ mes: "2026-12", receitas: "4200.00", despesas: "0.00", resultado: "4200.00" }],
        composicao: [], aberto: { pagar: "0.00", receber: "0.00", cartao: "0.00", vencido: "0.00" },
        vencimentos: [], fluxo: { periodo: "30", dias: 30, inicio: "2026-12-22", fim: "2027-01-21", saldo_atual: "8420.00", recebimentos: "0.00", pagamentos: "0.00", saldo_projetado: "8420.00", menor_saldo: "8420.00", menor_saldo_data: "2026-12-22", pontos: [] },
      }));
    }
    if (caminho.endsWith("/financeiro/lancamentos") && metodo === "POST") {
      return route.fulfill(json({ id: 99 }, 201));
    }
    if (caminho.endsWith("/financeiro/lancamentos")) {
      const tipo = url.searchParams.get("tipo") || "";
      const situacao = url.searchParams.get("situacao") || "";
      let itens = tipo === "transferencia" || caminho.includes("transfer") ? transferencias : [];
      if (tipo === "despesa") itens = [];
      if (tipo === "receita") itens = [];
      if (!tipo) itens = transferencias;
      if (situacao === "cancelado") itens = [];
      if (situacao === "programada") itens = transferencias.filter((item) => item.situacao === "Programada");
      if (situacao === "realizado") itens = transferencias.filter((item) => item.status === "realizado");
      return route.fulfill(json({
        periodo: { codigo: "mes_atual", inicio: "2026-12-01", fim: "2026-12-31" },
        indicadores: {
          receitas_realizadas: { valor: "0.00", quantidade: 0, base: "Data efetiva." },
          despesas_realizadas: { valor: "0.00", quantidade: 0, base: "Data efetiva." },
          resultado: { valor: "0.00", base: "Receitas menos despesas." },
          transferencias_realizadas: { valor: "500.00", quantidade: 1, base: "Data efetiva da transferência. Fica fora do resultado." },
          transferencias_programadas: { valor: "80.00", quantidade: 1, base: "Data prevista da transferência ainda em aberto. Não altera o saldo." },
          transferencias_canceladas: { valor: "0.00", quantidade: 0, base: "Data prevista da transferência cancelada, no período." },
          receitas_previstas: { valor: "0.00", quantidade: 0, base: "Vencimento." },
          despesas_previstas: { valor: "0.00", quantidade: 0, base: "Vencimento." },
        },
        obrigacoes: tipo === "despesa" || tipo === "receita" ? { a_vencer: "0.00", vence_hoje: "0.00", vencido: "0.00", parcial: "0.00", total_aberto: "0.00", realizado_periodo: "150.00", base_aberto: "Em aberto.", base_realizado: "No período." } : null,
        lancamentos: itens,
        contas,
        categorias: [],
      }));
    }
    if (caminho.endsWith("/financeiro/contas")) {
      return route.fulfill(json({ saldo_disponivel: "8420.00", contas_ativas: 1, saldo_investimentos: "0.00", patrimonio: "8420.00", contas: [] }));
    }
    if (caminho.endsWith("/financeiro/cartoes")) {
      return route.fulfill(json({ indicadores: {}, cartoes: [], contas, principais: [], titulares: [{ id: 1, nome: "Felix" }, { id: 2, nome: "Marina" }], bandeiras: [] }));
    }
    if (caminho.includes("/auth/logout")) return route.fulfill(json({}));
    return route.fulfill(json({}));
  };
  for (const rota of API_ROTAS) await page.route(rota, atender);
}

async function abrir(page: Page, caminho: string, usuario = { id: 1, nome: "Felix" }) {
  await mockar(page, usuario);
  await page.goto(`${BASE}${caminho}`, { waitUntil: "domcontentloaded" });
  await page.addStyleTag({ content: "nextjs-portal{display:none!important;pointer-events:none!important}" }).catch(() => {});
}

test.describe("LWK Financeiro — etapa 4J", () => {
  test.use({ baseURL: BASE, locale: "pt-BR" });
  test.describe.configure({ timeout: 60000 });

  test("reorganiza o menu e abre Transferências sem janela automática", async ({ page }) => {
    await abrir(page, `/loja/${SLUG}/financeiro`);
    await expect(page.getByRole("link", { name: "Transferências" })).toBeVisible({ timeout: 30000 });
    await expect(page.getByRole("link", { name: "Lançamentos" })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Relatórios" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Relatórios" })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Extrato financeiro" })).toHaveCount(0);
    await page.getByRole("link", { name: "Transferências" }).click();
    await expect(page).toHaveURL(/\/financeiro\/transferencias/, { timeout: 20000 });
    await expect(page.getByRole("heading", { name: "Transferências" })).toBeVisible({ timeout: 20000 });
    await expect(page.getByText("Gerencie as transferências entre suas contas bancárias.")).toBeVisible();
    await expect(page.getByRole("button", { name: "+ Nova transferência" })).toBeVisible();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(page.getByText("Apoio fictício").first()).toBeVisible();
    await expect(page.getByText("Felix").first()).toBeVisible();
    await expect(page.getByText("Marina").first()).toBeVisible();
  });

  test("filtra transferências pelos indicadores e preserva o extrato antigo", async ({ page }) => {
    await abrir(page, `/loja/${SLUG}/financeiro/transferencias`);
    await expect(page.getByRole("button", { name: /Transferências realizadas/ })).toContainText("R$ 500,00", { timeout: 30000 });
    await page.getByRole("button", { name: /Transferências programadas/ }).click();
    await expect(page.getByText("Reserva fictícia").first()).toBeVisible();
    await expect(page.getByText("Apoio fictício")).toHaveCount(0);
    await page.goto(`${BASE}/loja/${SLUG}/financeiro/lancamentos`, { waitUntil: "domcontentloaded" });
    await expect(page.getByRole("heading", { name: "Extrato financeiro" })).toBeVisible({ timeout: 15000 });
    await page.goto(`${BASE}/loja/${SLUG}/financeiro/extrato`, { waitUntil: "domcontentloaded" });
    await expect(page.getByRole("heading", { name: "Extrato financeiro" })).toBeVisible({ timeout: 15000 });
    await page.goto(`${BASE}/loja/${SLUG}/financeiro/relatorios`, { waitUntil: "domcontentloaded" });
    await expect(page.getByRole("heading", { name: "Relatórios" })).toBeVisible({ timeout: 15000 });
    await expect(page.getByText("A central de relatórios está em desenvolvimento.")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Extrato financeiro" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Nova receita" })).toHaveCount(0);
  });

  test("abre Relatórios direto no menu expandido, recolhido e no celular", async ({ page }) => {
    await abrir(page, `/loja/${SLUG}/financeiro`);
    await expect(page.getByRole("link", { name: "Relatórios" })).toBeVisible({ timeout: 30000 });
    await page.getByRole("link", { name: "Relatórios" }).click();
    await expect(page).toHaveURL(/\/financeiro\/relatorios/);
    await expect(page.getByText("A central de relatórios está em desenvolvimento.")).toBeVisible();
    await page.getByRole("button", { name: "Recolher menu" }).click();
    await expect(page.getByRole("link", { name: "Relatórios" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Extrato financeiro" })).toHaveCount(0);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`${BASE}/loja/${SLUG}/financeiro`, { waitUntil: "domcontentloaded" });
    await expect(page.getByRole("link", { name: "Relatórios" }).last()).toBeVisible({ timeout: 15000 });
    await page.getByRole("link", { name: "Relatórios" }).last().click();
    await expect(page).toHaveURL(/\/financeiro\/relatorios/);
    await expect(page.getByRole("heading", { name: "Relatórios" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Nova despesa" })).toHaveCount(0);
    await page.setViewportSize({ width: 768, height: 1024 });
    await page.goto(`${BASE}/loja/${SLUG}/financeiro/relatorios`, { waitUntil: "domcontentloaded" });
    await expect(page.getByRole("link", { name: "Pagar" })).toBeVisible({ timeout: 15000 });
    await expect(page.getByRole("link", { name: "Receber" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Transferir" })).toBeVisible();
    await expect(page.getByText("A central de relatórios está em desenvolvimento.")).toBeVisible();
  });

  test("direciona o dashboard para as páginas novas", async ({ page }) => {
    await abrir(page, `/loja/${SLUG}/financeiro`);
    await page.getByRole("button", { name: /Receitas do período/ }).click();
    await expect(page).toHaveURL(/\/financeiro\/receber\?/, { timeout: 20000 });
    await page.goto(`${BASE}/loja/${SLUG}/financeiro`, { waitUntil: "domcontentloaded" });
    await expect(page.getByRole("button", { name: /Despesas do período/ })).toBeVisible({ timeout: 20000 });
    await page.getByRole("button", { name: /Despesas do período/ }).click();
    await expect(page).toHaveURL(/\/financeiro\/pagar\?/, { timeout: 20000 });
    await page.goto(`${BASE}/loja/${SLUG}/financeiro`, { waitUntil: "domcontentloaded" });
    await expect(page.getByRole("button", { name: /Resultado do período/ })).toBeVisible({ timeout: 20000 });
    await page.getByRole("button", { name: /Resultado do período/ }).click();
    await expect(page).toHaveURL(/\/financeiro\/lancamentos\?/, { timeout: 15000 });
    await expect(page).toHaveURL(/periodo=personalizado/);
    await expect(page).toHaveURL(/obrigacao=realizado/);
    await page.goto(`${BASE}/loja/${SLUG}/financeiro`, { waitUntil: "domcontentloaded" });
    await expect(page.getByRole("button", { name: /Saldo disponível/ })).toBeVisible({ timeout: 20000 });
    await page.getByRole("button", { name: /Saldo disponível/ }).click();
    await expect(page).toHaveURL(/\/financeiro\/contas/, { timeout: 20000 });
  });

  test("mostra o responsável uma vez para cada usuário conectado", async ({ page }) => {
    await abrir(page, `/loja/${SLUG}/financeiro/contas`, { id: 1, nome: "Felix" });
    await page.getByRole("button", { name: "Nova conta" }).first().click();
    await expect(page.getByLabel("Responsável financeiro")).toContainText("Felix (Eu)", { timeout: 15000 });
    await page.getByLabel("Responsável financeiro").click();
    await expect(page.getByRole("option", { name: /Felix \(Eu\)/ })).toHaveCount(1);
    await expect(page.getByRole("option", { name: "Marina" })).toBeVisible();
    await expect(page.getByRole("option", { name: /Global/ })).toHaveCount(0);
    await page.keyboard.press("Escape");
    await abrir(page, `/loja/${SLUG}/financeiro/receber`, { id: 2, nome: "Marina" });
    await page.getByRole("button", { name: "Nova receita" }).click();
    await expect(page.getByLabel("Responsável financeiro")).toContainText("Marina (Eu)", { timeout: 15000 });
    await page.getByLabel("Responsável financeiro").click();
    await expect(page.getByRole("option", { name: /Marina \(Eu\)/ })).toHaveCount(1);
    await expect(page.getByRole("option", { name: "Felix" })).toBeVisible();
  });

  test("sugere o titular sem sobrescrever o preenchimento manual", async ({ page }) => {
    await abrir(page, `/loja/${SLUG}/financeiro/contas`);
    await page.getByRole("button", { name: "Nova conta" }).first().click();
    await expect(page.getByLabel("Titular da conta")).toHaveValue("Felix", { timeout: 15000 });
    await page.getByLabel("Titular da conta").fill("Titular manual");
    await page.getByLabel("Responsável financeiro").click();
    await page.getByRole("option", { name: "Marina" }).click();
    await expect(page.getByLabel("Titular da conta")).toHaveValue("Titular manual");
    await page.getByLabel("Responsável financeiro").click();
    await page.getByRole("option", { name: "Compartilhada — Família" }).click();
    await expect(page.getByLabel("Titular da conta")).toHaveValue("Titular manual");
  });

  test("usa o título da loja no aplicativo financeiro", async ({ page }) => {
    await abrir(page, `/loja/${SLUG}/financeiro`);
    await expect.poll(() => page.title(), { timeout: 15000 }).toMatch(/LWK Financeiro — CONTROLE LN/);
  });
});
