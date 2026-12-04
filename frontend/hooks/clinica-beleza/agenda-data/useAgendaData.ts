"use client";

import { useAgendaStatusColors } from "@/components/clinica-beleza/ClinicaBelezaThemeContext";
import { agendaGradeAindaCarregando } from "./agenda-event-mappers";
import { useAgendaEventos } from "./useAgendaEventos";
import { useAgendaOnlineStatus } from "./useAgendaOnlineStatus";
import { useAgendaOfflineCache } from "./useAgendaOfflineCache";
import {
  useAgendaCadastroQueries,
  useAgendaCalendarQueries,
  useAgendaHorariosTodos,
  useAgendaRefresh,
} from "./useAgendaQueries";

export function useAgendaData(selectedProfessional: string, patientId = "") {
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
  };
}
