import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  ClinicaBelezaAPI,
  type DocumentTemplateItem,
  type DocumentTemplateResumo,
} from "@/lib/clinica-beleza-api";
import { useToast } from "@/components/ui/Toast";
import {
  buildTemplateNovoPath,
  type TemplateListAction,
  type TemplateSituacaoFiltro,
  type TemplateSituacaoIndicador,
  type TemplateTipoIndicador,
} from "./templates-page-utils";

const PAGE_SIZE = 20;

export function useTemplatesPage() {
  const params = useParams();
  const router = useRouter();
  const toast = useToast();
  const slug = params.slug as string;

  const [busca, setBusca] = useState("");
  const [buscaDebounced, setBuscaDebounced] = useState("");
  const [filtroTipo, setFiltroTipo] = useState("");
  const [situacao, setSituacao] = useState<TemplateSituacaoFiltro>("todos");
  const [filtrosAbertos, setFiltrosAbertos] = useState(false);
  const [templates, setTemplates] = useState<DocumentTemplateItem[]>([]);
  const [resumo, setResumo] = useState<DocumentTemplateResumo | null>(null);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [totalCount, setTotalCount] = useState(0);
  const [deleteTarget, setDeleteTarget] = useState<DocumentTemplateItem | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [previewTarget, setPreviewTarget] = useState<DocumentTemplateItem | null>(null);
  const [previewTexto, setPreviewTexto] = useState("");
  const [previewResiduais, setPreviewResiduais] = useState<string[]>([]);
  const [previewLoading, setPreviewLoading] = useState(false);

  useEffect(() => {
    const t = window.setTimeout(() => setBuscaDebounced(busca.trim()), 300);
    return () => window.clearTimeout(t);
  }, [busca]);

  const situacaoIndicador: TemplateSituacaoIndicador | null =
    situacao === "ativos" || situacao === "inativos" ? situacao : null;
  const tipoIndicador: TemplateTipoIndicador | null = filtroTipo
    ? (filtroTipo as TemplateTipoIndicador)
    : null;

  const queryParams = useMemo(
    () => ({
      tipo: filtroTipo || undefined,
      q: buscaDebounced || undefined,
      situacao,
      resumo: 1,
      page,
      page_size: PAGE_SIZE,
    }),
    [buscaDebounced, filtroTipo, situacao, page],
  );

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await ClinicaBelezaAPI.templates.list(queryParams);
      setTemplates(data.results ?? []);
      setTotalCount(data.count ?? 0);
      setTotalPages(data.total_pages ?? Math.max(1, Math.ceil((data.count ?? 0) / PAGE_SIZE)));
      if (data.resumo) setResumo(data.resumo);
    } catch {
      toast.error("Erro ao carregar modelos.");
      setTemplates([]);
    } finally {
      setLoading(false);
    }
  }, [queryParams, toast]);

  useEffect(() => {
    void load();
  }, [load]);

  const limparFiltros = useCallback(() => {
    setBusca("");
    setBuscaDebounced("");
    setFiltroTipo("");
    setSituacao("todos");
    setFiltrosAbertos(false);
    setPage(1);
  }, []);

  const onToggleSituacao = useCallback((ind: TemplateSituacaoIndicador) => {
    setSituacao((prev) => (prev === ind ? "todos" : ind));
    setPage(1);
  }, []);

  const onToggleTipo = useCallback((tipo: TemplateTipoIndicador) => {
    setFiltroTipo((prev) => (prev === tipo ? "" : tipo));
    setPage(1);
  }, []);

  const openNew = useCallback(() => {
    router.push(buildTemplateNovoPath(slug));
  }, [router, slug]);

  const openEdit = useCallback(
    (t: DocumentTemplateItem) => {
      router.push(buildTemplateNovoPath(slug, t.id));
    },
    [router, slug],
  );

  const abrirPreview = useCallback(
    async (t: DocumentTemplateItem) => {
      setPreviewTarget(t);
      setPreviewTexto("");
      setPreviewResiduais([]);
      setPreviewLoading(true);
      try {
        const data = await ClinicaBelezaAPI.templates.preview({ template_id: t.id });
        setPreviewTexto(data.conteudo || t.conteudo);
        setPreviewResiduais(data.residuais ?? []);
      } catch {
        setPreviewTexto(t.conteudo);
        setPreviewResiduais([]);
        toast.error("Não foi possível gerar a prévia com dados de exemplo.");
      } finally {
        setPreviewLoading(false);
      }
    },
    [toast],
  );

  const confirmDelete = useCallback(async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      if (deleteTarget.em_uso) {
        await ClinicaBelezaAPI.templates.update(deleteTarget.id, { is_active: false });
        toast.success("Modelo inativado. O histórico dos documentos emitidos foi preservado.");
      } else {
        await ClinicaBelezaAPI.templates.delete(deleteTarget.id, { permanente: true });
        toast.success("Modelo excluído.");
      }
      setDeleteTarget(null);
      await load();
    } catch (e: unknown) {
      const msg =
        e && typeof e === "object" && "error" in e && typeof (e as { error: unknown }).error === "string"
          ? (e as { error: string }).error
          : "Erro ao excluir/inativar modelo.";
      toast.error(msg);
    } finally {
      setDeleting(false);
    }
  }, [deleteTarget, load, toast]);

  const onAction = useCallback(
    async (action: TemplateListAction, t: DocumentTemplateItem) => {
      switch (action) {
        case "editar":
          openEdit(t);
          break;
        case "duplicar":
          try {
            await ClinicaBelezaAPI.templates.duplicar(t.id);
            toast.success("Modelo duplicado.");
            await load();
          } catch {
            toast.error("Erro ao duplicar modelo.");
          }
          break;
        case "ativar":
          try {
            await ClinicaBelezaAPI.templates.update(t.id, { is_active: true });
            toast.success("Modelo ativado.");
            await load();
          } catch {
            toast.error("Erro ao ativar modelo.");
          }
          break;
        case "inativar":
          try {
            await ClinicaBelezaAPI.templates.update(t.id, { is_active: false });
            toast.success("Modelo inativado.");
            await load();
          } catch {
            toast.error("Erro ao inativar modelo.");
          }
          break;
        case "excluir":
          setDeleteTarget(t);
          break;
      }
    },
    [load, openEdit, toast],
  );

  return {
    slug,
    busca,
    setBusca: (v: string) => {
      setBusca(v);
      setPage(1);
    },
    filtroTipo,
    setFiltroTipo: (v: string) => {
      setFiltroTipo(v);
      setPage(1);
    },
    situacao,
    setSituacao: (v: TemplateSituacaoFiltro) => {
      setSituacao(v);
      setPage(1);
    },
    situacaoIndicador,
    tipoIndicador,
    onToggleSituacao,
    onToggleTipo,
    filtrosAbertos,
    setFiltrosAbertos,
    limparFiltros,
    templates,
    resumo,
    loading,
    page,
    setPage,
    totalPages,
    pageSize: PAGE_SIZE,
    totalCount,
    deleteTarget,
    setDeleteTarget,
    deleting,
    confirmDelete,
    openNew,
    onAction,
    previewTarget,
    previewTexto,
    previewResiduais,
    previewLoading,
    abrirPreview,
    fecharPreview: () => {
      setPreviewTarget(null);
      setPreviewResiduais([]);
    },
  };
}
