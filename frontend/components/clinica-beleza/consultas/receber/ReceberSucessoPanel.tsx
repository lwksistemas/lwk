"use client";

import { X } from "lucide-react";
import { CLINICA_FORMA_PAGAMENTO_LABEL } from "@/lib/clinica-beleza-constants";
import { formatCurrency } from "@/lib/financeiro-helpers";
import { valorPagamentoConsulta } from "@/hooks/clinica-beleza/consulta-detail-actions/consulta-detail-actions-utils";
import { consultaProcedimentoLabel, type Consulta } from "../consultas-types";
import {
  formatEntradasResumo,
  type EntradaPagamentoLinha,
} from "../modal-receber-consulta-utils";
import { EnviarReciboAssinaturaAcao } from "./EnviarReciboAssinaturaAcao";
import { ReceberReciboActions } from "./ReceberReciboActions";
import {
  resolverReceberSucessoModo,
  situacaoIsentoLabel,
  tituloReceberSucesso,
} from "./receber-sucesso-modo";

interface ReceberSucessoPanelProps {
  consultaExibida: Consulta;
  consultaStatus: string;
  precisaComplementar: boolean;
  ehAPrazo?: boolean;
  saldoAposRecebimento: number;
  reciboSnapshot: {
    desconto: number;
    totalLiquido: number;
    entradas: EntradaPagamentoLinha[];
  } | null;
  error: string;
  loading: boolean;
  onClose: () => void;
  onComplementar: () => void;
  onEstornar: () => void;
  onImprimir: () => void;
  onEmail: () => void;
  onWhatsApp: () => void;
}

export function ReceberSucessoPanel({
  consultaExibida,
  consultaStatus,
  precisaComplementar,
  ehAPrazo = false,
  saldoAposRecebimento,
  reciboSnapshot,
  error,
  loading,
  onClose,
  onComplementar,
  onEstornar,
  onImprimir,
  onEmail,
  onWhatsApp,
}: ReceberSucessoPanelProps) {
  const snap = reciboSnapshot;
  const modo = resolverReceberSucessoModo({
    consulta: consultaExibida,
    reciboSnapshot: snap,
    precisaComplementar,
    ehAPrazo,
  });
  const titulo = tituloReceberSucesso(modo);
  const resumoFormas = snap
    ? formatEntradasResumo(snap.entradas, CLINICA_FORMA_PAGAMENTO_LABEL as Record<string, string>)
    : "";
  const valorTotalConsulta = valorPagamentoConsulta(consultaExibida);
  const totalPago = Number(consultaExibida.valor_pago ?? 0);
  const consultaJaFinalizada = consultaStatus === "COMPLETED";
  const podeComplementarAqui = precisaComplementar && !consultaJaFinalizada;
  const ehNovoRecebimento = modo === "novo_recebimento" || modo === "parcial" || modo === "prazo_novo";
  const ehComprovanteIsento = modo === "comprovante_isento";
  const ehComprovantePago = modo === "comprovante_pago";
  const visualizandoReciboPrazo = modo === "prazo_visualizacao";

  const tituloCls =
    precisaComplementar
      ? "text-orange-700 dark:text-orange-400"
      : ehComprovanteIsento || visualizandoReciboPrazo || ehAPrazo
        ? "text-slate-700 dark:text-slate-300"
        : "text-green-700 dark:text-green-400";

  const boxCls =
    precisaComplementar
      ? "bg-orange-50 dark:bg-orange-900/20"
      : ehComprovanteIsento || visualizandoReciboPrazo || ehAPrazo
        ? "bg-slate-50 dark:bg-slate-800/40"
        : "bg-green-50 dark:bg-green-900/20";

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/50 p-4">
      <div className="bg-white dark:bg-neutral-800 rounded-2xl shadow-xl w-full max-w-2xl">
        <div className="flex items-center justify-between p-4 border-b dark:border-neutral-700">
          <h2 className={`text-lg font-bold ${tituloCls}`}>{titulo}</h2>
          <button type="button" onClick={onClose} className="p-2 hover:bg-gray-100 dark:hover:bg-neutral-700 rounded-lg">
            <X size={18} />
          </button>
        </div>
        <div className="p-6 space-y-4">
          <div className={`text-sm space-y-1 rounded-lg p-4 ${boxCls}`}>
            <p>
              <strong>Paciente:</strong> {consultaExibida.patient_name}
            </p>
            {consultaProcedimentoLabel(consultaExibida) && (
              <p>
                <strong>Procedimento:</strong> {consultaProcedimentoLabel(consultaExibida)}
              </p>
            )}

            {ehComprovanteIsento ? (
              <>
                <p>
                  <strong>Situação:</strong> {situacaoIsentoLabel(consultaExibida)}
                </p>
                <p>Atendimento sem valor a pagar.</p>
              </>
            ) : null}

            {ehComprovantePago ? (
              <>
                <p>
                  <strong>Valor total pago:</strong> {formatCurrency(totalPago > 0 ? totalPago : valorTotalConsulta)}
                </p>
                <p>
                  <strong>Situação:</strong> Quitado
                </p>
              </>
            ) : null}

            {ehNovoRecebimento ? (
              <>
                {valorTotalConsulta > 0 && (
                  <p>
                    <strong>Valor:</strong> {formatCurrency(valorTotalConsulta)}
                  </p>
                )}
                {snap && snap.desconto > 0 && (
                  <p>
                    <strong>Desconto:</strong> {formatCurrency(snap.desconto)}
                  </p>
                )}
                {Boolean(consultaExibida.retorno_gratuito) && Number(consultaExibida.valor_consulta) > 0.009 && (
                  <p>
                    <strong>Desconto da avaliação:</strong>{" "}
                    {formatCurrency(Number(consultaExibida.valor_consulta))}
                  </p>
                )}
                <p>
                  <strong>Valor recebido nesta operação:</strong>{" "}
                  {formatCurrency(snap?.totalLiquido ?? 0)}
                </p>
                {resumoFormas && (
                  <p>
                    <strong>Formas nesta operação:</strong> {resumoFormas}
                  </p>
                )}
                {totalPago > 0 && (
                  <p>
                    <strong>Total pago:</strong> {formatCurrency(totalPago)}
                  </p>
                )}
                {ehAPrazo && (
                  <p className="font-semibold text-slate-800 dark:text-slate-200 pt-1">
                    A prazo: {formatCurrency(Number(consultaExibida.valor_restante ?? 0))}
                    {consultaExibida.payment_data_vencimento
                      ? ` — vencimento ${consultaExibida.payment_data_vencimento.split("-").reverse().join("/")}`
                      : ""}
                  </p>
                )}
                {precisaComplementar && (
                  <p className="font-semibold text-orange-800 dark:text-orange-300 pt-1">
                    Saldo restante: {formatCurrency(saldoAposRecebimento)}
                    {consultaJaFinalizada
                      ? " — receba o saldo na página Financeiro."
                      : " — inclua outras formas para complementar."}
                  </p>
                )}
                {!precisaComplementar && saldoAposRecebimento > 0.009 && !ehAPrazo && (
                  <p className="font-semibold text-orange-800 dark:text-orange-300 pt-1">
                    Saldo restante: {formatCurrency(saldoAposRecebimento)}
                  </p>
                )}
              </>
            ) : null}

            {visualizandoReciboPrazo ? (
              <p className="font-semibold text-slate-800 dark:text-slate-200 pt-1">
                A prazo: {formatCurrency(Number(consultaExibida.valor_restante ?? 0))}
                {consultaExibida.payment_data_vencimento
                  ? ` — vencimento ${consultaExibida.payment_data_vencimento.split("-").reverse().join("/")}`
                  : ""}
              </p>
            ) : null}

            {!ehComprovanteIsento && (
              <p className="text-xs text-gray-500 dark:text-gray-400 pt-1">
                {ehComprovantePago
                  ? "Reimpressão e reenvio usam o comprovante já existente — não geram novo lançamento."
                  : "O recibo impresso/WhatsApp/e-mail lista todas as formas e o total já pago."}
              </p>
            )}
          </div>

          {podeComplementarAqui && (
            <button
              type="button"
              onClick={onComplementar}
              className="w-full py-2.5 rounded-lg text-white text-sm font-medium"
              style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
            >
              Complementar saldo (várias formas)
            </button>
          )}

          {ehComprovanteIsento ? (
            <>
              <p className="text-sm text-gray-600 dark:text-gray-400">
                Imprima o comprovante de atendimento (PDF). Não há recibo de pagamento neste caso.
              </p>
              <ReceberReciboActions
                onImprimir={onImprimir}
                onEmail={onEmail}
                onWhatsApp={onWhatsApp}
                somenteImpressao
              />
            </>
          ) : consultaJaFinalizada || visualizandoReciboPrazo || ehComprovantePago ? (
            <>
              <p className="text-sm text-gray-600 dark:text-gray-400">
                {visualizandoReciboPrazo
                  ? "Imprima ou reenvie o recibo assinado para o cliente:"
                  : ehComprovantePago
                    ? "Imprima ou reenvie o comprovante de pagamento:"
                    : "Envie o recibo de pagamento para o cliente:"}
              </p>
              <ReceberReciboActions
                onImprimir={onImprimir}
                onEmail={onEmail}
                onWhatsApp={onWhatsApp}
              />
              {(ehAPrazo || precisaComplementar) && consultaExibida.payment_id ? (
                <EnviarReciboAssinaturaAcao paymentId={consultaExibida.payment_id} />
              ) : null}
            </>
          ) : (
            <p className="text-sm text-gray-600 dark:text-gray-400 rounded-lg border border-gray-200 dark:border-neutral-600 p-3">
              Pagamento registrado. O comprovante fica disponível para impressão/envio
              após <strong>finalizar o atendimento</strong>.
            </p>
          )}

          {error && (
            <div className="p-2 rounded-lg bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-300 text-sm">
              {error}
            </div>
          )}

          <div className="flex justify-between items-center pt-2 gap-2">
            {consultaStatus !== "COMPLETED" && !ehComprovanteIsento && (
              <button
                type="button"
                onClick={onEstornar}
                disabled={loading}
                className="px-4 py-2 rounded-lg border border-red-300 text-red-600 hover:bg-red-50 text-sm disabled:opacity-50"
              >
                {loading ? "Corrigindo..." : "Corrigir pagamento"}
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-lg text-white ml-auto"
              style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
            >
              Fechar
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
