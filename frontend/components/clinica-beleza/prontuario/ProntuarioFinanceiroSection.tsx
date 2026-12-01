"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { ClinicaBelezaPanel } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ModalBaixaPayment } from "@/components/clinica-beleza/financeiro-page/components/ModalBaixaPayment";
import { ModalReceberProcedimentoAnterior } from "@/components/clinica-beleza/financeiro-page/components/ModalReceberProcedimentoAnterior";
import {
  classeLinhaReceita,
  classeSeloReceita,
  classeValorReceita,
  rotuloDataLancamentoReceita,
  rotuloVencimentoPrazo,
  statusPagamentoReceita,
} from "@/components/clinica-beleza/financeiro-page/payment-status";
import type { FinanceiroPayment } from "@/components/clinica-beleza/financeiro-page/types";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api";
import type { PacienteFinanceiroResumo } from "@/lib/clinica-beleza-api/client-entities";
import { formatApiErrorBody } from "@/lib/api-errors";
import { useToast } from "@/components/ui/Toast";
import { FinanceiroPacienteCard } from "./FinanceiroPacienteCard";
import {
  formaCobrancaContrato,
  formatarDataCurta,
  formatarMoedaBr,
  podeBaixarLancamento,
  rotuloOrigemLancamento,
} from "./prontuario-financeiro-utils";

interface ProntuarioFinanceiroSectionProps {
  patientId: number;
  isAdmin?: boolean;
  onAbrirConsulta?: (consultaId: number) => void;
}

function KpiCard({
  label,
  value,
  tone = "neutral",
}: {
  label: string;
  value: string;
  tone?: "neutral" | "green" | "amber" | "red";
}) {
  const toneClass =
    tone === "green"
      ? "border-green-200 bg-green-50 text-green-900 dark:border-green-900/40 dark:bg-green-950/30 dark:text-green-100"
      : tone === "amber"
        ? "border-amber-200 bg-amber-50 text-amber-950 dark:border-amber-900/40 dark:bg-amber-950/30 dark:text-amber-100"
        : tone === "red"
          ? "border-red-200 bg-red-50 text-red-900 dark:border-red-900/40 dark:bg-red-950/30 dark:text-red-100"
          : "border-gray-200 bg-white text-gray-900 dark:border-neutral-700 dark:bg-neutral-900 dark:text-gray-100";
  return (
    <div className={`rounded-xl border px-4 py-3 ${toneClass}`}>
      <p className="text-[11px] font-semibold uppercase tracking-wide opacity-70">{label}</p>
      <p className="mt-1 text-lg font-semibold tabular-nums">{value}</p>
    </div>
  );
}

function seloStatus(status: string): string {
  if (status === "PAID") return "Pago";
  if (status === "PARTIAL") return "Parcial";
  if (status === "PENDING") return "Pendente";
  if (status === "CANCELLED") return "Cancelado";
  return status;
}

export function ProntuarioFinanceiroSection({
  patientId,
  isAdmin = false,
  onAbrirConsulta,
}: ProntuarioFinanceiroSectionProps) {
  const toast = useToast();
  const [loading, setLoading] = useState(true);
  const [resumo, setResumo] = useState<PacienteFinanceiroResumo | null>(null);
  const [lancamentos, setLancamentos] = useState<FinanceiroPayment[]>([]);
  const [baixaPayment, setBaixaPayment] = useState<FinanceiroPayment | null>(null);
  const [anteriorPayment, setAnteriorPayment] = useState<FinanceiroPayment | null>(null);

  const carregar = useCallback(() => {
    setLoading(true);
    Promise.all([
      ClinicaBelezaAPI.patients.financeiroResumo(patientId),
      ClinicaBelezaAPI.financeiro.payments.list({ patient: patientId, page_size: 100 }),
    ])
      .then(([r, lista]) => {
        setResumo(r);
        setLancamentos(Array.isArray(lista) ? (lista as FinanceiroPayment[]) : []);
      })
      .catch((e) => {
        toast.error(formatApiErrorBody(e) || "Não foi possível carregar o financeiro do paciente.");
        setResumo(null);
        setLancamentos([]);
      })
      .finally(() => setLoading(false));
  }, [patientId, toast]);

  useEffect(() => {
    carregar();
  }, [carregar]);

  const abrirBaixa = (p: FinanceiroPayment) => {
    if (p.origem === "procedimento_anterior") {
      setAnteriorPayment(p);
      return;
    }
    setBaixaPayment(p);
  };

  const cobrar = async (p: FinanceiroPayment) => {
    try {
      const res = await ClinicaBelezaAPI.financeiro.payments.cobrar(p.id, "whatsapp");
      toast.success(res.message || "Cobrança enviada.");
    } catch (e) {
      toast.error(formatApiErrorBody(e) || "Não foi possível cobrar.");
    }
  };

  if (loading && !resumo) {
    return (
      <ClinicaBelezaPanel className="p-12 text-center text-sm text-gray-500 dark:text-gray-400">
        Carregando financeiro…
      </ClinicaBelezaPanel>
    );
  }

  const contratos = resumo?.contratos ?? [];

  return (
    <div className="space-y-4">
      {resumo?.inadimplente && resumo.inadimplencia_mensagem ? (
        <div className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-100">
          <AlertTriangle size={18} className="mt-0.5 shrink-0" />
          <p>{resumo.inadimplencia_mensagem}</p>
        </div>
      ) : null}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard label="Total recebido" value={formatarMoedaBr(resumo?.total_recebido)} tone="green" />
        <KpiCard label="Em aberto" value={formatarMoedaBr(resumo?.em_aberto)} tone="amber" />
        <KpiCard label="Vencido" value={formatarMoedaBr(resumo?.vencido)} tone="red" />
        <KpiCard
          label="Antes do sistema"
          value={formatarMoedaBr(resumo?.procedimentos_anteriores_aberto)}
          tone="amber"
        />
      </div>

      <ClinicaBelezaPanel className="overflow-hidden p-0">
        <div className="border-b border-gray-100 px-4 py-3 dark:border-neutral-800">
          <h3 className="text-sm font-semibold text-gray-900 dark:text-gray-100">Lançamentos</h3>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            Atendimentos, vendas de balcão e procedimentos anteriores deste paciente.
          </p>
        </div>
        {lancamentos.length === 0 ? (
          <p className="px-4 py-8 text-center text-sm text-gray-500 dark:text-gray-400">
            Nenhum lançamento financeiro encontrado.
          </p>
        ) : (
          <div className="max-h-[min(70vh,40rem)] overflow-auto">
            <table className="min-w-full text-left text-sm">
              <thead className="sticky top-0 z-10 bg-gray-50 text-xs uppercase tracking-wide text-gray-500 dark:bg-neutral-900 dark:text-gray-400">
                <tr>
                  <th className="px-3 py-2 font-semibold">Data</th>
                  <th className="px-3 py-2 font-semibold">Origem</th>
                  <th className="px-3 py-2 font-semibold">Descrição</th>
                  <th className="px-3 py-2 font-semibold">Valor</th>
                  <th className="px-3 py-2 font-semibold">Status</th>
                  <th className="hidden px-3 py-2 font-semibold sm:table-cell">Recebido</th>
                  <th className="px-3 py-2 font-semibold">Ações</th>
                </tr>
              </thead>
              <tbody>
                {lancamentos.map((p) => {
                  const status = statusPagamentoReceita(p);
                  const venc = rotuloVencimentoPrazo(p);
                  return (
                    <tr key={`${p.origem || "p"}-${p.id}`} className={classeLinhaReceita(status)}>
                      <td className="whitespace-nowrap px-3 py-2 tabular-nums">
                        {formatarDataCurta(p.data_atendimento)}
                      </td>
                      <td className="px-3 py-2">{rotuloOrigemLancamento(p)}</td>
                      <td className="px-3 py-2">
                        <button
                          type="button"
                          className="text-left hover:underline"
                          disabled={!p.consulta_id || !onAbrirConsulta}
                          onClick={() => {
                            if (p.consulta_id && onAbrirConsulta) onAbrirConsulta(p.consulta_id);
                          }}
                        >
                          {p.procedimento_nome || "—"}
                        </button>
                        {venc ? (
                          <p className="text-[11px] text-amber-700 dark:text-amber-300">{venc}</p>
                        ) : null}
                      </td>
                      <td className={`whitespace-nowrap px-3 py-2 tabular-nums ${classeValorReceita(status)}`}>
                        {formatarMoedaBr(p.valor_total_efetivo ?? p.valor_total)}
                        {Number(p.saldo_devedor) > 0.009 ? (
                          <span className="block text-[11px] opacity-80">
                            Falta {formatarMoedaBr(p.saldo_devedor)}
                          </span>
                        ) : null}
                      </td>
                      <td className="px-3 py-2">
                        <span className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium ${classeSeloReceita(status)}`}>
                          {seloStatus(status)}
                        </span>
                      </td>
                      <td className="hidden whitespace-nowrap px-3 py-2 tabular-nums sm:table-cell">
                        {rotuloDataLancamentoReceita(p)}
                      </td>
                      <td className="px-3 py-2">
                        <div className="flex flex-wrap gap-1.5">
                          {podeBaixarLancamento(p) ? (
                            <button
                              type="button"
                              onClick={() => abrirBaixa(p)}
                              className="rounded-lg bg-gray-100 px-2 py-1 text-xs font-medium text-gray-800 hover:bg-gray-200 dark:bg-neutral-800 dark:text-gray-100 dark:hover:bg-neutral-700"
                            >
                              Receber
                            </button>
                          ) : null}
                          {p.vencido && p.origem !== "procedimento_anterior" ? (
                            <button
                              type="button"
                              onClick={() => void cobrar(p)}
                              className="rounded-lg bg-amber-100 px-2 py-1 text-xs font-medium text-amber-900 hover:bg-amber-200 dark:bg-amber-900/40 dark:text-amber-100"
                            >
                              Cobrar
                            </button>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </ClinicaBelezaPanel>

      <ClinicaBelezaPanel className="overflow-hidden p-0">
        <div className="border-b border-gray-100 px-4 py-3 dark:border-neutral-800">
          <h3 className="text-sm font-semibold text-gray-900 dark:text-gray-100">Pacotes e protocolos</h3>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            Valores derivados das sessões — sem lançamento duplicado.
          </p>
        </div>
        {contratos.length === 0 ? (
          <p className="px-4 py-8 text-center text-sm text-gray-500 dark:text-gray-400">
            Nenhum pacote ou protocolo contratado.
          </p>
        ) : (
          <div className="overflow-auto">
            <table className="min-w-full text-left text-sm">
              <thead className="bg-gray-50 text-xs uppercase tracking-wide text-gray-500 dark:bg-neutral-900 dark:text-gray-400">
                <tr>
                  <th className="px-3 py-2 font-semibold">Nome</th>
                  <th className="px-3 py-2 font-semibold">Cobrança</th>
                  <th className="px-3 py-2 font-semibold">Sessões</th>
                  <th className="px-3 py-2 font-semibold">Total</th>
                  <th className="px-3 py-2 font-semibold">Recebido</th>
                  <th className="px-3 py-2 font-semibold">Saldo</th>
                </tr>
              </thead>
              <tbody>
                {contratos.map((c) => (
                  <tr key={c.id} className="border-b border-gray-100 dark:border-neutral-800">
                    <td className="px-3 py-2">
                      {c.nome}
                      <span className="ml-2 text-[11px] text-gray-400">
                        {c.personalizado ? "Personalizado" : "Catálogo"}
                      </span>
                    </td>
                    <td className="px-3 py-2">{formaCobrancaContrato(c.forma_cobranca)}</td>
                    <td className="px-3 py-2 tabular-nums">
                      {c.sessoes_agenda}/{c.sessoes}
                    </td>
                    <td className="px-3 py-2 tabular-nums">{formatarMoedaBr(c.valor_total)}</td>
                    <td className="px-3 py-2 tabular-nums text-green-700 dark:text-green-400">
                      {formatarMoedaBr(c.valor_recebido)}
                    </td>
                    <td className="px-3 py-2 tabular-nums text-amber-800 dark:text-amber-200">
                      {formatarMoedaBr(c.saldo)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </ClinicaBelezaPanel>

      {isAdmin ? (
        <FinanceiroPacienteCard patientId={patientId} open embedded onClose={() => undefined} />
      ) : null}

      <ModalBaixaPayment
        payment={baixaPayment}
        onClose={() => setBaixaPayment(null)}
        onSuccess={() => {
          setBaixaPayment(null);
          carregar();
        }}
      />
      <ModalReceberProcedimentoAnterior
        payment={anteriorPayment}
        onClose={() => setAnteriorPayment(null)}
        onSuccess={() => {
          setAnteriorPayment(null);
          carregar();
        }}
      />
    </div>
  );
}
