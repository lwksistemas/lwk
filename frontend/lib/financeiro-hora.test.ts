import { describe, expect, it } from "vitest";
import { formatarDataHoraFinanceira, hojeNoFuso } from "./financeiro-hora";

describe("horário do financeiro", () => {
  it("converte o instante UTC para o horário de São Paulo", () => {
    const texto = formatarDataHoraFinanceira("2026-12-21T14:26:00.000Z");
    expect(texto).toContain("11:26");
    expect(texto).toContain("21/12/2026");
    expect(texto).not.toContain("14:26");
  });

  it("mantém a data civil no fuso, mesmo perto da meia-noite UTC", () => {
    expect(hojeNoFuso("America/Sao_Paulo", new Date("2026-12-22T01:30:00.000Z"))).toBe("2026-12-21");
  });
});