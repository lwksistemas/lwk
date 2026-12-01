import { describe, expect, it } from "vitest";
import {
  contratoTemSaldo,
  formaCobrancaContrato,
  formatarDataCurta,
  formatarMoedaBr,
  podeBaixarLancamento,
  rotuloOrigemLancamento,
} from "@/components/clinica-beleza/prontuario/prontuario-financeiro-utils";
import type { FinanceiroPayment } from "@/components/clinica-beleza/financeiro-page/types";

function payment(partial: Partial<FinanceiroPayment>): FinanceiroPayment {
  return {
    id: 1,
    appointment: null,
    amount: "0",
    valor_total: "100",
    valor_total_efetivo: 100,
    saldo_devedor: 100,
    payment_method: "PRAZO",
    status: "PENDING",
    payment_date: null,
    data_vencimento: null,
    vencido: false,
    dias_atraso: 0,
    retorno_gratuito: false,
    comissao_percentual: 0,
    comissao_valor: "0",
    paciente_nome: "A",
    profissional_nome: "",
    procedimento_nome: "Botox",
    data_atendimento: "2026-01-01",
    created_at: "",
    ...partial,
  };
}

describe("prontuario-financeiro-utils", () => {
  it("rotula origem do lançamento", () => {
    expect(rotuloOrigemLancamento(payment({ origem: "procedimento_anterior" }))).toBe("Antes do sistema");
    expect(rotuloOrigemLancamento(payment({ origem: "venda_balcao" }))).toBe("Venda balcão");
    expect(rotuloOrigemLancamento(payment({ origem: "atendimento" }))).toBe("Atendimento");
  });

  it("só permite baixa com saldo", () => {
    expect(podeBaixarLancamento(payment({ status: "PENDING", saldo_devedor: 50 }))).toBe(true);
    expect(podeBaixarLancamento(payment({ status: "PAID", saldo_devedor: 0 }))).toBe(false);
  });

  it("formata contrato e moeda", () => {
    expect(formaCobrancaContrato("TOTAL")).toBe("Valor total");
    expect(contratoTemSaldo({
      id: 1,
      nome: "X",
      personalizado: true,
      forma_cobranca: "",
      sessoes: 1,
      sessoes_agenda: 0,
      valor_total: "100",
      valor_recebido: "0",
      saldo: "10",
      data_inicio: null,
    })).toBe(true);
    expect(formatarMoedaBr(12.5)).toMatch(/R\$/);
    expect(formatarDataCurta("2026-03-01")).toBe("01/03/2026");
  });
});
