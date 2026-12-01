import { describe, expect, it } from "vitest";
import type { ProntuarioDocItem } from "@/lib/clinica-beleza-api";
import {
  deveExibirBadgeTipo,
  filtrarDocumentosProntuario,
  resumoDocumento,
} from "@/components/clinica-beleza/prontuario/prontuario-documentos-utils";

const doc = (partial: Partial<ProntuarioDocItem> & Pick<ProntuarioDocItem, "id">): ProntuarioDocItem =>
  ({
    tipo: "receituario",
    titulo: "Receituário",
    conteudo: "Dipirona 500mg",
    professional_name: "Dra. Lia",
    consulta_id: 1,
    created_at: "2026-11-01T10:00:00.000Z",
    source: "documento_clinico",
    ...partial,
  }) as ProntuarioDocItem;

describe("prontuario documentos utils", () => {
  it("resume conteúdo longo", () => {
    const texto = "a".repeat(200);
    expect(resumoDocumento(texto, 50).endsWith("…")).toBe(true);
  });

  it("oculta badge de tipo quando já está no título", () => {
    expect(deveExibirBadgeTipo("Receituário", "Receituário")).toBe(false);
    expect(deveExibirBadgeTipo("Pedido de Exame", "Pedido de Exame")).toBe(false);
    expect(deveExibirBadgeTipo("Atestado / Declaração", "Atestado / Declaração")).toBe(false);
  });

  it("filtra por profissional e tipo", () => {
    const lista = filtrarDocumentosProntuario(
      [
        doc({ id: 1, tipo: "receituario", professional_name: "Dra. Lia" }),
        doc({
          id: 2,
          tipo: "pedido_exame",
          professional_name: "Dr. Rui",
          created_at: "2026-11-20T10:00:00.000Z",
        }),
      ],
      { periodo: "", profissional: "Dr. Rui", tipo: "pedido_exame" },
    );
    expect(lista.map((d) => d.id)).toEqual([2]);
  });
});
