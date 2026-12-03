import { describe, expect, it } from "vitest";
import { DEFAULT_COLUNAS_ESTOQUE } from "@/lib/clinica-estoque-colunas-config";
import {
  ESTOQUE_ACOES_WIDTH,
  ESTOQUE_COLUNA_RIGIDA,
  LARGURA_LISTAGEM_1366_MENU_ABERTO,
  larguraFixaListagem,
  largurasColunasEstoque,
} from "@/lib/estoque-listagem-colunas";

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

describe("larguras da listagem de estoque", () => {
  it("reserva a coluna de ações dentro dos 100% no layout padrão", () => {
    const widths = largurasColunasEstoque(DEFAULT_COLUNAS_ESTOQUE);
    expect(widths.preco_custo).toBe(ESTOQUE_COLUNA_RIGIDA.preco_custo);
    expect(widths.lote).toBe(ESTOQUE_COLUNA_RIGIDA.lote);
    expect(widths.numero_nota).toBe(ESTOQUE_COLUNA_RIGIDA.numero_nota);
    expect(widths.validade).toBe(ESTOQUE_COLUNA_RIGIDA.validade);
    expect(widths.nome).toContain(ESTOQUE_ACOES_WIDTH);
    expect(widths.ultimo_fornecedor).toContain("100%");
    expect(larguraFixaListagem(DEFAULT_COLUNAS_ESTOQUE)).toBeLessThan(
      LARGURA_LISTAGEM_1366_MENU_ABERTO - 160,
    );
  });

  it("com marca e categoria ainda sobra espaço para o nome, sem estourar 1366", () => {
    const widths = largurasColunasEstoque(TODAS);
    expect(widths.marca).toContain(ESTOQUE_ACOES_WIDTH);
    expect(widths.categoria).toContain(ESTOQUE_ACOES_WIDTH);
    expect(larguraFixaListagem(TODAS)).toBeLessThan(LARGURA_LISTAGEM_1366_MENU_ABERTO - 120);
  });
});
