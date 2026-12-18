"use client";

import { useEffect, useMemo, useState } from "react";
import { X } from "lucide-react";
import { useToast } from "@/components/ui/Toast";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api";
import { formatApiErrorBody } from "@/lib/api-errors";
import { formatCurrency } from "@/lib/financeiro-helpers";
import {
  deveAbrirComprovanteRecibo,
  saldoReceberConsulta,
} from "@/hooks/clinica-beleza/consulta-detail-actions/consulta-detail-actions-utils";
import { consultaTemProcedimento, type Consulta } from "./consultas-types";
import {
  buildReceberPayload,
  calcularTotalLiquido,
  novaLinhaEntrada,
  parseMoneyInput,
  round2,
  somaEntradas,
  somaEntradasPagas,
  taxaConsultaCobrada,
  validateReceberForm,
  valoresQuaseIguais,
  type EntradaPagamentoLinha,
} from "./modal-receber-consulta-utils";
import { ReceberDadosAtendimento } from "./receber/ReceberDadosAtendimento";
import { ReceberFormasPagamento } from "./receber/ReceberFormasPagamento";
import { ReceberSucessoPanel } from "./receber/ReceberSucessoPanel";

interface ModalReceberConsultaProps {
  open: boolean;
  consulta: Consulta;
  onClose: () => void;
  onSuccess: (consulta: Partial<Consulta>) => void;
  /** Caixa envia "pdv" para gravar o operador e barrar cliente ausente ou venda a prazo. */
  origem?: string;
}

export function ModalReceberConsulta({
  open,
  consulta,
  onClose,
  onSuccess,
  origem,
}: ModalReceberConsultaProps) {
  const toast = useToast();
  const valorConsulta = Number(consulta.valor_consulta ?? 0);
  const valorProcCatalogo = Number(consulta.valor_procedimentos ?? 0);

  const [totalProdutos, setTotalProdutos] = useState(0);
  const [desconto, setDesconto] = useState("");
  const [entradas, setEntradas] = useState<EntradaPagamentoLinha[]>([novaLinhaEntrada("CASH")]);
  const [markAsPaid, setMarkAsPaid] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [confirmado, setConfirmado] = useState(false);
  const [consultaAtualizada, setConsultaAtualizada] = useState<Consulta | null>(null);
  const [reciboSnapshot, setReciboSnapshot] = useState<{
    desconto: number;
    totalLiquido: number;
    entradas: EntradaPagamentoLinha[];
  } | null>(null);
  const [podeEditarValorProc, setPodeEditarValorProc] = useState(false);
  const [formaProtocolo, setFormaProtocolo] = useState<"" | "TOTAL" | "POR_CONSULTA">("");
  const cobrancaProtocolo = consulta.cobranca_protocolo;
  const escolhaPendente = Boolean(cobrancaProtocolo?.pendente);
  const [valorProcInput, setValorProcInput] = useState(() => String(valorProcCatalogo));

  const [prevOpen, setPrevOpen] = useState(false);

  const valorEscolhaProtocolo = !escolhaPendente
    ? null
    : formaProtocolo === "TOTAL"
      ? Number(cobrancaProtocolo?.valor_total ?? 0)
      : formaProtocolo === "POR_CONSULTA"
        ? Number(cobrancaProtocolo?.valor_parcela ?? 0)
        : 0;
  const valorProcedimentosEfetivo = valorEscolhaProtocolo != null
    ? valorEscolhaProtocolo
    : podeEditarValorProc
      ? parseMoneyInput(valorProcInput)
      : valorProcCatalogo;
  const valorProcAlterado =
    podeEditarValorProc && !valoresQuaseIguais(valorProcedimentosEfetivo, valorProcCatalogo);
  const taxaCobrada = taxaConsultaCobrada({
    retornoGratuito: Boolean(consulta.retorno_gratuito),
    valorConsulta,
    taxaLocal: Number(consulta.local_atendimento_valor_consulta ?? 0),
    cobrarTaxaComProcedimento: consulta.cobrar_taxa_com_procedimento,
    temProcedimento: consultaTemProcedimento(consulta),
  });
  const total = round2(taxaCobrada + valorProcedimentosEfetivo);
  const pagoAteAgora = Number(consulta.valor_pago ?? 0);
  const saldoApi = saldoReceberConsulta(consulta);
  const saldoBruto = Math.max(0, round2(total - pagoAteAgora));
  const saldoAtual =
    pagoAteAgora > 0.009 && saldoApi + 0.009 < saldoBruto ? saldoApi : saldoBruto;
  const baseReceber = saldoAtual > 0 ? saldoAtual : total;

  const reiniciarFormularioComplemento = (c: Consulta) => {
    const taxa = taxaConsultaCobrada({
      retornoGratuito: Boolean(c.retorno_gratuito),
      valorConsulta: Number(c.valor_consulta ?? 0),
      taxaLocal: Number(c.local_atendimento_valor_consulta ?? 0),
      cobrarTaxaComProcedimento: c.cobrar_taxa_com_procedimento,
      temProcedimento: consultaTemProcedimento(c),
    });
    const bruto = round2(taxa + Number(c.valor_procedimentos ?? 0));
    const pago = Number(c.valor_pago ?? 0);
    const saldoApiReset = saldoReceberConsulta(c);
    const saldoBrutoReset = Math.max(0, round2(bruto - pago));
    const saldoReset =
      pago > 0.009 && saldoApiReset + 0.009 < saldoBrutoReset ? saldoApiReset : saldoBrutoReset;
    const base = saldoReset > 0 ? saldoReset : bruto;
    setDesconto("");
    setEntradas([novaLinhaEntrada("CASH", base)]);
    setMarkAsPaid(true);
    setError("");
    setConsultaAtualizada(null);
    setReciboSnapshot(null);
    setConfirmado(false);
    setValorProcInput(String(Number(c.valor_procedimentos ?? 0)));
    const formaSalva = c.cobranca_protocolo?.forma_cobranca;
    setFormaProtocolo(formaSalva === "TOTAL" || formaSalva === "POR_CONSULTA" ? formaSalva : "");
  };

  useEffect(() => {
    if (!open) return;
    let ativo = true;
    ClinicaBelezaAPI.me
      .get()
      .then((me) => {
        if (!ativo) return;
        setPodeEditarValorProc(Boolean(me.pode_alterar_valor_procedimento));
      })
      .catch(() => {
        if (ativo) setPodeEditarValorProc(false);
      });
    return () => {
      ativo = false;
    };
  }, [open]);

  useEffect(() => {
    if (!open || !consulta.id || Number(consulta.valor_pago ?? 0) > 0.009) {
      setTotalProdutos(0);
      return;
    }
    let ativo = true;
    ClinicaBelezaAPI.consultas.produtos
      .list(consulta.id)
      .then((lista) => {
        if (!ativo) return;
        const itens = Array.isArray(lista) ? lista : [];
        const soma = itens.reduce((acc, item) => {
          if (item.finalidade !== "venda") return acc;
          const bruto = Number(item.quantidade || 0) * Number(item.preco_unitario || 0);
          return acc + Math.max(0, bruto - Number(item.desconto || 0));
        }, 0);
        setTotalProdutos(round2(soma));
      })
      .catch(() => {
        if (ativo) setTotalProdutos(0);
      });
    return () => {
      ativo = false;
    };
  }, [open, consulta.id, consulta.valor_pago]);

  useEffect(() => {
    if (open && !prevOpen) {
      if (deveAbrirComprovanteRecibo(consulta)) {
        setConfirmado(true);
        setConsultaAtualizada(consulta);
        setReciboSnapshot(null);
        setError("");
      } else {
        reiniciarFormularioComplemento(consulta);
      }
    }
    setPrevOpen(open);
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  const consultaExibida = consultaAtualizada || consulta;
  const saldoProp = saldoReceberConsulta(consulta);
  const saldoAtualizada = consultaAtualizada ? saldoReceberConsulta(consultaAtualizada) : 0;
  // Depois de confirmar, o saldo é o da resposta. O anterior ainda não tem o desconto.
  const saldoAposRecebimento = confirmado && consultaAtualizada ? saldoAtualizada : saldoProp;
  // "A prazo" = método PRAZO e nada pago ainda. Não é "parcial".
  const ehAPrazo =
    consultaExibida.payment_method === "PRAZO" && Number(consultaExibida.valor_pago ?? 0) <= 0;
  const precisaComplementar = confirmado && saldoAposRecebimento > 0 && !ehAPrazo;
  const consultaParaComplemento =
    saldoProp >= saldoAtualizada ? consulta : consultaExibida;
  const valorDesconto = parseMoneyInput(desconto);
  const totalLiquido = round2(calcularTotalLiquido(baseReceber, valorDesconto) + totalProdutos);
  const descontoIntegral = totalLiquido <= 0 && valorDesconto > 0;
  const distribuido = useMemo(() => somaEntradas(entradas), [entradas]);

  // Ao mudar desconto/total líquido com 1 linha, sincroniza o valor da linha
  useEffect(() => {
    if (!open || confirmado) return;
    if (entradas.length !== 1) return;
    const atual = parseMoneyInput(entradas[0].valor);
    if (!valoresQuaseIguais(atual, totalLiquido)) {
      setEntradas((prev) =>
        prev.length === 1 ? [{ ...prev[0], valor: totalLiquido > 0 ? String(totalLiquido) : "" }] : prev,
      );
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [totalLiquido, open, confirmado]);

  useEffect(() => {
    if (!open || confirmado) return;
    if (descontoIntegral) {
      setMarkAsPaid(true);
      return;
    }
    setMarkAsPaid(valoresQuaseIguais(distribuido, totalLiquido) && totalLiquido > 0);
  }, [descontoIntegral, distribuido, totalLiquido, open, confirmado]);

  if (!open) return null;

  const updateEntrada = (id: string, patch: Partial<EntradaPagamentoLinha>) => {
    setEntradas((prev) => prev.map((e) => (e.id === id ? { ...e, ...patch } : e)));
  };

  const addEntrada = () => {
    const resto = Math.max(0, Math.round((totalLiquido - distribuido) * 100) / 100);
    setEntradas((prev) => [...prev, novaLinhaEntrada("PIX", resto > 0 ? resto : "")]);
  };

  const removeEntrada = (id: string) => {
    setEntradas((prev) => (prev.length <= 1 ? prev : prev.filter((e) => e.id !== id)));
  };

  const handleConfirm = async () => {
    if (escolhaPendente && !formaProtocolo) {
      setError("Escolha o valor total com desconto ou o parcelamento por sessão.");
      return;
    }
    const validationError = validateReceberForm({
      totalLiquido,
      desconto: valorDesconto,
      base: baseReceber,
      entradas,
      markAsPaid,
      valorProcedimento: valorProcedimentosEfetivo,
      valorProcedimentoCatalogo: valorProcCatalogo,
      taxaConsulta: taxaCobrada,
      jaPago: Number(consulta.valor_pago ?? 0),
    });
    if (validationError) {
      setError(validationError);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const payload = buildReceberPayload({
        desconto: valorDesconto,
        entradas,
        markAsPaid,
        totalLiquido,
        valorProcedimentos: escolhaPendente || !valorProcAlterado ? undefined : valorProcedimentosEfetivo,
        formaCobranca: escolhaPendente ? formaProtocolo : undefined,
      });
      const data = await ClinicaBelezaAPI.consultas.receber(consulta.id, origem ? { ...payload, origem } : payload);
      const atualizada = (data as { consulta?: Consulta }).consulta;
      if (!atualizada) throw new Error("Resposta inválida ao registrar recebimento.");
      setReciboSnapshot({
        desconto: valorDesconto,
        // Valor pago no recibo = só o efetivamente recebido; "a prazo" não é pago.
        totalLiquido: somaEntradasPagas(entradas),
        entradas: [...entradas],
      });
      setConsultaAtualizada(atualizada);
      setConfirmado(true);
      onSuccess(atualizada);
    } catch (e: unknown) {
      setError(formatApiErrorBody(e) || "Erro ao registrar recebimento.");
    } finally {
      setLoading(false);
    }
  };

  const handleEstornar = async () => {
    if (!confirm("Corrigir o pagamento? O lançamento atual será limpo para você informar de novo. (Ainda não entrou no Financeiro.)")) return;
    setLoading(true);
    setError("");
    try {
      const res = await ClinicaBelezaAPI.consultas.estornarPagamento(consulta.id);
      const atualizada = res.consulta;
      if (!atualizada) throw new Error("Resposta inválida ao corrigir pagamento.");
      const consultaLimpa = { ...consulta, ...atualizada };
      onSuccess(consultaLimpa);
      reiniciarFormularioComplemento(consultaLimpa);
    } catch (e: unknown) {
      setError(formatApiErrorBody(e) || "Erro ao corrigir pagamento.");
    } finally {
      setLoading(false);
    }
  };

  const handleImprimir = async () => {
    const c = consultaAtualizada || consulta;
    // Aba no clique, igual à consulta: o Chrome mostra o PDF e o usuário imprime dali.
    const janelaPdf = window.open("", "_blank");
    const { fecharJanelaPdf, abrirPdfBlobFromResponse } = await import("@/lib/consulta-print");

    try {
      let resp: Response | null = null;
      if (c.payment_id) {
        resp = await ClinicaBelezaAPI.payments.assinaturaReciboPdf(c.payment_id);
      }
      if (!resp?.ok) {
        resp = await ClinicaBelezaAPI.consultas.reciboPdf(c.id);
      }
      if (!resp.ok) {
        fecharJanelaPdf(janelaPdf);
        toast.error("Não foi possível abrir o recibo.");
        return;
      }
      await abrirPdfBlobFromResponse(resp, "visualizar", janelaPdf);
    } catch (e: unknown) {
      fecharJanelaPdf(janelaPdf);
      toast.error(formatApiErrorBody(e) || "Não foi possível abrir o recibo.");
    }
  };

  const handleEnviarEmail = async () => {
    const c = consultaAtualizada || consulta;
    if (!c.payment_id) {
      toast.error("Pagamento não encontrado.");
      return;
    }
    try {
      await ClinicaBelezaAPI.payments.enviarRecibo(c.payment_id, "email");
      toast.success("Recibo enviado por email!");
    } catch (e: unknown) {
      const ax = e as { response?: { data?: { error?: string } } };
      toast.error(ax?.response?.data?.error || formatApiErrorBody(e) || "Erro ao enviar email.");
    }
  };

  const handleEnviarWhatsApp = async () => {
    const c = consultaAtualizada || consulta;
    if (!c.payment_id) {
      toast.error("Pagamento não encontrado.");
      return;
    }
    try {
      await ClinicaBelezaAPI.payments.enviarRecibo(c.payment_id, "whatsapp");
      toast.success("Recibo enviado por WhatsApp!");
    } catch (e: unknown) {
      const ax = e as { response?: { data?: { error?: string } } };
      toast.error(ax?.response?.data?.error || formatApiErrorBody(e) || "Erro ao enviar WhatsApp.");
    }
  };

  if (confirmado) {
    return (
      <ReceberSucessoPanel
        consultaExibida={consultaExibida}
        consultaStatus={consulta.status}
        precisaComplementar={precisaComplementar}
        ehAPrazo={ehAPrazo}
        saldoAposRecebimento={saldoAposRecebimento}
        reciboSnapshot={reciboSnapshot}
        error={error}
        loading={loading}
        onClose={onClose}
        onComplementar={() => reiniciarFormularioComplemento(consultaParaComplemento)}
        onEstornar={handleEstornar}
        onImprimir={handleImprimir}
        onEmail={handleEnviarEmail}
        onWhatsApp={handleEnviarWhatsApp}
      />
    );
  }

  const somaOk = descontoIntegral || (valoresQuaseIguais(distribuido, totalLiquido) && totalLiquido > 0);

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/50 p-4">
      <div className="bg-white dark:bg-neutral-800 rounded-2xl shadow-xl w-full max-w-3xl max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between p-4 border-b dark:border-neutral-700">
          <h2 className="text-lg font-bold text-gray-900 dark:text-gray-100">Receber pagamento</h2>
          <button type="button" onClick={onClose} className="p-2 hover:bg-gray-100 dark:hover:bg-neutral-700 rounded-lg">
            <X size={18} />
          </button>
        </div>
        <div className="p-5 space-y-4">
          {escolhaPendente ? (
            <fieldset className="space-y-2 rounded-lg border border-gray-200 dark:border-neutral-600 p-3">
              <legend className="px-1 text-sm font-medium text-gray-800 dark:text-gray-100">
                {cobrancaProtocolo?.nome} · sessão {cobrancaProtocolo?.sessao} de {cobrancaProtocolo?.sessoes}
              </legend>
              <p className="text-xs text-gray-500">
                A escolha do agendamento vale como sugestão. Dá para mudar aqui, até o primeiro recebimento.
              </p>
              <label className="flex items-start gap-2 text-sm text-gray-700 dark:text-gray-200">
                <input
                  type="radio"
                  name="forma-protocolo-receber"
                  className="mt-1"
                  checked={formaProtocolo === "TOTAL"}
                  onChange={() => setFormaProtocolo("TOTAL")}
                />
                <span>
                  Valor total com desconto — {formatCurrency(cobrancaProtocolo?.valor_total ?? 0)}
                  {Number(cobrancaProtocolo?.desconto ?? 0) > 0
                    ? ` (desconto ${formatCurrency(cobrancaProtocolo?.desconto ?? 0)})`
                    : ""}
                  . As outras sessões não geram nova cobrança.
                </span>
              </label>
              <label className="flex items-start gap-2 text-sm text-gray-700 dark:text-gray-200">
                <input
                  type="radio"
                  name="forma-protocolo-receber"
                  className="mt-1"
                  checked={formaProtocolo === "POR_CONSULTA"}
                  onChange={() => setFormaProtocolo("POR_CONSULTA")}
                />
                <span>
                  Parcelado por sessão — {formatCurrency(cobrancaProtocolo?.valor_parcela ?? 0)} nesta sessão.
                  As demais cobram a parcela delas.
                </span>
              </label>
            </fieldset>
          ) : null}
          {totalProdutos > 0.009 && (
            <p className="text-sm text-gray-600 dark:text-gray-300">
              Produtos vendidos neste atendimento: {formatCurrency(totalProdutos)}. O desconto acima vale só para os serviços.
            </p>
          )}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <ReceberDadosAtendimento
              consulta={consulta}
              valorConsulta={taxaCobrada}
              valorProcedimentos={valorProcedimentosEfetivo}
              total={total}
              saldoAtual={saldoAtual}
              desconto={desconto}
              onDescontoChange={setDesconto}
              totalLiquido={totalLiquido}
              podeEditarValorProcedimento={podeEditarValorProc && !escolhaPendente}
              valorProcedimentoInput={valorProcInput}
              onValorProcedimentoChange={setValorProcInput}
            />

            {descontoIntegral ? (
              <p className="text-sm text-gray-600 dark:text-gray-300 rounded-lg border border-gray-200 dark:border-neutral-600 p-3">
                Desconto integral. Nada a receber — confirme para quitar o atendimento.
              </p>
            ) : (
            <ReceberFormasPagamento
              entradas={entradas}
              distribuido={distribuido}
              totalLiquido={totalLiquido}
              somaOk={somaOk}
              onAdd={addEntrada}
              onRemove={removeEntrada}
              onUpdate={updateEntrada}
            />
            )}
          </div>

          {error && (
            <div className="p-2 rounded-lg bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-300 text-sm">
              {error}
            </div>
          )}

          <label className="flex items-center gap-2 text-sm pt-1">
            <input
              type="checkbox"
              checked={markAsPaid || descontoIntegral}
              disabled={descontoIntegral}
              onChange={(e) => setMarkAsPaid(e.target.checked)}
            />
            Quitar pagamento completo
          </label>

          {Number(consulta.valor_pago ?? 0) > 0 && consulta.status !== "COMPLETED" && (
            <button
              type="button"
              onClick={handleEstornar}
              disabled={loading}
              className="w-full py-2 text-sm rounded-lg border border-red-300 dark:border-red-700 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20"
            >
              Corrigir pagamento
            </button>
          )}

          <div className="flex gap-2 pt-2 border-t dark:border-neutral-700">
            <button
              type="button"
              onClick={onClose}
              className="flex-1 py-2 rounded-lg border border-gray-300 dark:border-neutral-600"
            >
              Cancelar
            </button>
            <button
              type="button"
              onClick={handleConfirm}
              disabled={loading}
              className="flex-1 py-2 rounded-lg text-white disabled:opacity-50"
              style={{ backgroundColor: 'var(--cb-primary, #8B3D52)' }}
            >
              {loading ? "Registrando..." : "Confirmar"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
