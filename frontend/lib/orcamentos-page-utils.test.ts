import { describe, expect, it } from "vitest";
import {
  aplicarDescontoNosItens,
  buildOrcamentosListQueryParams,
  descontoEmCentavos,
  formatDataValidade,
  montarObservacoesOrcamento,
  separarObservacoesOrcamento,
  totaisOrcamentoExibicao,
  validadeDiasAteData,
} from "@/components/clinica-beleza/orcamentos-page/orcamentos-page-utils";

describe("buildOrcamentosListQueryParams", () => {
  it("marca lista=1 e vista pendentes", () => {
    expect(
      buildOrcamentosListQueryParams({
        vista: "pendentes",
        dataInicio: "2026-12-01",
        dataFim: "2026-12-31",
      }),
    ).toEqual({
      lista: 1,
      vista: "pendentes",
      data_inicio: "2026-12-01",
      data_fim: "2026-12-31",
    });
  });
});

describe("formatDataValidade / validadeDiasAteData", () => {
  it("formata ISO sem fuso", () => {
    expect(formatDataValidade("2027-01-02")).toBe("02/01/2027");
  });

  it("calcula dias até a validade", () => {
    expect(validadeDiasAteData("2026-12-12", new Date(2026, 11, 2))).toBe(10);
  });
});

describe("observações e desconto", () => {
  it("monta e separa condições", () => {
    const texto = montarObservacoesOrcamento("Pix em 3x", "Cliente preferencial");
    expect(texto).toContain("Condições: Pix em 3x");
    expect(separarObservacoesOrcamento(texto)).toEqual({
      condicoes: "Pix em 3x",
      observacoes: "Cliente preferencial",
    });
  });

  it("aplica desconto proporcional e preserva valor negociado", () => {
    const itens = [
      { procedure_id: 1, nome: "A", valor: "100.00", qtd: 1 },
      { procedure_id: 2, nome: "B", valor: "100.00", qtd: 1 },
    ];
    const out = aplicarDescontoNosItens(itens, 5000);
    const soma = out.reduce((acc, it) => acc + Number(it.valor_customizado) * it.quantidade, 0);
    expect(soma).toBeCloseTo(150, 2);
    expect(out[0].valor_original).toBe("100.00");
    expect(out[1].valor_original).toBe("100.00");
    expect(Number(out[0].valor_customizado)).toBeLessThan(100);
  });

  it("converte desconto percentual em centavos", () => {
    expect(descontoEmCentavos("10", "percentual", 20000)).toBe(2000);
    expect(descontoEmCentavos("50", "reais", 20000)).toBe(5000);
  });

  it("calcula totais de exibição com desconto implícito", () => {
    expect(
      totaisOrcamentoExibicao(
        [
          { valor_original: "100", valor_customizado: "90", quantidade: 1 },
          { valor_original: "100", valor_customizado: "90", quantidade: 1 },
        ],
        "180",
      ),
    ).toEqual({ subtotal: 200, desconto: 20, total: 180 });
  });

  it("cenário orçamento 49: tabela comercial + resumo sem duplicar desconto", () => {
    const itens = [
      { valor_original: "130", valor_customizado: "104.37", quantidade: 1 },
      { valor_original: "380", valor_customizado: "305.07", quantidade: 1 },
      { valor_original: "300", valor_customizado: "240.86", quantidade: 1 },
    ];
    const totais = totaisOrcamentoExibicao(itens, "651.00");
    expect(totais).toEqual({ subtotal: 810, desconto: 159, total: 651 });
    const somaTabela = itens.reduce(
      (acc, it) => acc + Number(it.valor_original) * it.quantidade,
      0,
    );
    expect(somaTabela).toBe(810);
  });
});
