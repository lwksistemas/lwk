"use client";

import { Bold, Eye, FileText, Info, Italic, List, Loader2, Save, X } from "lucide-react";
import { ClinicaBelezaPageContent, ClinicaBelezaPanel } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { CLINICA_BELEZA_PRIMARY } from "@/components/clinica-beleza/clinica-beleza-nav";
import { useLojaTheme } from "@/hooks/useLojaTheme";
import { useParams } from "next/navigation";
import {
  TEMPLATE_FORM_INPUT_CLASS,
  TEMPLATE_FORM_LABEL_CLASS,
  TEMPLATE_FORM_SECTION_TITLE_CLASS,
  TEMPLATE_PLACEHOLDERS,
  TEMPLATE_TIPO_OPTIONS,
} from "./template-form-page-types";
import { useTemplateFormPage } from "./useTemplateFormPage";

export function TemplateFormPageContent() {
  const slug = useParams().slug as string;
  const { theme } = useLojaTheme(slug);
  const accentColor = theme.corPrimaria || CLINICA_BELEZA_PRIMARY;
  const page = useTemplateFormPage();

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title={page.isEditing ? "Editar modelo" : "Novo modelo"}
        subtitle={page.isEditing ? page.form.nome || undefined : "Cadastro de modelo de documento clínico"}
        icon={FileText}
        onBack={page.voltarLista}
      />
      <ClinicaBelezaPageContent className="flex flex-col flex-1 min-h-0 !p-0 !bg-[var(--cb-page-bg,#f7f2f4)] dark:!bg-gray-950">
        <div className="flex flex-col flex-1 min-h-0 w-full">
          <div className="flex-1 min-h-0 overflow-y-auto p-4 md:p-6 lg:p-8 bg-[var(--cb-page-bg,#f7f2f4)] dark:bg-gray-950">
            {page.loading ? (
              <div className="flex items-center justify-center py-16 text-gray-500">
                <Loader2 size={24} className="animate-spin mr-2" />
                Carregando modelo…
              </div>
            ) : (
              <>
                {page.error ? (
                  <div className="mb-5 p-3 rounded-lg bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-300 text-sm whitespace-pre-line">
                    {page.error}
                  </div>
                ) : null}

                <ClinicaBelezaPanel className="p-5 md:p-6 lg:p-8">
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 lg:gap-10 xl:gap-14 w-full max-w-none">
                    <div className="space-y-4">
                      <p className={TEMPLATE_FORM_SECTION_TITLE_CLASS}>Dados do modelo</p>
                      <div>
                        <label className={TEMPLATE_FORM_LABEL_CLASS}>Nome *</label>
                        <input
                          value={page.form.nome}
                          onChange={(e) => page.set("nome", e.target.value)}
                          className={TEMPLATE_FORM_INPUT_CLASS}
                          placeholder="Ex.: Receituário padrão"
                          autoFocus
                        />
                      </div>
                      <div>
                        <label className={TEMPLATE_FORM_LABEL_CLASS}>Tipo *</label>
                        <select
                          value={page.form.tipo}
                          onChange={(e) => page.set("tipo", e.target.value)}
                          className={TEMPLATE_FORM_INPUT_CLASS}
                        >
                          {TEMPLATE_TIPO_OPTIONS.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className={TEMPLATE_FORM_LABEL_CLASS}>Situação</label>
                        <select
                          value={page.form.is_active ? "ativo" : "inativo"}
                          onChange={(e) => page.set("is_active", e.target.value === "ativo")}
                          className={TEMPLATE_FORM_INPUT_CLASS}
                        >
                          <option value="ativo">Ativo</option>
                          <option value="inativo">Inativo</option>
                        </select>
                      </div>
                      <div>
                        <label className={TEMPLATE_FORM_LABEL_CLASS}>Descrição (opcional)</label>
                        <textarea
                          value={page.form.descricao}
                          onChange={(e) => page.set("descricao", e.target.value)}
                          className={`${TEMPLATE_FORM_INPUT_CLASS} resize-y min-h-[40px]`}
                          placeholder="Identificação interna do modelo"
                          rows={1}
                        />
                      </div>

                      <div className="space-y-3 pt-2">
                        <div className="flex items-center gap-2">
                          <Info size={16} className="text-gray-500 dark:text-gray-400 shrink-0" />
                          <p className="text-sm font-semibold text-gray-800 dark:text-gray-200">
                            Campos de preenchimento automático
                          </p>
                        </div>
                        <p className="text-xs text-gray-500 dark:text-gray-400">
                          Clique para inserir na posição do cursor. Serão substituídos pelos dados reais ao
                          emitir o documento.
                        </p>
                        <div className="grid grid-cols-1 gap-2 max-h-[28rem] overflow-y-auto pr-1">
                          {TEMPLATE_PLACEHOLDERS.map((p) => (
                            <button
                              key={p.tag}
                              type="button"
                              onClick={() => page.inserirPlaceholder(p.tag)}
                              className="flex items-center gap-2 px-3 py-2 rounded-lg border border-gray-200 dark:border-neutral-600 hover:bg-gray-50 dark:hover:bg-neutral-700 text-left transition-colors"
                            >
                              <code
                                className="text-xs font-mono px-1.5 py-0.5 rounded shrink-0"
                                style={{ backgroundColor: `${accentColor}18`, color: accentColor }}
                              >
                                {p.tag}
                              </code>
                              <span className="text-xs text-gray-600 dark:text-gray-400">{p.desc}</span>
                            </button>
                          ))}
                        </div>
                      </div>
                    </div>

                    <div className="space-y-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <p className={TEMPLATE_FORM_SECTION_TITLE_CLASS}>Conteúdo do documento</p>
                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            title="Negrito"
                            onClick={() => page.aplicarMarkdown("bold")}
                            className="p-2 rounded-lg border border-gray-200 dark:border-neutral-600 text-gray-600 hover:bg-gray-50 dark:hover:bg-neutral-700"
                          >
                            <Bold size={14} />
                          </button>
                          <button
                            type="button"
                            title="Itálico"
                            onClick={() => page.aplicarMarkdown("italic")}
                            className="p-2 rounded-lg border border-gray-200 dark:border-neutral-600 text-gray-600 hover:bg-gray-50 dark:hover:bg-neutral-700"
                          >
                            <Italic size={14} />
                          </button>
                          <button
                            type="button"
                            title="Lista"
                            onClick={() => page.aplicarMarkdown("list")}
                            className="p-2 rounded-lg border border-gray-200 dark:border-neutral-600 text-gray-600 hover:bg-gray-50 dark:hover:bg-neutral-700"
                          >
                            <List size={14} />
                          </button>
                          <button
                            type="button"
                            onClick={() => void page.abrirPreview()}
                            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border border-gray-200 dark:border-neutral-600 text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-neutral-700"
                          >
                            <Eye size={13} />
                            Visualizar
                          </button>
                        </div>
                      </div>
                      <div>
                        <label className={TEMPLATE_FORM_LABEL_CLASS}>Texto do documento *</label>
                        <textarea
                          ref={page.textareaRef}
                          value={page.form.conteudo}
                          onChange={(e) => page.set("conteudo", e.target.value)}
                          onSelect={page.rememberSelection}
                          onClick={page.rememberSelection}
                          onKeyUp={page.rememberSelection}
                          className={`${TEMPLATE_FORM_INPUT_CLASS} resize-y min-h-[420px] lg:min-h-[560px]`}
                          placeholder="Digite o conteúdo do modelo…"
                          rows={20}
                        />
                        <p className="mt-1 text-[11px] text-gray-500">
                          Formatação compatível com o PDF: **negrito**, *itálico* e listas com &quot;- &quot;.
                        </p>
                      </div>
                    </div>
                  </div>
                </ClinicaBelezaPanel>
              </>
            )}
          </div>

          {!page.loading ? (
            <div className="shrink-0 border-t border-gray-200 dark:border-neutral-700 bg-white/80 dark:bg-neutral-800/80 px-4 md:px-6 lg:px-8 py-4">
              <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-3 w-full">
                <button
                  type="button"
                  onClick={page.voltarLista}
                  className="sm:min-w-[120px] py-2.5 px-5 rounded-lg border border-gray-300 dark:border-neutral-600 text-sm font-medium text-gray-700 dark:text-gray-300 hover:bg-white dark:hover:bg-neutral-800"
                >
                  Cancelar
                </button>
                <button
                  type="button"
                  onClick={() => void page.salvar()}
                  disabled={page.saving}
                  className="sm:min-w-[180px] flex items-center justify-center gap-2 py-2.5 px-5 rounded-lg text-white text-sm font-medium disabled:opacity-60"
                  style={{ backgroundColor: accentColor }}
                >
                  {page.saving ? <Loader2 size={18} className="animate-spin" /> : <Save size={18} />}
                  {page.saving ? "Salvando…" : page.isEditing ? "Salvar alterações" : "Cadastrar modelo"}
                </button>
              </div>
            </div>
          ) : null}
        </div>
      </ClinicaBelezaPageContent>

      {page.previewOpen ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="bg-white dark:bg-neutral-800 rounded-2xl shadow-xl w-full max-w-2xl max-h-[90vh] flex flex-col">
            <div className="flex items-start justify-between gap-3 px-5 py-4 border-b border-gray-200 dark:border-neutral-700">
              <div>
                <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">Prévia do modelo</h3>
                <p className="text-xs text-gray-500 mt-0.5">
                  Dados fictícios identificados com [Exemplo]. Nenhum documento é emitido.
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
                      Campos inválidos ou desconhecidos:{" "}
                      <span className="font-mono">{page.previewResiduais.join(", ")}</span>.
                      Use a sintaxe correta (ex.: {"{{profissional_conselho}}"}).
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
