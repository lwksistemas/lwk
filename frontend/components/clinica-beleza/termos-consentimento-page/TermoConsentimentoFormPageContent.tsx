"use client";

import type { ReactNode } from "react";
import { Eye, History, Loader2, Plus, Save, ScrollText, Trash2, X } from "lucide-react";
import { useParams } from "next/navigation";
import { ClinicaBelezaPageContent } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { CLINICA_BELEZA_PRIMARY } from "@/components/clinica-beleza/clinica-beleza-nav";
import { useLojaTheme } from "@/hooks/useLojaTheme";
import { FORM_INPUT_CLASS, FORM_LABEL_CLASS } from "@/components/clinica-beleza/procedimentos-page/procedimentos-page-types";
import { ProcedimentosVinculadosField } from "./ProcedimentosVinculadosField";
import { TermoTextoEditor } from "./TermoTextoEditor";
import { TERMO_SECAO_TIPO_OPTIONS, TERMO_TIPO_OPTIONS } from "./termos-consentimento-utils";
import { useTermoConsentimentoForm } from "./useTermoConsentimentoForm";

function SectionCard({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children: ReactNode;
}) {
  return (
    <section className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-950/40 p-4 md:p-5 space-y-4">
      <div>
        <h2 className="text-sm font-semibold text-gray-900 dark:text-gray-100">{title}</h2>
        {description ? <p className="text-xs text-gray-500 mt-1">{description}</p> : null}
      </div>
      {children}
    </section>
  );
}

export function TermoConsentimentoFormPageContent() {
  const slug = useParams().slug as string;
  const { theme } = useLojaTheme(slug);
  const accentColor = theme.corPrimaria || CLINICA_BELEZA_PRIMARY;
  const page = useTermoConsentimentoForm();

  const subtitleParts = [
    page.form.tipo === "interativo" ? "TCLE Interativo" : "Termo simples",
    page.versaoAtual ? `Versão ${page.versaoAtual}` : null,
  ].filter(Boolean);

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title={page.isEditing ? "Editar termo" : "Novo termo"}
        subtitle={subtitleParts.join(" · ")}
        icon={ScrollText}
        onBack={page.voltarLista}
      />
      <ClinicaBelezaPageContent>
        {page.loading ? (
          <div className="flex items-center justify-center py-16 text-gray-500">
            <Loader2 size={24} className="animate-spin mr-2" />
            Carregando…
          </div>
        ) : (
          <div className="space-y-4">
            {page.error ? (
              <div className="p-3 rounded-lg bg-red-50 text-red-700 text-sm">{page.error}</div>
            ) : null}

            <div className="flex flex-wrap gap-2 justify-end">
              <button
                type="button"
                onClick={() => void page.visualizarPdf()}
                disabled={page.previewing}
                className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-gray-200 dark:border-neutral-700 text-sm font-medium text-gray-800 dark:text-gray-100 disabled:opacity-60"
              >
                {page.previewing ? <Loader2 size={15} className="animate-spin" /> : <Eye size={15} />}
                Visualizar PDF
              </button>
              {page.isEditing ? (
                <button
                  type="button"
                  onClick={() => void page.abrirHistorico()}
                  className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-gray-200 dark:border-neutral-700 text-sm font-medium text-gray-800 dark:text-gray-100"
                >
                  <History size={15} />
                  Histórico de versões
                </button>
              ) : null}
            </div>

            <SectionCard
              title="1. Informações gerais"
              description="Identificação do modelo na biblioteca da clínica."
            >
              <div>
                <label className={FORM_LABEL_CLASS}>Nome *</label>
                <input
                  value={page.form.nome}
                  onChange={(e) => page.set("nome", e.target.value)}
                  className={FORM_INPUT_CLASS}
                  placeholder="Ex.: TCLE Interativo — Depilação a Laser"
                />
              </div>
              <div>
                <label className={FORM_LABEL_CLASS}>Tipo de termo *</label>
                <select
                  value={page.form.tipo}
                  onChange={(e) => page.set("tipo", e.target.value as "simples" | "interativo")}
                  className={FORM_INPUT_CLASS}
                >
                  {TERMO_TIPO_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>{o.label}</option>
                  ))}
                </select>
                <p className="text-xs text-gray-500 mt-1">
                  Simples: texto contínuo. Interativo: seções com respostas do paciente (TCLE).
                </p>
              </div>
            </SectionCard>

            <SectionCard
              title="2. Procedimentos vinculados"
              description="Vários procedimentos podem usar o mesmo termo. Cada procedimento continua com no máximo um modelo."
            >
              <ProcedimentosVinculadosField
                procedimentos={page.procedimentosDisponiveis}
                selecionados={page.form.procedimentoIds}
                onChange={(ids) => page.set("procedimentoIds", ids)}
                accentColor={accentColor}
              />
            </SectionCard>

            <SectionCard
              title="3. Configurações de consentimento"
              description="Define se o termo apenas informa ou se bloqueia a realização do procedimento até a assinatura."
            >
              <div className="rounded-lg border border-gray-100 dark:border-neutral-800 bg-gray-50/70 dark:bg-neutral-900/40 p-3 space-y-2 text-xs text-gray-600 dark:text-gray-300">
                <p>
                  <strong className="text-gray-800 dark:text-gray-100">Informativo:</strong> o termo pode ser enviado e assinado, mas não impede iniciar a avaliação nem realizar o procedimento.
                </p>
                <p>
                  <strong className="text-gray-800 dark:text-gray-100">Obrigatório:</strong> o atendimento pode começar para avaliação; a execução/lançamento do procedimento fica bloqueada enquanto o consentimento estiver pendente ou recusado.
                </p>
              </div>

              <div className="flex flex-wrap gap-4 text-sm">
                <label className="inline-flex items-center gap-2">
                  <input
                    type="radio"
                    name="obrigatorio"
                    checked={!page.form.obrigatorio}
                    onChange={() => {
                      page.set("obrigatorio", false);
                      page.set("momentoBloqueio", "nenhum");
                    }}
                  />
                  Informativo
                </label>
                <label className="inline-flex items-center gap-2">
                  <input
                    type="radio"
                    name="obrigatorio"
                    checked={page.form.obrigatorio}
                    onChange={() => {
                      page.set("obrigatorio", true);
                      page.set("momentoBloqueio", "realizar_procedimento");
                    }}
                  />
                  Obrigatório
                </label>
              </div>

              <div className="flex flex-wrap gap-4 text-sm">
                <label className="inline-flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={page.form.exigeAssinaturaPaciente}
                    onChange={(e) => page.set("exigeAssinaturaPaciente", e.target.checked)}
                  />
                  Exigir assinatura do paciente
                </label>
                <label className="inline-flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={page.form.exigeAssinaturaProfissional}
                    onChange={(e) => page.set("exigeAssinaturaProfissional", e.target.checked)}
                  />
                  Exigir assinatura do profissional
                </label>
              </div>

              {page.form.obrigatorio ? (
                <div className="rounded-lg border border-amber-200/80 dark:border-amber-900/50 bg-amber-50/50 dark:bg-amber-950/20 p-3 space-y-2">
                  <label className={FORM_LABEL_CLASS}>Momento do bloqueio</label>
                  <select
                    value={page.form.momentoBloqueio}
                    onChange={(e) =>
                      page.set(
                        "momentoBloqueio",
                        e.target.value === "realizar_procedimento"
                          ? "realizar_procedimento"
                          : "nenhum",
                      )
                    }
                    className={FORM_INPUT_CLASS}
                  >
                    <option value="realizar_procedimento">Ao realizar o procedimento</option>
                    <option value="nenhum">Não bloqueia (apenas marca como obrigatório)</option>
                  </select>
                  <p className="text-xs text-gray-600 dark:text-gray-300">
                    Recomendado: bloquear ao realizar. A avaliação sem procedimento lançado permanece liberada.
                  </p>
                </div>
              ) : null}
            </SectionCard>

            <SectionCard
              title="4. Conteúdo do termo"
              description="Use variáveis para dados preenchidos no envio. A formatação leve (negrito, lista, título) é compatível com o PDF aprovado."
            >
              {page.form.tipo === "simples" ? (
                <TermoTextoEditor
                  value={page.form.conteudo}
                  onChange={(v) => page.set("conteudo", v)}
                  accentColor={accentColor}
                  rows={16}
                  placeholder="Escreva o texto do termo…"
                />
              ) : (
                <div className="space-y-4">
                  <div>
                    <label className={FORM_LABEL_CLASS}>Introdução (opcional)</label>
                    <p className="text-xs text-gray-500 mb-1">
                      Não coloque dados de paciente, profissional nem logomarca — o sistema preenche no envio.
                    </p>
                    <TermoTextoEditor
                      value={page.form.introducao}
                      onChange={(v) => page.set("introducao", v)}
                      accentColor={accentColor}
                      rows={5}
                    />
                  </div>
                  {page.form.secoes.map((secao, idx) => (
                    <div key={secao.id} className="rounded-lg border border-gray-200 dark:border-neutral-700 p-3 space-y-2">
                      <div className="flex items-center justify-between gap-2">
                        <p className="text-xs font-semibold text-gray-700 dark:text-gray-300">Seção {idx + 1}</p>
                        <button type="button" onClick={() => page.removeSecao(idx)} className="text-gray-400 hover:text-red-600">
                          <Trash2 size={14} />
                        </button>
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                        <input
                          value={secao.codigo}
                          onChange={(e) => page.patchSecao(idx, { codigo: e.target.value })}
                          className={FORM_INPUT_CLASS}
                          placeholder="I, II…"
                        />
                        <input
                          value={secao.titulo}
                          onChange={(e) => page.patchSecao(idx, { titulo: e.target.value })}
                          className={`${FORM_INPUT_CLASS} sm:col-span-2`}
                          placeholder="Título da seção"
                        />
                      </div>
                      <select
                        value={secao.tipo}
                        onChange={(e) => page.patchSecao(idx, { tipo: e.target.value as typeof secao.tipo })}
                        className={FORM_INPUT_CLASS}
                      >
                        {TERMO_SECAO_TIPO_OPTIONS.map((o) => (
                          <option key={o.value} value={o.value}>{o.label}</option>
                        ))}
                      </select>
                      <TermoTextoEditor
                        value={secao.texto}
                        onChange={(v) => page.patchSecao(idx, { texto: v })}
                        accentColor={accentColor}
                        rows={6}
                        placeholder="Texto que o paciente lê nesta seção"
                      />
                    </div>
                  ))}
                  <button
                    type="button"
                    onClick={page.addSecao}
                    className="inline-flex items-center gap-1.5 text-sm font-medium"
                    style={{ color: accentColor }}
                  >
                    <Plus size={16} /> Adicionar seção
                  </button>
                </div>
              )}
            </SectionCard>

            <div className="flex justify-end gap-2 sticky bottom-3">
              <button
                type="button"
                onClick={() => void page.visualizarPdf()}
                disabled={page.previewing}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-950 text-sm font-medium disabled:opacity-60"
              >
                {page.previewing ? <Loader2 size={16} className="animate-spin" /> : <Eye size={16} />}
                Visualizar PDF
              </button>
              <button
                type="button"
                onClick={() => void page.salvar()}
                disabled={page.saving}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-white text-sm font-medium disabled:opacity-60 shadow-sm"
                style={{ backgroundColor: accentColor }}
              >
                {page.saving ? <Loader2 size={16} className="animate-spin" /> : <Save size={16} />}
                Salvar
              </button>
            </div>
          </div>
        )}
      </ClinicaBelezaPageContent>

      {page.showHistorico ? (
        <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
          <div className="w-full max-w-lg rounded-xl bg-white dark:bg-neutral-950 shadow-xl border border-gray-200 dark:border-neutral-800">
            <div className="flex items-center justify-between px-4 py-3 border-b border-gray-200 dark:border-neutral-800">
              <div>
                <p className="text-sm font-semibold text-gray-900 dark:text-gray-100">Histórico de versões</p>
                {page.versaoAtual ? (
                  <p className="text-xs text-gray-500">Versão atual: {page.versaoAtual}</p>
                ) : null}
              </div>
              <button
                type="button"
                onClick={() => page.setShowHistorico(false)}
                className="text-gray-400 hover:text-gray-700"
                aria-label="Fechar"
              >
                <X size={18} />
              </button>
            </div>
            <ul className="max-h-80 overflow-y-auto divide-y divide-gray-100 dark:divide-neutral-800">
              {page.versoes.length === 0 ? (
                <li className="p-4 text-sm text-gray-500">Nenhuma versão registrada.</li>
              ) : (
                page.versoes.map((v) => (
                  <li key={v.id} className="px-4 py-3 text-sm">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-gray-900 dark:text-gray-100">
                        Versão {v.versao}
                        {page.versaoAtual === v.versao ? (
                          <span className="ml-2 text-[10px] uppercase tracking-wide text-emerald-700">atual</span>
                        ) : null}
                      </span>
                      <span className="text-xs text-gray-500">
                        {v.created_at
                          ? new Date(v.created_at).toLocaleString("pt-BR")
                          : "—"}
                      </span>
                    </div>
                    <p className="text-xs text-gray-500 mt-0.5 truncate">{v.nome}</p>
                  </li>
                ))
              )}
            </ul>
            <p className="px-4 py-3 text-[11px] text-gray-500 border-t border-gray-100 dark:border-neutral-800">
              Documentos já assinados continuam com a versão congelada no momento do envio.
            </p>
          </div>
        </div>
      ) : null}
    </>
  );
}
