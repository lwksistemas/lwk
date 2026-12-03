"use client";

import { DocumentoCriarSection } from "./documentos/DocumentoCriarSection";
import { DocumentoEmissaoPanel } from "./documentos/DocumentoEmissaoPanel";
import { DocumentoListaSection } from "./documentos/DocumentoListaSection";
import { ResultadoExameSection } from "./documentos/ResultadoExameSection";
import { useConsultaDocumentos } from "./documentos/useConsultaDocumentos";

export type { DocumentoAcao, DocumentoTipo } from "./documentos/documentos-types";

/**
 * Seção de documentos clínicos na consulta (receituário, exames, atestado, manual, Memed).
 */
export function ConsultaDocumentosTab({
  consultaId,
  consultaAtiva,
  professionalId,
  onUsarMemed,
  refreshPrescricoes = 0,
}: {
  consultaId: number;
  consultaAtiva: boolean;
  professionalId?: number | null;
  onUsarMemed?: () => void;
  refreshPrescricoes?: number;
}) {
  const {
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
  } = useConsultaDocumentos(consultaId, refreshPrescricoes);

  if (emissao) {
    return (
      <DocumentoEmissaoPanel
        tipo={emissao.tipo}
        acao={emissao.acao}
        consultaId={consultaId}
        professionalId={professionalId ?? undefined}
        onCancelar={voltarTelaInicial}
        onEmitido={onEmitidoComSucesso}
      />
    );
  }

  return (
    <div className="space-y-5">
      <DocumentoCriarSection
        consultaAtiva={consultaAtiva}
        openDropdown={openDropdown}
        onToggleDropdown={toggleDropdown}
        onAcao={(tipo, acao) => handleAcao(tipo, acao, onUsarMemed)}
        permiteMemed={permiteMemed}
        opcoesOcultas={memedAtivo}
        ultimaAcaoLabel={ultimaAcaoLabel}
        onMostrarOpcoes={voltarTelaInicial}
      />

      {!emFoco ? (
        <>
          <ResultadoExameSection consultaId={consultaId} consultaAtiva={consultaAtiva} />

          <DocumentoListaSection
            loading={loadingDocs}
            documentos={documentos}
            prescricoesMemed={prescricoesMemed}
            consultaAtiva={consultaAtiva}
            confirmDeleteId={confirmDeleteId}
            deletingId={deletingId}
            confirmDeleteMemedId={confirmDeleteMemedId}
            deletingMemedId={deletingMemedId}
            onConfirmDelete={setConfirmDeleteId}
            onCancelDelete={() => setConfirmDeleteId(null)}
            onDelete={(id) => void handleDelete(id)}
            onConfirmDeleteMemed={setConfirmDeleteMemedId}
            onCancelDeleteMemed={() => setConfirmDeleteMemedId(null)}
            onDeleteMemed={(id) => void handleDeleteMemed(id)}
            onPrescricaoPdfUrl={atualizarPdfUrlPrescricao}
          />
        </>
      ) : null}
    </div>
  );
}
