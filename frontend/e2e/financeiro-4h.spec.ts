import { expect, test, type Page } from "@playwright/test";

const BASE = process.env.FINANCEIRO_E2E_BASE || "https://lwksistemas.com.br";
const API_ROTAS = ["https://api.lwksistemas.com.br/**", "http://localhost:8000/**", "http://127.0.0.1:8000/**"];
const SLUG = "lwk";

const permissoesGestor = {
  ver_dashboard: true, ver_saldos: true, ver_cartoes: true, ver_faturas: true, ver_lancamentos: true,
  ver_limites: true, ver_historico_cartoes: true, gerenciar_cartoes: true, registrar_compras: true,
  gerenciar_contas: true, gerenciar_categorias: true, ver_calendario: true, gerenciar_usuarios: true,
  acessar_configuracoes: true, gerenciar_adequacao: true, cadastrar_despesas: true, cadastrar_receitas: true, editar_lancamentos: true,
  confirmar_pagamentos: true, confirmar_recebimentos: true, transferir: true, gerenciar_series: true,
  ver_proprios: true, ver_outros: true, ver_compartilhados: true, ver_global: true, editar_outros: true,
  ver_contas_outros: true, ver_cartoes_outros: true, transferir_responsaveis: true, importar_faturas: true,
};

const permissoesOperador = {
  ver_dashboard: true, ver_saldos: true, ver_lancamentos: true, ver_calendario: true,
  cadastrar_despesas: true, cadastrar_receitas: true, editar_lancamentos: true,
  confirmar_pagamentos: true, confirmar_recebimentos: true, ver_proprios: true,
  ver_outros: false, ver_compartilhados: false, ver_global: false, editar_outros: false,
  gerenciar_usuarios: false, acessar_configuracoes: false, gerenciar_adequacao: false, gerenciar_contas: false, gerenciar_cartoes: false,
};

type PerfilMock = "gestor" | "operador";

function json(body: unknown, status = 200) {
  return { status, contentType: "application/json", body: JSON.stringify(body) };
}

function visaoDe(perfil: PerfilMock) {
  if (perfil === "operador") {
    return {
      padrao: "minha",
      opcoes: [{ id: "minha", rotulo: "Minha visão — Operador" }],
      responsaveis: [{ id: 1, nome: "Felix", ativo: true }, { id: 3, nome: "Operador", ativo: true }],
      permissoes: permissoesOperador,
    };
  }
  return {
    padrao: "minha",
    opcoes: [
      { id: "minha", rotulo: "Minha visão — Felix" },
      { id: "outro:2", rotulo: "Marina", responsavel_id: 2 },
      { id: "global", rotulo: "Global — Todos" },
    ],
    responsaveis: [
      { id: 1, nome: "Felix", ativo: true },
      { id: 2, nome: "Marina", ativo: true },
    ],
    permissoes: permissoesGestor,
  };
}

function painel(visaoNome: string) {
  const global = visaoNome === "global";
  const compartilhada = visaoNome === "compartilhada";
  const marina = visaoNome === "outro";
  const receitas = global ? "8400.00" : compartilhada ? "2100.00" : marina ? "2100.00" : "4200.00";
  const despesas = global || compartilhada ? "2100.00" : "0.00";
  const saldo = global ? "12980.00" : compartilhada ? "200.00" : marina ? "4360.00" : "8420.00";
  const contas = global ? 3 : 1;
  return {
    periodo: "mes_atual", inicio: "2026-12-01", fim: "2026-12-22", referencia: "2026-12-22", demonstracao: false,
    visao: { modo: visaoNome },
    receitas, receitas_variacao: null, despesas, despesas_variacao: null,
    saldo, contas, resultado: (Number(receitas) - Number(despesas)).toFixed(2), margem: "10.0",
    saldos: global
      ? [
          { id: 1, nome: "Itaú Pessoal", instituicao: "Itaú", instituicao_codigo: "itau", tipo: "corrente", saldo: "8420.00", responsavel: "Felix" },
          { id: 2, nome: "Caixa Econômica", instituicao: "Caixa Econômica Federal", instituicao_codigo: "caixa", tipo: "corrente", saldo: "4360.00", responsavel: "Marina" },
          { id: 3, nome: "Casa compartilhada", instituicao: "Caixa Econômica Federal", instituicao_codigo: "caixa", tipo: "corrente", saldo: "200.00", responsavel: "Família", compartilhada: true },
        ]
      : [{ id: marina ? 2 : compartilhada ? 3 : 1, nome: marina ? "Caixa Econômica" : compartilhada ? "Casa compartilhada" : "Itaú Pessoal", instituicao: marina || compartilhada ? "Caixa Econômica Federal" : "Itaú", instituicao_codigo: marina || compartilhada ? "caixa" : "itau", tipo: "corrente", saldo, responsavel: marina ? "Marina" : compartilhada ? "Família" : "Felix" }],
    evolucao: [{ mes: "2026-12", receitas, despesas, resultado: (Number(receitas) - Number(despesas)).toFixed(2) }],
    composicao: Number(despesas) > 0 ? [{ categoria: "Moradia", categoria_id: 1, valor: despesas, percentual: "100.0" }] : [],
    aberto: { pagar: despesas, receber: receitas, cartao: "40.00", vencido: "0.00", base: "Todas as obrigações em aberto, sem o recorte do período." },
    vencimentos: [{ id: 1, descricao: marina ? "Academia" : compartilhada ? "Luz da casa" : "Internet móvel", categoria: "Moradia", vencimento: "2026-12-23", valor: "89.90", tipo: "despesa", vencido: false, situacao: "Previsto" }],
    fluxo: {
      periodo: "30", dias: 30, inicio: "2026-12-22", fim: "2027-01-21",
      saldo_atual: saldo, recebimentos: "0.00", pagamentos: "0.00", saldo_projetado: saldo,
      menor_saldo: saldo, menor_saldo_data: "2026-12-22",
      pontos: [{ data: "2026-12-22", saldo, itens: [] }],
    },
  };
}

async function mockar(page: Page, perfil: PerfilMock = "gestor") {
  const permissoes = perfil === "operador" ? permissoesOperador : permissoesGestor;
  const atender = async (route: Parameters<Parameters<Page["route"]>[1]>[0]) => {
    const url = new URL(route.request().url());
    const caminho = url.pathname.replace(/\/$/, "");
    const visaoNome = url.searchParams.get("visao") || "minha";
    const metodo = route.request().method();
    if (caminho.endsWith("/superadmin/lojas/info_publica")) {
      return route.fulfill(json({ tipo_loja_nome: "LWK Financeiro", atalho: "lwk", nome: "CONTROLE LN", perfil_financeiro: "familiar" }));
    }
    if (caminho.endsWith("/financeiro/eu")) {
      return route.fulfill(json({
        id: perfil === "operador" ? 3 : 1,
        nome: perfil === "operador" ? "Operador" : "Felix",
        perfil: perfil === "operador" ? "Operador" : "Proprietário",
        iniciais: perfil === "operador" ? "OP" : "FE",
        foto: null, gerenciar_usuarios: perfil !== "operador", assinatura: true, permissoes, visao: visaoDe(perfil),
      }));
    }
    if (caminho.endsWith("/financeiro/avisos")) {
      return route.fulfill(json({ preferencia: { ativo: false, no_dia: false, um_dia: false, tres_dias: false }, avisos: [] }));
    }
    if (caminho.endsWith("/financeiro/painel")) {
      if (perfil === "operador" && visaoNome === "global") {
        return route.fulfill(json({ detail: "Sem permissão para a visão Global." }, 403));
      }
      return route.fulfill(json(painel(visaoNome)));
    }
    if (caminho.endsWith("/financeiro/lancamentos") && metodo === "POST") {
      const corpo = route.request().postDataJSON() || {};
      if (perfil === "operador" && corpo.responsavel_usuario_id && String(corpo.responsavel_usuario_id) !== "3") {
        return route.fulfill(json({ detail: "Sem permissão para cadastrar ou editar registros de outro responsável." }, 403));
      }
      return route.fulfill(json({ id: 99, descricao: corpo.descricao }, 201));
    }
    if (caminho.endsWith("/financeiro/lancamentos")) {
      return route.fulfill(json({
        periodo: { codigo: url.searchParams.get("periodo") || "mes_atual", inicio: url.searchParams.get("inicio") || "2026-12-01", fim: url.searchParams.get("fim") || "2026-12-22" },
        indicadores: {},
        lancamentos: [{ id: 1, numero: 1, tipo: url.searchParams.get("tipo") || "receita", tipo_rotulo: "Receita", status: "realizado", situacao: "Recebido", descricao: visaoNome === "global" ? "Receita da casa" : "Salário Felix", valor: visaoNome === "global" ? "2100.00" : "4200.00", data_competencia: "2026-12-05", data_vencimento: "2026-12-05", data_pagamento: "2026-12-05", categoria: "Moradia", categoria_icone: "", categoria_cor: "", subcategoria: "", conta: "Itaú Pessoal", instituicao: "Itaú", instituicao_codigo: "itau", conta_id: 1, conta_destino_id: null, categoria_id: 1, subcategoria_id: null, conta_destino: "", instituicao_destino: "", instituicao_destino_codigo: "", forma: "pix", forma_rotulo: "Pix", observacoes: "", altera_saldo: true, criado_em: "", responsavel: visaoNome === "global" ? "Compartilhada" : "Felix" }],
        contas: [{ id: 1, nome: "Itaú Pessoal", instituicao: "Itaú", instituicao_codigo: "itau", tipo: "corrente", saldo_atual: "8420.00", data_saldo: "2026-12-01" }],
        categorias: [],
      }));
    }
    if (caminho.endsWith("/financeiro/contas")) {
      return route.fulfill(json({
        saldo_disponivel: "8420.00", contas_ativas: 1, saldo_investimentos: "0.00", patrimonio: "8420.00",
        contas: [{ id: 1, nome: "Itaú Pessoal", tipo: "corrente", tipo_rotulo: "Conta corrente", instituicao: "Itaú", instituicao_codigo: "itau", titular: "Felix", responsavel: "Felix", responsavel_usuario_id: 1, compartilhada: false, agencia: "", numero: "", saldo_inicial: "1000.00", data_saldo: "2026-12-01", cor: "#0B1F3A", icone: "banco", considerar_disponivel: true, observacoes: "", ativa: true, saldo_atual: "8420.00", movimentos: 1, pode_excluir: false, no_disponivel: true }],
      }));
    }
    if (caminho.endsWith("/financeiro/cartoes")) {
      return route.fulfill(json({
        indicadores: { limite_total: "8000.00", limite_utilizado: "40.00", limite_disponivel: "7960.00", faturas_mes: "0.00", faturas_aberto: "40.00", faturas_vencidas: "0.00" },
        cartoes: [], contas: [{ id: 1, nome: "Itaú Pessoal", instituicao: "Itaú", instituicao_codigo: "itau" }],
        principais: [], titulares: [{ id: 1, nome: "Felix" }, { id: 2, nome: "Marina" }], bandeiras: [{ id: "mastercard", rotulo: "Mastercard" }],
      }));
    }
    if (caminho.endsWith("/financeiro/adequacao") && metodo === "POST") {
      const corpo = route.request().postDataJSON() || {};
      if (!corpo.confirmar) {
        return route.fulfill(json({ exige_confirmacao: true, total: 1, itens: [{ tipo: "conta", id: 9, nome: "Conta antiga fictícia", responsavel: "Felix" }] }));
      }
      return route.fulfill(json({ aplicados: [{ tipo: "conta", id: 9 }], total: 1, restantes: 0 }));
    }
    if (caminho.endsWith("/financeiro/adequacao")) {
      if (perfil === "operador") return route.fulfill(json({ detail: "Sem permissão para esta operação." }, 403));
      return route.fulfill(json({
        contas: [{ id: 9, tipo: "conta", nome: "Conta antiga fictícia", responsavel: "Sem responsável" }],
        cartoes: [], lancamentos: [], series: [], compras: [], total: 1,
      }));
    }
    if (caminho.endsWith("/financeiro/categorias")) return route.fulfill(json({ categorias: [] }));
    if (caminho.includes("/auth/logout")) return route.fulfill(json({}));
    return route.fulfill(json({}));
  };
  for (const rota of API_ROTAS) {
    await page.route(rota, atender);
  }
}

async function escolherVisao(page: Page, rotulo: string) {
  await page.getByLabel("Visão financeira").click();
  await page.getByRole("option", { name: rotulo }).click();
}

async function escolherResponsavel(page: Page, rotulo: string | RegExp) {
  await page.getByLabel("Responsável financeiro").click();
  await page.getByRole("option", { name: rotulo }).click();
}

async function abrir(page: Page, caminho: string, perfil: PerfilMock = "gestor") {
  await mockar(page, perfil);
  await page.goto(`${BASE}${caminho}`, { waitUntil: "domcontentloaded" });
  await page.addStyleTag({ content: "nextjs-portal{display:none!important;pointer-events:none!important}" }).catch(() => {});
}

test.describe("LWK Financeiro — etapa 4H", () => {
  test.use({ baseURL: BASE, locale: "pt-BR" });

  test("abre em Minha visão depois do login", async ({ page }) => {
    await abrir(page, `/loja/${SLUG}/financeiro`);
    await expect(page.getByLabel("Visão financeira")).toContainText("Minha visão — Felix", { timeout: 30000 });
    await expect(page.getByRole("button", { name: /Receitas do período/ })).toContainText("R$ 4.200,00");
  });

  test("altera para a visão Global e atualiza os indicadores", async ({ page }) => {
    await abrir(page, `/loja/${SLUG}/financeiro`);
    await expect(page.getByRole("button", { name: /Receitas do período/ })).toContainText("R$ 4.200,00", { timeout: 30000 });
    await escolherVisao(page, "Global — Todos");
    await expect(page.getByLabel("Visão financeira")).toContainText("Global — Todos");
    await expect(page.getByRole("button", { name: /Receitas do período/ })).toContainText("R$ 8.400,00");
    await expect(page.getByRole("button", { name: /Saldo disponível/ })).toContainText("R$ 12.980,00");
    await expect(page.getByText("Casa compartilhada")).toBeVisible();
  });

  test("mantém a visão durante a navegação", async ({ page }) => {
    await abrir(page, `/loja/${SLUG}/financeiro`);
    await escolherVisao(page, "Global — Todos");
    await expect(page.getByRole("button", { name: /Receitas do período/ })).toContainText("R$ 8.400,00", { timeout: 30000 });
    await page.getByRole("link", { name: "Relatórios" }).click();
    await expect(page).toHaveURL(/\/financeiro\/relatorios/, { timeout: 15000 });
    await expect(page.getByRole("heading", { name: "Relatórios" })).toBeVisible();
    await expect(page.getByLabel("Visão financeira")).toContainText("Global — Todos");
    await page.goto(`${BASE}/loja/${SLUG}/financeiro/lancamentos`, { waitUntil: "domcontentloaded" });
    await expect(page.getByRole("heading", { name: "Extrato financeiro" })).toBeVisible();
    await expect(page.getByLabel("Visão financeira")).toContainText("Global — Todos");
    await expect(page.getByText("Receita da casa").first()).toBeVisible({ timeout: 15000 });
  });

  test("volta para Minha visão depois de sair e entrar de novo", async ({ page }) => {
    test.setTimeout(60000);
    await abrir(page, `/loja/${SLUG}/financeiro`);
    await escolherVisao(page, "Global — Todos");
    await expect(page.getByLabel("Visão financeira")).toContainText("Global — Todos", { timeout: 30000 });
    await page.getByRole("button", { name: "Menu do usuário" }).click();
    await page.getByRole("button", { name: "Sair" }).click();
    await page.waitForURL(/login/, { timeout: 20000 });
    expect(await page.evaluate(() => sessionStorage.getItem("lwk_financeiro_visao"))).toBeNull();
    await abrir(page, `/loja/${SLUG}/financeiro`);
    await expect(page.getByLabel("Visão financeira")).toContainText("Minha visão — Felix", { timeout: 30000 });
    await expect(page.getByRole("button", { name: /Receitas do período/ })).toContainText("R$ 4.200,00");
  });

  test("preserva os filtros ao abrir o detalhamento das receitas", async ({ page }) => {
    const pedidos: string[] = [];
    await abrir(page, `/loja/${SLUG}/financeiro`);
    page.on("request", (pedido) => {
      if (pedido.url().includes("/financeiro/lancamentos")) pedidos.push(pedido.url());
    });
    await escolherVisao(page, "Global — Todos");
    await expect(page.getByRole("button", { name: /Receitas do período/ })).toContainText("R$ 8.400,00", { timeout: 30000 });
    await page.getByRole("button", { name: /Receitas do período/ }).click();
    await expect(page).toHaveURL(/\/financeiro\/receber\?/);
    await expect(page).toHaveURL(/periodo=personalizado/);
    await expect(page).toHaveURL(/tipo_data=realizacao/);
    await expect(page).toHaveURL(/obrigacao=realizado/);
    await expect(page.getByLabel("Visão financeira")).toContainText("Global — Todos");
    await expect.poll(() => pedidos.some((url) => url.includes("visao=global") && url.includes("tipo=receita"))).toBeTruthy();
  });

  test("permite escolher o responsável nos cadastros", async ({ page }) => {
    await abrir(page, `/loja/${SLUG}/financeiro/lancamentos`);
    await page.getByRole("button", { name: "Nova receita" }).click();
    const campo = page.getByLabel("Responsável financeiro");
    await expect(campo).toContainText("Felix (Eu)", { timeout: 30000 });
    await campo.click();
    await expect(page.getByRole("option", { name: "Eu", exact: true })).toHaveCount(0);
    await expect(page.getByRole("option", { name: /Felix \(Eu\)/ })).toHaveCount(1);
    await page.getByRole("option", { name: "Marina" }).click();
    await expect(campo).toContainText("Marina");
    await escolherResponsavel(page, "Compartilhada — Família");
    await expect(campo).toContainText("Compartilhada — Família");
    await page.goto(`${BASE}/loja/${SLUG}/financeiro/contas`, { waitUntil: "domcontentloaded" });
    await page.getByRole("button", { name: "Nova conta" }).first().click();
    await expect(page.getByLabel("Responsável financeiro")).toContainText("Felix (Eu)");
    await escolherResponsavel(page, "Compartilhada — Família");
    await expect(page.getByLabel("Responsável financeiro")).toContainText("Compartilhada — Família");
  });

  test("bloqueia operação sem permissão", async ({ page }) => {
    test.setTimeout(60000);
    await abrir(page, `/loja/${SLUG}/financeiro`, "operador");
    await expect(page.getByLabel("Visão financeira")).toContainText("Minha visão — Operador", { timeout: 30000 });
    await page.getByLabel("Visão financeira").click();
    await expect(page.getByRole("listbox", { name: "Visão financeira" }).getByRole("option")).toHaveCount(1);
    await page.keyboard.press("Escape");
    await page.goto(`${BASE}/loja/${SLUG}/financeiro/lancamentos`, { waitUntil: "domcontentloaded" });
    await page.getByRole("button", { name: "Nova despesa" }).click();
    await expect(page.getByLabel("Responsável financeiro")).toContainText("Operador (Eu)", { timeout: 15000 });
    await page.getByLabel("Responsável financeiro").click();
    await expect(page.getByRole("option", { name: "Felix" })).toHaveCount(0);
    await page.keyboard.press("Escape");
    await page.goto(`${BASE}/loja/${SLUG}/financeiro/adequacao`, { waitUntil: "domcontentloaded" });
    await expect(page.getByText("Seu usuário não pode adequar responsáveis.")).toBeVisible({ timeout: 15000 });
  });

  test("faz a adequação com prévia e só confirma depois", async ({ page }) => {
    await abrir(page, `/loja/${SLUG}/financeiro/adequacao`);
    await expect(page.getByText("Conta antiga fictícia")).toBeVisible({ timeout: 30000 });
    const confirmar = page.getByRole("button", { name: "Confirmar atribuição" });
    await expect(confirmar).toBeDisabled();
    await page.locator("input[type=checkbox]").first().check();
    await escolherResponsavel(page, /Felix/);
    await page.getByRole("button", { name: "Prévia" }).click();
    await expect(page.getByText("Prévia da atribuição")).toBeVisible();
    await expect(page.getByText("Conta antiga fictícia → Felix")).toBeVisible();
    await expect(confirmar).toBeEnabled();
    await confirmar.click();
    await expect(page.getByText("Responsável atribuído. Valores, saldos, datas e vínculos permaneceram iguais.")).toBeVisible();
  });

  test("mantém o fluxo constante até o fim do período e a evolução alinhada aos indicadores", async ({ page }) => {
    await abrir(page, `/loja/${SLUG}/financeiro`);
    await escolherVisao(page, "Global — Todos");
    await expect(page.getByRole("button", { name: /Receitas do período/ })).toContainText("R$ 8.400,00", { timeout: 30000 });
    await expect(page.getByRole("button", { name: /Despesas do período/ })).toContainText("R$ 2.100,00");
    await expect(page.getByRole("button", { name: /Resultado do período/ })).toContainText("R$ 6.300,00");
    await expect(page.getByText("Itaú · Felix")).toBeVisible();
    await expect(page.getByText("Caixa Econômica Federal · Marina")).toBeVisible();
    await expect(page.getByText("Caixa Econômica Federal · Família")).toBeVisible();
    await expect(page.getByText("Controle financeiro inteligente")).toHaveCount(0);
    await page.getByLabel("Visão financeira").click();
    await expect(page.getByRole("option", { name: "Compartilhada — Família" })).toHaveCount(0);
    await expect(page.getByRole("option", { name: "Global — Todos" })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByLabel("Visão financeira")).toContainText("Global — Todos");
    const fluxo = page.locator(".recharts-area-curve").first();
    await expect(fluxo).toBeAttached();
    const caixa = await fluxo.boundingBox();
    expect(caixa?.width || 0).toBeGreaterThan(180);
    await page.setViewportSize({ width: 768, height: 1024 });
    await expect(page.getByText("100,0%")).toBeVisible();
    await expect(page.getByText("R$ 2.100,00").first()).toBeVisible();
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(page.getByRole("button", { name: /Receitas do período/ })).toContainText("R$ 8.400,00");
    const menu = page.locator("nav.fixed").filter({ hasText: "Dashboard" }).last();
    await expect(menu).toBeVisible();
    await expect(page.getByLabel("Visão financeira")).toContainText("Global — Todos");
  });
});
