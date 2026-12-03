import { describe, expect, it } from "vitest";
import type { Consulta } from "@/components/clinica-beleza/consultas/consultas-types";
import {
  resolverReceberSucessoModo,
  situacaoIsentoLabel,
  tituloReceberSucesso,
} from "@/components/clinica-beleza/consultas/receber/receber-sucesso-modo";

function consulta(partial: Partial<Consulta>): Consulta {
  return {
    id: 1,
    status: "COMPLETED",
    patient: 1,
    patient_name: "Teste",
    ...partial,
  } as Consulta;
}

describe("resolverReceberSucessoModo", () => {
  it("novo recebimento quando há snapshot", () => {
    expect(
      resolverReceberSucessoModo({
        consulta: consulta({ payment_status: "PAID", valor_pago: 100 }),
        reciboSnapshot: { totalLiquido: 100 },
        precisaComplementar: false,
        ehAPrazo: false,
      }),
    ).toBe("novo_recebimento");
  });

  it("comprovante pago ao reabrir Pago sem snapshot", () => {
    expect(
      resolverReceberSucessoModo({
        consulta: consulta({
          payment_status: "PAID",
          valor_pago: 200,
          valor_restante: 0,
          valor_procedimentos: 200,
        }),
        reciboSnapshot: null,
        precisaComplementar: false,
        ehAPrazo: false,
      }),
    ).toBe("comprovante_pago");
  });

  it("comprovante isento para retorno gratuito", () => {
    expect(
      resolverReceberSucessoModo({
        consulta: consulta({
          retorno_gratuito: true,
          valor_pago: 0,
          valor_procedimentos: 0,
          valor_consulta: 0,
        }),
        reciboSnapshot: null,
        precisaComplementar: false,
        ehAPrazo: false,
      }),
    ).toBe("comprovante_isento");
  });
});

describe("tituloReceberSucesso", () => {
  it("usa os títulos aprovados", () => {
    expect(tituloReceberSucesso("novo_recebimento")).toBe("Pagamento registrado com sucesso");
    expect(tituloReceberSucesso("comprovante_pago")).toBe("Comprovante de pagamento");
    expect(tituloReceberSucesso("comprovante_isento")).toBe("Comprovante de atendimento");
  });
});

describe("situacaoIsentoLabel", () => {
  it("diferencia retorno e isento", () => {
    expect(situacaoIsentoLabel(consulta({ retorno_gratuito: true }))).toBe("Retorno gratuito");
    expect(situacaoIsentoLabel(consulta({ retorno_gratuito: false }))).toBe("Isento");
  });
});
