import { describe, expect, it } from "vitest";
import {
  formatDuracaoPrevista,
  formatRetornoBannerMensagem,
  formatRetornoResumoCompact,
  formatTerminoPrevisto,
  RETORNO_AVALIACAO_ISENTA_TITULO,
} from "@/components/clinica-beleza/criar-agendamento/agendamento-resumo-format";
import { iconeTipoAgenda } from "@/components/clinica-beleza/criar-agendamento/TipoAgendaButtons";
import {
  estadoAposAdicionarProcedimento,
  estadoFecharListaDisponiveis,
  estadoToggleCategoria,
  MAX_ALTURA_SELECIONADOS_PX,
  mostrarListaDisponiveis,
  quantosChipsCabem,
  quantosChipsVisiveisComMais,
} from "@/components/clinica-beleza/procedure-picker-state";
import { ClipboardCheck, Layers, Stethoscope, RefreshCw } from "lucide-react";
import { buildAgendaPatientSearchQuery } from "@/components/clinica-beleza/patient-quick-register/patient-quick-register-utils";

describe("formatDuracaoPrevista", () => {
  it("formata horas e minutos", () => {
    expect(formatDuracaoPrevista(0)).toBe("Não definida");
    expect(formatDuracaoPrevista(45)).toBe("45min");
    expect(formatDuracaoPrevista(60)).toBe("1h");
    expect(formatDuracaoPrevista(150)).toBe("2h 30min");
  });
});

describe("formatRetornoResumoCompact", () => {
  it("compacta retorno com avaliação isenta em uma linha", () => {
    expect(formatRetornoResumoCompact(null)).toBe("Não informado");
    expect(formatRetornoResumoCompact({ elegivel: false })).toBe("Não informado");
    expect(
      formatRetornoResumoCompact({
        elegivel: true,
        dias_restantes: 26,
        mensagem: "Retorno da avaliação (26 dia(s) restantes no prazo de 30). Taxa de avaliação isenta.",
      }),
    ).toBe("Retorno com avaliação isenta · 26 dias restantes");
    expect(formatRetornoResumoCompact({ elegivel: true, dias_restantes: 1 })).toBe(
      "Retorno com avaliação isenta · 1 dia restante",
    );
    expect(formatRetornoResumoCompact({ elegivel: true })).toBe(RETORNO_AVALIACAO_ISENTA_TITULO);
  });
});

describe("formatRetornoBannerMensagem", () => {
  it("mantém título e prazo na mesma linha", () => {
    expect(RETORNO_AVALIACAO_ISENTA_TITULO).toBe("Retorno com avaliação isenta");
    expect(formatRetornoBannerMensagem({ elegivel: true, dias_restantes: 25 }, false)).toBe(
      "Retorno com avaliação isenta · 25 dias restantes para retorno sem taxa de avaliação.",
    );
    expect(formatRetornoBannerMensagem({ elegivel: true, dias_restantes: 25 }, true)).toBe(
      "Retorno com avaliação isenta · 25 dias restantes para retorno sem taxa de avaliação. Os procedimentos selecionados serão cobrados conforme os valores apresentados.",
    );
    expect(formatRetornoBannerMensagem({ elegivel: true, dias_restantes: 1 }, false)).toBe(
      "Retorno com avaliação isenta · 1 dia restante para retorno sem taxa de avaliação.",
    );
  });
});

describe("formatTerminoPrevisto", () => {
  it("soma horário de início com a duração", () => {
    expect(formatTerminoPrevisto("17:05", 120)).toBe("19:05");
    expect(formatTerminoPrevisto("17:30", 150)).toBe("20:00");
    expect(formatTerminoPrevisto("23:30", 60)).toBe("00:30");
    expect(formatTerminoPrevisto("17:05", 0)).toBeNull();
    expect(formatTerminoPrevisto("", 60)).toBeNull();
  });

  it("confirma o exemplo 11:45 + 2h30 → 14:15 na janela de conflito", () => {
    expect(formatTerminoPrevisto("11:45", 150)).toBe("14:15");
    expect(formatDuracaoPrevista(150)).toBe("2h 30min");
  });
});

describe("iconeTipoAgenda", () => {
  it("mapeia tipos conhecidos", () => {
    expect(iconeTipoAgenda("Consulta")).toBe(Stethoscope);
    expect(iconeTipoAgenda("RETORNO")).toBe(RefreshCw);
    expect(iconeTipoAgenda("Protocolo")).toBe(Layers);
    expect(iconeTipoAgenda("Avaliação")).toBe(ClipboardCheck);
  });
});

describe("buildAgendaPatientSearchQuery", () => {
  it("usa dígitos para telefone/CPF e texto para nome", () => {
    expect(buildAgendaPatientSearchQuery("  ")).toBe("");
    expect(buildAgendaPatientSearchQuery("Maria Silva")).toBe("Maria Silva");
    expect(buildAgendaPatientSearchQuery("(11) 99999-0000")).toBe("11999990000");
    expect(buildAgendaPatientSearchQuery("123.456.789-00")).toBe("12345678900");
  });
});

describe("procedure picker — lista disponível", () => {
  it("começa fechada sem categoria nem busca", () => {
    expect(mostrarListaDisponiveis({ categoriaAtiva: "", busca: "", listaAberta: false })).toBe(false);
  });

  it("abre ao ativar categoria ou buscar", () => {
    expect(
      mostrarListaDisponiveis(estadoToggleCategoria({ categoriaAtiva: "", busca: "", listaAberta: false }, "facial")),
    ).toBe(true);
    expect(mostrarListaDisponiveis({ categoriaAtiva: "", busca: "botox", listaAberta: false })).toBe(true);
  });

  it("fecha e limpa após adicionar", () => {
    expect(estadoAposAdicionarProcedimento()).toEqual({
      categoriaAtiva: "",
      busca: "",
      listaAberta: false,
    });
  });

  it("permite fechar sem selecionar e reabrir a mesma categoria", () => {
    const aberto = estadoToggleCategoria({ categoriaAtiva: "", busca: "", listaAberta: false }, "facial");
    expect(aberto).toEqual({ categoriaAtiva: "facial", busca: "", listaAberta: true });
    expect(estadoFecharListaDisponiveis({ ...aberto, busca: "x" })).toEqual({
      categoriaAtiva: "",
      busca: "",
      listaAberta: false,
    });
    const deNovo = estadoToggleCategoria({ categoriaAtiva: "", busca: "", listaAberta: false }, "facial");
    expect(deNovo.listaAberta).toBe(true);
    expect(estadoToggleCategoria(deNovo, "facial").listaAberta).toBe(false);
  });
});

describe("quantosChipsVisiveisComMais", () => {
  it("mostra todos quando cabem sem cortar", () => {
    expect(quantosChipsCabem(400, [80, 90, 100], 6)).toBe(3);
    expect(quantosChipsVisiveisComMais(400, [80, 90, 100], 110, 6)).toBe(3);
  });

  it("reserva espaço para + Categorias e não corta chip", () => {
    expect(quantosChipsVisiveisComMais(300, [80, 90, 100, 120], 110, 6)).toBe(2);
    expect(quantosChipsVisiveisComMais(200, [80, 90, 100, 120], 110, 6)).toBe(1);
  });

  it("com medição zerada, limita chips para forçar + Categorias", () => {
    expect(quantosChipsVisiveisComMais(400, [0, 0, 0, 0, 0], 110, 6)).toBe(4);
    expect(quantosChipsVisiveisComMais(0, [80, 90], 110, 6)).toBe(1);
  });

  it("lista de selecionados comporta até 4 cards sem scroll forçado", () => {
    expect(MAX_ALTURA_SELECIONADOS_PX).toBe(4 * 52 + 3 * 6);
  });
});
