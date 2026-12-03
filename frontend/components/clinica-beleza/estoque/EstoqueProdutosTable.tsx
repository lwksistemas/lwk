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
      {baixo ? "Estoque baixo" : "OK"}
    </span>
  );
}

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
        header: "Nome",
        className: "min-w-[12rem] w-[28%]",
        render: (p) => (
          <span className="font-medium text-gray-900 dark:text-gray-100" title={p.nome}>
            {p.nome}
          </span>
        ),
      },
      marca: {
        key: "marca",
        header: "Fornecedor",
        className: "hidden md:table-cell min-w-[8rem]",
        render: (p) => (
          <span className="text-gray-600 dark:text-gray-300" title={p.marca || undefined}>
            {p.marca || "—"}
          </span>
        ),
      },
      categoria: {
        key: "categoria",
        header: "Categoria",
        className: "whitespace-nowrap",
        render: (p) =>
          p.categoria_display ||
          estoqueCategoriaLabel(p.categoria_slug ?? p.categoria, categorias),
      },
      quantidade_atual: {
        key: "quantidade_atual",
        header: "Quantidade total",
        className: "text-right whitespace-nowrap",
        render: (p) => (
          <span className="tabular-nums font-medium text-gray-900 dark:text-gray-100">
            {p.quantidade_atual}
          </span>
        ),
      },
      quantidade_utilizavel: {
        key: "quantidade_utilizavel",
        header: "Quantidade utilizável",
        className: "text-right whitespace-nowrap hidden sm:table-cell",
        render: (p) => (
          <span className="tabular-nums text-gray-700 dark:text-gray-200">
            {p.quantidade_utilizavel ?? p.quantidade_atual}
          </span>
        ),
      },
      quantidade_minima: {
        key: "quantidade_minima",
        header: "Mínimo",
        className: "text-right whitespace-nowrap hidden sm:table-cell",
        render: (p) => p.quantidade_minima,
      },
      preco_custo: {
        key: "preco_custo",
        header: "Preço de custo",
        className: "text-right whitespace-nowrap",
        render: (p) => (
          <span className="tabular-nums whitespace-nowrap">{formatCurrency(p.preco_custo)}</span>
        ),
      },
      lote: {
        key: "lote",
        header: "Lote",
        className: "hidden lg:table-cell whitespace-nowrap",
        render: (p) => p.lote || "—",
      },
      numero_nota: {
        key: "numero_nota",
        header: "Nota",
        className: "hidden xl:table-cell whitespace-nowrap",
        render: (p) => p.numero_nota || "—",
      },
      validade: {
        key: "validade",
        header: "Validade",
        className: "hidden lg:table-cell whitespace-nowrap",
        render: (p) =>
          p.validade ? formatClinicaDataCurta(new Date(p.validade + "T00:00:00")) : "—",
      },
      status: {
        key: "status",
        header: "Status",
        className: "whitespace-nowrap",
        render: (p) => <StatusBadge produto={p} />,
      },
    };
    return keys.map((key) => registry[key]).filter(Boolean);
  }, [colunasVisiveis, categorias]);

  return (
    <section className="bg-white dark:bg-neutral-800 rounded-xl border border-gray-200 dark:border-neutral-700 overflow-hidden w-full">
      <EntityListTable
        dense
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
