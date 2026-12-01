import { describe, expect, it } from "vitest";
import type { PacienteFotoItem } from "@/lib/clinica-beleza-api";
import {
  intervaloDiasResumo,
  momentosCronologicosDistintos,
  ordenarFotosCronologicas,
  rotuloIdentificacaoFoto,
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
  it("ordena pela data do atendimento (não pela inclusão)", () => {
    const lista = ordenarFotosCronologicas([
      foto({
        id: 2,
        created_at: "2026-08-28T12:49:00.000Z",
        consulta_data: "27/08/2026 16:03",
        consulta_id: 10,
      }),
      foto({
        id: 1,
        created_at: "2026-11-21T14:28:00.000Z",
        consulta_data: "21/11/2026 11:19",
        consulta_id: 20,
      }),
    ]);
    expect(lista.map((f) => f.id)).toEqual([2, 1]);
    expect(intervaloDiasResumo(lista)).toBe(
      "86 dias entre a mais antiga e a mais recente",
    );
  });

  it("usa Anterior/Posterior só com atendimentos distintos", () => {
    expect(rotuloPosicaoCronologica(0, 2, false)).toBe("Anterior");
    expect(rotuloPosicaoCronologica(1, 2, false)).toBe("Posterior");
    expect(rotuloIdentificacaoFoto(1, 3, false, true)).toBe("Intermediária");
    expect(rotuloIdentificacaoFoto(0, 3, false, false)).toBe("Foto 1");
    expect(rotuloIdentificacaoFoto(2, 3, false, false)).toBe("Foto 3");
  });

  it("detecta fotos do mesmo atendimento", () => {
    const mesmas = [
      foto({ id: 1, consulta_id: 10, consulta_data: "27/08/2026 16:03" }),
      foto({ id: 2, consulta_id: 10, consulta_data: "27/08/2026 16:03" }),
      foto({ id: 3, consulta_id: 20, consulta_data: "21/11/2026 11:19" }),
    ];
    expect(momentosCronologicosDistintos(mesmas)).toBe(false);
    expect(
      momentosCronologicosDistintos([
        foto({ id: 1, consulta_id: 10, consulta_data: "27/08/2026 16:03" }),
        foto({ id: 2, consulta_id: 20, consulta_data: "21/11/2026 11:19" }),
      ]),
    ).toBe(true);
  });
});
