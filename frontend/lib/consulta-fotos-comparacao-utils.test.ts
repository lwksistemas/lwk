import { describe, expect, it } from "vitest";
import type { PacienteFotoItem } from "@/lib/clinica-beleza-api";
import {
  intervaloDiasResumo,
  ordenarFotosCronologicas,
  rotuloPosicaoCronologica,
} from "@/components/clinica-beleza/consultas/fotos-tab/consulta-fotos-comparacao-utils";

const foto = (partial: Partial<PacienteFotoItem> & Pick<PacienteFotoItem, "id">): PacienteFotoItem => ({
  url: `/f/${partial.id}.jpg`,
  origem: "painel",
  origem_display: "Painel",
  consulta_id: 1,
  consulta_data: "",
  created_at: "2026-11-01T10:00:00.000Z",
  ...partial,
});

describe("comparação de fotos", () => {
  it("ordena da mais antiga para a mais recente", () => {
    const lista = ordenarFotosCronologicas([
      foto({ id: 2, created_at: "2026-11-20T10:00:00.000Z" }),
      foto({ id: 1, created_at: "2026-11-01T10:00:00.000Z" }),
    ]);
    expect(lista.map((f) => f.id)).toEqual([1, 2]);
    expect(rotuloPosicaoCronologica(0, 2, false)).toBe("Anterior");
    expect(rotuloPosicaoCronologica(1, 2, false)).toBe("Posterior");
    expect(intervaloDiasResumo(lista)).toMatch(/19 dias|dias/);
  });

  it("calcula intervalo em dias de calendário", () => {
    const lista = ordenarFotosCronologicas([
      foto({ id: 1, created_at: "2026-08-27T23:30:00.000Z", consulta_data: "27/08/2026 20:30" }),
      foto({ id: 2, created_at: "2026-11-21T01:00:00.000Z", consulta_data: "21/11/2026 08:00" }),
    ]);
    expect(intervaloDiasResumo(lista)).toBe(
      "86 dias entre a mais antiga e a mais recente",
    );
  });
});
