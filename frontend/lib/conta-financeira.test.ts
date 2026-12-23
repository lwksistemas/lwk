import { describe, expect, it } from "vitest";
import { filtrarInstituicoes } from "@/lib/instituicoes-financeiras";
import { aoMudarTipo, filtrarContas, formularioVazio, valorParaCampo, type ContaFinanceira } from "@/lib/conta-financeira";

describe("contas financeiras", () => {
  it("encontra instituição sem acento e mantém Outros", () => {
    expect(filtrarInstituicoes("economica").map((item) => item.codigo)).toEqual(["caixa"]);
    expect(filtrarInstituicoes("").some((item) => item.codigo === "outros")).toBe(true);
    expect(filtrarInstituicoes("").length).toBe(15);
  });

  it("investimento sai do saldo disponível e carteira limpa agência", () => {
    const base = formularioVazio("2026-12-20");
    const investimento = aoMudarTipo({ ...base, considerar_disponivel: true, agencia: "1234" }, "investimento");
    expect(investimento.considerar_disponivel).toBe(false);
    expect(investimento.icone).toBe("investimento");
    const carteira = aoMudarTipo({ ...base, instituicao_codigo: "itau", instituicao: "Itaú", agencia: "1234", numero: "9" }, "carteira");
    expect(carteira.agencia).toBe("");
    expect(carteira.numero).toBe("");
    expect(carteira.instituicao).toBe("");
    expect(carteira.instituicao_codigo).toBe("");
  });

  it("formata saldo negativo e filtra a lista pelo titular", () => {
    expect(valorParaCampo("-10.50")).toBe("-10,50");
    const conta = {
      nome: "Reserva",
      instituicao: "Nubank",
      titular: "Ana",
      tipo_rotulo: "Conta corrente",
      agencia: "",
      numero: "",
    } as ContaFinanceira;
    expect(filtrarContas([conta], "ana")).toHaveLength(1);
    expect(filtrarContas([conta], "itau")).toHaveLength(0);
    const nubank = { ...conta, instituicao_codigo: "nubank", tipo: "corrente", ativa: true } as ContaFinanceira;
    const filtro = { instituicao: "nubank", tipo: "corrente", titular: "Ana", responsavel: "", situacao: "ativas" as const };
    expect(filtrarContas([nubank], "", filtro)).toHaveLength(1);
    expect(filtrarContas([nubank], "", { ...filtro, situacao: "inativas" })).toHaveLength(0);
  });
});
