"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useClinicaBelezaPaginatedList } from "@/hooks/clinica-beleza";
import { useAgendamentoCadastros } from "@/hooks/clinica-beleza/useAgendamentoCadastros";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api";
import {
  clinicaBelezaQueryKeys,
  fetchClinicaSchedulingProfessionals,
} from "@/lib/clinica-beleza-cadastros-api";
import { formatApiErrorBody } from "@/lib/api-errors";
import { useToast } from "@/components/ui/Toast";
import { ModalReceberConsulta } from "@/components/clinica-beleza/consultas/ModalReceberConsulta";
import { ConsultaProfessionalSelectModal } from "@/components/clinica-beleza/consultas/ConsultaProfessionalSelectModal";
import { textoModalProfissional } from "@/components/clinica-beleza/consultas/consulta-acesso";
import { prepararInicioConsulta } from "@/components/clinica-beleza/consultas/iniciar-consulta-fluxo";
import type { Consulta } from "@/components/clinica-beleza/consultas/consultas-types";
import { mensagemCancelarConsulta } from "@/components/clinica-beleza/prontuario/prontuario-consultas-utils";
import {
  buildProntuarioFinanceiroPath,
  buildProntuarioPacientePath,
} from "@/components/clinica-beleza/prontuario/prontuario-paths";
import { telefoneParaWhatsApp } from "@/lib/agendamento-online-format";
import { ConsultaDetailView, ConsultasListView } from "./ConsultasListView";
import { ConsultasPageModals } from "./ConsultasPageModals";
import type { ConsultaListAction } from "./ConsultaAcoesMenu";
import {
  useConsultasAgendaModals,
  useConsultasDeepLink,
  useConsultasNovaConsulta,
} from "./useConsultasPage";
import { useConsultasColunas } from "@/hooks/clinica-beleza/useConsultasColunas";
import { useClinicaPodeVerConsulta } from "@/hooks/clinica-beleza/useClinicaPodeVerConsulta";
import {
  buildConsultaDetailHref,
  buildConsultasListQueryParams,
  intervaloPeriodoConsultas,
  type ConsultasIndicador,
  type ConsultasListaVista,
  type ConsultasPeriodo,
} from "./consultas-page-utils";
import { consultaPagamentoUi } from "@/hooks/clinica-beleza/consulta-detail-actions/consulta-detail-actions-utils";

const DEBOUNCE_MS = 300;

function ConsultasPageWorkspace({ slug }: { slug: string }) {
  const router = useRouter();
  const toast = useToast();
  const queryClient = useQueryClient();
  const searchParams = useSearchParams();
  const consultaIdParam = searchParams.get("id");
  const { podeVerConsulta, loaded: acessoCarregado } = useClinicaPodeVerConsulta();
  const acessoClinico = acessoCarregado && podeVerConsulta;

  const [receberConsulta, setReceberConsulta] = useState<Consulta | null>(null);
  const [abrindoReceberId, setAbrindoReceberId] = useState<number | null>(null);
  const [iniciandoId, setIniciandoId] = useState<number | null>(null);
  const [excluindoId, setExcluindoId] = useState<number | null>(null);
  const [filtroProfissionalId, setFiltroProfissionalId] = useState<number | null>(null);
  /** Única fonte de verdade: indicador selecionado = filtro da listagem. */
  const [indicadorAtivo, setIndicadorAtivo] = useState<ConsultasIndicador>("iniciar");
  const vista: ConsultasListaVista = indicadorAtivo;
  const [periodo, setPeriodo] = useState<ConsultasPeriodo>("mes_atual");
  const [periodoInicio, setPeriodoInicio] = useState("");
  const [periodoFim, setPeriodoFim] = useState("");
  const [busca, setBusca] = useState("");
  const [buscaDebounced, setBuscaDebounced] = useState("");
  const [filtrosAbertos, setFiltrosAbertos] = useState(false);
  const [pageSize, setPageSize] = useState(20);
  const [podeVerFinanceiro, setPodeVerFinanceiro] = useState(false);
  const [consultaParaIniciar, setConsultaParaIniciar] = useState<Consulta | null>(null);
  const [showProfessionalModal, setShowProfessionalModal] = useState(false);
  const [profissionaisDisponiveis, setProfissionaisDisponiveis] = useState<
    Array<{ id: number; nome?: string; name?: string }>
  >([]);

  useEffect(() => {
    const t = window.setTimeout(() => setBuscaDebounced(busca.trim()), DEBOUNCE_MS);
    return () => window.clearTimeout(t);
  }, [busca]);

  useEffect(() => {
    ClinicaBelezaAPI.me
      .get()
      .then((me) => {
        setPodeVerFinanceiro(Boolean(me?.pode_ver_financeiro ?? me?.is_administrador));
      })
      .catch(() => setPodeVerFinanceiro(false));
  }, []);

  const intervalo = useMemo(
    () => intervaloPeriodoConsultas(periodo, { inicio: periodoInicio, fim: periodoFim }),
    [periodo, periodoInicio, periodoFim],
  );

  const queryParams = useMemo(
    () =>
      buildConsultasListQueryParams({
        professionalId: filtroProfissionalId,
        vista,
        dataInicio: intervalo.data_inicio || null,
        dataFim: intervalo.data_fim || null,
        search: buscaDebounced || null,
      }),
    [filtroProfissionalId, vista, intervalo, buscaDebounced],
  );

  const resumoParams = useMemo(() => {
    const p = { ...queryParams };
    delete p.fila;
    delete p.status;
    return p;
  }, [queryParams]);

  const resumoQuery = useQuery({
    queryKey: ["consultas-resumo-financeiro", resumoParams],
    queryFn: () => ClinicaBelezaAPI.consultas.resumoFinanceiro(resumoParams),
    enabled: !consultaIdParam,
  });

  const professionalsQuery = useQuery({
    queryKey: clinicaBelezaQueryKeys.schedulingProfessionals(),
    queryFn: fetchClinicaSchedulingProfessionals,
  });

  const {
    list: consultas,
    loading,
    load: loadConsultas,
    page,
    setPage,
    totalPages,
    totalCount,
  } = useClinicaBelezaPaginatedList<Consulta>({
    path: "/consultas/",
    queryParams,
    pageSize,
    enabled: !consultaIdParam,
  });

  const { colunasKeys } = useConsultasColunas();
  const agendaModals = useConsultasAgendaModals();
  const novaConsulta = useConsultasNovaConsulta(slug);
  const deepLink = useConsultasDeepLink(slug, consultas);
  const cadastros = useAgendamentoCadastros(novaConsulta.showNovaConsultaModal);

  const filtrosAvancadosCount =
    periodo === "periodo" && (periodoInicio || periodoFim) ? 1 : 0;
  // Padrão da tela: Para iniciar + mês atual, sem busca/profissional.
  const temFiltrosAtivos =
    Boolean(buscaDebounced) ||
    filtroProfissionalId != null ||
    periodo !== "mes_atual" ||
    indicadorAtivo !== "iniciar" ||
    filtrosAvancadosCount > 0;

  const limparFiltros = useCallback(() => {
    setBusca("");
    setBuscaDebounced("");
    setFiltroProfissionalId(null);
    setPeriodo("mes_atual");
    setPeriodoInicio("");
    setPeriodoFim("");
    setIndicadorAtivo("iniciar");
    setFiltrosAbertos(false);
    setPage(1);
  }, [setPage]);

  const aplicarIndicador = useCallback((tipo: Exclude<ConsultasIndicador, null>) => {
    setIndicadorAtivo((atual) => (atual === tipo ? null : tipo));
    setPage(1);
  }, [setPage]);

  const abrirReceberNaLista = useCallback(async (c: Consulta) => {
    setAbrindoReceberId(c.id);
    try {
      const fresh = (await ClinicaBelezaAPI.consultas.get(c.id)) as Consulta;
      setReceberConsulta(fresh);
    } catch {
      setReceberConsulta(c);
    } finally {
      setAbrindoReceberId(null);
    }
  }, []);

  const aposRecebimentoLista = useCallback(
    async (atualizada: Partial<Consulta>) => {
      setReceberConsulta((prev) => (prev ? { ...prev, ...atualizada } : null));
      await loadConsultas();
      await queryClient.invalidateQueries({ queryKey: ["consultas-resumo-financeiro"] });
    },
    [loadConsultas, queryClient],
  );

  const executarInicio = useCallback(
    async (consulta: Consulta) => {
      setIniciandoId(consulta.id);
      try {
        await ClinicaBelezaAPI.consultas.iniciar(consulta.id);
        toast.success("Consulta iniciada.");
        await loadConsultas();
        router.push(buildConsultaDetailHref(slug, consulta.id));
      } catch (e: unknown) {
        toast.error(formatApiErrorBody(e) || "Erro ao iniciar consulta.");
      } finally {
        setIniciandoId(null);
      }
    },
    [loadConsultas, router, slug, toast],
  );

  const iniciarNaLista = useCallback(
    async (consulta: Consulta, professionalId?: number) => {
      const prep = await prepararInicioConsulta(consulta, professionalId, {
        sucesso: toast.success,
        erro: toast.error,
      });
      if (prep.acao === "modal") {
        setProfissionaisDisponiveis(prep.profissionais);
        setConsultaParaIniciar(consulta);
        setShowProfessionalModal(true);
        return;
      }
      if (prep.acao === "erro") return;
      if (prep.acao === "trocou") {
        await loadConsultas();
        if (!prep.seguir) return;
      }
      await executarInicio(consulta);
    },
    [executarInicio, loadConsultas, toast],
  );

  const confirmarProfissional = useCallback(
    (professionalId: number) => {
      const consulta = consultaParaIniciar;
      setShowProfessionalModal(false);
      setConsultaParaIniciar(null);
      if (consulta) void iniciarNaLista(consulta, professionalId);
    },
    [consultaParaIniciar, iniciarNaLista],
  );

  const excluirNaLista = useCallback(
    async (consulta: Consulta) => {
      if (!confirm(mensagemCancelarConsulta(consulta))) return;
      setExcluindoId(consulta.id);
      try {
        if (consulta.status === "IN_PROGRESS") {
          await ClinicaBelezaAPI.consultas.cancelar(consulta.id);
        } else {
          await ClinicaBelezaAPI.consultas.excluir(consulta.id);
        }
        toast.success("Atendimento cancelado.");
        await loadConsultas();
        await queryClient.invalidateQueries({ queryKey: ["consultas-resumo-financeiro"] });
      } catch (e: unknown) {
        toast.error(formatApiErrorBody(e) || "Erro ao cancelar atendimento.");
      } finally {
        setExcluindoId(null);
      }
    },
    [loadConsultas, queryClient, toast],
  );

  const verProntuario = useCallback(
    (consulta: Consulta) => {
      router.push(buildProntuarioPacientePath(slug, consulta.patient));
    },
    [router, slug],
  );

  const handleMenuAction = useCallback(
    (action: ConsultaListAction, consulta: Consulta) => {
      if (action === "editar") {
        deepLink.abrirConsulta(consulta, false);
        return;
      }
      if (action === "prontuario") {
        verProntuario(consulta);
        return;
      }
      if (action === "financeiro") {
        router.push(buildProntuarioFinanceiroPath(slug, consulta.patient));
        return;
      }
      if (action === "agendamento") {
        const apptId = consulta.appointment;
        if (!apptId) {
          toast.warning("Este atendimento não possui agendamento vinculado.");
          return;
        }
        router.push(`/loja/${slug}/agenda?agendamento=${apptId}`);
        return;
      }
      if (action === "whatsapp") {
        if (consulta.patient_allow_whatsapp === false) {
          toast.warning("Cliente sem permissão para WhatsApp.");
          return;
        }
        const wa = telefoneParaWhatsApp(consulta.patient_phone || "");
        if (!wa) {
          toast.warning("Cliente sem telefone cadastrado.");
          return;
        }
        window.open(`https://wa.me/${wa}`, "_blank", "noopener,noreferrer");
        return;
      }
      if (action === "cancelar") {
        void excluirNaLista(consulta);
      }
    },
    [deepLink, excluirNaLista, router, slug, toast, verProntuario],
  );

  if (acessoClinico && deepLink.selected) {
    return (
      <ConsultaDetailView
        consulta={deepLink.selected}
        detailPreloaded={deepLink.detailPreloaded}
        onBack={deepLink.voltarLista}
        onSelectConsulta={(c) => deepLink.abrirConsulta(c, false)}
        onListRefresh={loadConsultas}
      />
    );
  }

  return (
    <>
      <ConsultasListView
        consultas={consultas}
        loading={loading || excluindoId != null}
        deepLinkError={deepLink.deepLinkError}
        page={page}
        totalPages={totalPages}
        totalCount={totalCount ?? 0}
        pageSize={pageSize}
        onPageSizeChange={(n) => {
          setPageSize(n);
          setPage(1);
        }}
        colunasVisiveis={colunasKeys}
        busca={busca}
        onBusca={(v) => {
          setBusca(v);
          setPage(1);
        }}
        profissionais={professionalsQuery.data ?? []}
        filtroProfissionalId={filtroProfissionalId}
        onFiltroProfissional={(id) => {
          setFiltroProfissionalId(id);
          setPage(1);
        }}
        periodo={periodo}
        onPeriodo={(p) => {
          setPeriodo(p);
          setPage(1);
        }}
        periodoInicio={periodoInicio}
        periodoFim={periodoFim}
        onPeriodoInicio={setPeriodoInicio}
        onPeriodoFim={setPeriodoFim}
        filtrosAbertos={filtrosAbertos}
        onToggleFiltros={() => setFiltrosAbertos((v) => !v)}
        filtrosAvancadosCount={filtrosAvancadosCount}
        temFiltrosAtivos={temFiltrosAtivos}
        onLimparFiltros={limparFiltros}
        totalPago={resumoQuery.data?.total_pago ?? 0}
        aReceber={resumoQuery.data?.a_receber ?? 0}
        paraIniciar={resumoQuery.data?.para_iniciar ?? 0}
        finalizados={resumoQuery.data?.finalizados ?? 0}
        indicadorAtivo={indicadorAtivo}
        onIndicador={aplicarIndicador}
        vista={vista}
        onNovaConsulta={novaConsulta.abrirNovaConsulta}
        onOpenConfigAgenda={() => agendaModals.setShowConfigAgendaMenu(true)}
        onSelectConsulta={(c) => deepLink.abrirConsulta(c, false)}
        onReceberConsulta={abrirReceberNaLista}
        onIniciarConsulta={iniciarNaLista}
        onVerProntuario={acessoClinico ? verProntuario : undefined}
        onMenuAction={handleMenuAction}
        acessoClinico={acessoClinico}
        podeVerFinanceiro={podeVerFinanceiro}
        recebendoConsultaId={abrindoReceberId}
        iniciandoConsultaId={iniciandoId}
        onPageChange={setPage}
        onLimparDeepLinkError={deepLink.limparDeepLinkError}
      />
      <ConsultasPageModals
        showNovaConsultaModal={novaConsulta.showNovaConsultaModal}
        novaConsultaDate={novaConsulta.novaConsultaDate}
        onFecharNovaConsulta={novaConsulta.fecharNovaConsulta}
        onConsultaCreated={(consultaId) => {
          ClinicaBelezaAPI.consultas
            .get(consultaId)
            .then((c) => {
              void loadConsultas();
              const criada = c as Consulta;
              if (consultaPagamentoUi(criada).mostrarIsento) return;
              setReceberConsulta(criada);
            })
            .catch(() => {
              void loadConsultas();
            });
        }}
        onAgendamentoSuccess={() => {
          void loadConsultas();
          void cadastros.reload();
        }}
        cadastros={cadastros}
        agendaModals={agendaModals}
      />
      {receberConsulta && (
        <ModalReceberConsulta
          open
          consulta={receberConsulta}
          origem="consulta"
          onClose={() => setReceberConsulta(null)}
          onSuccess={(c) => void aposRecebimentoLista(c)}
        />
      )}
      <ConsultaProfessionalSelectModal
        open={showProfessionalModal}
        profissionais={profissionaisDisponiveis}
        titulo={consultaParaIniciar ? textoModalProfissional(consultaParaIniciar).titulo : undefined}
        descricao={consultaParaIniciar ? textoModalProfissional(consultaParaIniciar).descricao : undefined}
        onSelect={confirmarProfissional}
        onClose={() => {
          setShowProfessionalModal(false);
          setConsultaParaIniciar(null);
        }}
      />
    </>
  );
}

export function ConsultasPageContent() {
  const params = useParams();
  const slug = params.slug as string;
  return <ConsultasPageWorkspace slug={slug} />;
}
