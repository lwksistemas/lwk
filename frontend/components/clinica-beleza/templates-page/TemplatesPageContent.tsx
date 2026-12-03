"use client";

import { FileText, Loader2, X } from "lucide-react";
import { ClinicaBelezaPageContent } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { TemplatesDeleteModal } from "./TemplatesDeleteModal";
import { TemplatesListView } from "./TemplatesListView";
import { useTemplatesPage } from "./useTemplatesPage";

export function TemplatesPageContent() {
  const page = useTemplatesPage();

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title="Modelos de documentos"
        subtitle="Gerencie os modelos de documentos clínicos reutilizáveis da sua clínica."
        icon={FileText}
        newLabel="Novo modelo"
        onNew={page.openNew}
      />
      <ClinicaBelezaPageContent>
        <TemplatesListView
          busca={page.busca}
          onBuscaChange={page.setBusca}
          filtroTipo={page.filtroTipo}
          onFiltroTipoChange={page.setFiltroTipo}
          situacao={page.situacao}
          onSituacaoChange={page.setSituacao}
          situacaoIndicador={page.situacaoIndicador}
          tipoIndicador={page.tipoIndicador}
          onToggleSituacao={page.onToggleSituacao}
          onToggleTipo={page.onToggleTipo}
          filtrosAbertos={page.filtrosAbertos}
          onToggleFiltros={() => page.setFiltrosAbertos((v) => !v)}
          onLimparFiltros={page.limparFiltros}
          resumo={page.resumo}
          templates={page.templates}
          loading={page.loading}
          page={page.page}
          totalPages={page.totalPages}
          pageSize={page.pageSize}
          totalCount={page.totalCount}
          onPageChange={page.setPage}
          onAction={(action, t) => void page.onAction(action, t)}
          onVisualizar={(t) => void page.abrirPreview(t)}
        />
      </ClinicaBelezaPageContent>

      {page.deleteTarget ? (
        <TemplatesDeleteModal
          target={page.deleteTarget}
          deleting={page.deleting}
          onClose={() => page.setDeleteTarget(null)}
          onConfirm={() => void page.confirmDelete()}
        />
      ) : null}

      {page.previewTarget ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="bg-white dark:bg-neutral-800 rounded-2xl shadow-xl w-full max-w-2xl max-h-[90vh] flex flex-col">
            <div className="flex items-start justify-between gap-3 px-5 py-4 border-b border-gray-200 dark:border-neutral-700">
              <div className="min-w-0">
                <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100 truncate">
                  {page.previewTarget.nome}
                </h3>
                <p className="text-xs text-gray-500 mt-0.5">
                  Prévia com dados de exemplo. Nenhum documento é emitido nesta tela.
                </p>
              </div>
              <button
                type="button"
                onClick={page.fecharPreview}
                className="p-1.5 rounded-lg text-gray-500 hover:bg-gray-100 dark:hover:bg-neutral-700"
                aria-label="Fechar"
              >
                <X size={18} />
              </button>
            </div>
            <div className="flex-1 min-h-0 overflow-y-auto p-5 space-y-3">
              {page.previewLoading ? (
                <div className="flex items-center justify-center py-16 text-gray-500">
                  <Loader2 size={22} className="animate-spin mr-2" />
                  Gerando prévia…
                </div>
              ) : (
                <>
                  {page.previewResiduais.length > 0 ? (
                    <p className="text-sm text-amber-800 dark:text-amber-200 bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 rounded-lg px-3 py-2">
                      Campos inválidos ou desconhecidos neste modelo:{" "}
                      <span className="font-mono">{page.previewResiduais.join(", ")}</span>.
                      Corrija a sintaxe (ex.: {"{{profissional_conselho}}"}) antes de emitir.
                    </p>
                  ) : null}
                  <pre className="whitespace-pre-wrap text-sm text-gray-800 dark:text-gray-100 font-sans leading-relaxed">
                    {page.previewTexto}
                  </pre>
                </>
              )}
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}
