"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  CheckCircle2,
  ClipboardList,
  Filter,
  Loader2,
  PenLine,
  Search,
  Send,
  X,
} from "lucide-react";
import { ClinicaBelezaPageContent } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { EntityListTable, type EntityListColumn } from "@/components/clinica-beleza/EntityListTable";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api/client";
import type { PedidoCompraItem } from "@/lib/clinica-beleza-api/client-ops";
import { formatCurrency } from "@/lib/financeiro-helpers";
import { extractEstoqueApiError } from "./estoque-types";
import { abrirPdfPedido, nomeArquivoPedidoPdf, numeroPedidoLabel } from "./pedido-compra-utils";
import { EstoquePedidoModal } from "./EstoquePedidoModal";
import {
  EstoquePedidoAcoesMenu,
  podeExcluirPedido,
  type PedidoListAction,
} from "./EstoquePedidoAcoesMenu";
import { EstoqueIndicadorChip } from "./EstoqueIndicadorChip";

function formatData(iso: string | null) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleDateString("pt-BR");
  } catch {
    return "—";
  }
}

type IndicadorPedido = "todos" | "rascunho" | "assinado" | "enviado";

function statusKey(p: PedidoCompraItem): string {
  return (p.status || "").toLowerCase();
}

function StatusBadge({ pedido }: { pedido: PedidoCompraItem }) {
  const s = statusKey(pedido);
  const styles: Record<string, string> = {
    rascunho:
      "bg-amber-100 dark:bg-amber-900/30 text-amber-800 dark:text-amber-200",
    assinado:
      "bg-violet-100 dark:bg-violet-900/30 text-violet-800 dark:text-violet-200",
    enviado:
      "bg-sky-100 dark:bg-sky-900/30 text-sky-800 dark:text-sky-200",
    cancelado:
      "bg-gray-100 dark:bg-neutral-700 text-gray-600 dark:text-gray-300",
  };
  return (
    <span
      className={`inline-flex px-2 py-0.5 rounded-full text-xs font-medium whitespace-nowrap ${
        styles[s] || "bg-gray-100 dark:bg-neutral-700 text-gray-700 dark:text-gray-200"
      }`}
    >
      {pedido.status_display || pedido.status}
    </span>
  );
}

export function EstoquePedidosPageContent() {
  const slug = useParams().slug as string;
  const router = useRouter();
  const basePath = useMemo(() => `/loja/${slug}/clinica-beleza/estoque`, [slug]);

  const [lista, setLista] = useState<PedidoCompraItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busca, setBusca] = useState("");
  const [indicador, setIndicador] = useState<IndicadorPedido>("todos");
  const [filtrosAbertos, setFiltrosAbertos] = useState(false);
  const [filtroStatus, setFiltroStatus] = useState("");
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

  const indicadores = useMemo(() => {
    const rascunho = lista.filter((p) => statusKey(p) === "rascunho").length;
    const assinados = lista.filter((p) => statusKey(p) === "assinado").length;
    const enviados = lista.filter((p) => statusKey(p) === "enviado").length;
    return { total: lista.length, rascunho, assinados, enviados };
  }, [lista]);

  const temFiltrosAtivos = Boolean(busca.trim() || indicador !== "todos" || filtroStatus);

  const filtrados = useMemo(() => {
    const q = busca.trim().toLowerCase();
    return lista.filter((p) => {
      const s = statusKey(p);
      if (indicador !== "todos" && s !== indicador) return false;
      if (filtroStatus && s !== filtroStatus) return false;
      if (!q) return true;
      const forn = (p.fornecedor.nome_fantasia || p.fornecedor.razao_social || "").toLowerCase();
      return (
        String(p.numero).includes(q) ||
        forn.includes(q) ||
        (p.status_display || "").toLowerCase().includes(q)
      );
    });
  }, [lista, busca, indicador, filtroStatus]);

  const limparFiltros = () => {
    setBusca("");
    setIndicador("todos");
    setFiltroStatus("");
  };

  const excluir = async (p: PedidoCompraItem) => {
    if (!podeExcluirPedido(p)) {
      setError("Pedidos assinados ou enviados não podem ser excluídos.");
      return;
    }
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

  const handleAction = async (action: PedidoListAction, p: PedidoCompraItem) => {
    if (action === "abrir" || action === "editar") {
      setPedidoId(p.id);
      setShowPedido(true);
      return;
    }
    if (action === "pdf") {
      try {
        const nome = nomeArquivoPedidoPdf({ numero: p.numero, fornecedor: p.fornecedor });
        await abrirPdfPedido(p.id, nome);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Erro ao gerar PDF.");
      }
      return;
    }
    void excluir(p);
  };

  const columns: EntityListColumn<PedidoCompraItem>[] = [
    {
      key: "numero",
      header: "Número",
      width: "12%",
      className: "whitespace-nowrap",
      render: (p) => (
        <span className="font-medium text-gray-900 dark:text-gray-100">
          nº {numeroPedidoLabel(p.numero)}
        </span>
      ),
    },
    {
      key: "fornecedor",
      header: "Fornecedor",
      width: "36%",
      className: "min-w-0",
      render: (p) => {
        const nome = p.fornecedor.nome_fantasia || p.fornecedor.razao_social;
        return (
          <span className="block truncate" title={nome}>
            {nome}
          </span>
        );
      },
    },
    {
      key: "data",
      header: "Data",
      width: "12%",
      className: "whitespace-nowrap",
      render: (p) => formatData(p.created_at),
    },
    {
      key: "valor",
      header: "Valor",
      width: "14%",
      className: "text-right whitespace-nowrap",
      render: (p) => formatCurrency(p.valor_total),
    },
    {
      key: "status",
      header: "Situação",
      width: "16%",
      className: "whitespace-nowrap",
      render: (p) => <StatusBadge pedido={p} />,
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
          <EstoqueIndicadorChip
            label="Total"
            value={indicadores.total}
            icon={<ClipboardList size={15} />}
            ativo={indicador === "todos"}
            onClick={() => setIndicador("todos")}
          />
          <EstoqueIndicadorChip
            label="Rascunhos"
            value={indicadores.rascunho}
            icon={<PenLine size={15} />}
            toneClassName="text-amber-700 bg-amber-50 dark:text-amber-300 dark:bg-amber-950/40"
            ativo={indicador === "rascunho"}
            onClick={() => setIndicador("rascunho")}
          />
          <EstoqueIndicadorChip
            label="Assinados"
            value={indicadores.assinados}
            icon={<CheckCircle2 size={15} />}
            toneClassName="text-violet-700 bg-violet-50 dark:text-violet-300 dark:bg-violet-950/40"
            ativo={indicador === "assinado"}
            onClick={() => setIndicador("assinado")}
          />
          <EstoqueIndicadorChip
            label="Enviados"
            value={indicadores.enviados}
            icon={<Send size={15} />}
            toneClassName="text-sky-700 bg-sky-50 dark:text-sky-300 dark:bg-sky-950/40"
            ativo={indicador === "enviado"}
            onClick={() => setIndicador("enviado")}
          />
        </div>

        <div className="space-y-2 mb-4">
          <div className="flex items-center gap-2 w-full">
            <div className="relative flex-1 min-w-0">
              <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
              <input
                type="search"
                value={busca}
                onChange={(e) => setBusca(e.target.value)}
                placeholder="Pesquisar por número, fornecedor ou situação…"
                className="w-full pl-9 pr-3 py-2 border border-gray-300 dark:border-neutral-600 rounded-lg bg-white dark:bg-neutral-800 text-sm"
              />
            </div>
            <button
              type="button"
              onClick={() => setFiltrosAbertos((v) => !v)}
              className="inline-flex items-center gap-1.5 px-3 py-2 text-sm rounded-lg border border-gray-300 dark:border-neutral-600 bg-white dark:bg-neutral-800 shrink-0"
              aria-expanded={filtrosAbertos}
            >
              <Filter size={16} />
              Filtros
            </button>
            {temFiltrosAtivos ? (
              <button
                type="button"
                onClick={limparFiltros}
                className="inline-flex items-center gap-1.5 px-3 py-2 text-sm rounded-lg border border-gray-300 dark:border-neutral-600 shrink-0"
              >
                <X size={14} />
                Limpar filtros
              </button>
            ) : null}
          </div>
          {filtrosAbertos ? (
            <div className="flex flex-wrap items-center gap-2 justify-end">
              <label htmlFor="pedido-filtro-status" className="text-xs font-medium text-gray-600 dark:text-gray-400">
                Situação
              </label>
              <select
                id="pedido-filtro-status"
                value={filtroStatus}
                onChange={(e) => setFiltroStatus(e.target.value)}
                className="min-w-[12rem] px-2.5 py-1.5 border border-gray-300 dark:border-neutral-600 rounded-lg bg-white dark:bg-neutral-800 text-sm"
              >
                <option value="">Todas</option>
                <option value="rascunho">Rascunho</option>
                <option value="assinado">Assinado</option>
                <option value="enviado">Enviado</option>
                <option value="cancelado">Cancelado</option>
              </select>
            </div>
          ) : null}
        </div>

        {error ? (
          <div className="mb-3 text-sm text-red-600 dark:text-red-400">{error}</div>
        ) : null}

        {loading ? (
          <div className="flex justify-center py-12">
            <Loader2 className="animate-spin text-gray-400" />
          </div>
        ) : (
          <div className="bg-white dark:bg-neutral-800 rounded-xl border border-gray-200 dark:border-neutral-700 overflow-hidden w-full min-w-0">
            <EntityListTable
              dense
              layoutFixed
              allowOverflowX={false}
              trailingWidth="2.5rem"
              columns={columns}
              rows={filtrados}
              rowKey={(p) => p.id}
              onRowClick={(p) => {
                setPedidoId(p.id);
                setShowPedido(true);
              }}
              emptyMessage={
                <div className="py-10 text-center text-sm text-gray-500">
                  {temFiltrosAtivos
                    ? "Nenhum pedido encontrado para a pesquisa ou filtro."
                    : "Nenhum pedido cadastrado."}
                </div>
              }
              trailingCell={(p) => (
                <EstoquePedidoAcoesMenu
                  pedido={p}
                  disabled={excluindoId === p.id}
                  onAction={handleAction}
                />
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
