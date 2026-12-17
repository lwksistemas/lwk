import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { ClinicaBelezaAPI, type ProntuarioData } from "@/lib/clinica-beleza-api";
import { fetchHistoricoPaciente } from "@/lib/clinica-beleza-cadastros-api";
import { formatApiErrorBody } from "@/lib/api-errors";
import { logger } from "@/lib/logger";
import { useToast } from "@/components/ui/Toast";
import type { Consulta } from "@/components/clinica-beleza/consultas/consultas-types";
import { prepararInicioConsulta } from "@/components/clinica-beleza/consultas/iniciar-consulta-fluxo";
import { buildConsultaDetailHref, buildConsultasBasePath } from "@/components/clinica-beleza/consultas-page/consultas-page-utils";
import {
  buildProntuarioConsultasResumo,
  contarAtendimentosRealizados,
  consultaPodeExcluirNoProntuario,
  dataRefProximoAtendimento,
  dataRefUltimoAtendimento,
} from "./prontuario-consultas-utils";
import { imprimirProntuarioPdf } from "./prontuario-document-print";
import { isProntuarioLocalTab, resolvePatientDisplayName } from "./prontuario-utils";
import type { ProntuarioPacienteHeaderData } from "./ProntuarioPacienteHeader";
import type { ProntuarioTabId } from "./prontuario-types";

export function useProntuarioPage() {
  const params = useParams();
  const router = useRouter();
  const searchParams = useSearchParams();
  const toast = useToast();
  const slug = params.slug as string;
  const patientId = Number(params.id);

  const tabParam = (searchParams.get("tab") || "").trim();
  const tabFromUrl: ProntuarioTabId =
    tabParam === "financeiro" ||
    tabParam === "resumo" ||
    tabParam === "fotos" ||
    tabParam === "atendimento" ||
    tabParam === "anamnese" ||
    tabParam === "evolucao" ||
    tabParam === "receituario" ||
    tabParam === "pedido_exame" ||
    tabParam === "atestado" ||
    tabParam === "orcamentos"
      ? tabParam
      : "resumo";
  const [activeTab, setActiveTab] = useState<ProntuarioTabId>(tabFromUrl);

  // Deep-link (?tab=financeiro etc.): mantém a aba alinhada à URL após navegação client-side.
  useEffect(() => {
    setActiveTab(tabFromUrl);
  }, [tabFromUrl, patientId]);
  const [data, setData] = useState<ProntuarioData | null>(null);
  const [loading, setLoading] = useState(false);
  const [patientName, setPatientName] = useState("");
  const [paciente, setPaciente] = useState<ProntuarioPacienteHeaderData | null>(null);
  const [pacienteLoading, setPacienteLoading] = useState(true);
  const [alergiasTexto, setAlergiasTexto] = useState<string | null>(null);
  const [consultas, setConsultas] = useState<Consulta[]>([]);
  const [consultasLoading, setConsultasLoading] = useState(true);
  const [printando, setPrintando] = useState<"secao" | "completo" | null>(null);
  const [iniciandoId, setIniciandoId] = useState<number | null>(null);
  const [excluindoId, setExcluindoId] = useState<number | null>(null);
  const [receberConsulta, setReceberConsulta] = useState<Consulta | null>(null);
  const [abrindoReceberId, setAbrindoReceberId] = useState<number | null>(null);
  const [showProfessionalModal, setShowProfessionalModal] = useState(false);
  const [consultaParaIniciar, setConsultaParaIniciar] = useState<Consulta | null>(null);
  const [profissionaisDisponiveis, setProfissionaisDisponiveis] = useState<
    { id: number; nome?: string; name?: string }[]
  >([]);

  const loadProntuario = useCallback(
    async (secao?: string) => {
      if (secao && isProntuarioLocalTab(secao as ProntuarioTabId)) return;
      setLoading(true);
      try {
        const result = await ClinicaBelezaAPI.prontuario.get(patientId, secao);
        setData(result);
      } catch (e) {
        logger.warn("Erro ao carregar prontuário:", e);
        setData(null);
      } finally {
        setLoading(false);
      }
    },
    [patientId],
  );

  const loadPaciente = useCallback(async () => {
    setPacienteLoading(true);
    try {
      const patient = await ClinicaBelezaAPI.get<{
        id?: number;
        name?: string;
        nome?: string;
        foto_url?: string | null;
        telefone?: string | null;
        phone?: string | null;
        data_nascimento?: string | null;
        birth_date?: string | null;
        created_at?: string | null;
      }>(`/patients/${patientId}/`);
      const nome = resolvePatientDisplayName(patient);
      setPatientName(nome);
      setPaciente({
        id: Number(patient.id) || patientId,
        nome,
        foto_url: patient.foto_url,
        telefone: patient.telefone,
        phone: patient.phone,
        data_nascimento: patient.data_nascimento,
        birth_date: patient.birth_date,
        created_at: patient.created_at,
      });
    } catch {
      setPatientName("Paciente");
      setPaciente({ id: patientId, nome: "Paciente" });
    } finally {
      setPacienteLoading(false);
    }
  }, [patientId]);

  const loadAlertasClinicos = useCallback(async () => {
    try {
      const result = await ClinicaBelezaAPI.prontuario.get(patientId, "anamnese");
      const lista = Array.isArray(result.anamneses)
        ? result.anamneses
        : result.anamnese
          ? [result.anamnese]
          : [];
      const comAlergia = [...lista]
        .reverse()
        .find((item) => String(item?.alergias || "").trim());
      setAlergiasTexto(comAlergia ? String(comAlergia.alergias).trim() : null);
    } catch {
      setAlergiasTexto(null);
    }
  }, [patientId]);

  const loadConsultas = useCallback(async () => {
    setConsultasLoading(true);
    try {
      const rows = await fetchHistoricoPaciente(patientId);
      setConsultas(rows);
    } catch (e) {
      logger.warn("Erro ao carregar consultas do prontuário:", e);
      setConsultas([]);
    } finally {
      setConsultasLoading(false);
    }
  }, [patientId]);

  useEffect(() => {
    void loadPaciente();
    void loadConsultas();
    void loadAlertasClinicos();
  }, [loadPaciente, loadConsultas, loadAlertasClinicos, patientId]);

  const handleTabChange = (tabId: ProntuarioTabId) => {
    setActiveTab(tabId);
    if (!isProntuarioLocalTab(tabId)) {
      setLoading(true);
      void loadProntuario(tabId);
    }
    // Volta ao topo do conteúdo ao trocar de aba (scroll do main da clínica).
    if (typeof document !== "undefined") {
      const main = document.querySelector("main");
      if (main instanceof HTMLElement) {
        main.scrollTo({ top: 0, behavior: "smooth" });
      } else {
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    }
  };

  const voltarHub = () => {
    router.push(buildConsultasBasePath(slug));
  };

  const abrirConsulta = (consultaId: number) => {
    router.push(buildConsultaDetailHref(slug, consultaId));
  };

  const handleBaixarPdf = async (secao?: string) => {
    if (printando) return;
    setPrintando(secao ? "secao" : "completo");
    try {
      await imprimirProntuarioPdf(patientId, secao, patientName);
    } catch (e) {
      toast.error(
        e instanceof Error
          ? e.message
          : secao
            ? "Erro ao gerar PDF da seção."
            : "Erro ao gerar PDF do prontuário.",
      );
    } finally {
      setPrintando(null);
    }
  };

  const executarInicio = useCallback(
    async (consulta: Consulta) => {
      setIniciandoId(consulta.id);
      try {
        await ClinicaBelezaAPI.consultas.iniciar(consulta.id);
        toast.success("Consulta iniciada.");
        router.push(buildConsultaDetailHref(slug, consulta.id));
      } catch (e: unknown) {
        toast.error(formatApiErrorBody(e) || "Erro ao iniciar consulta.");
      } finally {
        setIniciandoId(null);
      }
    },
    [router, slug, toast],
  );

  const iniciarConsulta = useCallback(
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
      if (consulta) void iniciarConsulta(consulta, professionalId);
    },
    [consultaParaIniciar, iniciarConsulta],
  );

  const abrirReceber = useCallback(async (consulta: Consulta) => {
    setAbrindoReceberId(consulta.id);
    try {
      const fresh = await ClinicaBelezaAPI.consultas.get(consulta.id);
      setReceberConsulta(fresh);
    } catch {
      setReceberConsulta(consulta);
    } finally {
      setAbrindoReceberId(null);
    }
  }, []);

  const aposRecebimento = useCallback(async (atualizada: Partial<Consulta>) => {
    setReceberConsulta((prev) => (prev ? { ...prev, ...atualizada } : null));
    await loadConsultas();
  }, [loadConsultas]);

  const excluirConsulta = useCallback(
    async (consulta: Consulta) => {
      if (!consultaPodeExcluirNoProntuario(consulta)) {
        toast.error(
          "Atendimento com movimentação financeira ou já finalizado não pode ser excluído. Utilize o cancelamento e o tratamento financeiro.",
        );
        return;
      }
      if (!confirm("Excluir este atendimento? O agendamento vinculado será cancelado.")) return;
      setExcluindoId(consulta.id);
      try {
        await ClinicaBelezaAPI.consultas.excluir(consulta.id);
        toast.success("Consulta excluída.");
        await loadConsultas();
      } catch (e: unknown) {
        toast.error(formatApiErrorBody(e) || "Erro ao excluir consulta.");
      } finally {
        setExcluindoId(null);
      }
    },
    [loadConsultas, toast],
  );

  const resumoConsultas = buildProntuarioConsultasResumo(consultas);
  const { consultaParaFotosId } = resumoConsultas;
  const ultimoAtendimentoEm = dataRefUltimoAtendimento(consultas);
  const proximoAtendimentoEm = dataRefProximoAtendimento(consultas);
  const totalAtendimentos = contarAtendimentosRealizados(consultas);

  return {
    slug,
    patientId,
    activeTab,
    data,
    loading,
    patientName,
    paciente,
    pacienteLoading,
    alergiasTexto,
    totalAtendimentos,
    ultimoAtendimentoEm,
    proximoAtendimentoEm,
    consultas,
    consultasLoading,
    consultaParaFotosId,
    printando,
    iniciandoId,
    excluindoId,
    receberConsulta,
    abrindoReceberId,
    showProfessionalModal,
    profissionaisDisponiveis,
    consultaParaIniciar,
    handleTabChange,
    recarregarProntuario: () => loadProntuario(activeTab),
    voltarHub,
    abrirConsulta,
    handleBaixarPdf,
    iniciarConsulta,
    confirmarProfissional,
    fecharProfessionalModal: () => {
      setShowProfessionalModal(false);
      setConsultaParaIniciar(null);
    },
    abrirReceber,
    fecharReceber: () => setReceberConsulta(null),
    aposRecebimento,
    excluirConsulta,
  };
}
