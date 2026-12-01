import { describe, expect, it } from "vitest";
import type { PacienteFotoItem } from "@/lib/clinica-beleza-api";
import {
  agruparFotosPorAtendimento,
  filtrarFotosProntuario,
} from "@/components/clinica-beleza/prontuario/prontuario-fotos-utils";

const foto = (partial: Partial<PacienteFotoItem> & Pick<PacienteFotoItem, "id">): PacienteFotoItem => ({
  url: `/f/${partial.id}.jpg`,
  origem: "painel",
  origem_display: "Painel",
  consulta_id: 10,
  consulta_data: "01/11/2026 10:00",
  created_at: "2026-11-01T13:00:00.000Z",
  ...partial,
});

describe("prontuario fotos utils", () => {
  it("filtra por atendimento e procedimento", () => {
    const lista = filtrarFotosProntuario(
      [
        foto({ id: 1, consulta_id: 10, procedure_name: "Botox" }),
        foto({ id: 2, consulta_id: 11, procedure_name: "Peeling", created_at: "2026-11-20T10:00:00.000Z" }),
      ],
      { periodo: "", consultaId: "11", procedimento: "Peeling", regiao: "" },
    );
    expect(lista.map((f) => f.id)).toEqual([2]);
  });

  it("agrupa por atendimento", () => {
    const grupos = agruparFotosPorAtendimento([
      foto({ id: 1, consulta_id: 10, consulta_numero: "003", professional_name: "Dra. Lia" }),
      foto({ id: 2, consulta_id: 10, consulta_numero: "003" }),
      foto({ id: 3, consulta_id: 12, consulta_numero: "004", created_at: "2026-11-20T10:00:00.000Z" }),
    ]);
    expect(grupos).toHaveLength(2);
    expect(grupos[0].consultaNumero).toBe("004");
    expect(grupos[1].fotos).toHaveLength(2);
  });
});
