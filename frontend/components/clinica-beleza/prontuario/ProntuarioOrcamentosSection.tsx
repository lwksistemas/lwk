"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import apiClient from "@/lib/api-client";
import { formatApiErrorBody } from "@/lib/api-errors";
import {
  clinicaBelezaQueryKeys,
  fetchClinicaSchedulingProfessionals,
} from "@/lib/clinica-beleza-cadastros-api";
import { useToast } from "@/components/ui/Toast";
import { ClinicaBelezaPanel } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { OrcamentoViewerModal } from "@/components/clinica-beleza/consultas/tab-panels/orcamento-tab/OrcamentoViewerModal";
import type { Orcamento } from "@/components/clinica-beleza/consultas/tab-panels/orcamento-tab/types";
import { NovoOrcamentoModal, type OrcamentoEdicao } from "@/components/clinica-beleza/orcamentos-page/NovoOrcamentoModal";
import { OrcamentosListTable } from "@/components/clinica-beleza/orcamentos-page/OrcamentosListTable";
import type { OrcamentoListAction, OrcamentoLista } from "@/components/clinica-beleza/orcamentos-page/orcamentos-page-utils";

interface Props {
  patientId: number;
  pacienteNome: string;
  novoOrcamento: number;
}

export function ProntuarioOrcamentosSection({ patientId, pacienteNome, novoOrcamento }: Props) {
  const toast = useToast();
  const [lista, setLista] = useState<Orcamento[]>([]);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [edicao, setEdicao] = useState<OrcamentoEdicao | null>(null);
  const [visualizando, setVisualizando] = useState<Orcamento | null>(null);
  const [abrindoPdf, setAbrindoPdf] = useState<number | null>(null);
  const [decidindoStatus, setDecidindoStatus] = useState<number | null>(null);
  const [enviandoCanal, setEnviandoCanal] = useState<"email" | "whatsapp" | null>(null);

  const professionalsQuery = useQuery({
    queryKey: clinicaBelezaQueryKeys.schedulingProfessionals(),
    queryFn: fetchClinicaSchedulingProfessionals,
  });

  const pacienteFixo = useMemo(
    () => ({ id: patientId, nome: pacienteNome || "Paciente" }),
    [patientId, pacienteNome],
  );

  const carregar = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await apiClient.get<Orcamento[]>("/clinica-beleza/orcamentos/", {
        params: { patient_id: patientId },
      });
      setLista(Array.isArray(data) ? data : []);
    } catch {
      setLista([]);
      toast.error("Não foi possível carregar os orçamentos.");
    } finally {
      setLoading(false);
    }
  }, [patientId, toast]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  useEffect(() => {
    if (novoOrcamento > 0) {
      setEdicao(null);
      setShowModal(true);
    }
  }, [novoOrcamento]);

  const linhas = useMemo<OrcamentoLista[]>(
    () =>
      lista.map((o) => ({
        id: o.id,
        consulta_id: o.consulta_id,
        patient_id: o.patient_id ?? patientId,
        patient_name: o.patient_name,
        professional_id: o.professional_id ?? null,
        professional_name: o.professional_name,
        valor_total: o.valor_total,
        validade_dias: o.validade_dias,
        data_validade: o.data_validade || "",
        vencido: Boolean(o.vencido),
        status: o.status,
        observacoes: o.observacoes,
        created_at: o.created_at,
        enviado_email: o.enviado_email,
        enviado_whatsapp: o.enviado_whatsapp,
        decisao_em: o.decisao_em,
        decisao_por: o.decisao_por,
        decisao_origem: o.decisao_origem,
      })),
    [lista, patientId],
  );

  const detalhe = useCallback(
    (id: number) => lista.find((o) => o.id === id) ?? null,
    [lista],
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
          await carregar();
        } else {
          toast.error(result?.erro || "Falha ao enviar o orçamento.");
        }
      } catch (e: unknown) {
        toast.error(formatApiErrorBody(e) || "Erro ao enviar o orçamento.");
      } finally {
        setEnviandoCanal(null);
      }
    },
    [carregar, toast],
  );

  const decidirStatus = useCallback(
    async (id: number, status: "ACEITO" | "RECUSADO") => {
      setDecidindoStatus(id);
      try {
        await apiClient.patch(`/clinica-beleza/orcamentos/${id}/`, { status });
        toast.success(status === "ACEITO" ? "Orçamento aceito." : "Orçamento recusado.");
        await carregar();
      } catch (e: unknown) {
        toast.error(formatApiErrorBody(e) || "Não foi possível atualizar o status.");
      } finally {
        setDecidindoStatus(null);
      }
    },
    [carregar, toast],
  );

  const excluir = useCallback(
    async (o: OrcamentoLista) => {
      if (!confirm("Excluir este orçamento?")) return;
      try {
        await apiClient.delete(`/clinica-beleza/orcamentos/${o.id}/`);
        toast.success("Orçamento excluído.");
        setVisualizando((atual) => (atual && atual.id === o.id ? null : atual));
        await carregar();
      } catch (e: unknown) {
        toast.error(formatApiErrorBody(e) || "Erro ao excluir.");
      }
    },
    [carregar, toast],
  );

  const handleMenuAction = useCallback(
    (action: OrcamentoListAction, o: OrcamentoLista) => {
      if (action === "visualizar") {
        setVisualizando(detalhe(o.id));
        return;
      }
      if (action === "pdf") void abrirPdf(o.id);
      if (action === "email") void enviar(o.id, "email");
      if (action === "whatsapp") void enviar(o.id, "whatsapp");
      if (action === "aceitar") void decidirStatus(o.id, "ACEITO");
      if (action === "recusar") void decidirStatus(o.id, "RECUSADO");
      if (action === "excluir") void excluir(o);
      if (action === "editar") {
        const atual = detalhe(o.id);
        if (!atual) return;
        if (atual.status === "ACEITO") {
          toast.warning("Orçamento aceito não pode ser editado.");
          return;
        }
        setVisualizando(null);
        setEdicao({ orcamento: atual, dataValidade: o.data_validade });
        setShowModal(true);
      }
    },
    [abrirPdf, decidirStatus, detalhe, enviar, excluir, toast],
  );

  return (
    <>
      {loading ? (
        <ClinicaBelezaPanel className="p-6 text-center text-sm text-gray-500">Carregando orçamentos…</ClinicaBelezaPanel>
      ) : linhas.length === 0 ? (
        <ClinicaBelezaPanel className="p-6 text-center text-sm text-gray-500">
          Nenhum orçamento deste paciente.
        </ClinicaBelezaPanel>
      ) : (
        <OrcamentosListTable
          orcamentos={linhas}
          ocultarProntuario
          onVisualizar={(o) => setVisualizando(detalhe(o.id))}
          onMenuAction={handleMenuAction}
        />
      )}

      <NovoOrcamentoModal
        open={showModal}
        profissionais={professionalsQuery.data ?? []}
        pacienteFixo={pacienteFixo}
        edicao={edicao}
        onClose={() => {
          setShowModal(false);
          setEdicao(null);
        }}
        onSaved={() => {
          setShowModal(false);
          setEdicao(null);
          void carregar();
        }}
      />

      {visualizando ? (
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
      ) : null}
    </>
  );
}
