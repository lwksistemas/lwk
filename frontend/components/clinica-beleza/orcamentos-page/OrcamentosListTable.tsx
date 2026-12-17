"use client";

import { useMemo } from "react";
import { Eye } from "lucide-react";
import { EntityListTable, type EntityListColumn } from "@/components/clinica-beleza/EntityListTable";
import { PacienteAvatar } from "@/components/clinica-beleza/PacienteAvatar";
import {
  STATUS_LABEL,
  statusBadgeClass,
} from "@/components/clinica-beleza/consultas/tab-panels/orcamento-tab/orcamento-tab-utils";
import { toUpperCase } from "@/lib/format-br";
import { formatCurrency } from "@/lib/financeiro-helpers";
import { OrcamentoAcoesMenu } from "./OrcamentoAcoesMenu";
import {
  formatDataValidade,
  type OrcamentoListAction,
  type OrcamentoLista,
} from "./orcamentos-page-utils";

interface Props {
  orcamentos: OrcamentoLista[];
  acessoClinico?: boolean;
  ocultarProntuario?: boolean;
  onVisualizar: (orcamento: OrcamentoLista) => void;
  onMenuAction: (action: OrcamentoListAction, orcamento: OrcamentoLista) => void;
}

const BADGE = "inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium whitespace-nowrap";

export function OrcamentoSituacaoBadges({ orcamento }: { orcamento: OrcamentoLista }) {
  return (
    <div className="flex flex-wrap items-center gap-1">
      <span className={`${BADGE} ${statusBadgeClass(orcamento.status)}`}>
        {STATUS_LABEL[orcamento.status] || orcamento.status}
      </span>
      {orcamento.vencido ? (
        <span className={`${BADGE} bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300`}>
          Vencido
        </span>
      ) : null}
      {orcamento.enviado_email ? (
        <span className={`${BADGE} bg-gray-100 text-gray-600 dark:bg-neutral-700 dark:text-gray-300`}>
          E-mail
        </span>
      ) : null}
      {orcamento.enviado_whatsapp ? (
        <span className={`${BADGE} bg-gray-100 text-gray-600 dark:bg-neutral-700 dark:text-gray-300`}>
          WhatsApp
        </span>
      ) : null}
    </div>
  );
}

export function OrcamentosListTable({
  orcamentos,
  acessoClinico = true,
  ocultarProntuario = false,
  onVisualizar,
  onMenuAction,
}: Props) {
  const columns = useMemo<EntityListColumn<OrcamentoLista>[]>(
    () => [
      {
        key: "cliente",
        header: "Nº / Cliente",
        className: "min-w-[16rem] w-[30%]",
        render: (o) => {
          const nome = toUpperCase(o.patient_name);
          return (
            <div className="flex items-center gap-2.5 min-w-0">
              <PacienteAvatar fotoUrl={o.patient_foto_url} name={o.patient_name} size="sm" />
              <div className="min-w-0">
                <p className="font-mono text-[11px] font-semibold text-gray-500 dark:text-gray-400 tabular-nums">
                  Nº {o.id}
                </p>
                <p
                  className="font-medium text-gray-900 dark:text-gray-100 uppercase text-[13px] truncate"
                  title={nome || undefined}
                >
                  {nome}
                </p>
              </div>
            </div>
          );
        },
      },
      {
        key: "profissional",
        header: "Profissional",
        className: "min-w-[9rem] w-[16%]",
        render: (o) => (
          <span
            className="text-gray-600 dark:text-gray-400 truncate block"
            title={o.professional_name || undefined}
          >
            {o.professional_name || "—"}
          </span>
        ),
      },
      {
        key: "valor",
        header: "Valor",
        className: "whitespace-nowrap",
        render: (o) => (
          <span className="font-semibold text-gray-900 dark:text-gray-100 tabular-nums">
            {formatCurrency(o.valor_total)}
          </span>
        ),
      },
      {
        key: "situacao",
        header: "Situação",
        className: "min-w-[8rem]",
        render: (o) => <OrcamentoSituacaoBadges orcamento={o} />,
      },
      {
        key: "validade",
        header: "Validade",
        className: "whitespace-nowrap",
        render: (o) => (
          <div className="text-sm tabular-nums">
            <span
              className={
                o.vencido ? "text-amber-700 dark:text-amber-300" : "text-gray-600 dark:text-gray-400"
              }
            >
              {formatDataValidade(o.data_validade)}
            </span>
            {o.vencido ? (
              <p className="text-[11px] text-amber-700 dark:text-amber-300">Prazo expirado</p>
            ) : null}
          </div>
        ),
      },
    ],
    [],
  );

  return (
    <EntityListTable
      rows={orcamentos}
      rowKey={(o) => o.id}
      onRowClick={onVisualizar}
      stickyHeader
      columns={columns}
      trailingWidth="15rem"
      stickyTrailing
      trailingCell={(o) => (
        <div className="flex items-center justify-end gap-1">
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onVisualizar(o);
            }}
            className="inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap border border-gray-300 dark:border-neutral-600 text-gray-800 dark:text-gray-100 hover:bg-gray-50 dark:hover:bg-neutral-800"
          >
            <Eye size={12} />
            Visualizar
          </button>
          <OrcamentoAcoesMenu
            orcamento={o}
            acessoClinico={acessoClinico}
            ocultarProntuario={ocultarProntuario}
            onAction={onMenuAction}
          />
        </div>
      )}
    />
  );
}
