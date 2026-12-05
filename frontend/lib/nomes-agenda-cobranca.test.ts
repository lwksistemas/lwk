import { describe, expect, it } from "vitest";
import { detalheCobrancaTipo, numeroDaTaxa, rotuloCobrancaTipo, taxaParaCampo } from "@/components/clinica-beleza/consultas/nomes-agenda/nomes-agenda-utils";
import type { NomeAgendaItem } from "@/lib/clinica-beleza-api";

function moeda(texto: string): string {
  return texto.replace(/\u00a0/g, " ");
}

function item(parcial: Partial<NomeAgendaItem> & Pick<NomeAgendaItem, "nome">): NomeAgendaItem {
  return {
    id: 1,
    is_active: true,
    created_at: "",
    updated_at: "",
    ...parcial,
  };
}

describe("taxaParaCampo", () => {
  it("mostra o valor da API no formato brasileiro", () => {
    expect(taxaParaCampo("150.00")).toBe("150,00");
    expect(taxaParaCampo(80)).toBe("80,00");
    expect(taxaParaCampo("1.500,50")).toBe("1.500,50");
    expect(taxaParaCampo("")).toBe("");
    expect(numeroDaTaxa("150,00")).toBe(150);
    expect(numeroDaTaxa("1.500,00")).toBe(1500);
    expect(numeroDaTaxa("150.00")).toBe(150);
    expect(numeroDaTaxa("abc")).toBeNull();
  });
});

describe("detalheCobrancaTipo", () => {
  it("separa valor e soma sem alterar a regra do tipo", () => {
    const consulta = detalheCobrancaTipo(item({ nome: "Consulta", cobra_taxa: true, valor_taxa: "150.00", cobra_taxa_com_procedimento: false }));
    expect(moeda(consulta.regra)).toBe("R$ 150,00");
    expect(consulta.soma).toBe("Não soma com o procedimento");
    expect(detalheCobrancaTipo(item({ nome: "Avaliação", cobra_taxa: true, valor_taxa: 80, cobra_taxa_com_procedimento: true })).soma).toBe(
      "Soma com o procedimento",
    );
    expect(detalheCobrancaTipo(item({ nome: "Atendimento", cobra_taxa: false }))).toEqual({
      regra: "Sem taxa",
      soma: null,
    });
    expect(detalheCobrancaTipo(item({ nome: "Retorno" })).regra).toBe("Conforme a regra de retorno gratuito");
    expect(detalheCobrancaTipo(item({ nome: "Pacote" })).regra).toBe("Conforme o contrato");
    expect(detalheCobrancaTipo(item({ nome: "Protocolo" })).regra).toBe("Conforme o contrato");
    expect(detalheCobrancaTipo(item({ nome: "Visita", cobra_taxa: null })).regra).toBe("A definir");
  });

  it("mantém o rótulo antigo de uma linha", () => {
    expect(moeda(rotuloCobrancaTipo(item({ nome: "Consulta", cobra_taxa: true, valor_taxa: 150, cobra_taxa_com_procedimento: false })))).toBe(
      "R$ 150,00 · não soma com procedimento",
    );
    expect(moeda(rotuloCobrancaTipo(item({ nome: "Consulta", cobra_taxa: true, valor_taxa: 150, cobra_taxa_com_procedimento: true })))).toBe(
      "R$ 150,00",
    );
  });
});
