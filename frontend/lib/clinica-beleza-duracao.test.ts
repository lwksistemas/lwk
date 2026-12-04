import { describe, expect, it } from "vitest";
import { duracaoProcedimentosSelecionados } from "@/lib/clinica-beleza-duracao";

describe("duracaoProcedimentosSelecionados", () => {
  const itens = [
    { id: 1, quantidade: 1, tempo_estimado: 30 },
    { id: 2, quantidade: 2, tempo_estimado: 20 },
    { id: 3, quantidade: 1, tempo_estimado: 40 },
  ];

  it("soma só os procedimentos marcados para a visita", () => {
    expect(duracaoProcedimentosSelecionados(itens, [2, 3])).toBe(80);
  });

  it("sem marcação considera os procedimentos ainda disponíveis", () => {
    expect(duracaoProcedimentosSelecionados(itens, [])).toBe(110);
  });
});
