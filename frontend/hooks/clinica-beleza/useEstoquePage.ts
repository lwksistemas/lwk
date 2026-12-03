"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, usePathname, useRouter, useSearchParams } from "next/navigation";
import type {
  EstoqueCategoria,
  EstoqueMovimentacaoHistorico,
  EstoqueProduto,
  EstoqueResumo,
} from "@/components/clinica-beleza/estoque/estoque-types";
import { extractEstoqueApiError } from "@/components/clinica-beleza/estoque/estoque-types";
import type { EstoqueFinalidadeFilter, EstoqueTipoItemFilter } from "@/components/clinica-beleza/estoque/EstoqueFilters";
import type { EstoqueIndicador } from "@/components/clinica-beleza/estoque/EstoqueResumoCards";
import type { EstoqueProdutoAction } from "@/components/clinica-beleza/estoque/EstoqueProdutoAcoesMenu";
import type { EstoqueMovTipo } from "@/components/clinica-beleza/estoque/EstoqueMovimentacaoModal";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api";
import { useToast } from "@/components/ui/Toast";

export interface UseEstoquePageOptions {
  defaultCategoria?: string;
}

export type EstoqueViewMode = "categorias" | "lista";

export function useEstoquePage({ defaultCategoria = "" }: UseEstoquePageOptions = {}) {
  const toast = useToast();
  const params = useParams();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const slug = params.slug as string;

  const [resumo, setResumo] = useState<EstoqueResumo | null>(null);
  const [loadingResumo, setLoadingResumo] = useState(true);
  const [produtos, setProdutos] = useState<EstoqueProduto[]>([]);
  const [loadingProdutos, setLoadingProdutos] = useState(true);
  const [categorias, setCategorias] = useState<EstoqueCategoria[]>([]);
  const [loadingCategorias, setLoadingCategorias] = useState(true);
  const [listError, setListError] = useState<string | null>(null);
  const [searchTerm, setSearchTerm] = useState("");
  const [categoriaFilter, setCategoriaFilter] = useState("");
  const [viewMode, setViewMode] = useState<EstoqueViewMode>("categorias");
  const [indicadorAtivo, setIndicadorAtivo] = useState<EstoqueIndicador>(null);
  const [filtrosAbertos, setFiltrosAbertos] = useState(false);
  const [finalidadeFilter, setFinalidadeFilter] = useState<EstoqueFinalidadeFilter>("");
  const [tipoItemFilter, setTipoItemFilter] = useState<EstoqueTipoItemFilter>("");

  const [showImportXmlModal, setShowImportXmlModal] = useState(false);
  const [showCategoriasModal, setShowCategoriasModal] = useState(false);
  const [showHistoricoModal, setShowHistoricoModal] = useState(false);
  const [historicoProduto, setHistoricoProduto] = useState<EstoqueProduto | null>(null);
  const [historicoData, setHistoricoData] = useState<EstoqueMovimentacaoHistorico[]>([]);
  const [showMovModal, setShowMovModal] = useState(false);
  const [movProduto, setMovProduto] = useState<EstoqueProduto | null>(null);
  const [movTipo, setMovTipo] = useState<EstoqueMovTipo>("entrada");
  const [showLotesModal, setShowLotesModal] = useState(false);
  const [lotesProduto, setLotesProduto] = useState<EstoqueProduto | null>(null);
  const [showComprasModal, setShowComprasModal] = useState(false);
  const [comprasProduto, setComprasProduto] = useState<EstoqueProduto | null>(null);
  const [saving, setSaving] = useState(false);

  const lojaCtx = useMemo(() => ({ slug }), [slug]);
  const loading = loadingResumo || loadingCategorias || (viewMode === "lista" && loadingProdutos);
  const basePath = `/loja/${slug}/clinica-beleza/estoque`;

  useEffect(() => {
    const cat = searchParams.get("categoria") || defaultCategoria;
    setCategoriaFilter(cat);
    if (cat) setViewMode("lista");
    const alerta = searchParams.get("alerta");
    if (alerta === "estoque_baixo" || alerta === "validade_proxima" || alerta === "todos") {
      setIndicadorAtivo(alerta);
      setViewMode("lista");
    }
  }, [searchParams, defaultCategoria]);

  const syncUrl = (opts: { categoria?: string; alerta?: EstoqueIndicador; lista?: boolean }) => {
    const qp = new URLSearchParams(searchParams.toString());
    const cat = opts.categoria !== undefined ? opts.categoria : categoriaFilter;
    const alerta = opts.alerta !== undefined ? opts.alerta : indicadorAtivo;
    if (cat) qp.set("categoria", cat);
    else qp.delete("categoria");
    if (alerta && alerta !== "todos") qp.set("alerta", alerta);
    else if (alerta === "todos") qp.set("alerta", "todos");
    else qp.delete("alerta");
    const qs = qp.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  };

  const setCategoriaFilterAndUrl = (value: string) => {
    setCategoriaFilter(value);
    if (value) setViewMode("lista");
    syncUrl({ categoria: value });
  };

  const selecionarCategoria = (cat: EstoqueCategoria) => {
    setViewMode("lista");
    setCategoriaFilter(cat.slug);
    syncUrl({ categoria: cat.slug });
  };

  const verTodos = () => {
    setViewMode("lista");
    setCategoriaFilter("");
    setIndicadorAtivo("todos");
    syncUrl({ categoria: "", alerta: "todos" });
  };

  const voltarCategorias = () => {
    setViewMode("categorias");
    setCategoriaFilter("");
    setIndicadorAtivo(null);
    setSearchTerm("");
    syncUrl({ categoria: "", alerta: null });
  };

  const aplicarIndicador = (id: EstoqueIndicador) => {
    const next = indicadorAtivo === id ? null : id;
    setIndicadorAtivo(next);
    setViewMode("lista");
    syncUrl({ alerta: next });
  };

  const loadCategorias = useCallback(async () => {
    setLoadingCategorias(true);
    try {
      const data = await ClinicaBelezaAPI.estoque.categorias.list(lojaCtx);
      setCategorias(Array.isArray(data) ? (data as EstoqueCategoria[]) : []);
    } catch {
      setCategorias([]);
    } finally {
      setLoadingCategorias(false);
    }
  }, [lojaCtx]);

  const loadProdutos = useCallback(async () => {
    setLoadingProdutos(true);
    setListError(null);
    try {
      const apiParams: {
        categoria?: string;
        search?: string;
        finalidade?: string;
        tipo_item?: "consumo" | "equipamento";
        estoque_baixo?: "true";
        validade_proxima?: "true";
      } = {};
      if (categoriaFilter) apiParams.categoria = categoriaFilter;
      if (searchTerm.trim()) apiParams.search = searchTerm.trim();
      if (finalidadeFilter && finalidadeFilter !== "todas") {
        apiParams.finalidade = finalidadeFilter;
      }
      if (tipoItemFilter) apiParams.tipo_item = tipoItemFilter;
      if (indicadorAtivo === "estoque_baixo") apiParams.estoque_baixo = "true";
      if (indicadorAtivo === "validade_proxima") apiParams.validade_proxima = "true";
      const items = await ClinicaBelezaAPI.estoque.list(apiParams, lojaCtx);
      setProdutos(Array.isArray(items) ? (items as EstoqueProduto[]) : []);
    } catch (err) {
      setProdutos([]);
      setListError(extractEstoqueApiError(err, "Não foi possível carregar a lista."));
    } finally {
      setLoadingProdutos(false);
    }
  }, [categoriaFilter, searchTerm, indicadorAtivo, finalidadeFilter, tipoItemFilter, lojaCtx]);

  const loadResumo = useCallback(async () => {
    try {
      const data = await ClinicaBelezaAPI.estoque.resumo(lojaCtx);
      setResumo(data as EstoqueResumo);
    } catch {
      setResumo(null);
    }
  }, [lojaCtx]);

  const loadAll = useCallback(async () => {
    setLoadingResumo(true);
    await Promise.all([loadProdutos(), loadResumo(), loadCategorias()]);
    setLoadingResumo(false);
  }, [loadProdutos, loadResumo, loadCategorias]);

  useEffect(() => {
    void loadResumo();
    void loadCategorias();
  }, [loadResumo, loadCategorias]);

  useEffect(() => {
    if (viewMode !== "lista") return;
    const timer = setTimeout(() => {
      void loadProdutos();
    }, searchTerm ? 300 : 0);
    return () => clearTimeout(timer);
  }, [loadProdutos, searchTerm, viewMode]);

  const handleExcluirProduto = async (id: number, nome: string) => {
    if (
      !confirm(
        `Excluir "${nome}" do estoque?\n\nProdutos já usados em consultas finalizadas não podem ser excluídos.`,
      )
    ) {
      return;
    }
    try {
      await ClinicaBelezaAPI.estoque.delete(id);
      toast.success("Produto excluído.");
      await loadAll();
    } catch (err) {
      toast.error(extractEstoqueApiError(err, "Não foi possível excluir o produto."));
    }
  };

  const moverProduto = async (produtoId: number, categoriaId: number) => {
    try {
      await ClinicaBelezaAPI.estoque.mover({ produto_ids: [produtoId], categoria_id: categoriaId });
      toast.success("Produto movido.");
      await loadAll();
    } catch (err) {
      toast.error(extractEstoqueApiError(err, "Não foi possível mover o produto."));
    }
  };

  const alterarAtivo = async (produto: EstoqueProduto, ativo: boolean) => {
    try {
      await ClinicaBelezaAPI.estoque.update(produto.id, { is_active: ativo }, lojaCtx);
      toast.success(ativo ? "Produto ativado." : "Produto inativado.");
      await loadAll();
    } catch (err) {
      toast.error(extractEstoqueApiError(err, "Não foi possível alterar o status."));
    }
  };

  const abrirHistorico = async (produto: EstoqueProduto) => {
    setHistoricoProduto(produto);
    setHistoricoData([]);
    setShowHistoricoModal(true);
    try {
      const data = await ClinicaBelezaAPI.estoque.historicoMovimentacoes(produto.id);
      setHistoricoData(Array.isArray(data) ? (data as EstoqueMovimentacaoHistorico[]) : []);
    } catch {
      setHistoricoData([]);
    }
  };

  const abrirNovoProduto = () => {
    router.push(`${basePath}/novo`);
  };

  const abrirEditarProduto = (produto: EstoqueProduto) => {
    router.push(`${basePath}/${produto.id}/editar`);
  };

  const abrirVisualizarProduto = (produto: EstoqueProduto) => {
    router.push(`${basePath}/${produto.id}/editar?modo=visualizar`);
  };

  const abrirMovimentacao = (produto: EstoqueProduto, tipo: EstoqueMovTipo) => {
    setMovProduto(produto);
    setMovTipo(tipo);
    setShowMovModal(true);
  };

  const fecharMovModal = () => {
    setShowMovModal(false);
    setMovProduto(null);
  };

  const registrarMovimentacao = async (
    quantidade: number,
    motivo: string,
    opts?: { destino_saida?: string },
  ) => {
    if (!movProduto) return;
    setSaving(true);
    try {
      const tipoApi = movTipo === "saida_interno" ? "saida" : movTipo;
      const destino =
        opts?.destino_saida ||
        (movTipo === "saida_interno" ? "interno" : undefined);
      await ClinicaBelezaAPI.estoque.movimentar(movProduto.id, {
        tipo: tipoApi,
        quantidade,
        motivo,
        ...(destino ? { destino_saida: destino } : {}),
      });
      fecharMovModal();
      await loadAll();
    } finally {
      setSaving(false);
    }
  };

  const handleProdutoAction = (action: EstoqueProdutoAction, produto: EstoqueProduto) => {
    switch (action) {
      case "visualizar":
        abrirVisualizarProduto(produto);
        break;
      case "editar":
        abrirEditarProduto(produto);
        break;
      case "entrada":
        abrirMovimentacao(produto, "entrada");
        break;
      case "saida":
        abrirMovimentacao(produto, "saida");
        break;
      case "saida_interno":
        abrirMovimentacao(produto, "saida_interno");
        break;
      case "lotes":
        setLotesProduto(produto);
        setShowLotesModal(true);
        break;
      case "historico":
        void abrirHistorico(produto);
        break;
      case "compras":
        setComprasProduto(produto);
        setShowComprasModal(true);
        break;
      case "alterar_categoria": {
        if (!categorias.length) {
          toast.error("Nenhuma categoria disponível.");
          return;
        }
        const opcoes = categorias
          .filter((c) => c.id !== produto.categoria)
          .map((c) => `${c.id}: ${c.nome}`)
          .join("\n");
        const raw = prompt(`Informe o ID da nova categoria:\n${opcoes}`);
        if (!raw) return;
        const id = Number(raw.trim().split(":")[0]);
        if (!id) {
          toast.error("Categoria inválida.");
          return;
        }
        void moverProduto(produto.id, id);
        break;
      }
      case "ativar":
        void alterarAtivo(produto, true);
        break;
      case "inativar":
        void alterarAtivo(produto, false);
        break;
      case "excluir":
        void handleExcluirProduto(produto.id, produto.nome);
        break;
      default:
        break;
    }
  };

  const limparFiltros = () => {
    setSearchTerm("");
    setCategoriaFilter("");
    setFinalidadeFilter("");
    setTipoItemFilter("");
    setIndicadorAtivo(null);
    setFiltrosAbertos(false);
    syncUrl({ categoria: "", alerta: null });
  };

  const emptyMessage = useMemo(() => {
    if (indicadorAtivo === "estoque_baixo") return "Nenhum produto com estoque baixo.";
    if (indicadorAtivo === "validade_proxima") return "Nenhum produto com validade próxima.";
    if (finalidadeFilter === "nao_definida") {
      return "Nenhum produto com finalidade pendente de revisão.";
    }
    if (finalidadeFilter === "procedimento") {
      return "Nenhum produto marcado para uso em procedimentos.";
    }
    if (finalidadeFilter === "interno") {
      return "Nenhum produto marcado para uso interno.";
    }
    if (finalidadeFilter === "venda") {
      return "Nenhum produto liberado para venda ao cliente.";
    }
    if (searchTerm.trim()) return "Nenhum produto encontrado para esta pesquisa.";
    if (categoriaFilter) return "Nenhum produto nesta categoria.";
    return "Nenhum produto cadastrado.";
  }, [indicadorAtivo, searchTerm, categoriaFilter, finalidadeFilter]);

  const categoriaAtual = categorias.find((c) => c.slug === categoriaFilter) ?? null;

  return {
    slug,
    basePath,
    lojaCtx,
    resumo,
    produtos,
    categorias,
    loading,
    loadingCategorias,
    listError,
    searchTerm,
    setSearchTerm,
    categoriaFilter,
    setCategoriaFilterAndUrl,
    viewMode,
    selecionarCategoria,
    verTodos,
    voltarCategorias,
    categoriaAtual,
    indicadorAtivo,
    aplicarIndicador,
    finalidadeFilter,
    setFinalidadeFilter,
    tipoItemFilter,
    setTipoItemFilter,
    filtrosAbertos,
    setFiltrosAbertos,
    temFiltrosAtivos: Boolean(
      searchTerm.trim() ||
        categoriaFilter ||
        (finalidadeFilter && finalidadeFilter !== "todas") ||
        Boolean(tipoItemFilter) ||
        (indicadorAtivo && indicadorAtivo !== "todos"),
    ),
    limparFiltros,
    emptyMessage,
    showImportXmlModal,
    setShowImportXmlModal,
    showCategoriasModal,
    setShowCategoriasModal,
    showHistoricoModal,
    setShowHistoricoModal,
    historicoProduto,
    historicoData,
    showMovModal,
    movProduto,
    movTipo,
    showLotesModal,
    setShowLotesModal,
    lotesProduto,
    showComprasModal,
    setShowComprasModal,
    comprasProduto,
    saving,
    loadAll,
    loadCategorias,
    handleProdutoAction,
    abrirNovoProduto,
    abrirMovimentacao,
    fecharMovModal,
    registrarMovimentacao,
  };
}
