"use client";

import { Ban, Check, FileText, Mail, MessageCircle, X } from "lucide-react";
import { formatCurrency } from "@/lib/financeiro-helpers";
import {
  formatDataValidade,
  separarObservacoesOrcamento,
  subtotalLinhaComercial,
  totaisOrcamentoExibicao,
  valorUnitarioComercial,
} from "@/components/clinica-beleza/orcamentos-page/orcamentos-page-utils";
import { formatarObservacoesOrcamento, statusBadgeClass, statusExibicao } from "./orcamento-tab-utils";
import type { Orcamento } from "./types";

interface OrcamentoViewerModalProps {
  visualizando: Orcamento;
  abrindoPdf: number | null;
  decidindoStatus: number | null;
  enviandoCanal?: "email" | "whatsapp" | null;
  onClose: () => void;
  onPdf: (id: number) => void;
  onEmail?: (id: number) => void;
  onWhatsApp?: (id: number) => void;
  onAceitar: (id: number) => void;
  onRecusar: (id: number) => void;
}

function formatarDataHora(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function origemDecisaoLabel(origem?: string): string {
  if (origem === "CLIENTE") return "confirmação do cliente";
  if (origem === "FUNCIONARIO") return "registro do funcionário";
  return "";
}

export function OrcamentoViewerModal({
  visualizando,
  abrindoPdf,
  decidindoStatus,
  enviandoCanal = null,
  onClose,
  onPdf,
  onEmail,
  onWhatsApp,
  onAceitar,
  onRecusar,
}: OrcamentoViewerModalProps) {
  const vencido = Boolean(visualizando.vencido);
  const situacao = statusExibicao(visualizando.status, vencido);
  const { condicoes, observacoes } = separarObservacoesOrcamento(visualizando.observacoes);
  const totais = totaisOrcamentoExibicao(visualizando.itens, visualizando.valor_total);
  const aceito = visualizando.status === "ACEITO";
  const recusado = visualizando.status === "RECUSADO";
  const decisaoOrigem = origemDecisaoLabel(visualizando.decisao_origem);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm p-3 sm:p-4"
      onClick={onClose}
    >
      <div
        className="bg-white dark:bg-neutral-800 rounded-2xl shadow-2xl w-full min-w-0 max-w-3xl max-h-[min(90vh,100%)] flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby="orcamento-visualizar-titulo"
        data-resizable-columns="off"
      >
        <div className="shrink-0 flex items-start justify-between gap-3 px-5 sm:px-6 py-3.5 border-b border-gray-200 dark:border-neutral-700">
          <div className="min-w-0 space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <h3
                id="orcamento-visualizar-titulo"
                className="text-lg font-semibold text-gray-900 dark:text-white"
              >
                Orçamento Nº {String(visualizando.id).padStart(2, "0")}
              </h3>
              <span
                className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${statusBadgeClass(
                  visualizando.status,
                  vencido,
                )}`}
              >
                {situacao}
              </span>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-gray-100 dark:hover:bg-neutral-700 text-gray-500 shrink-0"
            aria-label="Fechar"
          >
            <X size={18} />
          </button>
        </div>

        <div className="flex-1 min-h-0 min-w-0 overflow-y-auto overflow-x-hidden p-5 sm:p-6 space-y-5">
          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
            <div>
              <dt className="text-xs font-medium text-gray-500">Cliente</dt>
              <dd className="mt-0.5 text-gray-900 dark:text-gray-100 font-medium">
                {visualizando.patient_name || "—"}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-gray-500">Profissional responsável</dt>
              <dd className="mt-0.5 text-gray-900 dark:text-gray-100">
                {visualizando.professional_name || "Não informado"}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-gray-500">Data de emissão</dt>
              <dd className="mt-0.5 text-gray-900 dark:text-gray-100">
                {formatarDataHora(visualizando.created_at)}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-gray-500">Validade</dt>
              <dd className="mt-0.5 text-gray-900 dark:text-gray-100">
                {formatDataValidade(visualizando.data_validade)}
                {vencido ? (
                  <span className="ml-2 text-xs font-medium text-amber-700 dark:text-amber-300">
                    (vencido)
                  </span>
                ) : null}
              </dd>
            </div>
          </dl>

          {(aceito || recusado) && (visualizando.decisao_por || visualizando.decisao_em) ? (
            <p className="text-xs text-gray-500 rounded-lg bg-gray-50 dark:bg-neutral-900/50 px-3 py-2">
              {aceito
                ? visualizando.decisao_origem === "CLIENTE"
                  ? "Aceito"
                  : "Aceitação registrada"
                : "Recusado"}
              {visualizando.decisao_por ? ` por ${visualizando.decisao_por}` : ""}
              {visualizando.decisao_em ? ` em ${formatarDataHora(visualizando.decisao_em)}` : ""}
              {decisaoOrigem ? ` · ${decisaoOrigem}` : ""}
            </p>
          ) : null}

          <div className="rounded-lg border border-gray-200 dark:border-neutral-600 overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 dark:bg-neutral-900/80 text-gray-600 dark:text-gray-400">
                <tr>
                  <th className="px-3 py-2 text-left font-medium">Procedimento</th>
                  <th className="px-2 py-2 text-center font-medium w-16">Qtd</th>
                  <th className="px-2 py-2 text-right font-medium w-28">Valor unit.</th>
                  <th className="px-3 py-2 text-right font-medium w-28">Subtotal</th>
                </tr>
              </thead>
              <tbody>
                {visualizando.itens.map((it) => (
                  <tr key={it.id} className="border-t border-gray-100 dark:border-neutral-700">
                    <td className="px-3 py-2 text-gray-900 dark:text-gray-100 break-words">
                      {it.nome_procedimento}
                    </td>
                    <td className="px-2 py-2 text-center text-gray-600">{it.quantidade}</td>
                    <td className="px-2 py-2 text-right tabular-nums whitespace-nowrap">
                      {formatCurrency(valorUnitarioComercial(it))}
                    </td>
                    <td className="px-3 py-2 text-right font-medium tabular-nums whitespace-nowrap">
                      {formatCurrency(subtotalLinhaComercial(it))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="rounded-xl border border-gray-200 dark:border-neutral-600 bg-gray-50/60 dark:bg-neutral-900/40 p-3 space-y-1.5 text-sm">
            <div className="flex justify-between text-gray-600 dark:text-gray-300">
              <span>Subtotal</span>
              <span className="tabular-nums">{formatCurrency(totais.subtotal)}</span>
            </div>
            {totais.desconto > 0 ? (
              <div className="flex justify-between text-gray-600 dark:text-gray-300">
                <span>Desconto</span>
                <span className="tabular-nums">− {formatCurrency(totais.desconto)}</span>
              </div>
            ) : null}
            <div className="flex justify-between pt-2 border-t border-gray-200 dark:border-neutral-600">
              <span className="font-semibold text-gray-900 dark:text-white">Valor total</span>
              <span className="text-base font-bold tabular-nums text-gray-900 dark:text-white">
                {formatCurrency(totais.total)}
              </span>
            </div>
          </div>

          {condicoes ? (
            <div>
              <p className="text-xs font-medium text-gray-500 mb-1">Condições de pagamento</p>
              <p className="text-sm text-gray-800 dark:text-gray-200 whitespace-pre-wrap break-words leading-relaxed">
                {condicoes}
              </p>
            </div>
          ) : null}

          {observacoes ? (
            <div>
              <p className="text-xs font-medium text-gray-500 mb-1">Observações</p>
              <p className="text-sm text-gray-800 dark:text-gray-200 whitespace-pre-wrap break-words leading-relaxed">
                {formatarObservacoesOrcamento(observacoes)}
              </p>
            </div>
          ) : null}
        </div>

        <div className="shrink-0 flex flex-wrap gap-2 px-5 sm:px-6 py-3 border-t border-gray-200 dark:border-neutral-700 bg-white/90 dark:bg-neutral-800/90">
          <button
            type="button"
            onClick={() => onPdf(visualizando.id)}
            disabled={abrindoPdf === visualizando.id}
            className="flex items-center gap-1 px-4 py-2 text-sm text-white rounded-lg disabled:opacity-50"
            style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
          >
            <FileText size={16} /> {abrindoPdf === visualizando.id ? "Abrindo..." : "Abrir PDF"}
          </button>
          {onEmail ? (
            <button
              type="button"
              onClick={() => onEmail(visualizando.id)}
              disabled={enviandoCanal === "email"}
              className="flex items-center gap-1 px-4 py-2 text-sm border border-gray-300 dark:border-neutral-600 rounded-lg disabled:opacity-50"
            >
              <Mail size={16} /> {enviandoCanal === "email" ? "Enviando..." : "E-mail"}
            </button>
          ) : null}
          {onWhatsApp ? (
            <button
              type="button"
              onClick={() => onWhatsApp(visualizando.id)}
              disabled={enviandoCanal === "whatsapp"}
              className="flex items-center gap-1 px-4 py-2 text-sm border border-gray-300 dark:border-neutral-600 rounded-lg disabled:opacity-50"
            >
              <MessageCircle size={16} /> {enviandoCanal === "whatsapp" ? "Enviando..." : "WhatsApp"}
            </button>
          ) : null}
          {!aceito ? (
            <button
              type="button"
              onClick={() => onAceitar(visualizando.id)}
              disabled={decidindoStatus === visualizando.id}
              className="flex items-center gap-1 px-4 py-2 text-sm border border-emerald-300 text-emerald-800 rounded-lg disabled:opacity-50"
            >
              <Check size={16} /> Aceitar
            </button>
          ) : null}
          {!aceito && !recusado ? (
            <button
              type="button"
              onClick={() => onRecusar(visualizando.id)}
              disabled={decidindoStatus === visualizando.id}
              className="flex items-center gap-1 px-4 py-2 text-sm border border-red-300 text-red-700 rounded-lg disabled:opacity-50"
            >
              <Ban size={16} /> Recusar
            </button>
          ) : null}
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-sm border rounded-lg ml-auto"
          >
            Fechar
          </button>
        </div>
      </div>
    </div>
  );
}
