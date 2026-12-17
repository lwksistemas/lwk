"use client";

import { useMemo } from "react";
import { EntityListLoadMore } from "@/components/clinica-beleza/EntityListLoadMore";
import { EntityListTable, type EntityListColumn } from "@/components/clinica-beleza/EntityListTable";
import { PacienteAvatar } from "@/components/clinica-beleza/PacienteAvatar";
import { calcularIdadeAnos } from "@/components/clinica-beleza/prontuario/prontuario-utils";
import {
  entityActive,
  entityEmail,
  entityName,
  entityPhone,
  patientBirthDate,
  patientCpf,
} from "@/lib/clinica-beleza-entities";
import { formatTelefone, formatCpf } from "@/lib/format-br";
import { CONVENIO_PARTICULAR_LABEL } from "@/lib/convenio-precos";
import {
  DEFAULT_COLUNAS_PACIENTES,
  resolveColunasPacientes,
} from "@/lib/clinica-pacientes-colunas-config";
import { formatCodigoNumerico } from "@/lib/codigo-cliente";
import type { Patient } from "../lib/paciente-form-utils";
import { PacienteAcoesMenu, type PacienteListAction } from "./PacienteAcoesMenu";

export type IndicadorFiltroLista = "total" | "novos" | "aniversariantes" | "incompletos" | null;

export interface PacienteListViewProps {
  list: Patient[];
  loading: boolean;
  page: number;
  totalPages: number;
  totalCount: number;
  pageSize: number;
  onPageChange: (page: number) => void;
  onPageSizeChange?: (size: number) => void;
  onEdit: (patient: Patient) => void;
  onAction: (action: PacienteListAction, patient: Patient) => void;
  colunasVisiveis?: string[];
  situacao?: "com_consulta" | "ativos" | "inativos" | "unificados" | "todos";
  indicadorFiltro?: IndicadorFiltroLista;
  /** Exibe coluna dia/mês do aniversário (somente com filtro de aniversariantes). */
  mostrarAniversario?: boolean;
  podeVerProntuario?: boolean;
  podeVerFinanceiro?: boolean;
}

const PAGE_SIZE_OPTIONS = [20, 50, 100];

function formatDiaMesAniversario(raw?: string | null): string {
  if (!raw) return "—";
  const iso = String(raw).slice(0, 10);
  const parts = iso.split("-");
  if (parts.length < 3) return "—";
  const [, mes, dia] = parts;
  if (!mes || !dia) return "—";
  return `${dia}/${mes}`;
}

function SituacaoBadge({ ativo, unificado }: { ativo: boolean; unificado?: boolean }) {
  if (unificado) {
    return (
      <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-medium bg-orange-50 text-orange-700 dark:bg-orange-900/30 dark:text-orange-300">
        <span className="w-1.5 h-1.5 rounded-full bg-orange-500" />
        Unificado
      </span>
    );
  }
  return ativo ? (
    <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-medium bg-emerald-50 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300">
      <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
      Ativo
    </span>
  ) : (
    <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-medium bg-gray-100 text-gray-600 dark:bg-neutral-800 dark:text-gray-300">
      <span className="w-1.5 h-1.5 rounded-full bg-gray-400" />
      Arquivado
    </span>
  );
}

function emptyMessageFor(
  indicador: IndicadorFiltroLista | undefined,
  situacao: PacienteListViewProps["situacao"],
): string {
  if (indicador === "novos") return "Nenhum cliente cadastrado neste mês.";
  if (indicador === "aniversariantes") return "Nenhum aniversariante neste mês.";
  if (indicador === "incompletos") return "Nenhum cadastro incompleto.";
  if (indicador === "total") return "Nenhum cliente ativo.";
  if (situacao === "com_consulta") return "Nenhum cliente ativo com consulta finalizada.";
  if (situacao === "inativos") return "Nenhum cliente arquivado.";
  if (situacao === "unificados") return "Nenhum cadastro unificado.";
  if (situacao === "ativos") return "Nenhum cliente ativo.";
  return 'Nenhum cliente cadastrado. Clique em "Novo Cliente" para começar.';
}

function buildColumnRegistry(mostrarAniversario: boolean): EntityListColumn<Patient>[] {
  const cols: EntityListColumn<Patient>[] = [
    {
      key: "codigo",
      header: "Código",
      className: "w-[5.25rem] whitespace-nowrap",
      render: (p) => (
        <span className="tabular-nums text-[13px] font-medium text-gray-800 dark:text-gray-200">
          {p.id > 0 ? formatCodigoNumerico(p.id) : "—"}
        </span>
      ),
    },
    {
      key: "nome",
      header: "Cliente",
      className: "min-w-[18rem] w-[28%]",
      cellTitle: (p) => entityName(p) || undefined,
      render: (p) => (
        <div className="flex items-center gap-2.5 font-medium text-gray-900 dark:text-gray-100 min-w-0">
          <PacienteAvatar fotoUrl={p.foto_url} name={entityName(p)} size="sm" />
          <span className="truncate uppercase tracking-wide text-[13px]" title={entityName(p)}>
            {entityName(p)}
          </span>
          {p.id < 0 && (
            <span className="text-xs text-amber-600 dark:text-amber-400 font-normal shrink-0">
              (offline)
            </span>
          )}
        </div>
      ),
    },
  ];

  if (mostrarAniversario) {
    cols.push({
      key: "aniversario",
      header: "Aniversário",
      className: "whitespace-nowrap",
      render: (p) => (
        <span className="text-gray-700 dark:text-gray-300 tabular-nums">
          {formatDiaMesAniversario(patientBirthDate(p))}
        </span>
      ),
    });
  }

  cols.push(
    {
      key: "telefone",
      header: "Telefone",
      className: "whitespace-nowrap",
      render: (p) => (
        <span className="text-gray-700 dark:text-gray-300">
          {formatTelefone(entityPhone(p)) || "—"}
        </span>
      ),
    },
    {
      key: "email",
      header: "E-mail",
      className: "max-w-[12rem]",
      render: (p) => (
        <span className="text-gray-700 dark:text-gray-300 truncate block">
          {entityEmail(p) || "—"}
        </span>
      ),
    },
  );

  cols.push({
    key: "cpf",
    header: "CPF",
    className: "whitespace-nowrap",
    render: (p) => (
      <span className="text-gray-700 dark:text-gray-300">
        {formatCpf(patientCpf(p) || "") || "—"}
      </span>
    ),
  });

  cols.push(
    {
      key: "data_nascimento",
      header: "Nascimento",
      className: "whitespace-nowrap",
      render: (p) => {
        const valor = patientBirthDate(p) || "";
        const texto = valor.includes("-") ? valor.slice(0, 10).split("-").reverse().join("/") : valor;
        return <span className="text-gray-700 dark:text-gray-300 tabular-nums">{texto || "—"}</span>;
      },
    },
    {
      key: "cidade",
      header: "Cidade",
      className: "whitespace-nowrap",
      render: (p) => (
        <span className="text-gray-700 dark:text-gray-300 truncate block max-w-[8rem]">
          {(p.cidade || "").trim().toUpperCase() || "—"}
        </span>
      ),
    },
    {
      key: "sexo",
      header: "Sexo",
      className: "whitespace-nowrap",
      render: (p) => (
        <span className="text-gray-700 dark:text-gray-300">
          {p.sexo === "M" ? "Masculino" : p.sexo === "F" ? "Feminino" : "—"}
        </span>
      ),
    },
    {
      key: "idade",
      header: "Idade",
      className: "whitespace-nowrap",
      render: (p) => {
        const idade = calcularIdadeAnos(patientBirthDate(p));
        return (
          <span className="text-gray-700 dark:text-gray-300">
            {idade != null ? `${idade} anos` : "—"}
          </span>
        );
      },
    },
    {
      key: "convenio",
      header: "Convênio",
      render: (p) => (
        <span className="text-gray-700 dark:text-gray-300 truncate block max-w-[9rem]">
          {p.convenio_name || CONVENIO_PARTICULAR_LABEL}
        </span>
      ),
    },
    {
      key: "situacao",
      header: "Situação",
      className: "whitespace-nowrap",
      render: (p) => <SituacaoBadge ativo={entityActive(p)} unificado={p.situacao_cadastro === "unificado"} />,
    },
  );

  return cols;
}

export function PacienteListView({
  list,
  loading,
  page,
  totalPages,
  totalCount,
  pageSize,
  onPageChange,
  onPageSizeChange,
  onEdit,
  onAction,
  colunasVisiveis,
  situacao = "ativos",
  indicadorFiltro = null,
  mostrarAniversario = false,
  podeVerProntuario = false,
  podeVerFinanceiro = false,
}: PacienteListViewProps) {
  const columns = useMemo(() => {
    const keys =
      colunasVisiveis && colunasVisiveis.length > 0
        ? colunasVisiveis
        : DEFAULT_COLUNAS_PACIENTES;
    const registro = buildColumnRegistry(mostrarAniversario);
    const porChave = new Map(registro.map((coluna) => [coluna.key, coluna]));
    const ordem: EntityListColumn<Patient>[] = [];
    for (const key of keys) {
      const coluna = porChave.get(key);
      if (coluna) ordem.push(coluna);
    }
    if (mostrarAniversario && !ordem.some((coluna) => coluna.key === "aniversario")) {
      const aniversario = porChave.get("aniversario");
      const nome = ordem.findIndex((coluna) => coluna.key === "nome");
      if (aniversario) ordem.splice(nome >= 0 ? nome + 1 : 0, 0, aniversario);
    }
    if (!ordem.some((coluna) => coluna.key === "nome")) {
      const nome = porChave.get("nome");
      if (nome) ordem.unshift(nome);
    }
    if (!ordem.some((coluna) => coluna.key === "situacao")) {
      const situacaoColuna = porChave.get("situacao");
      if (situacaoColuna) ordem.push(situacaoColuna);
    }
    return ordem;
  }, [colunasVisiveis, mostrarAniversario]);

  const resumoMobile = resolveColunasPacientes(
    colunasVisiveis && colunasVisiveis.length > 0 ? colunasVisiveis : DEFAULT_COLUNAS_PACIENTES,
  )
    .map((c) => c.key)
    .filter((k) => k !== "nome");

  if (loading) {
    return (
      <div className="text-center py-16 text-gray-500 dark:text-gray-400">
        Carregando...
      </div>
    );
  }

  const emptyText = emptyMessageFor(indicadorFiltro, situacao);

  const empty = (
    <div className="p-10 text-center text-gray-500 dark:text-gray-400">{emptyText}</div>
  );

  const cellText = (p: Patient, key: string): string => {
    if (key === "codigo") return p.id > 0 ? formatCodigoNumerico(p.id) : "";
    if (key === "cidade") return (p.cidade || "").trim().toUpperCase();
    if (key === "telefone") return formatTelefone(entityPhone(p)) || "Sem telefone";
    if (key === "email") return entityEmail(p) || "—";
    if (key === "cpf") return formatCpf(patientCpf(p) || "") || "—";
    if (key === "convenio") return p.convenio_name || CONVENIO_PARTICULAR_LABEL;
    return "";
  };

  const trailing = (p: Patient) => (
    <PacienteAcoesMenu
      patient={p}
      podeVerProntuario={podeVerProntuario}
      podeVerFinanceiro={podeVerFinanceiro}
      onAction={onAction}
    />
  );

  return (
    <div className="rounded-xl bg-white/80 dark:bg-neutral-800/80 border border-gray-200 dark:border-neutral-700 shadow-sm overflow-visible w-full max-w-full min-w-0">
      {list.length === 0 ? (
        empty
      ) : (
        <>
          <ul className="sm:hidden divide-y divide-gray-100 dark:divide-neutral-700">
            {list.map((p) => (
              <li key={p.id} className="flex items-center gap-1 pr-1">
                <div
                  role="button"
                  tabIndex={0}
                  onClick={() => onEdit(p)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      onEdit(p);
                    }
                  }}
                  className="flex-1 flex items-center gap-3 px-3 py-2.5 text-left touch-manipulation active:bg-gray-50 dark:active:bg-neutral-700/40 min-w-0 cursor-pointer"
                >
                  <PacienteAvatar fotoUrl={p.foto_url} name={entityName(p)} size="sm" />
                  <div className="min-w-0 flex-1">
                    <p className="font-medium text-gray-900 dark:text-gray-100 truncate uppercase text-[13px]" title={entityName(p)}>
                      {entityName(p)}
                    </p>
                    <p className="text-xs text-gray-500 dark:text-gray-400 truncate mt-0.5">
                      {mostrarAniversario
                        ? formatDiaMesAniversario(patientBirthDate(p))
                        : null}
                      {mostrarAniversario ? " · " : ""}
                      {resumoMobile.map((k) => cellText(p, k)).filter(Boolean).slice(0, 2).join(" · ") || "—"}
                    </p>
                  </div>
                  <SituacaoBadge ativo={entityActive(p)} />
                </div>
                {trailing(p)}
              </li>
            ))}
          </ul>

          <div className="hidden sm:block max-w-full min-w-0">
            <EntityListTable
              rows={list}
              rowKey={(p) => p.id}
              onRowClick={onEdit}
              columns={columns}
              stickyHeader
              trailingCell={trailing}
            />
          </div>
        </>
      )}

      <div className="px-3 sm:px-4 py-2 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-t border-gray-100 dark:border-neutral-700">
        {onPageSizeChange ? (
          <label className="inline-flex items-center gap-2 text-xs text-gray-500">
            Por página
            <select
              value={pageSize}
              onChange={(e) => onPageSizeChange(Number(e.target.value))}
              className="text-sm border border-gray-200 dark:border-neutral-600 rounded-lg px-2 py-1.5 bg-white dark:bg-neutral-800"
            >
              {PAGE_SIZE_OPTIONS.map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <span />
        )}
        <EntityListLoadMore
          page={page}
          totalPages={totalPages}
          totalCount={totalCount}
          pageSize={pageSize}
          loading={loading}
          onPageChange={onPageChange}
          itemLabel="clientes"
        />
      </div>
    </div>
  );
}
