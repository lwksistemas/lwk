import { useCallback } from "react";
import {
  resolveDefaultLocalId,
  resolveDefaultNomeAgendaId,
} from "@/components/clinica-beleza/criar-agendamento/criar-agendamento-utils";
import { calcularDuracaoAgendamento, duracaoProcedimentosSelecionados } from "@/lib/clinica-beleza-duracao";
import { normalizarTipoAgendaNome } from "@/lib/clinica-beleza-tipo-agenda";
import { isBrowserOffline, isFetchNetworkError } from "@/lib/clinica-beleza-offline";
import { workHoursRejectionMessage } from "@/lib/clinica-beleza-work-hours";
import { buildAppointmentDate, buildCriarAgendamentoPayload, classificarSelecaoProtocolo } from "./criar-agendamento-builders";
import {
  buildOfflineAgendaEvent,
  enqueueAgendamentoOffline,
  enqueueConsultaOffline,
} from "./criar-agendamento-offline";
import {
  createQuickPatient,
  submitAgendamentoOnline,
  submitConsultaOnline,
  submitProtocoloPersonalizado,
} from "./criar-agendamento-submit-api";
import type { CriarAgendamentoSubmitContext, CriarAgendamentoSubmitOptions } from "./criar-agendamento-submit-types";
import {
  CRIAR_AGENDAMENTO_DEFAULT_TIME,
  CRIAR_AGENDAMENTO_OFFLINE_SAVE_ERROR,
  extractCriarAgendamentoSubmitError,
  mapSubmitValidationError,
} from "./criar-agendamento-submit-utils";

export function useCriarAgendamentoSubmit(
  options: CriarAgendamentoSubmitOptions,
  ctx: CriarAgendamentoSubmitContext,
) {
  const {
    selectedDate,
    professionals,
    patients,
    procedures,
    nomesAgenda,
    locaisAtendimento,
    onClose,
    onSuccess,
    onConsultaCreated,
    onOfflineEventCreated,
  } = options;

  const {
    isConsulta,
    validateBase,
    resetForm,
    patientId,
    professionalId,
    convenioId,
    selectedProcedures,
    resumo,
    dateInput,
    time,
    notes,
    nomeAgendaId,
    localAtendimentoId,
    retornoProcedureId,
    horariosProfissional,
    protocolos,
    protocolosCarregando,
    formaCobranca,
    protocoloClienteId,
    protocoloModeloId,
    protocolosDaCliente,
    setProtocoloClienteId,
    createLoading,
    disponibilidadeError,
    setCreateLoading,
    setCreateError,
    setTime,
    setDateInput,
    setNotes,
    setNomeAgendaId,
    setLocalAtendimentoId,
  } = ctx;

  const resetAndClose = useCallback(() => {
    resetForm();
    setTime(CRIAR_AGENDAMENTO_DEFAULT_TIME);
    setDateInput("");
    setNotes("");
    setNomeAgendaId("");
    setLocalAtendimentoId("");
    setProtocoloClienteId("");
    setCreateError("");
    setCreateLoading(false);
    onClose();
  }, [
    onClose,
    resetForm,
    setCreateError,
    setCreateLoading,
    setDateInput,
    setLocalAtendimentoId,
    setNomeAgendaId,
    setNotes,
    setProtocoloClienteId,
    setTime,
  ]);

  const handleCreatePatient = useCallback(
    async (data: { nome: string; telefone: string; cpf: string }) => createQuickPatient(data),
    [],
  );

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (createLoading) return;
    const validationError = validateBase();
    if (validationError) {
      setCreateError(mapSubmitValidationError(validationError));
      return;
    }
    if (!professionalId) {
      setCreateError("Selecione o profissional.");
      return;
    }
    const agendaId = nomeAgendaId || resolveDefaultNomeAgendaId(nomesAgenda);
    if (!agendaId) {
      setCreateError("Selecione o tipo de agenda.");
      return;
    }
    if (disponibilidadeError) {
      setCreateError(disponibilidadeError);
      return;
    }
    const localId = localAtendimentoId || resolveDefaultLocalId(locaisAtendimento);
    const date = buildAppointmentDate(dateInput, time, selectedDate);
    if (!date) {
      setCreateError("Data não definida.");
      return;
    }

    const protocoloDaCliente = protocolosDaCliente.find((item) => item.id === protocoloClienteId) ?? null;
    const tipoAgenda = nomesAgenda.find((item) => item.id === Number(agendaId))?.nome || "";
    const tipoNormalizado = normalizarTipoAgendaNome(tipoAgenda);
    const agendaEhProtocolo = tipoNormalizado === "PROTOCOLO";
    const agendaEhPacote = tipoNormalizado === "PACOTE";
    const protocoloModelo = agendaEhProtocolo
      ? protocolos.find((item) => item.id === protocoloModeloId) ?? null
      : null;
    const proceduresDoHorario = agendaEhProtocolo ? [] : selectedProcedures;
    if (agendaEhPacote && protocoloDaCliente?.modalidade !== "pacote") {
      setCreateError("Escolha o pacote do paciente.");
      return;
    }
    if (agendaEhProtocolo && !protocoloDaCliente && !protocoloModelo) {
      setCreateError(
        protocolosDaCliente.length > 0 || protocolos.length > 0
          ? "Escolha o protocolo."
          : "Não há protocolo para agendar. Cadastre no prontuário ou em Protocolos.",
      );
      return;
    }
    if (agendaEhProtocolo && protocoloDaCliente && selectedProcedures.length > 0) {
      setCreateError("O protocolo personalizado é agendado sozinho. Tire os outros procedimentos.");
      return;
    }
    if ((agendaEhPacote || agendaEhProtocolo) && protocoloDaCliente) {
      if (!localId) {
        setCreateError("Selecione o local de atendimento.");
        return;
      }
      const duracaoProtocolo = agendaEhPacote
        ? duracaoProcedimentosSelecionados(
            protocoloDaCliente.procedimentos_disponiveis,
            ctx.procedimentosVisita || [],
          )
        : protocoloDaCliente.tempo_minutos || resumo.duracao;
      const localSelProtocolo = locaisAtendimento.find((l) => l.id === localId);
      const profSelProtocolo = professionals.find((p) => p.id === professionalId);
      const duracaoChecagemProtocolo = calcularDuracaoAgendamento(
        duracaoProtocolo,
        profSelProtocolo,
        localSelProtocolo,
      );
      const horarioProtocolo = workHoursRejectionMessage(date, duracaoChecagemProtocolo, horariosProfissional);
      if (horarioProtocolo) {
        setCreateError(horarioProtocolo);
        return;
      }
      if (isBrowserOffline()) {
        setCreateError(
          agendaEhPacote
            ? "O pacote precisa de conexão para agendar a visita."
            : "O protocolo personalizado precisa de conexão para criar as sessões.",
        );
        return;
      }
      setCreateLoading(true);
      setCreateError("");
      try {
        const escolhidos = agendaEhPacote
          ? (ctx.procedimentosVisita || [])
              .map((id) => protocoloDaCliente.procedimentos_disponiveis?.find((item) => item.id === id))
              .filter((item): item is { id: number; nome: string; quantidade: number } => Boolean(item))
          : [];
        await submitProtocoloPersonalizado({
          contratoId: protocoloDaCliente.id,
          professionalId: Number(professionalId),
          localId,
          date,
          formaCobranca: agendaEhPacote ? undefined : formaCobranca,
          procedimentos: escolhidos.length
            ? escolhidos.map((item) => ({ procedure: item.id, quantidade: item.quantidade }))
            : undefined,
        });
        resetAndClose();
        onSuccess();
      } catch (err: unknown) {
        setCreateError(extractCriarAgendamentoSubmitError(err, false));
      } finally {
        setCreateLoading(false);
      }
      return;
    }

    if (protocolosCarregando && (proceduresDoHorario.length > 0 || protocoloModelo)) {
      setCreateError("Carregando protocolos. Tente novamente.");
      return;
    }
    const selecao = classificarSelecaoProtocolo(procedures, proceduresDoHorario, protocolos);
    if (selecao.tipo === "erro") {
      setCreateError(selecao.mensagem);
      return;
    }
    const protocolo = protocoloModelo;

    const localSel = localId ? locaisAtendimento.find((l) => l.id === localId) : undefined;
    const profSel = professionalId ? professionals.find((p) => p.id === professionalId) : undefined;
    const duracaoBase = protocolo?.tempo_estimado || resumo.duracao;
    const duracaoChecagem = calcularDuracaoAgendamento(duracaoBase, profSel, localSel);

    const horarioMsg = workHoursRejectionMessage(date, duracaoChecagem, horariosProfissional);
    if (horarioMsg) {
      setCreateError(horarioMsg);
      return;
    }
    if (protocolo && !localId) {
      setCreateError("Selecione o local de atendimento.");
      return;
    }
    if (protocolo && isBrowserOffline()) {
      setCreateError("O protocolo precisa de conexão para criar as sessões.");
      return;
    }

    setCreateLoading(true);
    setCreateError("");

    const basePayload = buildCriarAgendamentoPayload({
      patientId,
      agendaId: Number(agendaId),
      notes,
      date,
      professionalId,
      localId,
      convenioId,
      selectedProcedures: protocolo ? [protocolo.procedure] : proceduresDoHorario,
      retornoProcedureId: protocolo ? "" : retornoProcedureId,
      formaCobranca: protocolo ? formaCobranca : undefined,
    });

    const finishConsultaOffline = async () => {
      await enqueueConsultaOffline(basePayload);
      resetAndClose();
      onSuccess();
    };

    const finishAgendamentoOffline = async () => {
      await enqueueAgendamentoOffline(basePayload);
      if (onOfflineEventCreated) {
        onOfflineEventCreated(
          buildOfflineAgendaEvent({
            date,
            duracaoMinutos: duracaoChecagem,
            patientId,
            professionalId,
            selectedProcedures,
            agendaId: Number(agendaId),
            notes,
            patients,
            professionals,
            procedures,
            nomesAgenda,
            resumoValor: resumo.valor,
            resumoDuracao: resumo.duracao,
          }),
        );
      }
      resetAndClose();
    };

    try {
      if (isBrowserOffline()) {
        if (isConsulta) {
          await finishConsultaOffline();
          return;
        }
        await finishAgendamentoOffline();
        return;
      }

      if (isConsulta) {
        const consulta = await submitConsultaOnline(basePayload);
        resetAndClose();
        onSuccess();
        if (consulta?.id != null) onConsultaCreated?.(Number(consulta.id));
        return;
      }

      await submitAgendamentoOnline(basePayload);
      resetAndClose();
      onSuccess();
    } catch (err: unknown) {
      const msg = extractCriarAgendamentoSubmitError(err, isConsulta);

      if (isFetchNetworkError(msg) && !protocolo) {
        try {
          if (isConsulta) {
            await finishConsultaOffline();
            return;
          }
          await finishAgendamentoOffline();
          return;
        } catch {
          setCreateError(CRIAR_AGENDAMENTO_OFFLINE_SAVE_ERROR);
          return;
        }
      }

      setCreateError(msg);
    } finally {
      setCreateLoading(false);
    }
  };

  return { resetAndClose, handleSubmit, handleCreatePatient };
}
