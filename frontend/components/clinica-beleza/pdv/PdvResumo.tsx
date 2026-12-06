import Link from "next/link";
import { ArrowLeftRight, Banknote, CalendarClock, CreditCard, DollarSign, PenLine, QrCode, Receipt, Wallet } from "lucide-react";
import { EnviarReciboAssinaturaAcao } from "@/components/clinica-beleza/consultas/receber/EnviarReciboAssinaturaAcao";
import { ReceberReciboActions } from "@/components/clinica-beleza/consultas/receber/ReceberReciboActions";
import { formatCurrency } from "@/lib/financeiro-helpers";
import { FORMAS_PDV } from "./pdv-utils";
import { TituloPainel } from "./PdvPecas";
import { campoPdv, painelPdv, rosa } from "./pdv-tipos";

const ICONE_FORMA = {
  PIX: QrCode,
  CASH: Banknote,
  CREDIT_CARD: CreditCard,
  DEBIT_CARD: Wallet,
  TRANSFER: ArrowLeftRight,
  PRAZO: CalendarClock,
} as const;

export function PdvResumo({
  subtotal,
  aba,
  editandoDesconto,
  desconto,
  onDesconto,
  onEditarDesconto,
  descontoNum,
  pago,
  total,
  vendaAPrazo,
  slug,
  atendimentoIsento,
  aguardandoChegada,
  forma,
  onForma,
  caixaAberto,
  mostrarFormas,
  formasExibidas,
  quitado,
  consultaFinalizada,
  salvando,
  consultaId,
  onReceberServico,
  onReceberVenda,
  mostrarRecibo,
  paymentRecibo,
  onImprimirRecibo,
  onEnviarRecibo,
}: {
  subtotal: number;
  aba: "servico" | "venda";
  editandoDesconto: boolean;
  desconto: string;
  onDesconto: (valor: string) => void;
  onEditarDesconto: (aberto: boolean) => void;
  descontoNum: number;
  pago: number;
  total: number;
  vendaAPrazo: boolean;
  slug: string;
  atendimentoIsento: boolean;
  aguardandoChegada: boolean;
  forma: string;
  onForma: (valor: string) => void;
  caixaAberto: boolean;
  mostrarFormas: boolean;
  formasExibidas: { id: number; rotulo: string; valor: number }[];
  quitado: boolean;
  consultaFinalizada: boolean;
  salvando: boolean;
  consultaId?: number;
  onReceberServico: () => void;
  onReceberVenda: () => void;
  mostrarRecibo: boolean;
  paymentRecibo: number;
  onImprimirRecibo: () => void;
  onEnviarRecibo: (canal: "email" | "whatsapp") => void;
}) {
  const podeCobrar = !vendaAPrazo && !atendimentoIsento && !aguardandoChegada && !(aba === "servico" && quitado);

  return (
    <section className={`${painelPdv} h-full min-h-0`}>
      <div className="shrink-0 border-b border-[#f0e4e6] px-3 py-2.5 dark:border-gray-700">
        <TituloPainel icone={<Receipt size={16} />}>Resumo e pagamento</TituloPainel>
      </div>
      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-4 py-3 text-sm">
        <div className="flex justify-between text-gray-700 dark:text-gray-200"><span className="text-gray-500 dark:text-gray-400">Subtotal</span><span>{formatCurrency(subtotal)}</span></div>
        <div className="flex justify-between text-gray-700 dark:text-gray-200">
          <span className="text-gray-500 dark:text-gray-400">Desconto</span>
          {aba === "venda" && editandoDesconto ? (
            <input autoFocus value={desconto} onChange={(e) => onDesconto(e.target.value)} onBlur={() => onEditarDesconto(false)} className={`${campoPdv} w-24 px-2 py-1 text-right`} />
          ) : aba === "venda" ? (
            <button type="button" className="inline-flex items-center gap-1" onClick={() => onEditarDesconto(true)}>{formatCurrency(descontoNum)} <PenLine size={12} /></button>
          ) : (
            <span>{formatCurrency(descontoNum)}</span>
          )}
        </div>
        {pago > 0.009 && aba === "servico" && <div className="flex justify-between text-gray-700 dark:text-gray-200"><span className="text-gray-500 dark:text-gray-400">Já recebido</span><span>{formatCurrency(pago)}</span></div>}
        <div className="flex items-center justify-between rounded-xl px-3 py-3" style={{ backgroundColor: "color-mix(in srgb, var(--cb-primary, #8B3D52) 12%, transparent)" }}>
          <span className="text-sm font-medium" style={{ color: rosa }}>Total a receber</span>
          <span className="text-lg font-semibold" style={{ color: rosa }}>{formatCurrency(total)}</span>
        </div>
        {vendaAPrazo ? (
          <p className="rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
            Esta venda está a prazo. O recebimento fica no{" "}
            <Link href={`/loja/${slug}/clinica-beleza/financeiro`} className="font-medium underline">Financeiro</Link>.
          </p>
        ) : atendimentoIsento ? (
          <p className="rounded-xl bg-sky-50 px-3 py-2 text-sm text-sky-800 dark:bg-sky-950/40 dark:text-sky-200">Retorno isento. Sem valor a receber.</p>
        ) : aguardandoChegada ? (
          <p className="rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
            A cliente ainda não chegou. Marque como presente para o caixa receber.
          </p>
        ) : podeCobrar ? (
          <div>
            <p className="mb-2 text-sm text-gray-600 dark:text-gray-300">Forma de pagamento</p>
            <div className="grid grid-cols-2 gap-2">
              {FORMAS_PDV.map((item) => {
                const Icone = ICONE_FORMA[item.id];
                const ativo = aba === "venda" && forma === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    aria-pressed={ativo}
                    onClick={() => { if (aba === "venda") onForma(item.id); }}
                    className={ativo
                      ? "flex items-center gap-2 rounded-xl border px-2.5 py-2 text-left text-xs font-medium text-white"
                      : "flex items-center gap-2 rounded-xl border border-[#f0e4e6] bg-white px-2.5 py-2 text-left text-xs font-medium text-gray-700 dark:border-gray-600 dark:bg-gray-900 dark:text-gray-200"}
                    style={ativo ? { backgroundColor: rosa, borderColor: rosa } : undefined}
                  >
                    <Icone size={15} className="shrink-0" />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        ) : null}
        {!vendaAPrazo && !atendimentoIsento && !aguardandoChegada && !caixaAberto && (
          <p className="rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-800 dark:bg-amber-950/40 dark:text-amber-200">Abra o caixa para receber.</p>
        )}
        {mostrarFormas && (
          <div className="space-y-2">
            <p className="text-sm text-gray-600 dark:text-gray-300">Formas de pagamento</p>
            {formasExibidas.map((linha) => (
              <div key={linha.id} className="flex items-center justify-between rounded-xl border border-[#f0e4e6] px-3 py-2 text-sm dark:border-gray-600">
                <span className="text-gray-800 dark:text-gray-100">{linha.rotulo}</span>
                <strong className="text-gray-900 dark:text-gray-100">{formatCurrency(linha.valor)}</strong>
              </div>
            ))}
            {quitado && !consultaFinalizada && (
              <p className="rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
                Pagamento registrado. O recibo só pode ser impresso ou enviado depois de finalizar o atendimento.
              </p>
            )}
          </div>
        )}
        {mostrarRecibo && paymentRecibo > 0 && (
          <div className="space-y-3">
            <ReceberReciboActions
              onImprimir={onImprimirRecibo}
              onEmail={() => onEnviarRecibo("email")}
              onWhatsApp={() => onEnviarRecibo("whatsapp")}
            />
            {vendaAPrazo && <EnviarReciboAssinaturaAcao paymentId={paymentRecibo} />}
          </div>
        )}
      </div>
      <div className="shrink-0 border-t border-[#f0e4e6] px-4 py-3 dark:border-gray-700">
        {podeCobrar && (
          <button
            type="button"
            disabled={salvando || !caixaAberto || (aba === "venda" ? total <= 0 : (!consultaId || total <= 0))}
            onClick={() => {
              if (aba === "servico") {
                onReceberServico();
                return;
              }
              onReceberVenda();
            }}
            className="flex w-full items-center justify-center gap-2 rounded-xl py-3 text-sm font-semibold text-white disabled:opacity-50"
            style={{ backgroundColor: rosa }}
          >
            <DollarSign size={16} /> {salvando ? "Recebendo..." : aba === "venda" ? "Finalizar venda" : "Receber pagamento"}
          </button>
        )}
      </div>
    </section>
  );
}
