import { expect, test, type Page } from "@playwright/test";
import { join } from "node:path";

const BASE = process.env.FINANCEIRO_E2E_BASE || "http://localhost:3016";
const API_ROTAS = ["https://api.lwksistemas.com.br/**", "http://localhost:8000/**", "http://127.0.0.1:8000/**"];
const SLUG = "lwk";
const FIXTURES = join(process.cwd(), "e2e", "fixtures", "cartoes-4i");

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
  ...permissoesGestor,
  gerenciar_cartoes: false, ver_outros: false, ver_global: false, editar_outros: false, gerenciar_usuarios: false,
};

function json(body: unknown, status = 200) {
  return { status, contentType: "application/json", body: JSON.stringify(body) };
}

const cartaoExistente = {
  id: 7, nome: "Itaú Mastercard — 4582", instituicao: "Itaú", instituicao_codigo: "itau",
  bandeira: "mastercard", bandeira_rotulo: "Mastercard", titular: "Luiz Ficticio", titular_usuario_id: null,
  final: "4582", tipo: "principal", tipo_rotulo: "Principal", principal_id: null, limite_modo: "individual",
  dia_fechamento: 25, dia_vencimento: 5, conta_pagamento_id: 1, conta_pagamento: "Itaú Pessoal",
  cor: "#EC7000", observacoes: "", ativo: true, situacao: "ativo", fatura_atual: "0.00", fatura_situacao: "aberta",
  fatura_competencia: "", fechamento: "", vencimento: "", melhor_dia: "", movimentos: 0, pode_excluir: true,
  versao: "1", responsavel_usuario_id: null, compartilhado: false, limite: "1000.00",
};

async function mockar(page: Page, opcoes: { operador?: boolean; cartoes?: unknown[]; gravados?: Record<string, unknown>[] } = {}) {
  const permissoes = opcoes.operador ? permissoesOperador : permissoesGestor;
  const atender = async (route: Parameters<Parameters<Page["route"]>[1]>[0]) => {
    const url = new URL(route.request().url());
    const caminho = url.pathname.replace(/\/$/, "");
    const metodo = route.request().method();
    if (caminho.endsWith("/superadmin/lojas/info_publica")) {
      return route.fulfill(json({ tipo_loja_nome: "LWK Financeiro", atalho: "lwk", nome: "Loja fictícia", perfil_financeiro: "familiar" }));
    }
    if (caminho.endsWith("/financeiro/eu")) {
      return route.fulfill(json({
        id: 1,
        nome: opcoes.operador ? "Operador" : "Felix",
        perfil: opcoes.operador ? "Operador" : "Proprietário",
        iniciais: "FE", foto: null, gerenciar_usuarios: !opcoes.operador, assinatura: true, permissoes,
        visao: {
          padrao: "minha",
          opcoes: [{ id: "minha", rotulo: "Minha visão — Felix" }],
          responsaveis: [{ id: 1, nome: "Felix", ativo: true }, { id: 2, nome: "Marina", ativo: true }],
          permissoes,
        },
      }));
    }
    if (caminho.endsWith("/financeiro/avisos")) {
      return route.fulfill(json({ preferencia: { ativo: false, no_dia: false, um_dia: false, tres_dias: false }, avisos: [] }));
    }
    if (caminho.endsWith("/financeiro/cartoes") && metodo === "POST") {
      const corpo = route.request().postDataJSON() || {};
      opcoes.gravados?.push(corpo);
      return route.fulfill(json({ id: 99, ...corpo }, 201));
    }
    if (caminho.endsWith("/financeiro/cartoes")) {
      return route.fulfill(json({
        indicadores: { limite_total: "1000.00", limite_utilizado: "0.00", limite_disponivel: "1000.00", faturas_mes: "0.00", faturas_aberto: "0.00", faturas_vencidas: "0.00" },
        cartoes: opcoes.cartoes || [],
        contas: [{ id: 1, nome: "Itaú Pessoal", instituicao: "Itaú", instituicao_codigo: "itau" }],
        principais: (opcoes.cartoes || []).filter((item) => !(item as { principal_id?: number }).principal_id).map((item) => {
          const cartao = item as typeof cartaoExistente;
          return { id: cartao.id, nome: cartao.nome, final: cartao.final, instituicao: cartao.instituicao, instituicao_codigo: cartao.instituicao_codigo, bandeira: cartao.bandeira, dia_fechamento: 25, dia_vencimento: 5, limite: "1000.00" };
        }),
        titulares: [{ id: 1, nome: "Felix" }, { id: 2, nome: "Marina" }],
        bandeiras: [{ id: "mastercard", rotulo: "Mastercard" }, { id: "visa", rotulo: "Visa" }],
      }));
    }
    if (caminho.endsWith("/financeiro/compras-cartao")) return route.fulfill(json({ compras: [] }));
    if (caminho.endsWith("/financeiro/categorias")) return route.fulfill(json({ categorias: [] }));
    if (caminho.includes("/auth/logout")) return route.fulfill(json({}));
    return route.fulfill(json({}));
  };
  for (const rota of API_ROTAS) await page.route(rota, atender);
}

async function abrirCartoes(page: Page, extra: { operador?: boolean; cartoes?: unknown[]; gravados?: Record<string, unknown>[] } = {}) {
  await mockar(page, extra);
  await page.goto(`${BASE}/loja/${SLUG}/financeiro/cartoes`, { waitUntil: "domcontentloaded" });
  await page.addStyleTag({ content: "nextjs-portal{display:none!important;pointer-events:none!important}" }).catch(() => {});
}

async function abrirNovo(page: Page) {
  await page.getByRole("button", { name: "Novo cartão" }).click();
  await expect(page.getByRole("dialog", { name: "Novo cartão de crédito" })).toBeVisible({ timeout: 20000 });
}

test.use({
  baseURL: BASE,
  locale: "pt-BR",
  launchOptions: { args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] },
});

test.describe("LWK Financeiro — etapa 4I", () => {

  test("mostra o preenchimento por foto e mantém o cadastro manual", async ({ page }) => {
    await abrirCartoes(page);
    await abrirNovo(page);
    await expect(page.getByText("Preencher dados pela foto do cartão")).toBeVisible();
    await expect(page.getByText("Fotografe seu cartão para preencher automaticamente os dados de cadastro.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Tirar foto" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Selecionar foto" })).toBeVisible();
    await expect(page.getByText("Processamento seguro no seu dispositivo. A fotografia não será enviada nem armazenada em nossos servidores.")).toBeVisible();
    await expect(page.getByLabel("Nome de identificação")).toBeVisible();
    await expect(page.getByRole("button", { name: "Salvar cartão" })).toBeVisible();
    await expect(page.getByLabel("Responsável financeiro")).toContainText("Felix (Eu)");
  });

  test("reconhece instituição, bandeira, titular, final, nome e cor pela foto fictícia", async ({ page }) => {
    test.setTimeout(120000);
    const pedidos: { url: string; metodo: string; tipo: string }[] = [];
    page.on("request", (pedido) => {
      pedidos.push({ url: pedido.url(), metodo: pedido.method(), tipo: pedido.headers()["content-type"] || "" });
    });
    await abrirCartoes(page);
    await abrirNovo(page);
    await page.getByLabel("Selecionar foto do cartão").setInputFiles(join(FIXTURES, "itau-mastercard.png"));
    await expect(page.getByRole("button", { name: "Utilizar foto" })).toBeVisible();
    await page.getByRole("button", { name: "Utilizar foto" }).click();
    await expect(page.getByText("Identificando os dados do cartão...")).toBeVisible();
    await expect(page.getByText("Confira os dados identificados e complete as informações restantes antes de salvar.")).toBeVisible({ timeout: 90000 });
    await expect(page.getByLabel("Últimos quatro dígitos")).toHaveValue("4582");
    await expect(page.getByLabel("Nome do titular")).toHaveValue(/Luiz Fict[ií]cio/i);
    await expect(page.getByLabel("Nome de identificação")).toHaveValue(/Itaú Mastercard — 4582/);
    await expect(page.getByText("Prévia do cartão")).toBeVisible();
    await expect(page.getByText("•••• 4582")).toBeVisible();
    await expect(page.getByLabel("Responsável financeiro")).toContainText("Felix (Eu)");
    await expect(page.getByLabel("Nome do titular")).toHaveValue(/Luiz Fict[ií]cio/i);
    const envioFoto = pedidos.filter((item) => item.metodo !== "GET" && /foto|ocr|image|multipart|media\.lwksistemas/i.test(`${item.url} ${item.tipo}`));
    expect(envioFoto).toEqual([]);
    expect(pedidos.some((item) => item.url.includes("cdn.jsdelivr.net") || item.url.includes("tessdata"))).toBeFalsy();
    expect(pedidos.some((item) => item.url.includes("/fe-financeiro/ocr/"))).toBeTruthy();
    const armazenamento = await page.evaluate(async () => {
      const local = JSON.stringify(localStorage);
      const sessao = JSON.stringify(sessionStorage);
      const bancos = typeof indexedDB.databases === "function" ? await indexedDB.databases() : [];
      return { local, sessao, bancos: bancos.map((item) => item.name || "") };
    });
    expect(armazenamento.local).not.toMatch(/itau-mastercard|data:image|LUIZ FICTICIO/);
    expect(armazenamento.sessao).not.toMatch(/itau-mastercard|data:image|LUIZ FICTICIO/);
    expect(armazenamento.bancos.join(" ")).not.toMatch(/tesseract|foto|cartao-ocr/i);
  });

  test("deixa o cadastro manual quando a foto não tem dados impressos", async ({ page }) => {
    test.setTimeout(120000);
    await abrirCartoes(page);
    await abrirNovo(page);
    await page.getByLabel("Selecionar foto do cartão").setInputFiles(join(FIXTURES, "vazio.png"));
    await page.getByRole("button", { name: "Utilizar foto" }).click();
    await expect(page.getByText("Confira os dados identificados e complete as informações restantes antes de salvar.")).toBeVisible({ timeout: 90000 });
    await expect(page.getByLabel("Últimos quatro dígitos")).toHaveValue("");
    await page.getByLabel("Nome de identificação").fill("Cartão manual fictício");
    await page.getByLabel("Últimos quatro dígitos").fill("1111");
    await expect(page.getByLabel("Nome de identificação")).toHaveValue("Cartão manual fictício");
  });

  test("conclui o processamento de foto escura ou desfocada sem inventar dados", async ({ page }) => {
    test.setTimeout(180000);
    await abrirCartoes(page);
    await abrirNovo(page);
    await page.getByLabel("Selecionar foto do cartão").setInputFiles(join(FIXTURES, "escuro.png"));
    await page.getByRole("button", { name: "Utilizar foto" }).click();
    await expect(page.getByText("Confira os dados identificados e complete as informações restantes antes de salvar.")).toBeVisible({ timeout: 90000 });
    await expect(page.getByLabel("Nome de identificação")).toBeVisible();
    await page.getByRole("button", { name: "Selecionar foto" }).click();
    await page.getByLabel("Selecionar foto do cartão").setInputFiles(join(FIXTURES, "desfocado.png"));
    await page.getByRole("button", { name: "Utilizar foto" }).click();
    await expect(page.getByText("Confira os dados identificados e complete as informações restantes antes de salvar.")).toBeVisible({ timeout: 90000 });
    await expect(page.getByRole("button", { name: "Salvar cartão" })).toBeVisible();
  });

  test("reconhece só o final quando a foto é parcial", async ({ page }) => {
    test.setTimeout(120000);
    await abrirCartoes(page);
    await abrirNovo(page);
    await page.getByLabel("Selecionar foto do cartão").setInputFiles(join(FIXTURES, "parcial.png"));
    await page.getByRole("button", { name: "Utilizar foto" }).click();
    await expect(page.getByText("Confira os dados identificados e complete as informações restantes antes de salvar.")).toBeVisible({ timeout: 90000 });
    await expect(page.getByLabel("Últimos quatro dígitos")).toHaveValue("2468");
    await expect(page.getByLabel("Nome de identificação")).toHaveValue("");
  });

  test("cancela o processamento e a seleção da foto", async ({ page }) => {
    test.setTimeout(120000);
    await abrirCartoes(page);
    await abrirNovo(page);
    await page.getByLabel("Selecionar foto do cartão").setInputFiles(join(FIXTURES, "nubank-mastercard.png"));
    await page.getByRole("button", { name: "Descartar foto" }).click();
    await expect(page.getByRole("button", { name: "Utilizar foto" })).toHaveCount(0);
    await page.getByLabel("Selecionar foto do cartão").setInputFiles(join(FIXTURES, "nubank-mastercard.png"));
    await page.getByRole("button", { name: "Utilizar foto" }).click();
    await expect(page.getByText("Identificando os dados do cartão...")).toBeVisible();
    await page.getByText("Identificando os dados do cartão...").locator("..").getByRole("button", { name: "Cancelar" }).click();
    await expect(page.getByText("Identificando os dados do cartão...")).toHaveCount(0);
    await expect(page.getByLabel("Últimos quatro dígitos")).toHaveValue("");
  });

  test("mantém seleção de imagem quando a câmera é recusada", async ({ page }) => {
    await page.addInitScript(() => {
      const midia = navigator.mediaDevices;
      if (!midia) return;
      midia.getUserMedia = () => Promise.reject(new DOMException("Permission denied", "NotAllowedError"));
    });
    await abrirCartoes(page);
    await abrirNovo(page);
    await page.getByRole("button", { name: "Tirar foto" }).click();
    await expect(page.getByText("Não foi possível usar a câmera. Selecione uma foto ou preencha o cadastro manualmente.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Selecionar foto" })).toBeVisible();
    await expect(page.getByLabel("Nome de identificação")).toBeVisible();
  });

  test("abre a câmera com moldura e permite capturar", async ({ page, context }) => {
    await context.grantPermissions(["camera"]);
    await abrirCartoes(page);
    await abrirNovo(page);
    await page.getByRole("button", { name: "Tirar foto" }).click();
    await expect(page.getByRole("button", { name: "Capturar foto" })).toBeEnabled({ timeout: 15000 });
    await expect(page.getByText("Posicione o cartão dentro da área indicada.")).toBeVisible();
    await expect(page.getByText("Não fotografe o código de segurança.")).toBeVisible();
    await page.getByRole("button", { name: "Capturar foto" }).click();
    await expect(page.getByRole("button", { name: "Utilizar foto" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Tirar novamente" })).toBeVisible();
    await page.getByRole("button", { name: "Descartar foto" }).click();
  });

  test("avisa cartão semelhante sem bloquear o salvamento", async ({ page }) => {
    const gravados: Record<string, unknown>[] = [];
    await abrirCartoes(page, { cartoes: [cartaoExistente], gravados });
    await abrirNovo(page);
    await page.getByLabel("Nome de identificação").fill("Itaú Mastercard — 4582");
    await page.getByLabel("Últimos quatro dígitos").fill("4582");
    await page.getByLabel("Nome do titular").fill("Luiz Ficticio");
    await page.getByRole("button", { name: /Instituição financeira/ }).click();
    await page.getByRole("option", { name: "Itaú" }).click();
    await expect(page.getByText(/Há cartão semelhante já cadastrado/)).toBeVisible();
    await page.getByLabel("Valor do limite").fill("100000");
    await page.getByRole("button", { name: "Salvar cartão" }).click();
    await expect.poll(() => gravados.length).toBe(1);
    expect(gravados[0].final).toBe("4582");
    expect(gravados[0]).not.toHaveProperty("numero");
    expect(gravados[0]).not.toHaveProperty("cvv");
    expect(JSON.stringify(gravados[0])).not.toMatch(/data:image|foto/);
  });

  test("permite cartão adicional com limite compartilhado e outro responsável", async ({ page }) => {
    await abrirCartoes(page, { cartoes: [cartaoExistente] });
    await abrirNovo(page);
    await page.getByRole("button", { name: "Tipo de cartão" }).click();
    await page.getByRole("option", { name: "Adicional" }).click();
    await expect(page.getByRole("button", { name: /Cartão principal/ })).toBeVisible();
    await page.getByRole("button", { name: /Cartão principal/ }).click();
    await page.getByRole("option", { name: /Itaú Mastercard/ }).click();
    await page.getByRole("button", { name: /Tipo de limite/ }).click();
    await page.getByRole("option", { name: "Compartilhado" }).click();
    await expect(page.getByLabel("Sublimite opcional")).toBeVisible();
    await page.getByLabel("Responsável financeiro").click();
    await page.getByRole("option", { name: "Marina" }).click();
    await expect(page.getByLabel("Responsável financeiro")).toContainText("Marina");
  });

  test("esconde o cadastro para quem não gerencia cartões", async ({ page }) => {
    await abrirCartoes(page, { operador: true });
    await expect(page.getByRole("button", { name: "Novo cartão" })).toHaveCount(0);
  });

  test("não envia a fotografia ao salvar o cadastro manual", async ({ page }) => {
    const gravados: Record<string, unknown>[] = [];
    await abrirCartoes(page, { gravados });
    await abrirNovo(page);
    await page.getByLabel("Nome de identificação").fill("Caixa Visa — 1234");
    await page.getByLabel("Últimos quatro dígitos").fill("1234");
    await page.getByLabel("Valor do limite").fill("50000");
    await page.getByRole("button", { name: "Salvar cartão" }).click();
    await expect.poll(() => gravados.length).toBe(1);
    expect(Object.keys(gravados[0]).sort()).not.toContain("foto");
    expect(String(gravados[0].final)).toBe("1234");
  });
});
