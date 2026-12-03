"use client";

import { AlertCircle, CheckCircle2, FileUp, Loader2, X } from "lucide-react";
import type { EstoqueImportarXmlModalProps } from "./estoque-importar-xml-types";
import { EstoqueImportarXmlForm } from "./EstoqueImportarXmlForm";
import { EstoqueImportarXmlPreview } from "./EstoqueImportarXmlPreview";
import { EstoqueImportarXmlResult } from "./EstoqueImportarXmlResult";
import { itemPrecisaConfirmacao } from "./estoque-importar-xml-utils";
import { useEstoqueImportarXml } from "./useEstoqueImportarXml";

export function EstoqueImportarXmlModal({
  open,
  onClose,
  onSuccess,
  categorias,
  defaultCategoriaSlug,
}: EstoqueImportarXmlModalProps) {
  const {
    arquivo,
    categoria,
    setCategoria,
    loading,
    error,
    preview,
    resultado,
    pendentes,
    notaId,
    sincronizando,
    operacao,
    setOperacao,
    propriedade,
    setPropriedade,
    lancarDespesa,
    setLancarDespesa,
    equipamentosNota,
    handleClose,
    handleFileChange,
    voltarPreview,
    enviarXml,
    updateProduto,
    updateProdutoCategoria,
    aplicarAosIguais,
    abrirPendente,
    confirmarPendente,
    ignorarPendente,
    sincronizar,
    responderPagamento,
  } = useEstoqueImportarXml(open, onClose, onSuccess, { categorias, defaultCategoriaSlug });

  if (!open) return null;

  // Preview/confirmação precisa de largura: nomes longos + qtd/preço + categoria.
  const modalLargo = Boolean(preview || resultado);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-3 sm:p-4">
      <div
        className={`bg-white dark:bg-neutral-900 rounded-xl shadow-xl w-full max-h-[92vh] flex flex-col ${
          modalLargo ? "max-w-6xl" : "max-w-4xl"
        }`}
      >
        <div className="flex items-center justify-between px-5 sm:px-6 py-4 border-b border-gray-200 dark:border-neutral-700 shrink-0">
          <div>
            <h2 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
              {preview && !resultado ? "Conferência dos produtos" : "Importar XML (NF-e)"}
            </h2>
            <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
              {preview && !resultado
                ? "Revise categorias, quantidades e vínculo antes de confirmar"
                : "Importe produtos da nota fiscal eletrônica"}
            </p>
          </div>
          <button
            type="button"
            onClick={handleClose}
            disabled={loading}
            className="p-1.5 rounded-lg hover:bg-gray-100 dark:hover:bg-neutral-800"
          >
            <X size={20} className="text-gray-500" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-4 space-y-4">
          {error && (
            <div className="p-3 rounded-lg bg-red-50 dark:bg-red-900/20 text-red-600 dark:text-red-400 text-sm flex items-start gap-2">
              <AlertCircle size={16} className="shrink-0 mt-0.5" />
              {error}
            </div>
          )}

          {resultado && (
            <EstoqueImportarXmlResult
              resultado={resultado}
              respondendo={loading}
              onResponderPagamento={(pago, vencimento) => void responderPagamento(pago, vencimento)}
            />
          )}
          {preview && !resultado && (
            <EstoqueImportarXmlPreview
              preview={preview}
              categorias={categorias}
              equipamentos={operacao === "equipamento" || operacao === "remessa" ? equipamentosNota : undefined}
              onProdutoCategoriaChange={updateProdutoCategoria}
              onProdutoChange={updateProduto}
              onAplicarIguais={aplicarAosIguais}
            />
          )}
          {!resultado && !preview && (
            <div className="space-y-4">
              <div className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-gray-50/70 dark:bg-neutral-800/40 p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="text-sm font-semibold text-gray-900 dark:text-gray-100">Notas pendentes na SEFAZ</p>
                    <p className="text-xs text-gray-500 mt-0.5">Consulta com o certificado A1 da clínica</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => void sincronizar()}
                    disabled={loading || sincronizando}
                    className="text-xs font-medium px-3 py-1.5 rounded-lg border border-gray-300 dark:border-neutral-600 bg-white dark:bg-neutral-900 disabled:opacity-50"
                  >
                    {sincronizando ? "Consultando..." : "Buscar na SEFAZ"}
                  </button>
                </div>
                {pendentes.length === 0 ? (
                  <p className="text-xs text-gray-500">Nenhuma nota aguardando no momento.</p>
                ) : (
                  <ul className="space-y-2">
                    {pendentes.map((nota) => (
                      <li
                        key={nota.id}
                        className="flex flex-wrap items-center justify-between gap-2 text-sm rounded-lg border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 px-3 py-2"
                      >
                        <span>
                          NF {nota.numero || "—"} — {nota.fornecedor || "Fornecedor"}
                          <span className="block text-xs text-gray-500">
                            {nota.status_display}
                            {nota.data_emissao ? ` · ${nota.data_emissao}` : ""}
                            {nota.ultimo_erro ? ` · ${nota.ultimo_erro}` : ""}
                          </span>
                        </span>
                        <span className="flex gap-2">
                          {nota.tem_xml && (
                            <button
                              type="button"
                              className="text-xs font-medium px-2 py-1 rounded-md border border-gray-300 dark:border-neutral-600"
                              onClick={() => void abrirPendente(nota.id)}
                            >
                              Abrir
                            </button>
                          )}
                          <button
                            type="button"
                            className="text-xs text-gray-500 px-2 py-1"
                            onClick={() => void ignorarPendente(nota.id)}
                          >
                            Ignorar
                          </button>
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            <EstoqueImportarXmlForm
              arquivo={arquivo}
              categoria={categoria}
              onCategoriaChange={setCategoria}
              onFileChange={handleFileChange}
              categorias={categorias}
            />
            </div>
          )}
        </div>

        {preview && !resultado ? (
          <div className="px-6 py-3 border-t border-gray-200 dark:border-neutral-700 space-y-2 text-sm">
            <p className="font-medium text-gray-800 dark:text-gray-100">Qual é esta nota?</p>
            <div className="flex flex-wrap gap-3">
              {[
                ["mercadoria", "Compra de mercadoria"],
                ["equipamento", "Compra de equipamento"],
                ["remessa", "Remessa temporária"],
              ].map(([valor, rotulo]) => (
                <label key={valor} className="inline-flex items-center gap-1.5">
                  <input type="radio" name="operacao-nota" checked={operacao === valor} onChange={() => setOperacao(valor)} />
                  {rotulo}
                </label>
              ))}
            </div>
            {operacao === "remessa" ? (
              <label className="block text-xs text-gray-600 dark:text-gray-300">
                Propriedade do bem de terceiro
                <select
                  className="mt-1 block rounded-lg border border-gray-300 dark:border-neutral-600 bg-white dark:bg-neutral-800 px-2 py-1"
                  value={propriedade}
                  onChange={(e) => setPropriedade(e.target.value)}
                >
                  <option value="">Escolha</option>
                  <option value="alugado">Alugado</option>
                  <option value="comodato">Comodato</option>
                  <option value="emprestado">Emprestado</option>
                </select>
                <span className="block mt-1">A remessa não entra no estoque de consumo e não gera conta a pagar.</span>
              </label>
            ) : null}
            {operacao === "equipamento" ? (
              <label className="inline-flex items-center gap-2 text-xs text-gray-600 dark:text-gray-300">
                <input type="checkbox" checked={lancarDespesa} onChange={(e) => setLancarDespesa(e.target.checked)} />
                Lançar a compra em contas a pagar
              </label>
            ) : null}
          </div>
        ) : null}
        <div className="px-6 py-4 border-t border-gray-200 dark:border-neutral-700 flex justify-between gap-3 shrink-0">
          {resultado ? (
            <button
              type="button"
              onClick={handleClose}
              className="ml-auto px-4 py-2 text-sm font-medium text-white rounded-lg"
              style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
            >
              Fechar
            </button>
          ) : preview ? (
            <>
              <button
                type="button"
                onClick={voltarPreview}
                className="px-4 py-2 text-sm text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-neutral-800 rounded-lg"
              >
                Voltar
              </button>
              <button
                type="button"
                onClick={() => void (notaId ? confirmarPendente() : enviarXml(true))}
                disabled={
                  loading
                  || preview.produtos.some(itemPrecisaConfirmacao)
                  || !operacao
                  || (operacao === "remessa" && !propriedade)
                }
                className="flex items-center gap-2 px-4 py-2 text-sm font-medium text-white rounded-lg disabled:opacity-50"
                style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
              >
                {loading ? <Loader2 size={16} className="animate-spin" /> : <CheckCircle2 size={16} />}
                Confirmar importação ({preview.produtos.filter((p) => p.acao !== "ignorar" && !itemPrecisaConfirmacao(p)).length})
              </button>
            </>
          ) : (
            <>
              <button
                type="button"
                onClick={handleClose}
                className="px-4 py-2 text-sm text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-neutral-800 rounded-lg"
              >
                Cancelar
              </button>
              <button
                type="button"
                onClick={() => void enviarXml(false)}
                disabled={loading || !arquivo}
                className="flex items-center gap-2 px-4 py-2 text-sm font-medium text-white rounded-lg disabled:opacity-50"
                style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
              >
                {loading ? <Loader2 size={16} className="animate-spin" /> : <FileUp size={16} />}
                Visualizar produtos
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
