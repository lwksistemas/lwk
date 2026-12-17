"use client";

import { useAgendaStatusColors } from "@/components/clinica-beleza/ClinicaBelezaThemeContext";
import { agendaGradeAindaCarregando } from "./agenda-event-mappers";
import { useAgendaEventos } from "./useAgendaEventos";
import { useAgendaOnlineStatus } from "./useAgendaOnlineStatus";
import { useAgendaOfflineCache } from "./useAgendaOfflineCache";
import type { AgendaPacienteConsulta } from "@/lib/clinica-beleza-cadastros-api";
import {
  useAgendaCadastroQueries,
  useAgendaCalendarQueries,
  useAgendaHorariosTodos,
  useAgendaRefresh,
} from "./useAgendaQueries";

function chaveIntervalo(patientId: string, consulta: AgendaPacienteConsulta | null): string {
  if (!patientId) return "";
  if (!consulta) return "pendente";
  if (consulta.modo === "todos") return "todos";
  return `${consulta.start}|${consulta.end}`;
}

export function useAgendaData(
  selectedProfessional: string,
  patientId = "",
  consulta: AgendaPacienteConsulta | null = null,
) {
  const intervaloChave = chaveIntervalo(patientId, consulta);
  const isOnline = useAgendaOnlineStatus();
  const statusColors = useAgendaStatusColors();

  const {
    professionalsQuery,
    professionals,
    patients,
    procedures,
    nomesAgenda,
    tiposAgendaFalha,
    locaisAtendimento,
  } = useAgendaCadastroQueries(isOnline);

  const { eventsQuery, horariosTrabalho, bloqueios } = useAgendaCalendarQueries(
    isOnline,
    selectedProfessional,
    patientId,
    consulta,
    intervaloChave,
  );
  const horariosPorProfissional = useAgendaHorariosTodos(
    isOnline,
    professionals,
    selectedProfessional,
  );

  useAgendaOfflineCache(isOnline, professionals, patients, procedures, eventsQuery.data);

  const { eventos, setEventos, offlineLoading, loadOffline } = useAgendaEventos({
    isOnline,
    selectedProfessional,
    eventsData: eventsQuery.data,
    bloqueios: patientId ? [] : bloqueios,
    horariosTrabalho,
    horariosPorProfissional,
    professionals,
    patients,
    procedures,
    statusColors,
  });

  const { carregarDados, recarregarEventos, setPatients } = useAgendaRefresh(
    isOnline,
    selectedProfessional,
    loadOffline,
    patientId,
    intervaloChave,
  );

  const loading = agendaGradeAindaCarregando({
    isOnline,
    offlineLoading,
    professionalsLoading: professionalsQuery.isLoading,
    eventsLoading: eventsQuery.isLoading,
    eventosCount: eventos.length,
  });

  return {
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
    buscandoEventos: eventsQuery.isFetching,
  };
}
