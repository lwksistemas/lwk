"use client";

import { useMemo, type ReactNode } from "react";
import { AlertTriangle, Clock, Info } from "lucide-react";
import {
  estoqueCategoriaLabel,
  type EstoqueCategoria,
  type EstoqueProduto,
  type EstoqueResumo,
} from "@/components/clinica-beleza/estoque/estoque-types";
import { DEFAULT_COLUNAS_ESTOQUE } from "@/lib/clinica-estoque-colunas-config";
import { formatClinicaDataCurta } from "@/lib/clinica-beleza-datetime";
import {
  colunaEstoqueEncolhe,
  trilhasListagemEstoque,
} from "@/lib/estoque-listagem-colunas";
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
        className="inline-flex items-center whitespace-nowrap gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-yellow-100 dark:bg-yellow-900/30 text-yellow-900 dark:text-yellow-200"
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
        className="inline-flex items-center whitespace-nowrap gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-amber-100 dark:bg-amber-900/30 text-amber-900 dark:text-amber-200"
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

interface ColunaGrade {
  key: string;
  header: string;
  className?: string;
  headerClassName?: string;
  cellTitle?: (row: EstoqueProduto) => string | undefined;
  render: (row: EstoqueProduto) => ReactNode;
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
    const registry: Record<string, ColunaGrade> = {
      nome: {
        key: "nome",
        header: "Produto",
        className: "min-w-0 overflow-hidden",
        headerClassName: "min-w-0 overflow-hidden whitespace-normal",
        cellTitle: (p) => p.nome,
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
        className: "min-w-0 overflow-hidden",
        headerClassName: "min-w-0 overflow-hidden whitespace-normal",
        cellTitle: (p) => (p.ultimo_fornecedor || "").trim() || undefined,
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
        className: "whitespace-nowrap",
        render: (p) => <StatusBadge produto={p} />,
      },
    };
    return keys.map((key) => registry[key]).filter(Boolean);
  }, [colunasVisiveis, categorias]);

  const trilhas = trilhasListagemEstoque(
    colunasVisiveis && colunasVisiveis.length > 0 ? colunasVisiveis : DEFAULT_COLUNAS_ESTOQUE,
  ).join(" ");

  return (
    <section className="bg-white dark:bg-neutral-800 rounded-xl border border-gray-200 dark:border-neutral-700 overflow-hidden w-full min-w-0">
      {produtos.length === 0 ? (
        <div className="py-10 text-center text-sm text-gray-500 dark:text-gray-400">{emptyMessage}</div>
      ) : (
        <div
          data-testid="estoque-grade"
          className="grid w-full min-w-0 text-sm"
          style={{ gridTemplateColumns: trilhas }}
        >
          <div
            className="grid items-center border-b border-gray-200 bg-gray-50 text-gray-600 dark:border-neutral-700 dark:bg-neutral-900 dark:text-gray-300"
            style={{ gridColumn: "1 / -1", gridTemplateColumns: "subgrid" }}
          >
            {columns.map((col) => (
              <div
                key={col.key}
                className={`px-1.5 py-2 font-semibold ${col.headerClassName || "whitespace-nowrap"} ${colunaEstoqueEncolhe(col.key) ? "min-w-0 overflow-hidden" : ""}`}
                title={col.header}
              >
                {col.header}
              </div>
            ))}
            <div
              className="sticky right-0 z-[2] bg-gray-50 px-0.5 py-2 dark:bg-neutral-900"
              aria-label="Ações"
            />
          </div>
          {produtos.map((produto) => (
            <div
              key={produto.id}
              className="group grid items-center border-t border-gray-100 hover:bg-[#F5E6EA]/40 dark:border-neutral-700/80 dark:hover:bg-neutral-700/30"
              style={{ gridColumn: "1 / -1", gridTemplateColumns: "subgrid" }}
            >
              {columns.map((col) => (
                <div
                  key={col.key}
                  className={`min-w-0 px-1.5 py-1.5 align-middle ${col.className || ""}`}
                  title={col.cellTitle?.(produto)}
                >
                  {col.render(produto)}
                </div>
              ))}
              <div className="sticky right-0 z-[1] flex items-center justify-center bg-inherit px-0.5 py-1">
                <EstoqueProdutoAcoesMenu produto={produto} onAction={onAction} />
              </div>
            </div>
          ))}
        </div>
      )}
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
