"use client";

import { ArrowLeft, ClipboardList, FileUp, Package, Settings2, Truck } from "lucide-react";
import { useRouter } from "next/navigation";
import { ClinicaBelezaPageContent } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { ClinicaBelezaRelatedLinks } from "@/components/clinica-beleza/ClinicaBelezaRelatedLinks";
import { EstoqueCategoriasGrid } from "@/components/clinica-beleza/estoque/EstoqueCategoriasGrid";
import { EstoqueCategoriasModal } from "@/components/clinica-beleza/estoque/EstoqueCategoriasModal";
import { EstoqueFilters } from "@/components/clinica-beleza/estoque/EstoqueFilters";
import { EstoqueHistoricoModal } from "@/components/clinica-beleza/estoque/EstoqueHistoricoModal";
import { EstoqueMovimentacaoModal } from "@/components/clinica-beleza/estoque/EstoqueMovimentacaoModal";
import { EstoqueProdutosTable } from "@/components/clinica-beleza/estoque/EstoqueProdutosTable";
import { EstoqueResumoCards } from "@/components/clinica-beleza/estoque/EstoqueResumoCards";
import { EstoqueImportarXmlModal } from "@/components/clinica-beleza/estoque/EstoqueImportarXmlModal";
import { EstoqueLotesComprasModal } from "@/components/clinica-beleza/estoque/EstoqueLotesComprasModal";
import { useEstoquePage } from "@/hooks/clinica-beleza/useEstoquePage";
import { useEstoqueColunas } from "@/hooks/clinica-beleza/useEstoqueColunas";

export interface EstoquePageContentProps {
  title?: string;
  subtitle?: string;
  defaultCategoria?: string;
  backHref?: string;
  relatedLinks?: { label: string; href: string }[];
}

const headerBtn =
  "inline-flex items-center gap-1 px-2 py-1.5 text-xs font-medium whitespace-nowrap shrink-0 rounded-lg border border-gray-300 dark:border-neutral-600 bg-white dark:bg-neutral-800 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-neutral-700";

export function EstoquePageContent({
  title = "Estoque",
  subtitle = "Produtos, insumos e movimentações",
  defaultCategoria = "",
  backHref,
  relatedLinks = [],
}: EstoquePageContentProps) {
  const page = useEstoquePage({ defaultCategoria });
  const { colunasKeys } = useEstoqueColunas();
  const router = useRouter();
  const emLista = page.viewMode === "lista";

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title={title}
        subtitle={subtitle}
        backHref={backHref}
        icon={Package}
        newLabel="Novo produto"
        onNew={page.abrirNovoProduto}
        keepActionsInline
        extraActions={
          <div className="flex items-center gap-1 flex-nowrap justify-end">
            {emLista && (
              <button
                type="button"
                onClick={page.voltarCategorias}
                className={headerBtn}
                title="Voltar às categorias"
                aria-label="Voltar às categorias"
              >
                <ArrowLeft size={16} />
                <span className="hidden xl:inline">Categorias</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => page.setShowCategoriasModal(true)}
              className={headerBtn}
            >
              <Settings2 size={16} />
              <span className="hidden sm:inline">Categorias</span>
            </button>
            <button
              type="button"
              onClick={() => page.setShowImportXmlModal(true)}
              className={headerBtn}
            >
              <FileUp size={16} />
              <span className="hidden sm:inline">Importar XML</span>
            </button>
            <button
              type="button"
              onClick={() => router.push(`${page.basePath}/equipamentos`)}
              className={headerBtn}
            >
              <Package size={16} />
              <span className="hidden sm:inline">Equipamentos</span>
            </button>
            <button
              type="button"
              onClick={() => router.push(`${page.basePath}/fornecedores`)}
              className={headerBtn}
            >
              <Truck size={16} />
              <span className="hidden sm:inline">Fornecedores</span>
            </button>
            <button
              type="button"
              onClick={() => router.push(`${page.basePath}/pedidos`)}
              className={headerBtn}
            >
              <ClipboardList size={16} />
              <span className="hidden sm:inline">Compras</span>
            </button>
          </div>
        }
      />
      <ClinicaBelezaPageContent>
        {page.loading && !page.resumo && page.viewMode === "categorias" ? (
          <div className="flex justify-center py-12">
            <div
              className="w-10 h-10 border-4 border-t-transparent rounded-full animate-spin"
              style={{ borderColor: "var(--cb-primary, #8B3D52)", borderTopColor: "transparent" }}
            />
          </div>
        ) : (
          <>
            <EstoqueResumoCards
              resumo={page.resumo}
              indicadorAtivo={page.indicadorAtivo}
              onIndicador={page.aplicarIndicador}
            />
            {page.viewMode === "categorias" ? (
              <EstoqueCategoriasGrid
                categorias={page.categorias}
                loading={page.loadingCategorias}
                totalProdutos={page.resumo?.total_produtos}
                onSelect={page.selecionarCategoria}
                onVerTodos={page.verTodos}
              />
            ) : (
              <>
                <EstoqueFilters
                  searchTerm={page.searchTerm}
                  onSearchChange={page.setSearchTerm}
                  categoriaFilter={page.categoriaFilter}
                  onCategoriaChange={page.setCategoriaFilterAndUrl}
                  finalidadeFilter={page.finalidadeFilter}
                  onFinalidadeChange={page.setFinalidadeFilter}
                  tipoItemFilter={page.tipoItemFilter}
                  onTipoItemChange={page.setTipoItemFilter}
                  categorias={page.categorias}
                  filtrosAbertos={page.filtrosAbertos}
                  onToggleFiltros={() => page.setFiltrosAbertos((v) => !v)}
                  temFiltrosAtivos={page.temFiltrosAtivos}
                  onLimparFiltros={page.limparFiltros}
                  categoriaNome={page.categoriaAtual?.nome}
                />
                {page.listError && (
                  <div className="mb-4 px-4 py-3 rounded-lg bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 text-sm text-red-700 dark:text-red-300">
                    Erro ao carregar produtos: {page.listError}
                  </div>
                )}
                <EstoqueProdutosTable
                  produtos={page.produtos}
                  resumo={page.resumo}
                  categorias={page.categorias}
                  emptyMessage={page.emptyMessage}
                  onAction={page.handleProdutoAction}
                  colunasVisiveis={colunasKeys}
                />
              </>
            )}
          </>
        )}
        <ClinicaBelezaRelatedLinks slug={page.slug} items={relatedLinks} />
      </ClinicaBelezaPageContent>

      {page.showMovModal && page.movProduto && (
        <EstoqueMovimentacaoModal
          key={`${page.movProduto.id}-${page.movTipo}`}
          produto={page.movProduto}
          tipo={page.movTipo}
          saving={page.saving}
          onClose={page.fecharMovModal}
          onSubmit={page.registrarMovimentacao}
        />
      )}
      <EstoqueImportarXmlModal
        open={page.showImportXmlModal}
        onClose={() => page.setShowImportXmlModal(false)}
        onSuccess={page.loadAll}
        categorias={page.categorias}
        defaultCategoriaSlug={page.categoriaFilter || undefined}
      />
      <EstoqueCategoriasModal
        open={page.showCategoriasModal}
        onClose={() => page.setShowCategoriasModal(false)}
        onChanged={() => void page.loadAll()}
        lojaCtx={page.lojaCtx}
      />
      {page.showHistoricoModal && page.historicoProduto && (
        <EstoqueHistoricoModal
          produto={page.historicoProduto}
          historico={page.historicoData}
          onClose={() => page.setShowHistoricoModal(false)}
        />
      )}
      {page.showLotesModal && page.lotesProduto && (
        <EstoqueLotesComprasModal
          produto={page.lotesProduto}
          titulo="Lotes e validades"
          onClose={() => page.setShowLotesModal(false)}
        />
      )}
      {page.showComprasModal && page.comprasProduto && (
        <EstoqueLotesComprasModal
          produto={page.comprasProduto}
          titulo="Histórico de compras"
          onClose={() => page.setShowComprasModal(false)}
        />
      )}
    </>
  );
}
