import { useCallback, useEffect, useState } from "react";
import { ClinicaBelezaAPI, type DocumentoClinicoItem, type PrescricaoMemedItem } from "@/lib/clinica-beleza-api";
import { useToast } from "@/components/ui/Toast";
import { logger } from "@/lib/logger";
import { parseListaDocumentos } from "../historico/historico-utils";
import type { DocumentoAcao, DocumentoTipo } from "./documentos-types";
import { labelAcaoDocumento } from "./documentos-types";

export type EmissaoAtiva = {
  tipo: DocumentoTipo;
  acao: Exclude<DocumentoAcao, "memed">;
} | null;

export function useConsultaDocumentos(consultaId: number, refreshPrescricoes = 0) {
  const toast = useToast();
  const [openDropdown, setOpenDropdown] = useState<DocumentoTipo | null>(null);
  const [documentos, setDocumentos] = useState<DocumentoClinicoItem[]>([]);
  const [prescricoesMemed, setPrescricoesMemed] = useState<PrescricaoMemedItem[]>([]);
  const [loadingDocs, setLoadingDocs] = useState(true);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);
  const [confirmDeleteMemedId, setConfirmDeleteMemedId] = useState<number | null>(null);
  const [deletingMemedId, setDeletingMemedId] = useState<number | null>(null);
  const [permiteMemed, setPermiteMemed] = useState(true);
  const [emissao, setEmissao] = useState<EmissaoAtiva>(null);
  const [memedAtivo, setMemedAtivo] = useState(false);
  const [ultimaAcaoLabel, setUltimaAcaoLabel] = useState<string | null>(null);

  const emFoco = Boolean(emissao) || memedAtivo;

  const fetchDocumentos = useCallback(async () => {
    try {
      setLoadingDocs(true);
      const [data, presc, lojaInfo] = await Promise.all([
        ClinicaBelezaAPI.documentos.list(consultaId).catch(() => []),
        ClinicaBelezaAPI.memed.listarPrescricoesConsulta(consultaId).catch(() => []),
        ClinicaBelezaAPI.loja.info().catch(() => null),
      ]);
      setDocumentos(parseListaDocumentos(data));
      setPrescricoesMemed(Array.isArray(presc) ? presc : []);
      if (lojaInfo && typeof lojaInfo.tem_memed === "boolean") {
        setPermiteMemed(lojaInfo.tem_memed);
      }
    } catch (e) {
      logger.warn("Erro ao listar documentos da consulta:", e);
      setDocumentos([]);
      setPrescricoesMemed([]);
    } finally {
      setLoadingDocs(false);
    }
  }, [consultaId]);

  const registrarDocumentoCriado = useCallback(
    async (created: DocumentoClinicoItem) => {
      setDocumentos((prev) => {
        if (prev.some((d) => d.id === created.id)) return prev;
        return [created, ...prev];
      });
      await fetchDocumentos();
    },
    [fetchDocumentos],
  );

  useEffect(() => {
    void fetchDocumentos();
  }, [fetchDocumentos, refreshPrescricoes]);

  // Memed conclui via overlay do shell e incrementa refreshPrescricoes —
  // volta à tela inicial completa (exame + lista).
  useEffect(() => {
    if (refreshPrescricoes <= 0) return;
    setMemedAtivo(false);
    setOpenDropdown(null);
    setUltimaAcaoLabel(null);
  }, [refreshPrescricoes]);

  const handleDelete = async (docId: number) => {
    setDeletingId(docId);
    try {
      await ClinicaBelezaAPI.documentos.delete(consultaId, docId);
      await fetchDocumentos();
    } catch {
      // documento pode já ter sido excluído
    } finally {
      setDeletingId(null);
      setConfirmDeleteId(null);
    }
  };

  const handleDeleteMemed = async (prescricaoId: number) => {
    setDeletingMemedId(prescricaoId);
    try {
      await ClinicaBelezaAPI.memed.excluirPrescricao(consultaId, prescricaoId);
      await fetchDocumentos();
      toast.success("Prescrição excluída.");
    } catch {
      toast.error("Erro ao excluir prescrição.");
    } finally {
      setDeletingMemedId(null);
      setConfirmDeleteMemedId(null);
    }
  };

  const toggleDropdown = (tipo: DocumentoTipo) => {
    setOpenDropdown((prev) => (prev === tipo ? null : tipo));
  };

  const handleAcao = (tipo: DocumentoTipo, acao: DocumentoAcao, onUsarMemed?: () => void) => {
    setOpenDropdown(null);
    setUltimaAcaoLabel(labelAcaoDocumento(tipo, acao));
    if (acao === "memed") {
      setMemedAtivo(true);
      setEmissao(null);
      onUsarMemed?.();
      return;
    }
    setMemedAtivo(false);
    setEmissao({ tipo, acao });
  };

  const voltarTelaInicial = useCallback(() => {
    setEmissao(null);
    setMemedAtivo(false);
    setOpenDropdown(null);
    setUltimaAcaoLabel(null);
  }, []);

  const onEmitidoComSucesso = useCallback(
    async (created?: DocumentoClinicoItem) => {
      if (created) await registrarDocumentoCriado(created);
      else await fetchDocumentos();
      toast.success("Documento emitido.");
      voltarTelaInicial();
    },
    [fetchDocumentos, registrarDocumentoCriado, toast, voltarTelaInicial],
  );

  const atualizarPdfUrlPrescricao = (prescricaoId: number, url: string) => {
    setPrescricoesMemed((prev) =>
      prev.map((item) => (item.id === prescricaoId ? { ...item, pdf_url: url } : item)),
    );
  };

  return {
    openDropdown,
    documentos,
    prescricoesMemed,
    loadingDocs,
    deletingId,
    confirmDeleteId,
    setConfirmDeleteId,
    confirmDeleteMemedId,
    setConfirmDeleteMemedId,
    deletingMemedId,
    emissao,
    emFoco,
    memedAtivo,
    handleDelete,
    handleDeleteMemed,
    toggleDropdown,
    handleAcao,
    atualizarPdfUrlPrescricao,
    permiteMemed,
    ultimaAcaoLabel,
    voltarTelaInicial,
    onEmitidoComSucesso,
    fetchDocumentos,
  };
}
