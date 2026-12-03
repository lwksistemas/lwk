"use client";

import { useMemo } from "react";
import { AlertTriangle, Clock, Info } from "lucide-react";
import {
  EntityListTable,
  type EntityListColumn,
} from "@/components/clinica-beleza/EntityListTable";
import {
  estoqueCategoriaLabel,
  type EstoqueCategoria,
  type EstoqueProduto,
  type EstoqueResumo,
} from "@/components/clinica-beleza/estoque/estoque-types";
import { DEFAULT_COLUNAS_ESTOQUE } from "@/lib/clinica-estoque-colunas-config";
import { formatClinicaDataCurta } from "@/lib/clinica-beleza-datetime";
import { formatCurrency } from "@/lib/financeiro-helpers";
import { EstoqueProdutoAcoesMenu, type EstoqueProdutoAction } from "./EstoqueProdutoAcoesMenu";

/** Prioridade: Inativo > Baixo > A vencer > Pendente > OK */
function StatusBadge({ produto }: { produto: EstoqueProduto }) {
  if (produto.is_active === false) {
    return (
      <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-gray-100 dark:bg-neutral-700 text-gray-600 dark:text-gray-300">
        Inativo
      </span>
    );
  }
  const baixo =
    produto.estoque_baixo ?? produto.quantidade_atual <= produto.quantidade_minima;
  if (baixo) {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-red-100 dark:bg-red-900/30 text-red-800 dark:text-red-300">
        <AlertTriangle size={12} />
        Baixo
      </span>
    );
  }
  if (produto.validade_proxima) {
    const dias = produto.dias_alerta_validade ?? 90;
    return (
      <span
        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-yellow-100 dark:bg-yellow-900/30 text-yellow-900 dark:text-yellow-200"
        title={`Validade dentro do alerta de ${dias} dias`}
      >
        <Clock size={12} />
        A vencer
      </span>
    );
  }
  const rastreioPendente =
    produto.rastreabilidade_pendente ??
    (!!(produto.exige_lote) && (!(produto.lote || "").trim() || !produto.validade));
  if (rastreioPendente) {
    return (
      <span
        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-amber-100 dark:bg-amber-900/30 text-amber-900 dark:text-amber-200"
        title="Produto exige lote e validade, mas ainda faltam essas informações"
      >
        <Info size={12} />
        Pendente
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-green-100 dark:bg-green-900/30 text-green-800 dark:text-green-300">
      OK
    </span>
  );
}

/**
 * 1366×768 menu aberto (~1050px úteis): rem críticos com minWidth
 * (não encolher custo/lote); Produto/Fornecedor dividem o resto + truncate;
 * ⋮ reservado à direita.
 */
const WIDTHS: Record<string, { width?: string; minWidth?: string }> = {
  nome: {},
  ultimo_fornecedor: {},
  marca: {},
  categoria: {},
  quantidade_atual: { width: "3.1rem", minWidth: "3.1rem" },
  quantidade_utilizavel: { width: "3.25rem", minWidth: "3.25rem" },
  quantidade_minima: { width: "2.75rem", minWidth: "2.75rem" },
  preco_custo: { width: "8.25rem", minWidth: "8.25rem" },
  lote: { width: "7.5rem", minWidth: "7.5rem" },
  numero_nota: { width: "4rem", minWidth: "4rem" },
  validade: { width: "5.5rem", minWidth: "5.5rem" },
  status: { width: "5.5rem", minWidth: "5.5rem" },
};

const ACOES_WIDTH = "2.75rem";

interface Props {
  produtos: EstoqueProduto[];
  resumo: EstoqueResumo | null;
  categorias?: EstoqueCategoria[];
  emptyMessage?: string;
  onAction: (action: EstoqueProdutoAction, produto: EstoqueProduto) => void;
  colunasVisiveis?: string[];
}

export function EstoqueProdutosTable({
  produtos,
  resumo,
  categorias,
  emptyMessage = "Nenhum produto encontrado",
  onAction,
  colunasVisiveis,
}: Props) {
  const columns = useMemo(() => {
    const keys =
      colunasVisiveis && colunasVisiveis.length > 0 ? colunasVisiveis : DEFAULT_COLUNAS_ESTOQUE;
    const registry: Record<string, EntityListColumn<EstoqueProduto>> = {
      nome: {
        key: "nome",
        header: "Produto",
        width: WIDTHS.nome.width,
        className: "min-w-0 overflow-hidden",
        render: (p) => (
          <span
            className="block font-medium text-gray-900 dark:text-gray-100 truncate"
            title={p.nome}
          >
            {p.nome}
          </span>
        ),
      },
      ultimo_fornecedor: {
        key: "ultimo_fornecedor",
        header: "Último fornecedor",
        width: WIDTHS.ultimo_fornecedor.width,
        className: "min-w-0 overflow-hidden",
        headerClassName: "whitespace-nowrap",
        render: (p) => {
          const txt = (p.ultimo_fornecedor || "").trim();
          return (
            <span
              className="block truncate text-gray-600 dark:text-gray-300"
              title={txt || undefined}
            >
              {txt || "—"}
            </span>
          );
        },
      },
      marca: {
        key: "marca",
        header: "Marca/fabricante",
        width: WIDTHS.marca.width,
        className: "min-w-0 overflow-hidden",
        render: (p) => (
          <span
            className="block truncate text-gray-600 dark:text-gray-300"
            title={p.marca || undefined}
          >
            {p.marca || "—"}
          </span>
        ),
      },
      categoria: {
        key: "categoria",
        header: "Categoria",
        width: WIDTHS.categoria.width,
        className: "min-w-0 overflow-hidden",
        render: (p) => {
          const label =
            p.categoria_display ||
            estoqueCategoriaLabel(p.categoria_slug ?? p.categoria, categorias);
          return (
            <span className="block truncate" title={label}>
              {label}
            </span>
          );
        },
      },
      quantidade_atual: {
        key: "quantidade_atual",
        header: "Qtd.",
        width: WIDTHS.quantidade_atual.width,
        minWidth: WIDTHS.quantidade_atual.minWidth,
        className: "text-right whitespace-nowrap",
        headerClassName: "text-right whitespace-nowrap",
        render: (p) => (
          <span
            className="tabular-nums font-semibold text-gray-900 dark:text-gray-100"
            title="Quantidade total em estoque"
          >
            {p.quantidade_atual}
          </span>
        ),
      },
      quantidade_utilizavel: {
        key: "quantidade_utilizavel",
        header: "Utiliz.",
        width: WIDTHS.quantidade_utilizavel.width,
        minWidth: WIDTHS.quantidade_utilizavel.minWidth,
        className: "text-right whitespace-nowrap",
        headerClassName: "text-right whitespace-nowrap",
        render: (p) => (
          <span
            className="tabular-nums text-gray-600 dark:text-gray-300"
            title="Quantidade utilizável (saldo disponível pelos lotes/validades)"
          >
            {p.quantidade_utilizavel ?? p.quantidade_atual}
          </span>
        ),
      },
      quantidade_minima: {
        key: "quantidade_minima",
        header: "Mín.",
        width: WIDTHS.quantidade_minima.width,
        minWidth: WIDTHS.quantidade_minima.minWidth,
        className: "text-right whitespace-nowrap",
        headerClassName: "text-right whitespace-nowrap",
        render: (p) => (
          <span className="tabular-nums" title="Estoque mínimo">
            {p.quantidade_minima}
          </span>
        ),
      },
      preco_custo: {
        key: "preco_custo",
        header: "Custo",
        width: WIDTHS.preco_custo.width,
        minWidth: WIDTHS.preco_custo.minWidth,
        className: "text-right whitespace-nowrap",
        headerClassName: "text-right whitespace-nowrap",
        render: (p) => {
          const txt = formatCurrency(p.preco_custo);
          return (
            <span className="tabular-nums whitespace-nowrap" title={txt}>
              {txt}
            </span>
          );
        },
      },
      lote: {
        key: "lote",
        header: "Lote",
        width: WIDTHS.lote.width,
        minWidth: WIDTHS.lote.minWidth,
        className: "whitespace-nowrap",
        render: (p) => (
          <span className="whitespace-nowrap tabular-nums" title={p.lote || undefined}>
            {p.lote || "—"}
          </span>
        ),
      },
      numero_nota: {
        key: "numero_nota",
        header: "Nota",
        width: WIDTHS.numero_nota.width,
        minWidth: WIDTHS.numero_nota.minWidth,
        className: "whitespace-nowrap",
        render: (p) => (
          <span className="whitespace-nowrap" title={p.numero_nota || undefined}>
            {p.numero_nota || "—"}
          </span>
        ),
      },
      validade: {
        key: "validade",
        header: "Validade",
        width: WIDTHS.validade.width,
        minWidth: WIDTHS.validade.minWidth,
        className: "whitespace-nowrap",
        render: (p) => {
          const txt = p.validade
            ? formatClinicaDataCurta(new Date(p.validade + "T00:00:00"))
            : "—";
          return (
            <span className="whitespace-nowrap tabular-nums" title={txt}>
              {txt}
            </span>
          );
        },
      },
      status: {
        key: "status",
        header: "Status",
        width: WIDTHS.status.width,
        minWidth: WIDTHS.status.minWidth,
        className: "whitespace-nowrap",
        render: (p) => <StatusBadge produto={p} />,
      },
    };
    return keys.map((key) => registry[key]).filter(Boolean);
  }, [colunasVisiveis, categorias]);

  return (
    <section className="bg-white dark:bg-neutral-800 rounded-xl border border-gray-200 dark:border-neutral-700 overflow-hidden w-full min-w-0">
      <EntityListTable
        dense
        layoutFixed
        allowOverflowX={false}
        trailingWidth={ACOES_WIDTH}
        columns={columns}
        rows={produtos}
        rowKey={(p) => p.id}
        emptyMessage={
          <div className="py-10 text-center text-sm text-gray-500 dark:text-gray-400">{emptyMessage}</div>
        }
        trailingCell={(p) => <EstoqueProdutoAcoesMenu produto={p} onAction={onAction} />}
      />
      {produtos.length > 0 && (
        <div className="px-3 py-2 text-sm text-gray-500 dark:text-gray-400 border-t border-gray-100 dark:border-neutral-700">
          {produtos.length} produto{produtos.length !== 1 ? "s" : ""} exibido
          {produtos.length !== 1 ? "s" : ""}
          {resumo?.total_produtos != null && resumo.total_produtos !== produtos.length
            ? ` · ${resumo.total_produtos} no total`
            : ""}
        </div>
      )}
    </section>
  );
}
