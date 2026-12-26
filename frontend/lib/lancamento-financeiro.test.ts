import { describe, expect, it } from "vitest";
import { alteraSaldo, classeSituacao, classeValor, filtrosAdicionaisAtivos, formasDoTipo, mascaraReais, mensagemSaldo, mesDoCalendario, rotuloSituacao, saldoDepois, subcategoriasDa } from "./lancamento-financeiro";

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
    expect(filtrosAdicionaisAtivos({ tipoData: "movimento", tipo: "", contaId: "", categoriaId: "4", subcategoriaId: "", situacao: "" })).toBe(1);
    expect(filtrosAdicionaisAtivos({ tipoData: "vencimento", tipo: "", contaId: "", categoriaId: "", subcategoriaId: "", situacao: "" })).toBe(1);
    expect(formasDoTipo("receita").some(([codigo]) => codigo === "debito_automatico")).toBe(false);
    expect(formasDoTipo("despesa")[0][0]).toBe("a_definir");
    const categorias = [{ id: 4, subcategorias: [{ id: 8, nome: "Supermercado" }] }, { id: 5, subcategorias: [{ id: 9, nome: "Salário" }] }];
    expect(subcategoriasDa(categorias, "4").map((item) => item.nome)).toEqual(["Supermercado"]);
    expect(filtrosAdicionaisAtivos({ tipoData: "movimento", tipo: "", contaId: "", categoriaId: "", subcategoriaId: "", situacao: "", exibirCancelados: true })).toBe(1);
    expect(classeSituacao("Cancelado")).toContain("slate");
    expect(classeSituacao("Previsto")).toContain("blue");
    expect(classeSituacao("Transferido")).toContain("emerald");
    expect(classeSituacao("Vencido")).toContain("rose");
    expect(classeSituacao("Estornado")).toContain("amber");
    expect(classeValor("cancelado", "receita")).toContain("slate");
    expect(rotuloSituacao({ status: "previsto", tipo: "receita", data_vencimento: "2026-12-20" }, "2026-12-21")).toBe("Vencido");
    expect(rotuloSituacao({ status: "realizado", tipo: "transferencia" }, "2026-12-21")).toBe("Transferido");
    expect(mesDoCalendario("2026-12-01")).toEqual({ ano: 2026, mes: 12 });
    expect(mesDoCalendario("2026-12")).toEqual({ ano: 2026, mes: 12 });
    expect(mesDoCalendario("", new Date(2026, 11, 26))).toEqual({ ano: 2026, mes: 12 });
  });
});
