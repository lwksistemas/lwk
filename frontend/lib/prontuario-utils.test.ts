import { describe, expect, it } from "vitest";
import type { ProntuarioData } from "@/lib/clinica-beleza-api";
import {
  calcularIdadeAnos,
  documentoCardKey,
  extractAnamneseDisplayFields,
  extractEvolucaoDisplayFields,
  formatarDataCurtaBr,
  formatarDataHoraBr,
  getProntuarioDocsForTab,
  isProntuarioDocTab,
  prontuarioTipoLabel,
  resolvePatientDisplayName,
  tipoAlertaAlergia,
} from "@/components/clinica-beleza/prontuario/prontuario-utils";

const emptyProntuario = (): ProntuarioData => ({
  receituario: [],
  pedido_exame: [],
  atestado: [],
  documento_personalizado: [],
  evolucao: [],
  anamnese: null,
});

describe("isProntuarioDocTab", () => {
  it("identifica abas de documentos", () => {
    expect(isProntuarioDocTab("receituario")).toBe(true);
    expect(isProntuarioDocTab("anamnese")).toBe(false);
    expect(isProntuarioDocTab("resumo")).toBe(false);
    expect(isProntuarioDocTab("fotos")).toBe(false);
  });
});

describe("getProntuarioDocsForTab", () => {
  it("retorna documentos da seção", () => {
    const data = emptyProntuario();
    data.receituario = [
      {
        id: 1,
        tipo: "receituario",
        titulo: "Rx",
        conteudo: "texto",
        professional_name: null,
        consulta_id: null,
        created_at: null,
        source: "documento_clinico",
      },
    ];
    expect(getProntuarioDocsForTab(data, "receituario")).toHaveLength(1);
  });
});

describe("prontuarioTipoLabel", () => {
  it("traduz tipos conhecidos", () => {
    expect(prontuarioTipoLabel("atestado")).toBe("Atestado / Declaração");
    expect(prontuarioTipoLabel("outro")).toBe("outro");
  });
});

describe("resolvePatientDisplayName", () => {
  it("prioriza name e depois nome", () => {
    expect(resolvePatientDisplayName({ name: "Ana" })).toBe("Ana");
    expect(resolvePatientDisplayName({ nome: "Maria" })).toBe("Maria");
    expect(resolvePatientDisplayName({})).toBe("Paciente");
  });
});

describe("extractAnamneseDisplayFields", () => {
  it("filtra campos vazios", () => {
    const fields = extractAnamneseDisplayFields({
      id: 1,
      queixa_principal: "Dor",
      historico_medico: "",
      medicamentos_uso: "",
      alergias: "",
      tipo_pele: "",
      observacoes: "",
      created_at: null,
      updated_at: null,
    });
    expect(fields).toHaveLength(1);
    expect(fields[0].label).toBe("Queixa Principal");
  });
});

describe("extractEvolucaoDisplayFields", () => {
  it("retorna apenas campos preenchidos", () => {
    const fields = extractEvolucaoDisplayFields({
      id: 1,
      descricao: "Evoluiu bem",
      procedimento_realizado: "",
      produtos_utilizados: "",
      orientacoes: "",
      professional_name: null,
      consulta_id: null,
      created_at: null,
    });
    expect(fields).toHaveLength(1);
  });
});

describe("documentoCardKey", () => {
  it("combina source e id", () => {
    expect(
      documentoCardKey({
        id: 5,
        source: "memed",
        tipo: "receituario",
        titulo: "",
        conteudo: "",
        professional_name: null,
        consulta_id: null,
        created_at: null,
      }),
    ).toBe("memed-5");
  });
});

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
    expect(formatarDataHoraBr("2024-03-10T14:30:00")).toMatch(/10\/03\/2024/);
    expect(formatarDataHoraBr("2024-03-10T14:30:00")).toMatch(/14:30/);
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
