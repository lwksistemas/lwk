import { describe, expect, it } from "vitest";
import {
  calcularIdadeAnos,
  formatarDataCurtaBr,
  tipoAlertaAlergia,
} from "@/components/clinica-beleza/prontuario/prontuario-utils";

describe("prontuario utils header", () => {
  it("calcula idade e formata data curta", () => {
    expect(calcularIdadeAnos(null)).toBe(null);
    expect(calcularIdadeAnos("")).toBe(null);
    const nasc = new Date();
    nasc.setFullYear(nasc.getFullYear() - 30);
    nasc.setMonth(0);
    nasc.setDate(15);
    const iso = nasc.toISOString().slice(0, 10);
    expect(calcularIdadeAnos(iso)).toBe(30);
    expect(formatarDataCurtaBr("2024-03-10")).toMatch(/10\/03\/2024/);
  });

  it("não trata alergia vazia como ausência e diferencia negação", () => {
    expect(tipoAlertaAlergia("")).toBe(null);
    expect(tipoAlertaAlergia(null)).toBe(null);
    expect(tipoAlertaAlergia("  ")).toBe(null);
    expect(tipoAlertaAlergia("Nega alergias conhecidas")?.tipo).toBe("ok");
    expect(tipoAlertaAlergia("Penicilina")?.tipo).toBe("alerta");
    expect(tipoAlertaAlergia("Dipirona e contraste iodado")?.texto).toContain("Dipirona");
  });
});
