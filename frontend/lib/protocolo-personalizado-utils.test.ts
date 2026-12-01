import { describe, expect, it } from "vitest";
import {
  montarResumoFinanceiroProtocoloForm,
  rotuloSituacaoProtocolo,
} from "@/components/clinica-beleza/prontuario/protocolo-personalizado-utils";

describe("montarResumoFinanceiroProtocoloForm", () => {
  it("multiplica composição da sessão pela quantidade", () => {
    const resumo = montarResumoFinanceiroProtocoloForm(
      { bruto: 350, desconto: 35, liquido: 315 },
      4,
    );
    expect(resumo.valorPorSessao).toBe(350);
    expect(resumo.quantidadeSessoes).toBe(4);
    expect(resumo.valorTotalSemDesconto).toBe(1400);
    expect(resumo.desconto).toBe(140);
    expect(resumo.valorFinal).toBe(1260);
    expect(resumo.valorPorSessaoComDesconto).toBe(315);
  });

  it("usa ao menos uma sessão", () => {
    const resumo = montarResumoFinanceiroProtocoloForm({ bruto: 100, desconto: 0, liquido: 100 }, 0);
    expect(resumo.quantidadeSessoes).toBe(1);
    expect(resumo.valorFinal).toBe(100);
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
