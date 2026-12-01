import { describe, expect, it } from "vitest";
import { contarFiltrosAtivos } from "@/components/clinica-beleza/prontuario/ProntuarioFiltrosPainel";

describe("contarFiltrosAtivos", () => {
  it("ignora vazios e conta preenchidos", () => {
    expect(
      contarFiltrosAtivos({
        periodo: "",
        profissional: "Dra. Lia",
        procedimento: "",
        status: "COMPLETED",
      }),
    ).toBe(2);
  });

  it("retorna zero quando tudo está vazio", () => {
    expect(contarFiltrosAtivos({ periodo: "", profissional: "", tipo: "" })).toBe(0);
  });
});
