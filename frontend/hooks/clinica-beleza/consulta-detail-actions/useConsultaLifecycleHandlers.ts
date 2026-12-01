import { useCallback, type RefObject } from "react";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api";
import { fetchHistoricoPaciente } from "@/lib/clinica-beleza-cadastros-api";
import { formatApiErrorBody } from "@/lib/api-errors";
import { logger } from "@/lib/logger";
import { useToast } from "@/components/ui/Toast";
import { consultaEstaConcluida, type Consulta } from "@/components/clinica-beleza/consultas/consultas-types";
import { prepararInicioConsulta } from "@/components/clinica-beleza/consultas/iniciar-consulta-fluxo";
import type { ConsultaDetailLoaderSlice } from "./consulta-detail-actions-types";
import type { MemedPrescricaoHandle } from "@/components/clinica-beleza/consultas/MemedPrescricao";

type LifecycleUiSlice = {
  setIniciando: (v: boolean) => void;
  setShowProfessionalModal: (v: boolean) => void;
  setProfissionaisDisponiveis: (p: { id: number; nome?: string; name?: string }[]) => void;
  setShowReceberModal: (v: boolean) => void;
  setRecebendo: (v: boolean) => void;
  setEmitindoNfse: (v: boolean) => void;
  setFinalizando: (v: boolean) => void;
  memedRef: RefObject<MemedPrescricaoHandle | null>;
};

export function useConsultaLifecycleHandlers(
  loader: ConsultaDetailLoaderSlice & {
    onBack: () => void;
    onListRefresh: () => void | Promise<void>;
  },
  ui: LifecycleUiSlice,
) {
  const toast = useToast();
  const {
    selected,
    setSelected,
    setTab,
    setHistorico,
    loadDetalhes,
    onBack,
    onListRefresh,
  } = loader;

  const {
    setIniciando,
    setShowProfessionalModal,
    setProfissionaisDisponiveis,
    setShowReceberModal,
    setRecebendo,
    setEmitindoNfse,
    setFinalizando,
    memedRef,
  } = ui;

  const iniciarConsulta = useCallback(
    async (professionalId?: number) => {
      const prep = await prepararInicioConsulta(selected, professionalId, {
        sucesso: toast.success,
        erro: toast.error,
      });
      if (prep.acao === "modal") {
        setProfissionaisDisponiveis(prep.profissionais);
        setShowProfessionalModal(true);
        return;
      }
      if (prep.acao === "erro") return;
      if (prep.acao === "trocou") {
        setSelected({ ...selected, ...prep.atualizada });
        await onListRefresh();
        if (!prep.seguir) return;
      }

      if (!confirm("Iniciar atendimento? A agenda será marcada como Em atendimento.")) return;
      setIniciando(true);
      try {
        const data = await ClinicaBelezaAPI.consultas.iniciar(selected.id);
        setSelected({ ...selected, ...data });
        await onListRefresh();
        const hist = await fetchHistoricoPaciente(selected.patient).catch(() => []);
        setHistorico(hist);
        toast.success("Consulta iniciada.");
        // Alerta preventivo: não bloqueia o início; a finalização é que exige assinaturas.
        try {
          const termo = await ClinicaBelezaAPI.consultas.termoConsentimento.get(selected.id);
          const pendentes = (termo.termos_procedimentos || []).filter(
            (t) => t.status !== "concluido",
          );
          if (termo.exige_termo && pendentes.length > 0) {
            const lista = pendentes
              .map((t) => `${t.procedure_nome} (${t.status_display || t.status})`)
              .join("; ");
            toast.warning(
              `Há termo(s) de consentimento obrigatório pendente(s): ${lista}. ` +
                "Envie e conclua as assinaturas na área de Termos antes de finalizar.",
            );
            setTab("documentos");
          }
        } catch {
          /* termo opcional na abertura */
        }
      } catch (e: unknown) {
        toast.error(formatApiErrorBody(e) || "Erro ao iniciar consulta.");
      } finally {
        setIniciando(false);
      }
    },
    [
      onListRefresh,
      selected,
      setHistorico,
      setIniciando,
      setProfissionaisDisponiveis,
      setSelected,
      setShowProfessionalModal,
      setTab,
      toast,
    ],
  );

  const abrirReceberModal = useCallback(async () => {
    setRecebendo(true);
    try {
      const fresh = await ClinicaBelezaAPI.consultas.get(selected.id);
      setSelected({ ...selected, ...fresh });
      setShowReceberModal(true);
    } catch {
      setShowReceberModal(true);
    } finally {
      setRecebendo(false);
    }
  }, [selected, setRecebendo, setSelected, setShowReceberModal]);

  const aposRecebimento = useCallback(
    async (consultaAtualizada: Partial<Consulta>) => {
      setRecebendo(true);
      try {
        const merged = { ...selected, ...consultaAtualizada };
        setSelected(merged);
        await loadDetalhes(merged);
        await onListRefresh();
        // NÃO fechar o modal aqui — mostra tela de recibo para o usuário imprimir/enviar.
      } finally {
        setRecebendo(false);
      }
    },
    [
      loadDetalhes,
      onListRefresh,
      selected,
      setRecebendo,
      setSelected,
    ],
  );

  const abrirFinalizarModal = useCallback(async () => {
    try {
      const termo = await ClinicaBelezaAPI.consultas.termoConsentimento.get(selected.id);
      const pendentes = (termo.termos_procedimentos || []).filter((t) => t.status !== "concluido");
      if (termo.exige_termo && pendentes.length > 0) {
        const lista = pendentes
          .map((t) => `• ${t.procedure_nome} — ${t.status_display || t.status}`)
          .join("\n");
        const ir = confirm(
          `Não é possível finalizar: há termo(s) de consentimento obrigatório pendente(s):\n\n${lista}\n\n` +
            "Abrir a área de Termos de consentimento agora?",
        );
        if (ir) setTab("documentos");
        return;
      }
    } catch {
      /* backend ainda bloqueia se a consulta dos termos falhar */
    }

    if (!confirm("Finalizar atendimento? A agenda será marcada como Concluída.")) return;
    setFinalizando(true);
    try {
      const updated = await ClinicaBelezaAPI.consultas.finalizar(selected.id, {});
      const consultaAtualizada = { ...selected, ...updated };
      setSelected(consultaAtualizada);
      setTab("atendimento");
      await loadDetalhes(consultaAtualizada);
      await onListRefresh();
      toast.success("Consulta finalizada. Agenda marcada como Concluída.");
    } catch (e: unknown) {
      const msg = formatApiErrorBody(e) || "Erro ao finalizar consulta.";
      toast.error(msg);
      if (/termo de consentimento/i.test(msg)) {
        setTab("documentos");
      }
    } finally {
      setFinalizando(false);
    }
  }, [selected, setSelected, setTab, loadDetalhes, onListRefresh, setFinalizando, toast]);

  const reabrirConsulta = useCallback(async () => {
    if (
      !confirm(
        "Reabrir este atendimento finalizado?\n\n" +
          "• Ele volta para 'Em atendimento' para incluir procedimentos ou correções.\n" +
          "• O pagamento já recebido e a nota fiscal NÃO são desfeitos.\n" +
          "• Enquanto estiver reaberta, o lançamento sai temporariamente da tela do Financeiro e volta ao finalizar de novo.\n" +
          "• Se incluir procedimento, o saldo extra entra como valor a receber ao finalizar.",
      )
    )
      return;
    setFinalizando(true);
    try {
      const updated = await ClinicaBelezaAPI.consultas.reabrir(selected.id);
      const consultaAtualizada = { ...selected, ...updated };
      setSelected(consultaAtualizada);
      setTab("atendimento");
      await loadDetalhes(consultaAtualizada);
      await onListRefresh();
      toast.success("Consulta reaberta. Você já pode incluir procedimentos ou correções.");
    } catch (e: unknown) {
      toast.error(formatApiErrorBody(e) || "Erro ao reabrir consulta.");
    } finally {
      setFinalizando(false);
    }
  }, [selected, setSelected, setTab, loadDetalhes, onListRefresh, setFinalizando, toast]);

  const abrirMemed = useCallback(() => {
    if (!memedRef.current) return;
    void memedRef.current.abrir().catch((e: unknown) => {
      logger.warn("Erro ao abrir a Memed:", e);
      toast.error(e instanceof Error ? e.message : "Erro ao abrir a prescrição da Memed.");
    });
  }, [memedRef, toast]);

  const excluirConsulta = useCallback(async () => {
    if (consultaEstaConcluida(selected)) {
      toast.warning("Consultas concluídas não podem ser excluídas.");
      return;
    }
    if (!confirm("Excluir este atendimento? O agendamento vinculado será cancelado.")) return;
    try {
      await ClinicaBelezaAPI.consultas.excluir(selected.id);
      await onListRefresh();
      toast.success("Consulta excluída.");
      onBack();
    } catch (e: unknown) {
      toast.error(formatApiErrorBody(e) || "Erro ao excluir consulta.");
    }
  }, [onBack, onListRefresh, selected, toast]);

  const emitirNfseConsulta = useCallback(async () => {
    if (selected.payment_status !== "PAID") {
      toast.warning("Só é possível emitir nota quando o pagamento estiver quitado.");
      return;
    }
    if (!confirm("Emitir NFS-e deste atendimento pago?")) return;
    setEmitindoNfse(true);
    try {
      const res = await ClinicaBelezaAPI.consultas.emitirNfse(selected.id);
      toast.success(res.message || (res.queued ? "NFS-e enfileirada." : "NFS-e emitida."));
    } catch (e: unknown) {
      toast.error(formatApiErrorBody(e) || "Erro ao emitir NFS-e.");
    } finally {
      setEmitindoNfse(false);
    }
  }, [selected, setEmitindoNfse, toast]);

  return {
    iniciarConsulta,
    abrirReceberModal,
    aposRecebimento,
    abrirFinalizarModal,
    reabrirConsulta,
    abrirMemed,
    excluirConsulta,
    emitirNfseConsulta,
  };
}
