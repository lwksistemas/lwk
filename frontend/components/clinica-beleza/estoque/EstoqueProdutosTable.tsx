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

function TruncTip({ text, className }: { text: string; className?: string }) {
  return (
    <span className={className || "block truncate max-w-[14rem]"} title={text}>
      {text}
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
        render: (p) => (
          <TruncTip text={p.nome} className="block font-medium text-gray-900 dark:text-gray-100 truncate max-w-[16rem]" />
        ),
      },
      marca: {
        key: "marca",
        header: "Fornecedor",
        className: "hidden md:table-cell",
        render: (p) => (
          <TruncTip text={p.marca || "—"} className="block truncate max-w-[12rem] text-gray-600 dark:text-gray-300" />
        ),
      },
      categoria: {
        key: "categoria",
        header: "Categoria",
        render: (p) =>
          p.categoria_display ||
          estoqueCategoriaLabel(p.categoria_slug ?? p.categoria, categorias),
      },
      quantidade_atual: {
        key: "quantidade_atual",
        header: "Qtd total",
        className: "text-right",
        render: (p) => (
          <span className="tabular-nums font-medium text-gray-900 dark:text-gray-100">
            {p.quantidade_atual}
          </span>
        ),
      },
      quantidade_utilizavel: {
        key: "quantidade_utilizavel",
        header: "Utilizável",
        className: "text-right hidden sm:table-cell",
        render: (p) => (
          <span className="tabular-nums text-gray-700 dark:text-gray-200">
            {p.quantidade_utilizavel ?? p.quantidade_atual}
          </span>
        ),
      },
      quantidade_minima: {
        key: "quantidade_minima",
        header: "Mínimo",
        className: "text-right hidden sm:table-cell",
        render: (p) => p.quantidade_minima,
      },
      preco_custo: {
        key: "preco_custo",
        header: "Custo",
        className: "text-right",
        render: (p) => formatCurrency(p.preco_custo),
      },
      lote: {
        key: "lote",
        header: "Lote",
        className: "hidden lg:table-cell",
        render: (p) => (
          <TruncTip text={p.lote || "—"} className="block truncate max-w-[8rem] text-gray-600 dark:text-gray-300" />
        ),
      },
      numero_nota: {
        key: "numero_nota",
        header: "Nota",
        className: "hidden xl:table-cell",
        render: (p) => p.numero_nota || "—",
      },
      validade: {
        key: "validade",
        header: "Validade",
        className: "hidden lg:table-cell",
        render: (p) =>
          p.validade ? formatClinicaDataCurta(new Date(p.validade + "T00:00:00")) : "—",
      },
      status: {
        key: "status",
        header: "Status",
        render: (p) => <StatusBadge produto={p} />,
      },
    };
    return keys.map((key) => registry[key]).filter(Boolean);
  }, [colunasVisiveis, categorias]);

  return (
    <section className="bg-white dark:bg-neutral-800 rounded-xl border border-gray-200 dark:border-neutral-700 overflow-hidden">
      <EntityListTable
        columns={columns}
        rows={produtos}
        rowKey={(p) => p.id}
        emptyMessage={
          <div className="py-10 text-center text-sm text-gray-500 dark:text-gray-400">{emptyMessage}</div>
        }
        trailingCell={(p) => <EstoqueProdutoAcoesMenu produto={p} onAction={onAction} />}
      />
      {produtos.length > 0 && (
        <div className="px-4 py-3 text-sm text-gray-500 dark:text-gray-400 border-t border-gray-100 dark:border-neutral-700">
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
