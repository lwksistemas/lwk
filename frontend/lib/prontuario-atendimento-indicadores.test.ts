import { describe, expect, it } from "vitest";
import type { Consulta } from "@/components/clinica-beleza/consultas/consultas-types";
import {
  buildIndicadoresPorConsulta,
  filtrarFotosDaConsulta,
} from "@/components/clinica-beleza/prontuario/prontuario-atendimento-indicadores";

const consulta = (partial: Partial<Consulta> & Pick<Consulta, "id" | "status">): Consulta =>
  ({
    patient: 1,
    procedure: 1,
    patient_name: "Ana",
    professional_name: "Dra. Lia",
    procedure_name: "Limpeza",
    valor_consulta: 0,
    total_evolucoes: 0,
    ...partial,
  }) as Consulta;

describe("indicadores atendimento", () => {
  it("filtra fotos só pelo consulta_id e ordena do mais recente", () => {
    const fotos = [
      { id: 1, consulta_id: 10, url: "a", origem: "painel", origem_display: "", consulta_data: "", created_at: "2026-01-01T10:00:00Z" },
      { id: 2, consulta_id: 20, url: "b", origem: "painel", origem_display: "", consulta_data: "", created_at: "2026-01-02T10:00:00Z" },
      { id: 3, consulta_id: 10, url: "c", origem: "painel", origem_display: "", consulta_data: "", created_at: "2026-01-03T10:00:00Z" },
    ];
    expect(filtrarFotosDaConsulta(fotos, 10).map((f) => f.id)).toEqual([3, 1]);
  });

  it("agrega indicadores por vínculo explícito", () => {
    const c10 = consulta({ id: 10, status: "COMPLETED", total_evolucoes: 2, observacoes_gerais: "ok" });
    const c20 = consulta({ id: 20, status: "COMPLETED" });
    const ind = buildIndicadoresPorConsulta({
      consultas: [c10, c20],
      fotos: [
        { id: 1, consulta_id: 10, url: "a", origem: "painel", origem_display: "", consulta_data: "", created_at: "" },
      ],
      prescricoes: [
        {
          id: 1,
          consulta: 10,
          patient: 1,
          professional: null,
          prescricao_id: "1",
          resumo: "exame",
          itens: [{ tipo: "exame" }],
          created_at: "2026-01-01",
        },
        {
          id: 2,
          consulta: 20,
          patient: 1,
          professional: null,
          prescricao_id: "2",
          resumo: "dipirona",
          itens: [{ tipo: "medicamento" }],
          created_at: "2026-01-02",
        },
      ],
      documentosPorConsulta: {
        "10": [{ id: 9, consulta: 10, patient: 1, professional: 1, professional_name: null, template: null, tipo: "documento_personalizado", titulo: "Outro", conteudo: "", created_at: "" }],
      },
      resultadosExame: [{ consulta_id: 10, source: "resultado_exame", tipo: "pedido_exame", id: 1, titulo: "", conteudo: "", professional_name: null, created_at: null }],
    });
    expect(ind[10].fotos).toBe(1);
    expect(ind[10].evolucoes).toBe(2);
    expect(ind[10].exames).toBe(2); // memed + resultado
    expect(ind[10].documentos).toBe(1);
    expect(ind[10].notas).toBe(true);
    expect(ind[20].receitas).toBe(1);
    expect(ind[20].fotos).toBe(0);
  });
});
