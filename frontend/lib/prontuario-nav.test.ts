import { describe, expect, it } from "vitest";
import {
  CLINICA_BELEZA_NAV_ITEMS,
  isClinicaBelezaNavActive,
  navItemsClinicaBeleza,
  usuarioPodeAbrirConsultas,
  usuarioPodeVerConsulta,
} from "@/components/clinica-beleza/clinica-beleza-nav";
import {
  buildAgendaPacientePath,
  buildProntuarioAgendamentoPath,
  buildProntuarioFinanceiroPath,
  buildProntuarioPacientePath,
  isProntuarioPacientePath,
} from "@/components/clinica-beleza/prontuario/prontuario-paths";

describe("prontuario paths", () => {
  it("monta a ficha do paciente", () => {
    expect(buildProntuarioPacientePath("clinicaharmonis", 9)).toBe(
      "/loja/clinicaharmonis/clinica-beleza/pacientes/9/prontuario",
    );
  });

  it("monta atalhos de financeiro e agenda do cliente", () => {
    expect(buildProntuarioFinanceiroPath("clinicaharmonis", 9)).toBe(
      "/loja/clinicaharmonis/clinica-beleza/pacientes/9/prontuario?tab=financeiro",
    );
    expect(buildAgendaPacientePath("clinicaharmonis", 9)).toBe(
      "/loja/clinicaharmonis/agenda?paciente=9",
    );
  });

  it("monta ficha a partir do paciente do agendamento", () => {
    expect(buildProntuarioAgendamentoPath("clinicaharmonis", 9)).toBe(
      "/loja/clinicaharmonis/clinica-beleza/pacientes/9/prontuario",
    );
    expect(buildProntuarioAgendamentoPath("clinicaharmonis", "12")).toBe(
      "/loja/clinicaharmonis/clinica-beleza/pacientes/12/prontuario",
    );
    expect(buildProntuarioAgendamentoPath("", 9)).toBe(null);
    expect(buildProntuarioAgendamentoPath("clinicaharmonis", 0)).toBe(null);
    expect(buildProntuarioAgendamentoPath("clinicaharmonis", undefined)).toBe(null);
  });

  it("reconhece path da ficha", () => {
    expect(
      isProntuarioPacientePath("/loja/clinicaharmonis/clinica-beleza/pacientes/9/prontuario", "clinicaharmonis"),
    ).toBe(true);
    expect(
      isProntuarioPacientePath("/loja/clinicaharmonis/clinica-beleza/prontuario", "clinicaharmonis"),
    ).toBe(false);
  });
});

describe("nav consultas", () => {
  it("mostra Atendimentos no menu no lugar do hub Prontuário", () => {
    expect(CLINICA_BELEZA_NAV_ITEMS.map((i) => i.label)).toContain("Atendimentos");
    const labels = CLINICA_BELEZA_NAV_ITEMS.map((i) => i.label);
    expect(labels[labels.indexOf("Atendimentos") + 1]).toBe("PDV / Caixa");
    expect(CLINICA_BELEZA_NAV_ITEMS.map((i) => i.label)).not.toContain("Prontuário");
    expect(CLINICA_BELEZA_NAV_ITEMS.map((i) => i.label)).not.toContain("Consultas");
    expect(CLINICA_BELEZA_NAV_ITEMS.map((i) => i.label)).toContain("Financeiro");
  });

  it("marca Atendimentos na lista e no hub; Clientes na ficha do prontuário", () => {
    const slug = "clinicaharmonis";
    const pathConsultas = "clinica-beleza/consultas";
    const pathClientes = "clinica-beleza/pacientes";
    const ficha = "/loja/clinicaharmonis/clinica-beleza/pacientes/3/prontuario";

    expect(isClinicaBelezaNavActive("/loja/clinicaharmonis/clinica-beleza/consultas", slug, pathConsultas)).toBe(
      true,
    );
    expect(isClinicaBelezaNavActive("/loja/clinicaharmonis/clinica-beleza/prontuario", slug, pathConsultas)).toBe(
      true,
    );
    expect(isClinicaBelezaNavActive(ficha, slug, pathConsultas)).toBe(false);
    expect(isClinicaBelezaNavActive("/loja/clinicaharmonis/clinica-beleza/pacientes", slug, pathConsultas)).toBe(
      false,
    );

    expect(isClinicaBelezaNavActive(ficha, slug, pathClientes)).toBe(true);
    expect(isClinicaBelezaNavActive("/loja/clinicaharmonis/clinica-beleza/pacientes", slug, pathClientes)).toBe(
      true,
    );
    expect(isClinicaBelezaNavActive("/loja/clinicaharmonis/clinica-beleza/consultas", slug, pathClientes)).toBe(
      false,
    );
  });

  it("esconde Atendimentos para quem não pode abrir e mantém para profissional/admin", () => {
    expect(usuarioPodeVerConsulta({ perfil: "recepcionista" })).toBe(false);
    expect(usuarioPodeVerConsulta({ perfil: "recepcao" })).toBe(false);
    expect(usuarioPodeVerConsulta({ perfil: "profissional" })).toBe(true);
    expect(usuarioPodeVerConsulta({ is_administrador: true, perfil: "recepcionista" })).toBe(true);
    expect(usuarioPodeVerConsulta({ pode_ver_consulta: false, perfil: "profissional" })).toBe(false);
    expect(usuarioPodeAbrirConsultas({ perfil: "recepcionista" })).toBe(true);
    expect(usuarioPodeAbrirConsultas({ perfil: "recepcao" })).toBe(true);
    expect(usuarioPodeAbrirConsultas({ perfil: "caixa" })).toBe(false);
    expect(usuarioPodeAbrirConsultas({ pode_abrir_consultas: true, perfil: "recepcionista" })).toBe(true);
    expect(usuarioPodeAbrirConsultas({ pode_ver_consulta: false, pode_abrir_consultas: false })).toBe(false);
    expect(navItemsClinicaBeleza(false).map((i) => i.label)).not.toContain("Atendimentos");
    expect(navItemsClinicaBeleza(true).map((i) => i.label)).toContain("Atendimentos");
    expect(navItemsClinicaBeleza(false).map((i) => i.label)).toContain("Agenda");
  });
});
