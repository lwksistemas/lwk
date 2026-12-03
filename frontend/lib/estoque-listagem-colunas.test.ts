import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { EstoqueProdutosTable } from "@/components/clinica-beleza/estoque/EstoqueProdutosTable";
import type { EstoqueProduto } from "@/components/clinica-beleza/estoque/estoque-types";
import { DEFAULT_COLUNAS_ESTOQUE } from "@/lib/clinica-estoque-colunas-config";
import {
  ESTOQUE_ACOES_WIDTH,
  trilhasListagemEstoque,
} from "@/lib/estoque-listagem-colunas";
import { calcularPosicaoMenuAcoes } from "@/lib/estoque-menu-posicao";

function produtoDeTeste(indice: number): EstoqueProduto {
  return {
    id: indice + 1,
    nome: `Toxina botulínica tipo A — apresentação comercial longa ${indice + 1}`,
    categoria: indice % 3 === 0 ? 1 : 2,
    categoria_display: indice % 3 === 0 ? "Toxina" : "Descartável",
    ultimo_fornecedor: "Distribuidora Nacional de Insumos Estéticos e Farmacêuticos Ltda",
    quantidade_atual: 12,
    quantidade_utilizavel: 10,
    quantidade_minima: 2,
    preco_custo: indice === 0 ? 80000 : 19.9,
    validade: "2026-12-31",
    lote: "12345678901234567890",
    numero_nota: "123456",
    validade_proxima: indice % 5 === 0,
    tipo_item: indice % 7 === 0 ? "equipamento" : "consumo",
    is_active: true,
  };
}

const TODAS = [
  "nome",
  "ultimo_fornecedor",
  "marca",
  "categoria",
  "quantidade_atual",
  "quantidade_utilizavel",
  "quantidade_minima",
  "preco_custo",
  "lote",
  "numero_nota",
  "validade",
  "status",
];

describe("grade da listagem de estoque", () => {
  it("mantém a coluna de ações fixa no fim e só encolhe nome e fornecedor", () => {
    const trilhas = trilhasListagemEstoque(DEFAULT_COLUNAS_ESTOQUE);
    expect(trilhas.at(-1)).toBe(ESTOQUE_ACOES_WIDTH);
    expect(trilhas.filter((trilha) => trilha === ESTOQUE_ACOES_WIDTH)).toHaveLength(1);
    expect(trilhas.some((trilha) => trilha.includes("calc(") || trilha.includes("%"))).toBe(false);
    expect(trilhas[0]).toBe("minmax(0, 2.4fr)");
    expect(trilhas[1]).toBe("minmax(0, 1.6fr)");
    for (const trilha of trilhas.slice(2, -1)) {
      expect(trilha).toBe("max-content");
    }
  });

  it("não devolve a coluna de ações ao espaço flexível quando entram marca e categoria", () => {
    const trilhas = trilhasListagemEstoque(TODAS);
    expect(trilhas.at(-1)).toBe(ESTOQUE_ACOES_WIDTH);
    expect(trilhas.filter((trilha) => trilha.startsWith("minmax(0,"))).toEqual([
      "minmax(0, 2.4fr)",
      "minmax(0, 1.6fr)",
      "minmax(0, 1fr)",
      "minmax(0, 1fr)",
    ]);
    expect(trilhas.filter((trilha) => trilha === "max-content")).toHaveLength(8);
  });
});

describe("regressão da coluna de ações", () => {
  it("mantém o menu nas 37 linhas e não volta a usar tabela de largura fixa", () => {
    const html = renderToStaticMarkup(
      createElement(EstoqueProdutosTable, {
        produtos: Array.from({ length: 37 }, (_, indice) => produtoDeTeste(indice)),
        resumo: null,
        onAction: () => undefined,
      }),
    );
    expect(html.match(/aria-label="Ações do produto"/g)).toHaveLength(37);
    expect(html).toContain('data-testid="estoque-grade"');
    expect(html).toContain(`grid-template-columns:${trilhasListagemEstoque(DEFAULT_COLUNAS_ESTOQUE).join(" ")}`);
    expect(html.endsWith(ESTOQUE_ACOES_WIDTH) || html.includes(`${ESTOQUE_ACOES_WIDTH}`)).toBe(true);
    expect(html).not.toContain("table-fixed");
    expect(html).toContain("A vencer");
    expect(html).toContain("R$");
    expect(html).toContain("31/12/2026");
    expect(html).toContain("12345678901234567890");
  });
});

function filtrarComoAListagem(
  produtos: EstoqueProduto[],
  filtro: { tipo?: string; validade?: boolean; categoria?: number; busca?: string },
) {
  const busca = (filtro.busca || "").trim().toLowerCase();
  return produtos.filter((produto) => {
    if (filtro.tipo && produto.tipo_item !== filtro.tipo) return false;
    if (filtro.validade && !produto.validade_proxima) return false;
    if (filtro.categoria && produto.categoria !== filtro.categoria) return false;
    if (busca) {
      const texto = `${produto.nome} ${produto.ultimo_fornecedor || ""}`.toLowerCase();
      if (!texto.includes(busca)) return false;
    }
    return true;
  });
}

function htmlDaLista(produtos: EstoqueProduto[]) {
  return renderToStaticMarkup(
    createElement(EstoqueProdutosTable, {
      produtos,
      resumo: null,
      onAction: () => undefined,
    }),
  );
}

describe("regressão do menu com filtros", () => {
  const base = Array.from({ length: 37 }, (_, indice) => produtoDeTeste(indice));
  const casos = [
    { nome: "tipo equipamento", filtro: { tipo: "equipamento" }, quantidade: 6 },
    { nome: "validade próxima", filtro: { validade: true }, quantidade: 8 },
    { nome: "categoria Toxina", filtro: { categoria: 1 }, quantidade: 13 },
    { nome: "pesquisa da última linha", filtro: { busca: "longa 37" }, quantidade: 1 },
  ];

  it.each(casos)("mantém o menu na última linha com $nome", ({ filtro, quantidade }) => {
    const lista = filtrarComoAListagem(base, filtro);
    const html = htmlDaLista(lista);
    const ultimo = lista[lista.length - 1];
    expect(lista).toHaveLength(quantidade);
    expect(html.match(/aria-label="Ações do produto"/g)).toHaveLength(quantidade);
    expect(html).toContain(ultimo.nome);
    expect(html).toContain(ESTOQUE_ACOES_WIDTH);
    expect(html).not.toContain("table-fixed");
  });

  it("abre o menu da última linha filtrada dentro da tela", () => {
    const posicao = calcularPosicaoMenuAcoes(
      { top: 690, bottom: 722, right: 1288 },
      { width: 1366, height: 768 },
      420,
    );
    expect(posicao.flipUp).toBe(true);
    expect(posicao.top - posicao.maxHeight).toBeGreaterThanOrEqual(72);
    expect(posicao.top).toBeLessThanOrEqual(722);
    expect(posicao.left).toBeGreaterThanOrEqual(8);
    expect(posicao.left + 240).toBeLessThanOrEqual(1366);
  });
});

describe("menu de ações da listagem", () => {
  it("abre para cima na última linha e permanece dentro da tela", () => {
    const posicao = calcularPosicaoMenuAcoes(
      { top: 700, bottom: 732, right: 1300 },
      { width: 1366, height: 768 },
      420,
    );
    expect(posicao.flipUp).toBe(true);
    expect(posicao.top - posicao.maxHeight).toBeGreaterThanOrEqual(72);
    expect(posicao.top).toBeLessThanOrEqual(700);
    expect(posicao.left + 240).toBeLessThanOrEqual(1366);
    expect(posicao.maxHeight).toBeGreaterThan(200);
  });

  it("abre para baixo na primeira linha sem passar do rodapé", () => {
    const posicao = calcularPosicaoMenuAcoes(
      { top: 120, bottom: 152, right: 1300 },
      { width: 1366, height: 768 },
      420,
    );
    expect(posicao.flipUp).toBe(false);
    expect(posicao.top).toBeGreaterThanOrEqual(152);
    expect(posicao.top + posicao.maxHeight).toBeLessThanOrEqual(768);
  });
});
