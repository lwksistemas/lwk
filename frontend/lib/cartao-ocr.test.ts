import { describe, expect, it } from "vitest";
import { descartarNumeroCompleto, extrairFinalCartao, lerTextoCartao, sugerirNomeCartao } from "./cartao-ocr";
import { avisoDuplicidade, cartoesSemelhantes } from "./cartao-duplicidade";
import type { CartaoFinanceiro } from "./cartao-financeiro";

describe("leitura local do cartão", () => {
  it("aproveita só os últimos quatro dígitos mesmo se o número completo aparecer", () => {
    expect(extrairFinalCartao("4111 1111 1111 4582")).toBe("4582");
    expect(extrairFinalCartao("•••• 4582")).toBe("4582");
    expect(descartarNumeroCompleto("4111 1111 1111 4582")).not.toMatch(/4111/);
    expect(lerTextoCartao("ITAU MASTERCARD 4111 1111 1111 4582").final).toBe("4582");
  });

  it("identifica instituição, bandeira, titular e sugere o nome", () => {
    const leitura = lerTextoCartao("ITAU\nMASTERCARD\nLUIZ FICTICIO\n•••• 4582");
    expect(leitura.instituicao_codigo).toBe("itau");
    expect(leitura.bandeira).toBe("mastercard");
    expect(leitura.titular).toBe("Luiz Ficticio");
    expect(leitura.final).toBe("4582");
    expect(leitura.nome).toBe("Itaú Mastercard — 4582");
    expect(lerTextoCartao("LUIZ FICTICIO MASTERCARD").titular).toBe("Luiz Ficticio");
    expect(leitura.cor).toBe("#EC7000");
  });

  it("não inventa instituição nem bandeira quando o texto é insuficiente", () => {
    const leitura = lerTextoCartao("CARTAO SEM DADOS");
    expect(leitura.instituicao_codigo).toBe("");
    expect(leitura.bandeira).toBe("");
    expect(leitura.final).toBe("");
    expect(sugerirNomeCartao("", "visa", "1234")).toBe("");
  });

  it("reconhece Caixa Visa e Nubank Mastercard nos exemplos pedidos", () => {
    expect(lerTextoCartao("CAIXA VISA FINAL 1234").nome).toBe("Caixa Visa — 1234");
    expect(lerTextoCartao("NUBANK MASTERCARD 7890").nome).toBe("Nubank Mastercard — 7890");
    expect(lerTextoCartao("SANTANDER VISA 5678").nome).toBe("Santander Visa — 5678");
  });
});

describe("duplicidade de cartão", () => {
  const existente = {
    id: 1,
    nome: "Itaú Mastercard — 4582",
    instituicao: "Itaú",
    instituicao_codigo: "itau",
    bandeira: "mastercard",
    titular: "Luiz Ficticio",
    titular_usuario_id: 1,
    final: "4582",
    tipo: "principal",
    tipo_rotulo: "Principal",
    principal_id: null,
    limite_modo: "individual",
    dia_fechamento: 25,
    dia_vencimento: 5,
    conta_pagamento_id: null,
    conta_pagamento: "",
    cor: "#EC7000",
    observacoes: "",
    ativo: true,
    situacao: "ativo",
    fatura_atual: "0.00",
    fatura_situacao: "aberta",
    fatura_competencia: "",
    fechamento: "",
    vencimento: "",
    melhor_dia: "",
    movimentos: 0,
    pode_excluir: true,
    versao: "1",
    responsavel_usuario_id: null,
    compartilhado: false,
  } as CartaoFinanceiro;

  it("avisa cartão semelhante sem bloquear finais iguais de cartões diferentes", () => {
    const semelhantes = cartoesSemelhantes({
      instituicao_codigo: "itau",
      bandeira: "mastercard",
      final: "4582",
      titular: "Luiz Ficticio",
      compartilhado: false,
    }, [existente]);
    expect(semelhantes).toHaveLength(1);
    expect(avisoDuplicidade(semelhantes)).toMatch(/Confira/);
    expect(cartoesSemelhantes({
      instituicao_codigo: "nubank",
      bandeira: "mastercard",
      final: "4582",
      titular: "Outra Pessoa",
    }, [existente])).toHaveLength(0);
  });
});
