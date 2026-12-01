export type DescontoTipo = "fixo" | "percentual";

export function aplicarDescontoProtocolo(
  bruto: number,
  tipo: DescontoTipo,
  valor: number,
): { desconto: number; liquido: number } {
  const total = Math.round(bruto * 100) / 100;
  const informado = Math.round((Number.isFinite(valor) ? valor : 0) * 100) / 100;
  let desconto = 0;
  if (tipo === "percentual") {
    const pct = Math.min(100, Math.max(0, informado));
    desconto = Math.round(total * pct) / 100;
  } else {
    desconto = Math.min(total, Math.max(0, informado));
  }
  desconto = Math.round(desconto * 100) / 100;
  return { desconto, liquido: Math.round((total - desconto) * 100) / 100 };
}

export type ResumoFinanceiroProtocoloForm = {
  valorPorSessao: number;
  quantidadeSessoes: number;
  valorTotalSemDesconto: number;
  desconto: number;
  valorFinal: number;
  valorPorSessaoComDesconto: number;
};

/** Quadro financeiro do formulário: composição por sessão × quantidade de sessões. */
export function montarResumoFinanceiroProtocoloForm(
  conta: { bruto: number; desconto: number; liquido: number },
  sessoesRaw: string | number,
): ResumoFinanceiroProtocoloForm {
  const sessoes = Math.max(1, Math.floor(Number(sessoesRaw) || 1));
  const brutoSessao = Math.round((Number(conta.bruto) || 0) * 100) / 100;
  const descontoSessao = Math.round((Number(conta.desconto) || 0) * 100) / 100;
  const liquidoSessao = Math.round((Number(conta.liquido) || 0) * 100) / 100;
  return {
    valorPorSessao: brutoSessao,
    quantidadeSessoes: sessoes,
    valorTotalSemDesconto: Math.round(brutoSessao * sessoes * 100) / 100,
    desconto: Math.round(descontoSessao * sessoes * 100) / 100,
    valorFinal: Math.round(liquidoSessao * sessoes * 100) / 100,
    valorPorSessaoComDesconto: liquidoSessao,
  };
}

export type SituacaoProtocoloContrato =
  | "aguardando_inicio"
  | "em_andamento"
  | "concluido"
  | "cancelado";

export function rotuloSituacaoProtocolo(situacao: SituacaoProtocoloContrato | string): string {
  switch (situacao) {
    case "em_andamento":
      return "Em andamento";
    case "concluido":
      return "Concluído";
    case "cancelado":
      return "Cancelado";
    case "aguardando_inicio":
    default:
      return "Aguardando início";
  }
}
