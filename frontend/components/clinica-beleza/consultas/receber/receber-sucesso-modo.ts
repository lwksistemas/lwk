import { consultaPagamentoUi } from "@/hooks/clinica-beleza/consulta-detail-actions/consulta-detail-actions-utils";
import type { Consulta } from "../consultas-types";

/** Modo da janela pós-recebimento / comprovante (sem novo lançamento). */
export type ReceberSucessoModo =
  | "novo_recebimento"
  | "parcial"
  | "prazo_novo"
  | "prazo_visualizacao"
  | "comprovante_pago"
  | "comprovante_isento";

/**
 * Snapshot presente = acabou de registrar um recebimento nesta sessão.
 * Sem snapshot = só visualização/reenvio (Pago, Isento, a prazo).
 */
export function resolverReceberSucessoModo(opts: {
  consulta: Consulta;
  reciboSnapshot: { totalLiquido: number } | null;
  precisaComplementar: boolean;
  ehAPrazo: boolean;
}): ReceberSucessoModo {
  const { consulta, reciboSnapshot, precisaComplementar, ehAPrazo } = opts;
  const temSnapshot = reciboSnapshot != null;
  const ui = consultaPagamentoUi(consulta);

  if (temSnapshot) {
    if (precisaComplementar) return "parcial";
    if (ehAPrazo) return "prazo_novo";
    return "novo_recebimento";
  }

  if (ui.mostrarIsento || ui.mostrarRecibo) return "comprovante_isento";
  if (Boolean(consulta.retorno_gratuito) && Number(consulta.valor_pago ?? 0) <= 0.009) {
    return "comprovante_isento";
  }
  if (ehAPrazo) return "prazo_visualizacao";
  return "comprovante_pago";
}

export function tituloReceberSucesso(modo: ReceberSucessoModo): string {
  switch (modo) {
    case "parcial":
      return "Pagamento parcial registrado";
    case "prazo_novo":
      return "Pagamento a prazo registrado";
    case "prazo_visualizacao":
      return "Recibo a prazo";
    case "novo_recebimento":
      return "Pagamento registrado com sucesso";
    case "comprovante_pago":
      return "Comprovante de pagamento";
    case "comprovante_isento":
      return "Comprovante de atendimento";
  }
}

export function situacaoIsentoLabel(consulta: Consulta): string {
  return Boolean(consulta.retorno_gratuito) ? "Retorno gratuito" : "Isento";
}
