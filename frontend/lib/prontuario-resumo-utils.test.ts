import { describe, expect, it } from "vitest";
import type { Consulta } from "@/components/clinica-beleza/consultas/consultas-types";
import {
  buildProntuarioResumoKpis,
  descricaoProcedimentosAtendimento,
  filtrarConsultasResumo,
} from "@/components/clinica-beleza/prontuario/prontuario-resumo-utils";

const consulta = (partial: Partial<Consulta> & Pick<Consulta, "id" | "status">): Consulta =>
  ({
    patient: 1,
    procedure: 1,
    patient_name: "Ana",
    professional_name: "Dra. Lia",
    procedure_name: "Limpeza de pele",
    valor_consulta: 0,
    total_evolucoes: 0,
    ...partial,
  }) as Consulta;

describe("prontuario resumo utils", () => {
  it("monta KPIs clínicos e financeiros alinhados ao badge", () => {
    const kpis = buildProntuarioResumoKpis([
      consulta({
        id: 1,
        status: "COMPLETED",
        data_fim: "2026-10-01T10:00:00",
        valor_pago: 100,
        valor_restante: 0,
        payment_status: "PAID",
      }),
      consulta({
        id: 2,
        status: "COMPLETED",
        data_fim: "2026-11-01T10:00:00",
        retorno_gratuito: true,
        valor_consulta: 0,
        valor_pagamento: 0,
        valor_pago: 0,
        valor_restante: 0,
      }),
      // retorno_gratuito com procedimento cobrado NÃO conta como Retorno no badge
      consulta({
        id: 5,
        status: "COMPLETED",
        data_fim: "2026-10-15T10:00:00",
        retorno_gratuito: true,
        valor_consulta: 0,
        valor_procedimentos: 200,
        valor_pagamento: 200,
        valor_pago: 200,
        valor_restante: 0,
        payment_status: "PAID",
      }),
      consulta({ id: 3, status: "CANCELLED", valor_pago: 0, valor_restante: 50 }),
      consulta({
        id: 4,
        status: "RECEBER",
        appointment_date: "2026-12-01T10:00:00",
        valor_pago: 40,
        valor_restante: 60,
        payment_status: "PARTIAL",
        valor_pagamento: 100,
      }),
    ]);
    expect(kpis.total).toBe(5);
    expect(kpis.finalizados).toBe(3);
    expect(kpis.retornos).toBe(1);
    expect(kpis.cancelados).toBe(1);
    expect(kpis.ultimoEm).toBe("2026-11-01T10:00:00");
    expect(kpis.totalRecebido).toBe(340);
    expect(kpis.aReceber).toBe(60);
  });

  it("filtra e ordena do mais recente ao mais antigo", () => {
    const agora = new Date("2026-11-15T12:00:00");
    const lista = filtrarConsultasResumo(
      [
        consulta({
          id: 1,
          status: "COMPLETED",
          data_fim: "2026-10-01T10:00:00",
          professional_name: "Dra. Lia",
          procedure_name: "Botox",
        }),
        consulta({
          id: 2,
          status: "SCHEDULED",
          appointment_date: "2026-11-20T10:00:00",
          professional_name: "Dr. Rui",
          procedure_name: "Peeling",
        }),
        consulta({
          id: 3,
          status: "CANCELLED",
          appointment_date: "2026-11-10T10:00:00",
          professional_name: "Dra. Lia",
          procedure_name: "Botox",
        }),
      ],
      {
        periodo: "90",
        profissional: "Dra. Lia",
        procedimento: "Botox",
        status: "",
      },
      agora,
    );
    expect(lista.map((c) => c.id)).toEqual([3, 1]);
  });

  it("explica atendimento sem procedimento e marca o retorno", () => {
    expect(
      descricaoProcedimentosAtendimento(
        consulta({ id: 1, status: "COMPLETED", procedure_name: "Limpeza de pele" }),
      ),
    ).toBe("Limpeza de pele");
    expect(
      descricaoProcedimentosAtendimento(
        consulta({
          id: 2,
          status: "COMPLETED",
          procedure_name: "",
          procedures_list: [],
          retorno_gratuito: true,
          valor_consulta: 0,
          valor_pagamento: 0,
          valor_pago: 0,
          valor_restante: 0,
        }),
      ),
    ).toBe("Retorno sem procedimento vinculado");
    expect(
      descricaoProcedimentosAtendimento(
        consulta({
          id: 3,
          status: "COMPLETED",
          procedure_name: "",
          procedures_list: [],
          valor_pago: 80,
          valor_restante: 0,
          payment_status: "PAID",
        }),
      ),
    ).toBe("Sem procedimento vinculado");
  });
});
