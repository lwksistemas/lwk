"use client";

import { useMemo } from "react";
import { AlertTriangle } from "lucide-react";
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
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium ${
        baixo
          ? "bg-red-100 dark:bg-red-900/30 text-red-800 dark:text-red-300"
          : "bg-green-100 dark:bg-green-900/30 text-green-800 dark:text-green-300"
      }`}
    >
      {baixo && <AlertTriangle size={12} />}
      {baixo ? "Baixo" : "OK"}
    </span>
  );
}

/** Larguras para 1366×768 com menu aberto — prioriza Produto e Fornecedor. */
const WIDTHS: Record<string, string> = {
  nome: "24%",
  marca: "15%",
  categoria: "9%",
  quantidade_atual: "7%",
  quantidade_utilizavel: "7%",
  quantidade_minima: "6%",
  preco_custo: "9%",
  lote: "8%",
  numero_nota: "7%",
  validade: "8%",
  status: "6%",
};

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
        width: WIDTHS.nome,
        className: "min-w-0",
        render: (p) => (
          <span
            className="block font-medium text-gray-900 dark:text-gray-100 truncate"
            title={p.nome}
          >
            {p.nome}
          </span>
        ),
      },
      marca: {
        key: "marca",
        header: "Fornecedor",
        width: WIDTHS.marca,
        className: "min-w-0",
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
        width: WIDTHS.categoria,
        className: "min-w-0",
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
        header: "Qtd. total",
        width: WIDTHS.quantidade_atual,
        className: "text-right whitespace-nowrap",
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
        header: "Utilizável",
        width: WIDTHS.quantidade_utilizavel,
        className: "text-right whitespace-nowrap",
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
        header: "Mínimo",
        width: WIDTHS.quantidade_minima,
        className: "text-right whitespace-nowrap",
        render: (p) => <span className="tabular-nums">{p.quantidade_minima}</span>,
      },
      preco_custo: {
        key: "preco_custo",
        header: "Custo unit.",
        width: WIDTHS.preco_custo,
        className: "text-right whitespace-nowrap",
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
        width: WIDTHS.lote,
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
        width: WIDTHS.numero_nota,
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
        width: WIDTHS.validade,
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
        width: WIDTHS.status,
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
        trailingWidth="2.5rem"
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
