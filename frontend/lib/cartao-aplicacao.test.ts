import { describe, expect, it } from "vitest";
import { formularioCartaoVazio } from "./cartao-financeiro";
import { aplicarLeituraCartao } from "./cartao-aplicacao";
import { lerTextoCartao } from "./cartao-ocr";

describe("aplicação da leitura no cadastro", () => {
  it("preenche campos vazios e não troca o responsável financeiro pelo titular da foto", () => {
    const leitura = lerTextoCartao("ITAU\nMASTERCARD\nLUIZ FICTICIO\n•••• 4582");
    const resultado = aplicarLeituraCartao(formularioCartaoVazio(), leitura, new Set(), false);
    expect(resultado.formulario.nome).toBe("Itaú Mastercard — 4582");
    expect(resultado.formulario.instituicao_codigo).toBe("itau");
    expect(resultado.formulario.titular).toBe("Luiz Ficticio");
    expect(resultado.formulario.final).toBe("4582");
    expect(resultado.formulario.responsavel_usuario_id).toBe("");
    expect(resultado.formulario.compartilhado).toBe(false);
    expect(resultado.preenchidos).toContain("final");
  });

  it("pede confirmação antes de sobrescrever o que foi digitado", () => {
    const formulario = { ...formularioCartaoVazio(), nome: "Cartão da casa", final: "1111" };
    const leitura = lerTextoCartao("NUBANK MASTERCARD LUIZ FICTICIO 7890");
    const resultado = aplicarLeituraCartao(formulario, leitura, new Set(["nome", "final"]), false);
    expect(resultado.conflitos).toEqual(expect.arrayContaining(["nome", "final"]));
    expect(resultado.formulario.nome).toBe("Cartão da casa");
    expect(resultado.formulario.final).toBe("1111");
  });
});
