import { describe, expect, it } from "vitest";
import {
  aplicarDescontoNosItens,
  buildOrcamentosListQueryParams,
  formatDataValidade,
  montarObservacoesOrcamento,
  separarObservacoesOrcamento,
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

  it("aplica desconto proporcional nos itens", () => {
    const itens = [
      { procedure_id: 1, nome: "A", valor: "100.00", qtd: 1 },
      { procedure_id: 2, nome: "B", valor: "100.00", qtd: 1 },
    ];
    const out = aplicarDescontoNosItens(itens, 5000);
    const soma = out.reduce((acc, it) => acc + Number(it.valor_customizado) * it.quantidade, 0);
    expect(soma).toBeCloseTo(150, 2);
  });
});
