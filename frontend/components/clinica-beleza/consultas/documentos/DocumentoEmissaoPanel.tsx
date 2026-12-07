"use client";

import { useEffect, useMemo, useState } from "react";
import { ArrowLeft, Eye, Layers, Loader2, PenLine } from "lucide-react";
import {
  ClinicaBelezaAPI,
  type DocumentTemplateItem,
  type DocumentoClinicoItem,
} from "@/lib/clinica-beleza-api";
import { logger } from "@/lib/logger";
import { FORM_INPUT_CLASS } from "@/components/clinica-beleza/procedimentos-page/procedimentos-page-types";
import { documentoTipoLabel, type DocumentoAcao, type DocumentoTipo } from "./documentos-types";

type Etapa = "modelos" | "edicao";

interface Props {
  tipo: DocumentoTipo;
  acao: Exclude<DocumentoAcao, "memed">;
  consultaId?: number;
  patientId?: number;
  professionalId?: number;
  onCancelar: () => void;
  onEmitido: (created?: DocumentoClinicoItem) => void | Promise<void>;
}

export function DocumentoEmissaoPanel({
  tipo,
  acao,
  consultaId,
  patientId,
  professionalId,
  onCancelar,
  onEmitido,
}: Props) {
  const [etapa, setEtapa] = useState<Etapa>(acao === "manual" ? "edicao" : "modelos");
  const [templates, setTemplates] = useState<DocumentTemplateItem[]>([]);
  const [loadingTemplates, setLoadingTemplates] = useState(acao === "template");
  const [busca, setBusca] = useState("");
  const [template, setTemplate] = useState<DocumentTemplateItem | null>(null);
  const [titulo, setTitulo] = useState("");
  const [conteudo, setConteudo] = useState("");
  const [conteudoOriginal, setConteudoOriginal] = useState("");
  const [carregandoPreview, setCarregandoPreview] = useState(false);
  const [emitindo, setEmitindo] = useState(false);
  const [erro, setErro] = useState("");
  const [previewAberto, setPreviewAberto] = useState(false);

  useEffect(() => {
    if (acao !== "template") return;
    setLoadingTemplates(true);
    (async () => {
      try {
        const params: Record<string, string | number> = {
          tipo,
          situacao: "ativos",
          page_size: 100,
        };
        if (professionalId) params.professional = professionalId;
        const data = await ClinicaBelezaAPI.templates.list(params);
        setTemplates(data.results ?? []);
      } catch (e) {
        logger.warn("Erro ao carregar modelos:", e);
        setTemplates([]);
      } finally {
        setLoadingTemplates(false);
      }
    })();
  }, [acao, professionalId, tipo]);

  const filtrados = useMemo(() => {
    const q = busca.trim().toLowerCase();
    if (!q) return templates;
    return templates.filter((t) => t.nome.toLowerCase().includes(q));
  }, [busca, templates]);

  const dirty = conteudo !== conteudoOriginal || Boolean(titulo.trim());

  const confirmarSaida = (destino: () => void) => {
    if (dirty && !window.confirm("Há alterações não salvas. Deseja sair mesmo assim?")) return;
    destino();
  };

  const selecionarModelo = async (tpl: DocumentTemplateItem) => {
    setTemplate(tpl);
    setErro("");
    setCarregandoPreview(true);
    setEtapa("edicao");
    try {
      const data = await ClinicaBelezaAPI.templates.preview({
        template_id: tpl.id,
        ...(consultaId ? { consulta_id: consultaId } : { patient_id: patientId }),
      });
      setConteudo(data.conteudo);
      setConteudoOriginal(data.conteudo);
      if (data.residuais?.length) {
        setErro(
          `Campos inválidos ou não preenchidos: ${data.residuais.join(", ")}. ` +
            "Corrija antes de emitir (ex.: {{profissional_conselho}}).",
        );
      }
    } catch (e) {
      logger.warn("Erro no preview do modelo:", e);
      setConteudo(tpl.conteudo);
      setConteudoOriginal(tpl.conteudo);
      setErro("Não foi possível preencher automaticamente. Revise o conteúdo antes de emitir.");
    } finally {
      setCarregandoPreview(false);
    }
  };

  const emitir = async () => {
    if (!conteudo.trim() || emitindo) return;
    const residualLocal = conteudo.match(/\{+[a-z0-9_]+\}+/gi) ?? [];
    if (residualLocal.length) {
      setErro(
        `Campos inválidos ou não preenchidos: ${[...new Set(residualLocal)].join(", ")}. ` +
          "Corrija antes de emitir.",
      );
      return;
    }
    setEmitindo(true);
    setErro("");
    try {
      const payload = {
        tipo,
        titulo: titulo.trim() || undefined,
        conteudo: conteudo.trim(),
        template_id: template?.id,
      };
      const created = consultaId
        ? await ClinicaBelezaAPI.documentos.create(consultaId, payload)
        : patientId
          ? await ClinicaBelezaAPI.documentos.createPaciente(patientId, payload)
          : null;
      if (!created) {
        setErro("Não foi possível identificar o paciente ou o atendimento.");
        return;
      }
      await onEmitido(created);
    } catch (e: unknown) {
      logger.warn("Erro ao emitir documento:", e);
      const msg =
        e && typeof e === "object" && "error" in e && typeof (e as { error: unknown }).error === "string"
          ? (e as { error: string }).error
          : "Erro ao emitir documento. Tente novamente.";
      setErro(msg);
    } finally {
      setEmitindo(false);
    }
  };

  return (
    <div className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-800/80 overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-b border-gray-100 dark:border-neutral-700">
        <div className="flex items-center gap-2 min-w-0">
          {acao === "template" ? (
            <Layers size={18} className="text-purple-500 shrink-0" />
          ) : (
            <PenLine size={18} className="text-green-500 shrink-0" />
          )}
          <div className="min-w-0">
            <h3 className="font-semibold text-gray-900 dark:text-gray-100 text-sm truncate">
              {documentoTipoLabel(tipo)} · {acao === "template" ? "Usar modelo" : "Digitar manualmente"}
            </h3>
            <p className="text-xs text-gray-500 truncate">
              {etapa === "modelos"
                ? "Selecione um modelo ativo"
                : template
                  ? `Modelo: ${template.nome}`
                  : "Revise o conteúdo antes de emitir"}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => confirmarSaida(onCancelar)}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm border border-gray-200 dark:border-neutral-600 text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-neutral-700"
        >
          <ArrowLeft size={14} />
          Voltar
        </button>
      </div>

      <div className="p-4 md:p-6 space-y-4">
        {etapa === "modelos" ? (
          <>
            <input
              value={busca}
              onChange={(e) => setBusca(e.target.value)}
              className={FORM_INPUT_CLASS}
              placeholder="Pesquisar modelo por nome…"
            />
            {loadingTemplates ? (
              <div className="flex items-center justify-center py-10 text-gray-500">
                <Loader2 size={18} className="animate-spin mr-2" />
                Carregando modelos…
              </div>
            ) : filtrados.length === 0 ? (
              <p className="text-sm text-gray-500 text-center py-8">
                Nenhum modelo ativo de {documentoTipoLabel(tipo).toLowerCase()} encontrado.
              </p>
            ) : (
              <ul className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {filtrados.map((tpl) => (
                  <li key={tpl.id}>
                    <button
                      type="button"
                      onClick={() => void selecionarModelo(tpl)}
                      className="w-full text-left rounded-lg border border-gray-200 dark:border-neutral-600 px-3 py-3 hover:bg-gray-50 dark:hover:bg-neutral-700 transition-colors"
                    >
                      <p className="text-sm font-medium text-gray-900 dark:text-gray-100">{tpl.nome}</p>
                      {tpl.descricao ? (
                        <p className="text-xs text-gray-500 mt-0.5 line-clamp-2">{tpl.descricao}</p>
                      ) : null}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </>
        ) : (
          <>
            {carregandoPreview ? (
              <div className="flex items-center justify-center py-10 text-gray-500">
                <Loader2 size={18} className="animate-spin mr-2" />
                Preenchendo dados do atendimento…
              </div>
            ) : (
              <>
                <div>
                  <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                    Título (opcional)
                  </label>
                  <input
                    value={titulo}
                    onChange={(e) => setTitulo(e.target.value)}
                    className={FORM_INPUT_CLASS}
                    placeholder={`${documentoTipoLabel(tipo)} — ${new Date().toLocaleDateString("pt-BR")}`}
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                    Conteúdo *
                  </label>
                  <textarea
                    value={conteudo}
                    onChange={(e) => setConteudo(e.target.value)}
                    className={`${FORM_INPUT_CLASS} min-h-[320px] resize-y`}
                    rows={14}
                  />
                </div>
              </>
            )}
          </>
        )}

        {erro ? <p className="text-sm text-red-600 dark:text-red-400">{erro}</p> : null}
      </div>

      {etapa === "edicao" && !carregandoPreview ? (
        <div className="flex flex-col-reverse sm:flex-row sm:justify-between gap-2 px-4 md:px-6 py-3 border-t border-gray-100 dark:border-neutral-700 bg-gray-50/70 dark:bg-neutral-900/40">
          <div className="flex flex-wrap gap-2">
            {acao === "template" ? (
              <button
                type="button"
                onClick={() =>
                  confirmarSaida(() => {
                    setEtapa("modelos");
                    setTemplate(null);
                    setConteudo("");
                    setConteudoOriginal("");
                    setTitulo("");
                    setErro("");
                  })
                }
                className="px-3 py-2 rounded-lg text-sm border border-gray-200 dark:border-neutral-600"
              >
                Voltar aos modelos
              </button>
            ) : null}
            <button
              type="button"
              onClick={() => confirmarSaida(onCancelar)}
              className="px-3 py-2 rounded-lg text-sm border border-gray-200 dark:border-neutral-600"
            >
              Cancelar
            </button>
          </div>
          <div className="flex flex-wrap gap-2 sm:justify-end">
            <button
              type="button"
              onClick={() => setPreviewAberto(true)}
              disabled={!conteudo.trim()}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm border border-gray-200 dark:border-neutral-600 disabled:opacity-50"
            >
              <Eye size={14} />
              Visualizar documento
            </button>
            <button
              type="button"
              onClick={() => void emitir()}
              disabled={!conteudo.trim() || emitindo}
              className="px-4 py-2 rounded-lg text-sm font-medium text-white disabled:opacity-50"
              style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
            >
              {emitindo ? "Emitindo…" : "Emitir documento"}
            </button>
          </div>
        </div>
      ) : null}

      {previewAberto ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="bg-white dark:bg-neutral-800 rounded-2xl shadow-xl w-full max-w-2xl max-h-[90vh] flex flex-col">
            <div className="flex items-center justify-between px-5 py-3 border-b dark:border-neutral-700">
              <h4 className="font-semibold text-gray-900 dark:text-gray-100">Prévia do documento</h4>
              <button
                type="button"
                onClick={() => setPreviewAberto(false)}
                className="text-sm text-gray-500 hover:underline"
              >
                Fechar
              </button>
            </div>
            <pre className="flex-1 overflow-y-auto p-5 whitespace-pre-wrap text-sm font-sans text-gray-800 dark:text-gray-100">
              {conteudo}
            </pre>
          </div>
        </div>
      ) : null}
    </div>
  );
}
