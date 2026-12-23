import { describe, expect, it } from "vitest";
import { completarFluxo, dominioEvolucao, ticksEixo } from "./financeiro-graficos";

describe("gráficos do dashboard financeiro", () => {
  it("mantém o saldo constante até a data final quando não há movimentação", () => {
    const pontos = completarFluxo(
      [{ data: "2026-12-22", saldo: "12980.00", itens: [] }],
      "2026-12-22",
      "2027-01-21",
      "12980.00",
    );
    expect(pontos).toHaveLength(31);
    expect(pontos[0]).toMatchObject({ data: "2026-12-22", saldo: "12980.00" });
    expect(pontos.at(-1)).toMatchObject({ data: "2027-01-21", saldo: "12980.00" });
    expect(pontos.every((ponto) => ponto.saldo === "12980.00")).toBe(true);
  });

  it("preserva o degrau da movimentação intermediária e o saldo do último dia", () => {
    const pontos = completarFluxo(
      [
        { data: "2026-12-22", saldo: "1000.00", itens: [] },
        { data: "2026-12-25", saldo: "700.00", itens: [{ tipo: "despesa" }] },
        { data: "2026-12-29", saldo: "400.00", itens: [{ tipo: "despesa" }] },
      ],
      "2026-12-22",
      "2026-12-29",
      "1000.00",
    );
    expect(pontos.find((ponto) => ponto.data === "2026-12-24")?.saldo).toBe("1000.00");
    expect(pontos.find((ponto) => ponto.data === "2026-12-25")?.saldo).toBe("700.00");
    expect(pontos.at(-1)?.saldo).toBe("400.00");
  });

  it("abre a escala da evolução para resultado negativo e para zero", () => {
    expect(dominioEvolucao([4200, 0, 4200])[0]).toBe(0);
    expect(dominioEvolucao([2100, 2100, 0])).toEqual([0, 3000]);
    expect(dominioEvolucao([-1500, 800])[0]).toBeLessThan(0);
  });

  it("evita marcas repetidas quando não há movimentação", () => {
    expect(dominioEvolucao([0, 0, 0])).toEqual([0, 1]);
    expect(ticksEixo(0, 1)).toEqual([0, 1]);
    expect(new Set(ticksEixo(0, 1).map((valor) => valor.toFixed(0))).size).toBe(2);
  });

  it("mantém a escala da evolução quando há movimentação", () => {
    expect(dominioEvolucao([2100, 2100, 0])).toEqual([0, 3000]);
  });
});
