import { describe, expect, it } from "vitest";
import {
  montarContaPacoteComQuantidades,
  montarResumoFinanceiroProtocoloForm,
  ratearLiquidoPorSessao,
  ratearValor,
  valoresDasSessoes,
  rotuloSituacaoProtocolo,
  somaDistribuicao,
} from "@/components/clinica-beleza/prontuario/protocolo-personalizado-utils";

describe("montarContaPacoteComQuantidades", () => {
  it("calcula PRP×4 + Botox×1 com 20% no total", () => {
    const conta = montarContaPacoteComQuantidades(
      [
        { preco: 700, quantidade: 4 },
        { preco: 1500, quantidade: 1 },
      ],
      "total",
      "percentual",
      20,
    );
    expect(conta.bruto).toBe(4300);
    expect(conta.desconto).toBe(860);
    expect(conta.liquido).toBe(3440);
  });
});

describe("montarResumoFinanceiroProtocoloForm", () => {
  it("usa totais do pacote e média por sessão", () => {
    const resumo = montarResumoFinanceiroProtocoloForm(
      { bruto: 4300, desconto: 860, liquido: 3440 },
      4,
    );
    expect(resumo.valorTotalSemDesconto).toBe(4300);
    expect(resumo.desconto).toBe(860);
    expect(resumo.valorFinal).toBe(3440);
    expect(resumo.quantidadeSessoes).toBe(4);
    expect(resumo.valorPorSessao).toBe(1075);
    expect(resumo.valorPorSessaoComDesconto).toBe(860);
  });
});

describe("ratearValor do pacote 500 menos 100", () => {
  it("fecha 80, 240 e 80", () => {
    const conta = montarContaPacoteComQuantidades(
      [
        { preco: 100, quantidade: 1 },
        { preco: 300, quantidade: 1 },
        { preco: 100, quantidade: 1 },
      ],
      "total",
      "fixo",
      100,
    );
    expect(conta.bruto).toBe(500);
    expect(conta.desconto).toBe(100);
    expect(conta.liquido).toBe(400);
    const pesos = [100, 300, 100];
    expect(ratearValor(conta.desconto, pesos)).toEqual([20, 60, 20]);
    const liquidos = ratearValor(conta.liquido, pesos);
    expect(liquidos).toEqual([80, 240, 80]);
    expect(liquidos.reduce((a, b) => a + b, 0)).toBe(400);
  });

  it("deixa o centavo restante na última linha", () => {
    const partes = ratearValor(100, [1, 1, 1]);
    expect(partes).toEqual([33.33, 33.33, 33.34]);
    expect(partes.reduce((a, b) => a + b, 0)).toBe(100);
  });
});

describe("ratearLiquidoPorSessao", () => {
  it("rateia 3440 como 1760 + 560×3", () => {
    const partes = ratearLiquidoPorSessao(3440, [2200, 700, 700, 700]);
    expect(partes).toEqual([1760, 560, 560, 560]);
    expect(partes.reduce((a, b) => a + b, 0)).toBe(3440);
  });
});

describe("valoresDasSessoes", () => {
  const itens = [
    { preco: 100, quantidade: 1, distribuicao: [{ sessao: 1, quantidade: 1 }] },
    { preco: 300, quantidade: 1, distribuicao: [{ sessao: 1, quantidade: 1 }] },
    { preco: 100, quantidade: 1, distribuicao: [{ sessao: 2, quantidade: 1 }] },
  ];

  it("mostra 320 e 80 quando o desconto de 100 está no total", () => {
    const partes = valoresDasSessoes(itens, 2, "total", "fixo", 100, 400);
    expect(partes).toEqual([320, 80]);
    expect(partes.reduce((a, b) => a + b, 0)).toBe(400);
  });

  it("aplica desconto em reais ou porcentagem em cada procedimento", () => {
    const partes = valoresDasSessoes(
      [
        { preco: 100, quantidade: 1, distribuicao: [{ sessao: 1, quantidade: 1 }], desconto_tipo: "percentual", desconto_valor: 10 },
        { preco: 300, quantidade: 1, distribuicao: [{ sessao: 1, quantidade: 1 }], desconto_tipo: "fixo", desconto_valor: 0 },
        { preco: 100, quantidade: 1, distribuicao: [{ sessao: 2, quantidade: 1 }], desconto_tipo: "fixo", desconto_valor: 20 },
      ],
      2,
      "individual",
      "fixo",
      0,
      0,
    );
    expect(partes).toEqual([390, 80]);
  });
});

describe("somaDistribuicao", () => {
  it("soma células", () => {
    expect(somaDistribuicao([{ sessao: 1, quantidade: 2 }, { sessao: 3, quantidade: 1 }])).toBe(3);
  });
});

describe("rotuloSituacaoProtocolo", () => {
  it("rotula situações derivadas", () => {
    expect(rotuloSituacaoProtocolo("aguardando_inicio")).toBe("Aguardando início");
    expect(rotuloSituacaoProtocolo("em_andamento")).toBe("Em andamento");
    expect(rotuloSituacaoProtocolo("concluido")).toBe("Concluído");
    expect(rotuloSituacaoProtocolo("cancelado")).toBe("Cancelado");
  });
});
