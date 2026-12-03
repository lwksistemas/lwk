"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { ClipboardList, Loader2, Trash2 } from "lucide-react";
import { ClinicaBelezaPageContent } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { EntityListTable, type EntityListColumn } from "@/components/clinica-beleza/EntityListTable";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api/client";
import type { PedidoCompraItem } from "@/lib/clinica-beleza-api/client-ops";
import { formatCurrency } from "@/lib/financeiro-helpers";
import { extractEstoqueApiError } from "./estoque-types";
import { numeroPedidoLabel } from "./pedido-compra-utils";
import { EstoquePedidoModal } from "./EstoquePedidoModal";

function formatData(iso: string | null) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleDateString("pt-BR");
  } catch {
    return "—";
  }
}

export function EstoquePedidosPageContent() {
  const slug = useParams().slug as string;
  const router = useRouter();
  const basePath = useMemo(() => `/loja/${slug}/clinica-beleza/estoque`, [slug]);

  const [lista, setLista] = useState<PedidoCompraItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busca, setBusca] = useState("");
  const [showPedido, setShowPedido] = useState(false);
  const [pedidoId, setPedidoId] = useState<number | null>(null);
  const [excluindoId, setExcluindoId] = useState<number | null>(null);

  const carregar = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setLista(await ClinicaBelezaAPI.estoque.pedidos.list());
    } catch (err) {
      setError(extractEstoqueApiError(err, "Erro ao carregar pedidos."));
      setLista([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  const filtrados = useMemo(() => {
    const q = busca.trim().toLowerCase();
    if (!q) return lista;
    return lista.filter((p) => {
      const forn = (p.fornecedor.nome_fantasia || p.fornecedor.razao_social || "").toLowerCase();
      return (
        String(p.numero).includes(q) ||
        forn.includes(q) ||
        (p.status_display || "").toLowerCase().includes(q)
      );
    });
  }, [lista, busca]);

  const indicadores = useMemo(() => {
    const rascunho = lista.filter((p) => /rascunho/i.test(p.status) || /rascunho/i.test(p.status_display)).length;
    const enviados = lista.filter((p) => /envi/i.test(p.status) || /envi/i.test(p.status_display)).length;
    return { total: lista.length, rascunho, enviados };
  }, [lista]);

  const excluir = async (p: PedidoCompraItem) => {
    if (!confirm(`Excluir o pedido nº ${numeroPedidoLabel(p.numero)}? Esta ação não pode ser desfeita.`)) {
      return;
    }
    setExcluindoId(p.id);
    try {
      await ClinicaBelezaAPI.estoque.pedidos.delete(p.id);
      setLista((atual) => atual.filter((item) => item.id !== p.id));
    } catch (err) {
      setError(extractEstoqueApiError(err, "Erro ao excluir pedido."));
    } finally {
      setExcluindoId(null);
    }
  };

  const columns: EntityListColumn<PedidoCompraItem>[] = [
    {
      key: "numero",
      header: "Número",
      render: (p) => (
        <span className="font-medium text-gray-900 dark:text-gray-100">
          nº {numeroPedidoLabel(p.numero)}
        </span>
      ),
    },
    {
      key: "fornecedor",
      header: "Fornecedor",
      render: (p) => (
        <span className="truncate max-w-[14rem] block" title={p.fornecedor.nome_fantasia || p.fornecedor.razao_social}>
          {p.fornecedor.nome_fantasia || p.fornecedor.razao_social}
        </span>
      ),
    },
    {
      key: "data",
      header: "Data",
      className: "hidden sm:table-cell",
      render: (p) => formatData(p.created_at),
    },
    {
      key: "valor",
      header: "Valor",
      className: "text-right",
      render: (p) => formatCurrency(p.valor_total),
    },
    {
      key: "status",
      header: "Situação",
      render: (p) => (
        <span className="inline-flex px-2 py-0.5 rounded-full text-xs font-medium bg-gray-100 dark:bg-neutral-700 text-gray-700 dark:text-gray-200">
          {p.status_display || p.status}
        </span>
      ),
    },
  ];

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title="Pedidos de compra"
        subtitle="Listagem e acompanhamento de pedidos"
        icon={ClipboardList}
        onBack={() => router.push(basePath)}
        newLabel="Novo pedido"
        onNew={() => {
          setPedidoId(null);
          setShowPedido(true);
        }}
      />
      <ClinicaBelezaPageContent>
        <div className="flex flex-wrap gap-2 mb-3">
          <div className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 px-3 py-2 text-sm">
            Total <strong className="ml-1">{indicadores.total}</strong>
          </div>
          <div className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 px-3 py-2 text-sm">
            Rascunhos <strong className="ml-1">{indicadores.rascunho}</strong>
          </div>
          <div className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 px-3 py-2 text-sm">
            Enviados <strong className="ml-1">{indicadores.enviados}</strong>
          </div>
        </div>

        <div className="mb-4">
          <input
            type="search"
            value={busca}
            onChange={(e) => setBusca(e.target.value)}
            placeholder="Pesquisar por número, fornecedor ou situação…"
            className="w-full max-w-xl px-3 py-2 border border-gray-300 dark:border-neutral-600 rounded-lg bg-white dark:bg-neutral-800 text-sm"
          />
        </div>

        {error ? (
          <div className="mb-3 text-sm text-red-600 dark:text-red-400">{error}</div>
        ) : null}

        {loading ? (
          <div className="flex justify-center py-12">
            <Loader2 className="animate-spin text-gray-400" />
          </div>
        ) : (
          <div className="bg-white dark:bg-neutral-800 rounded-xl border border-gray-200 dark:border-neutral-700 overflow-hidden">
            <EntityListTable
              columns={columns}
              rows={filtrados}
              rowKey={(p) => p.id}
              onRowClick={(p) => {
                setPedidoId(p.id);
                setShowPedido(true);
              }}
              emptyMessage={
                <div className="py-10 text-center text-sm text-gray-500">
                  {busca.trim() ? "Nenhum pedido encontrado para a pesquisa." : "Nenhum pedido cadastrado."}
                </div>
              }
              trailingCell={(p) => (
                <button
                  type="button"
                  title="Excluir pedido"
                  disabled={excluindoId === p.id}
                  onClick={(e) => {
                    e.stopPropagation();
                    void excluir(p);
                  }}
                  className="p-2 rounded-lg text-gray-400 hover:text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40 disabled:opacity-50"
                >
                  {excluindoId === p.id ? (
                    <Loader2 size={16} className="animate-spin" />
                  ) : (
                    <Trash2 size={16} />
                  )}
                </button>
              )}
            />
          </div>
        )}
      </ClinicaBelezaPageContent>

      <EstoquePedidoModal
        open={showPedido}
        pedidoId={pedidoId}
        onClose={() => {
          setShowPedido(false);
          setPedidoId(null);
          void carregar();
        }}
        onDeleted={() => {
          setShowPedido(false);
          setPedidoId(null);
          void carregar();
        }}
      />
    </>
  );
}
