"use client";

/**
 * Página de Agenda - Clínica da Beleza
 * Grade Dia/Semana própria, mês FullCalendar, bloqueio de horários.
 */

import { useCallback, useMemo, useRef, useState } from "react";
import { useParams, useSearchParams } from "next/navigation";
import { Plus } from "lucide-react";
import type { AgendaEventData } from "@/lib/clinica-beleza-agenda-types";
import type { BloqueioSelecionado } from "@/lib/bloqueio-serie";
import { useAgendaMutations } from "@/hooks/useAgendaMutations";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { searchClinicaPatients, type AgendaPacienteConsulta } from "@/lib/clinica-beleza-cadastros-api";
import { useClinicaBelezaDark } from "@/hooks/useClinicaBelezaDark";
import { useAgendaData } from "@/hooks/clinica-beleza/useAgendaData";
import { useAgendaCalendarConfig } from "@/hooks/clinica-beleza/useAgendaCalendarConfig";
import { useAgendaPageEffects } from "@/hooks/clinica-beleza/useAgendaPageEffects";
import { useAgendaPageHandlers } from "@/hooks/clinica-beleza/useAgendaPageHandlers";
import { AgendaCalendarSection } from "./components/AgendaCalendarSection";
import { AgendaPageHeaderActions } from "./components/AgendaPageHeaderActions";
import { AgendaPageModals } from "./components/AgendaPageModals";
import { AgendaConfigModals } from "@/components/clinica-beleza/consultas/AgendaConfigModals";
import { useConsultasAgendaModals } from "@/components/clinica-beleza/consultas-page/useConsultasPage";

type PeriodoCliente = "todos" | "mes" | "mes_passado" | "90" | "personalizado";

const PERIODOS_CLIENTE: { id: PeriodoCliente; rotulo: string }[] = [
  { id: "todos", rotulo: "Todo o histórico" },
  { id: "mes", rotulo: "Mês atual" },
  { id: "mes_passado", rotulo: "Mês passado" },
  { id: "90", rotulo: "Últimos 90 dias" },
  { id: "personalizado", rotulo: "Personalizado" },
];

function diaIso(data: Date): string {
  const mes = String(data.getMonth() + 1).padStart(2, "0");
  const dia = String(data.getDate()).padStart(2, "0");
  return `${data.getFullYear()}-${mes}-${dia}`;
}

function consultaDoPeriodo(periodo: PeriodoCliente, inicio: string, fim: string): AgendaPacienteConsulta | null {
  const hoje = new Date();
  if (periodo === "todos") return { modo: "todos" };
  if (periodo === "mes") {
    return {
      modo: "intervalo",
      start: diaIso(new Date(hoje.getFullYear(), hoje.getMonth(), 1)),
      end: diaIso(new Date(hoje.getFullYear(), hoje.getMonth() + 1, 0)),
    };
  }
  if (periodo === "mes_passado") {
    return {
      modo: "intervalo",
      start: diaIso(new Date(hoje.getFullYear(), hoje.getMonth() - 1, 1)),
      end: diaIso(new Date(hoje.getFullYear(), hoje.getMonth(), 0)),
    };
  }
  if (periodo === "90") {
    return {
      modo: "intervalo",
      start: diaIso(new Date(hoje.getFullYear(), hoje.getMonth(), hoje.getDate() - 90)),
      end: diaIso(hoje),
    };
  }
  if (!inicio || !fim || fim < inicio) return null;
  return { modo: "intervalo", start: inicio, end: fim };
}

export default function AgendaPage() {
  const params = useParams();
  const searchParams = useSearchParams();
  const slug = params.slug as string;
  const pacienteParam = (searchParams.get("paciente") || searchParams.get("patient") || "").trim();
  const pacienteIdFiltro =
    pacienteParam && Number.isFinite(Number(pacienteParam)) && Number(pacienteParam) > 0
      ? String(Number(pacienteParam))
      : "";

  const [selectedProfessional, setSelectedProfessional] = useState<string>("");
  const [showModal, setShowModal] = useState(false);
  const [selectedEvent, setSelectedEvent] = useState<AgendaEventData | null>(null);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [selectedDate, setSelectedDate] = useState<Date | null>(null);
  const [showModalBloqueio, setShowModalBloqueio] = useState(false);
  const [selectedBloqueio, setSelectedBloqueio] = useState<BloqueioSelecionado | null>(null);
  const [modoAgenda, setModoAgenda] = useState<"grade" | "lista">(
    pacienteIdFiltro ? "lista" : "grade",
  );
  const [createProfessionalId, setCreateProfessionalId] = useState("");

  useClinicaBelezaDark();

  const isMutatingRef = useRef(false);
  const isDraggingRef = useRef(false);
  const [periodoCliente, setPeriodoCliente] = useState<PeriodoCliente>("todos");
  const [inicioPeriodo, setInicioPeriodo] = useState("");
  const [fimPeriodo, setFimPeriodo] = useState("");
  const consultaPaciente = useMemo(
    () => (pacienteIdFiltro ? consultaDoPeriodo(periodoCliente, inicioPeriodo, fimPeriodo) : null),
    [fimPeriodo, inicioPeriodo, pacienteIdFiltro, periodoCliente],
  );
  const periodoIncompleto = Boolean(pacienteIdFiltro && periodoCliente === "personalizado" && !consultaPaciente);

  const {
    eventos,
    setEventos,
    loading,
    professionals,
    horariosTrabalho,
    patients,
    setPatients,
    procedures,
    nomesAgenda,
    tiposAgendaFalha,
    locaisAtendimento,
    bloqueios,
    carregarDados,
    recarregarEventos,
    buscandoEventos,
  } = useAgendaData(selectedProfessional, pacienteIdFiltro, consultaPaciente);

  const eventosVisiveis = useMemo(() => {
    if (!pacienteIdFiltro) return eventos;
    const pid = Number(pacienteIdFiltro);
    return eventos.filter((evt) => {
      const props = evt.extendedProps || {};
      if (props.isBloqueio || props.isIntervalo) return false;
      return Number(props.patient) === pid;
    });
  }, [eventos, pacienteIdFiltro]);

  const nomePacienteFiltro = useMemo(() => {
    if (!pacienteIdFiltro) return null;
    const hit = eventosVisiveis.find((e) => e.extendedProps?.patient_name);
    return hit?.extendedProps?.patient_name?.trim() || null;
  }, [eventosVisiveis, pacienteIdFiltro]);

  const { calendarPlugins, ptBrLocale, visualAtivo } = useAgendaPageEffects({
    searchParams,
    selectedProfessional,
    carregarDados,
    recarregarEventos,
    showModal,
    selectedEvent,
    eventos,
    setSelectedEvent,
    setShowModal,
    setSelectedDate,
    setShowCreateModal,
    isMutatingRef,
    isDraggingRef,
  });

  const {
    temHorarioExpediente,
    businessHours,
    hiddenDays,
    slotMinTime,
    slotMaxTime,
  } = useAgendaCalendarConfig(selectedProfessional, horariosTrabalho);

  const searchPatients = useCallback((query: string) => searchClinicaPatients(query), []);

  const {
    updatingStatus,
    reenviandoMensagem,
    salvandoDetalhe,
    conflictData,
    conflictResolving,
    confirmacaoAlteracao,
    responderConfirmacao,
    moverEvento,
    moverAgendamentoGrade,
    redimensionarEvento,
    redimensionarAgendamentoGrade,
    deletarEvento,
    atualizarStatusAgendamento,
    atualizarDetalheAgendamento,
    reenviarMensagemWhatsApp,
    handleConflitoUseServer,
    handleConflitoUseLocal,
    closeConflictModal,
  } = useAgendaMutations({
    onReload: carregarDados,
    selectedProfessional,
    professionals,
    selectedEvent,
    setSelectedEvent,
    setShowModal,
    isMutatingRef,
  });

  const { handleEventClick, handleEventClickArg, abrirEventoDaLista, handleDateClick } = useAgendaPageHandlers({
    selectedProfessional,
    horariosTrabalho,
    bloqueios,
    setSelectedEvent,
    setShowModal,
    setSelectedBloqueio,
    setSelectedDate,
    setShowCreateModal,
  });

  // IMPORTANTE: hooks antes de qualquer return — loading flip quebrava a página no Android.
  const abrirNovoAgendamento = useCallback(() => {
    const now = new Date();
    const step = 15;
    const rounded = new Date(now);
    const mins = rounded.getMinutes();
    const next = Math.ceil(mins / step) * step;
    if (next >= 60) {
      rounded.setHours(rounded.getHours() + 1, 0, 0, 0);
    } else {
      rounded.setMinutes(next, 0, 0);
    }
    setSelectedDate(rounded);
    setCreateProfessionalId(selectedProfessional);
    setShowCreateModal(true);
  }, [selectedProfessional]);

  const agendaModals = useConsultasAgendaModals();

  if (loading && eventos.length === 0) {
    return (
      <div className="flex flex-1 items-center justify-center min-h-[320px]">
        <div className="text-center">
          <div
            className="w-12 h-12 border-4 border-t-transparent rounded-full animate-spin mx-auto mb-4"
            style={{ borderColor: 'var(--cb-primary, #8B3D52) transparent transparent transparent' }}
          />
          <p className="text-sm text-gray-600 dark:text-gray-300">Carregando agenda...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="relative flex min-h-0 flex-1 flex-col">
      <ClinicaBelezaStandardPageHeader
        title={pacienteIdFiltro ? "Agendamentos do cliente" : "Agenda"}
        subtitle={
          pacienteIdFiltro
            ? nomePacienteFiltro
              ? `Somente agendamentos de ${nomePacienteFiltro}`
              : "Somente agendamentos do cliente selecionado"
            : undefined
        }
        backHref={
          pacienteIdFiltro
            ? `/loja/${slug}/clinica-beleza/pacientes`
            : `/loja/${slug}/dashboard`
        }
        showOffline={false}
        extraActions={
          <AgendaPageHeaderActions
            modoAgenda={modoAgenda}
            onToggleModo={() => setModoAgenda((m) => (m === "grade" ? "lista" : "grade"))}
            selectedProfessional={selectedProfessional}
            onSelectProfessional={setSelectedProfessional}
            professionals={professionals}
            onBloquear={() => setShowModalBloqueio(true)}
            onNovo={abrirNovoAgendamento}
            onConfigurar={() => agendaModals.setShowConfigAgendaMenu(true)}
          />
        }
      />

      <div className="flex min-h-0 min-w-0 flex-1 flex-col p-2 sm:p-4 lg:p-6 pb-[max(5.5rem,calc(env(safe-area-inset-bottom)+4.5rem))] sm:pb-4 lg:pb-6">
        {pacienteIdFiltro ? (
          <div className="mb-3 flex flex-col gap-2">
            <div className="flex flex-wrap gap-2">
              {PERIODOS_CLIENTE.map((opcao) => {
                const ativo = periodoCliente === opcao.id;
                return (
                  <button
                    key={opcao.id}
                    type="button"
                    onClick={() => setPeriodoCliente(opcao.id)}
                    className={`rounded-full px-3 py-1 text-xs font-medium ${
                      ativo
                        ? "text-white"
                        : "border border-gray-200 bg-white text-gray-700 dark:border-neutral-700 dark:bg-neutral-900 dark:text-gray-200"
                    }`}
                    style={ativo ? { backgroundColor: "var(--cb-primary, #8B3D52)" } : undefined}
                  >
                    {opcao.rotulo}
                  </button>
                );
              })}
            </div>
            {periodoCliente === "personalizado" ? (
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <input
                  type="date"
                  value={inicioPeriodo}
                  onChange={(evento) => setInicioPeriodo(evento.target.value)}
                  className="rounded-lg border border-gray-200 bg-white px-2 py-1 dark:border-neutral-700 dark:bg-neutral-900"
                  aria-label="Data inicial"
                />
                <input
                  type="date"
                  value={fimPeriodo}
                  onChange={(evento) => setFimPeriodo(evento.target.value)}
                  className="rounded-lg border border-gray-200 bg-white px-2 py-1 dark:border-neutral-700 dark:bg-neutral-900"
                  aria-label="Data final"
                />
              </div>
            ) : null}
            <p className="text-sm text-gray-600 dark:text-gray-300">
              {periodoIncompleto
                ? fimPeriodo && inicioPeriodo && fimPeriodo < inicioPeriodo
                  ? "A data final é anterior à inicial."
                  : "Informe as duas datas do período."
                : buscandoEventos
                  ? "Buscando agendamentos..."
                  : `${eventosVisiveis.length} agendamento${eventosVisiveis.length === 1 ? "" : "s"} encontrado${eventosVisiveis.length === 1 ? "" : "s"}.`}
            </p>
          </div>
        ) : null}
        <div className="flex min-h-0 min-w-0 flex-1 flex-col bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 shadow-sm overflow-hidden">
          <AgendaCalendarSection
            modoAgenda={modoAgenda}
            eventos={eventosVisiveis}
            emptyLabel={
              pacienteIdFiltro
                ? "Nenhum agendamento encontrado para este cliente."
                : undefined
            }
            calendarPlugins={calendarPlugins}
            ptBrLocale={ptBrLocale}
            selectedProfessional={selectedProfessional}
            temHorarioExpediente={temHorarioExpediente}
            businessHours={businessHours}
            hiddenDays={hiddenDays}
            slotMinTime={slotMinTime}
            slotMaxTime={slotMaxTime}
            onAbrirLista={abrirEventoDaLista}
            onEventClick={handleEventClickArg}
            onDateClick={handleDateClick}
            onEventDrop={moverEvento}
            onEventResize={redimensionarEvento}
            isDraggingRef={isDraggingRef}
            professionals={professionals}
            onNovoHorario={(_date, professionalId) => {
              setCreateProfessionalId(professionalId > 0 ? String(professionalId) : "");
            }}
            onMoverGrade={moverAgendamentoGrade}
            onRedimensionarGrade={redimensionarAgendamentoGrade}
            visual={visualAtivo}
            onVisibleRangeChange={recarregarEventos}
          />
        </div>
      </div>

      {/* FAB mobile — botão Novo some do topo lotado; fica fixo e visível */}
      <button
        type="button"
        onClick={abrirNovoAgendamento}
        className="sm:hidden fixed z-40 flex items-center justify-center gap-2 rounded-full text-white shadow-lg active:scale-95 transition-transform touch-manipulation px-4 h-14 bottom-[max(1.25rem,env(safe-area-inset-bottom))] right-4"
        style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
        aria-label="Novo agendamento"
        title="Novo agendamento"
      >
        <Plus size={22} strokeWidth={2.5} />
        <span className="text-sm font-semibold pr-0.5">Agendar</span>
      </button>

      <AgendaPageModals
        selectedBloqueio={selectedBloqueio}
        onCloseBloqueio={() => setSelectedBloqueio(null)}
        showModal={showModal}
        selectedEvent={selectedEvent}
        onCloseDetalhe={() => setShowModal(false)}
        onReload={carregarDados}
        onUpdateStatus={atualizarStatusAgendamento}
        onSalvarDetalhe={atualizarDetalheAgendamento}
        onDelete={deletarEvento}
        onReenviarWhatsApp={reenviarMensagemWhatsApp}
        updatingStatus={updatingStatus}
        salvandoDetalhe={salvandoDetalhe}
        reenviandoMensagem={reenviandoMensagem}
        showCreateModal={showCreateModal}
        onCloseCreate={() => {
          setShowCreateModal(false);
          setCreateProfessionalId("");
        }}
        selectedDate={selectedDate}
        defaultProfessionalId={createProfessionalId || selectedProfessional}
        professionals={professionals}
        patients={patients}
        procedures={procedures}
        nomesAgenda={nomesAgenda}
        tiposAgendaFalha={tiposAgendaFalha}
        locaisAtendimento={locaisAtendimento}
        onPatientsChange={setPatients}
        onSearchPatients={searchPatients}
        onOfflineEventCreated={(evt) => setEventos((prev) => [...prev, evt as AgendaEventData])}
        showModalBloqueio={showModalBloqueio}
        onCloseModalBloqueio={() => setShowModalBloqueio(false)}
        conflictData={conflictData}
        onCloseConflict={closeConflictModal}
        onUseServer={handleConflitoUseServer}
        onUseLocal={handleConflitoUseLocal}
        conflictResolving={conflictResolving}
        confirmacaoAlteracao={confirmacaoAlteracao}
        onConfirmarAlteracao={() => responderConfirmacao(true)}
        onCancelarAlteracao={() => responderConfirmacao(false)}
      />
      <AgendaConfigModals agendaModals={agendaModals} />
    </div>
  );
}
