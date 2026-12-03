"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import apiClient from "@/lib/api-client";
import { useClinicaBelezaPaginatedList } from "@/hooks/clinica-beleza";
import { useClinicaPodeVerConsulta } from "@/hooks/clinica-beleza/useClinicaPodeVerConsulta";
import {
  clinicaBelezaQueryKeys,
  fetchClinicaSchedulingProfessionals,
} from "@/lib/clinica-beleza-cadastros-api";
import { formatApiErrorBody } from "@/lib/api-errors";
import { useToast } from "@/components/ui/Toast";
import { buildProntuarioPacientePath } from "@/components/clinica-beleza/prontuario/prontuario-paths";
import { OrcamentoViewerModal } from "@/components/clinica-beleza/consultas/tab-panels/orcamento-tab/OrcamentoViewerModal";
import type { Orcamento } from "@/components/clinica-beleza/consultas/tab-panels/orcamento-tab/types";
import { NovoOrcamentoModal, type OrcamentoEdicao } from "./NovoOrcamentoModal";
import { OrcamentosListView } from "./OrcamentosListView";
import {
  buildOrcamentosListQueryParams,
  buildOrcamentosResumoParams,
  intervaloPeriodoOrcamentos,
  type OrcamentoListAction,
  type OrcamentoLista,
  type OrcamentosIndicador,
  type OrcamentosPeriodo,
  type OrcamentosResumo,
  type OrcamentosVista,
} from "./orcamentos-page-utils";

const DEBOUNCE_MS = 300;

function OrcamentosPageWorkspace({ slug }: { slug: string }) {
  const router = useRouter();
  const toast = useToast();
  const queryClient = useQueryClient();
  const { podeVerConsulta, loaded } = useClinicaPodeVerConsulta();
  const acessoClinico = loaded && podeVerConsulta;

  const [filtroProfissionalId, setFiltroProfissionalId] = useState<number | null>(null);
  const [indicadorAtivo, setIndicadorAtivo] = useState<OrcamentosIndicador>(null);
  const vista: OrcamentosVista = indicadorAtivo;
  const [periodo, setPeriodo] = useState<OrcamentosPeriodo>("mes_atual");
  const [periodoInicio, setPeriodoInicio] = useState("");
  const [periodoFim, setPeriodoFim] = useState("");
  const [busca, setBusca] = useState("");
  const [buscaDebounced, setBuscaDebounced] = useState("");
  const [filtrosAbertos, setFiltrosAbertos] = useState(false);
  const [pageSize, setPageSize] = useState(20);

  const [showModal, setShowModal] = useState(false);
  const [edicao, setEdicao] = useState<OrcamentoEdicao | null>(null);
  const [visualizando, setVisualizando] = useState<Orcamento | null>(null);
  const [abrindoPdf, setAbrindoPdf] = useState<number | null>(null);
  const [decidindoStatus, setDecidindoStatus] = useState<number | null>(null);
  const [enviandoCanal, setEnviandoCanal] = useState<"email" | "whatsapp" | null>(null);

  useEffect(() => {
    if (loaded && !podeVerConsulta) {
      router.replace(`/loja/${slug}/agenda`);
    }
  }, [loaded, podeVerConsulta, router, slug]);

  useEffect(() => {
    const t = window.setTimeout(() => setBuscaDebounced(busca.trim()), DEBOUNCE_MS);
    return () => window.clearTimeout(t);
  }, [busca]);

  useEffect(() => {
    if (!visualizando) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setVisualizando(null);
    };
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [visualizando]);

  const intervalo = useMemo(
    () => intervaloPeriodoOrcamentos(periodo, { inicio: periodoInicio, fim: periodoFim }),
    [periodo, periodoInicio, periodoFim],
  );

  const queryParams = useMemo(
    () =>
      buildOrcamentosListQueryParams({
        professionalId: filtroProfissionalId,
        vista,
        dataInicio: intervalo.data_inicio || null,
        dataFim: intervalo.data_fim || null,
        search: buscaDebounced || null,
      }),
    [filtroProfissionalId, vista, intervalo, buscaDebounced],
  );

  const resumoParams = useMemo(
    () =>
      buildOrcamentosResumoParams({
        professionalId: filtroProfissionalId,
        dataInicio: intervalo.data_inicio || null,
        dataFim: intervalo.data_fim || null,
        search: buscaDebounced || null,
      }),
    [filtroProfissionalId, intervalo, buscaDebounced],
  );

  const resumoQuery = useQuery({
    queryKey: ["orcamentos-resumo", resumoParams],
    queryFn: async () => {
      const { data } = await apiClient.get<OrcamentosResumo>("/clinica-beleza/orcamentos/resumo/", {
        params: resumoParams,
      });
      return data;
    },
    enabled: acessoClinico,
  });

  const professionalsQuery = useQuery({
    queryKey: clinicaBelezaQueryKeys.schedulingProfessionals(),
    queryFn: fetchClinicaSchedulingProfessionals,
    enabled: acessoClinico,
  });

  const {
    list: orcamentos,
    loading,
    load: loadOrcamentos,
    page,
    setPage,
    totalPages,
    totalCount,
    error,
  } = useClinicaBelezaPaginatedList<OrcamentoLista>({
    path: "/orcamentos/",
    queryParams,
    pageSize,
    enabled: acessoClinico,
  });

  const filtrosAvancadosCount = periodo === "periodo" && (periodoInicio || periodoFim) ? 1 : 0;
  // Padrão da tela: sem situação, mês atual, sem busca/profissional.
  const temFiltrosAtivos =
    Boolean(buscaDebounced) ||
    filtroProfissionalId != null ||
    periodo !== "mes_atual" ||
    indicadorAtivo != null ||
    filtrosAvancadosCount > 0;

  const limparFiltros = useCallback(() => {
    setBusca("");
    setBuscaDebounced("");
    setFiltroProfissionalId(null);
    setPeriodo("mes_atual");
    setPeriodoInicio("");
    setPeriodoFim("");
    setIndicadorAtivo(null);
    setFiltrosAbertos(false);
    setPage(1);
  }, [setPage]);

  const aplicarIndicador = useCallback(
    (tipo: Exclude<OrcamentosIndicador, null>) => {
      setIndicadorAtivo((atual) => (atual === tipo ? null : tipo));
      setPage(1);
    },
    [setPage],
  );

  const recarregar = useCallback(async () => {
    await loadOrcamentos();
    await queryClient.invalidateQueries({ queryKey: ["orcamentos-resumo"] });
  }, [loadOrcamentos, queryClient]);

  /** A listagem não traz itens; busca o orçamento completo na lista do cliente. */
  const carregarDetalhe = useCallback(async (o: OrcamentoLista): Promise<Orcamento | null> => {
    try {
      const { data } = await apiClient.get<Orcamento[]>("/clinica-beleza/orcamentos/", {
        params: { patient_id: o.patient_id },
      });
      const found = (Array.isArray(data) ? data : []).find((x) => x.id === o.id);
      if (!found) return null;
      return {
        ...found,
        professional_id: found.professional_id ?? o.professional_id,
        data_validade: found.data_validade || o.data_validade,
        vencido: found.vencido ?? o.vencido,
        decisao_em: found.decisao_em ?? o.decisao_em,
        decisao_por: found.decisao_por ?? o.decisao_por,
        decisao_origem: found.decisao_origem ?? o.decisao_origem,
      };
    } catch {
      return null;
    }
  }, []);

  const visualizar = useCallback(
    async (o: OrcamentoLista) => {
      const detalhe = await carregarDetalhe(o);
      if (!detalhe) {
        toast.error("Não foi possível carregar o orçamento.");
        return;
      }
      setVisualizando(detalhe);
    },
    [carregarDetalhe, toast],
  );

  const abrirPdf = useCallback(
    async (id: number) => {
      setAbrindoPdf(id);
      try {
        const res = await apiClient.get(`/clinica-beleza/orcamentos/${id}/pdf/`, { responseType: "blob" });
        const blob = res.data instanceof Blob ? res.data : new Blob([res.data], { type: "application/pdf" });
        const url = window.URL.createObjectURL(blob);
        window.open(url, "_blank");
        setTimeout(() => window.URL.revokeObjectURL(url), 10000);
      } catch {
        toast.error("Erro ao gerar PDF.");
      } finally {
        setAbrindoPdf(null);
      }
    },
    [toast],
  );

  const enviar = useCallback(
    async (id: number, canal: "email" | "whatsapp") => {
      setEnviandoCanal(canal);
      try {
        const { data } = await apiClient.post(`/clinica-beleza/orcamentos/${id}/enviar/`, { canais: [canal] });
        const result = data?.[canal];
        if (result?.sucesso) {
          toast.success(`Orçamento enviado por ${canal === "email" ? "e-mail" : "WhatsApp"}!`);
          setVisualizando((atual) =>
            atual && atual.id === id
              ? {
                  ...atual,
                  status: atual.status === "RASCUNHO" ? "ENVIADO" : atual.status,
                  enviado_email: canal === "email" ? true : atual.enviado_email,
                  enviado_whatsapp: canal === "whatsapp" ? true : atual.enviado_whatsapp,
                }
              : atual,
          );
          await recarregar();
        } else {
          toast.error(result?.erro || `Falha ao enviar por ${canal === "email" ? "e-mail" : "WhatsApp"}.`);
        }
      } catch (e: unknown) {
        toast.error(formatApiErrorBody(e) || `Erro ao enviar por ${canal === "email" ? "e-mail" : "WhatsApp"}.`);
      } finally {
        setEnviandoCanal(null);
      }
    },
    [recarregar, toast],
  );

  const decidirStatus = useCallback(
    async (id: number, status: "ACEITO" | "RECUSADO") => {
      setDecidindoStatus(id);
      try {
        const { data } = await apiClient.patch(`/clinica-beleza/orcamentos/${id}/`, { status });
        toast.success(status === "ACEITO" ? "Orçamento aceito." : "Orçamento recusado.");
        setVisualizando((atual) =>
          atual && atual.id === id
            ? {
                ...atual,
                status,
                decisao_em: data?.decisao_em ?? atual.decisao_em,
                decisao_por: data?.decisao_por ?? atual.decisao_por,
                decisao_origem: data?.decisao_origem ?? atual.decisao_origem,
              }
            : atual,
        );
        await recarregar();
      } catch (e: unknown) {
        toast.error(formatApiErrorBody(e) || "Não foi possível atualizar o status.");
      } finally {
        setDecidindoStatus(null);
      }
    },
    [recarregar, toast],
  );

  const excluir = useCallback(
    async (o: OrcamentoLista) => {
      if (!confirm("Excluir este orçamento?")) return;
      try {
        await apiClient.delete(`/clinica-beleza/orcamentos/${o.id}/`);
        toast.success("Orçamento excluído.");
        setVisualizando((atual) => (atual && atual.id === o.id ? null : atual));
        await recarregar();
      } catch (e: unknown) {
        toast.error(formatApiErrorBody(e) || "Erro ao excluir.");
      } finally {
        }
    },
    [recarregar, toast],
  );

  const editar = useCallback(
    async (o: OrcamentoLista) => {
      if (o.status === "ACEITO") {
        toast.warning("Orçamento aceito não pode ser editado.");
        return;
      }
      const detalhe = await carregarDetalhe(o);
      if (!detalhe) {
        toast.error("Não foi possível carregar o orçamento.");
        return;
      }
      if (detalhe.itens.some((it) => !it.procedure_id)) {
        toast.warning("Itens sem procedimento cadastrado não serão copiados para a edição.");
      }
      setVisualizando(null);
      setEdicao({ orcamento: detalhe, dataValidade: o.data_validade });
      setShowModal(true);
    },
    [carregarDetalhe, toast],
  );

  const handleMenuAction = useCallback(
    (action: OrcamentoListAction, o: OrcamentoLista) => {
      switch (action) {
        case "visualizar":
          void visualizar(o);
          break;
        case "pdf":
          void abrirPdf(o.id);
          break;
        case "email":
          void enviar(o.id, "email");
          break;
        case "whatsapp":
          void enviar(o.id, "whatsapp");
          break;
        case "aceitar":
          void decidirStatus(o.id, "ACEITO");
          break;
        case "recusar":
          void decidirStatus(o.id, "RECUSADO");
          break;
        case "editar":
          void editar(o);
          break;
        case "excluir":
          void excluir(o);
          break;
        case "prontuario":
          router.push(buildProntuarioPacientePath(slug, o.patient_id));
          break;
      }
    },
    [abrirPdf, decidirStatus, editar, enviar, excluir, router, slug, visualizar],
  );

  const fecharModal = useCallback(() => {
    setShowModal(false);
    setEdicao(null);
  }, []);

  if (!loaded || !podeVerConsulta) {
    return <div className="text-center py-16 text-gray-500">Redirecionando...</div>;
  }

  return (
    <>
      <OrcamentosListView
        orcamentos={orcamentos}
        loading={loading}
        page={page}
        totalPages={totalPages}
        totalCount={totalCount ?? 0}
        pageSize={pageSize}
        onPageSizeChange={(n) => {
          setPageSize(n);
        }}
        onPageChange={setPage}
        busca={busca}
        onBusca={setBusca}
        profissionais={professionalsQuery.data ?? []}
        filtroProfissionalId={filtroProfissionalId}
        onFiltroProfissional={setFiltroProfissionalId}
        periodo={periodo}
        onPeriodo={setPeriodo}
        periodoInicio={periodoInicio}
        periodoFim={periodoFim}
        onPeriodoInicio={setPeriodoInicio}
        onPeriodoFim={setPeriodoFim}
        filtrosAbertos={filtrosAbertos}
        onToggleFiltros={() => setFiltrosAbertos((v) => !v)}
        filtrosAvancadosCount={filtrosAvancadosCount}
        temFiltrosAtivos={temFiltrosAtivos}
        onLimparFiltros={limparFiltros}
        resumo={resumoQuery.data}
        indicadorAtivo={indicadorAtivo}
        onIndicador={aplicarIndicador}
        vista={vista}
        erro={error}
        acessoClinico={acessoClinico}
        onNovoOrcamento={() => {
          setEdicao(null);
          setShowModal(true);
        }}
        onVisualizar={(o) => void visualizar(o)}
        onMenuAction={handleMenuAction}
      />

      <NovoOrcamentoModal
        open={showModal}
        profissionais={professionalsQuery.data ?? []}
        edicao={edicao}
        onClose={fecharModal}
        onSaved={() => void recarregar()}
      />

      {visualizando && (
        <OrcamentoViewerModal
          visualizando={visualizando}
          abrindoPdf={abrindoPdf}
          decidindoStatus={decidindoStatus}
          enviandoCanal={enviandoCanal}
          onClose={() => setVisualizando(null)}
          onPdf={(id) => void abrirPdf(id)}
          onEmail={(id) => void enviar(id, "email")}
          onWhatsApp={(id) => void enviar(id, "whatsapp")}
          onAceitar={(id) => void decidirStatus(id, "ACEITO")}
          onRecusar={(id) => void decidirStatus(id, "RECUSADO")}
        />
      )}
    </>
  );
}

export function OrcamentosPageContent() {
  const params = useParams();
  const slug = params.slug as string;
  return <OrcamentosPageWorkspace slug={slug} />;
}
