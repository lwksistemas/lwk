import { describe, expect, it } from "vitest";
import { alteraSaldo, filtrosAdicionaisAtivos, mascaraReais, mensagemSaldo, saldoDepois, subcategoriasDa } from "./lancamento-financeiro";

describe("lançamentos", () => {
  it("formata o valor em reais e avisa o efeito no saldo", () => {
    expect(mascaraReais("500000")).toBe("R$\u00a05.000,00");
    expect(alteraSaldo(true, "2026-12-05", "2026-12-01")).toBe(true);
    expect(alteraSaldo(true, "2026-11-30", "2026-12-01")).toBe(false);
    expect(alteraSaldo(false, "2026-12-05", "2026-12-01")).toBe(false);
    expect(mensagemSaldo("receita", false, false, false)).toContain("não altera o saldo");
    expect(saldoDepois(1000, "despesa", 1500, true)).toBe(-500);
    expect(saldoDepois(1000, "despesa", 1500, false)).toBe(1000);
  });

  it("conta só os filtros adicionais e limita a subcategoria à categoria", () => {
    expect(filtrosAdicionaisAtivos({ tipoData: "vencimento", tipo: "", contaId: "", categoriaId: "4", subcategoriaId: "", situacao: "" })).toBe(1);
    const categorias = [{ id: 4, subcategorias: [{ id: 8, nome: "Supermercado" }] }, { id: 5, subcategorias: [{ id: 9, nome: "Salário" }] }];
    expect(subcategoriasDa(categorias, "4").map((item) => item.nome)).toEqual(["Supermercado"]);
  });
});
