"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { Filter, Image, ScrollText, X } from "lucide-react";
import { ClinicaBelezaPageContent } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { useClinicaBelezaPaginatedList } from "@/hooks/clinica-beleza";
import {
  ClinicaBelezaAPI,
  type TermoConsentimentoResumo,
  type TermoConsentimentoTemplateItem,
  type TermoConsentimentoVersaoItem,
} from "@/lib/clinica-beleza-api";
import { useToast } from "@/components/ui/Toast";
import { FORM_INPUT_CLASS } from "@/components/clinica-beleza/procedimentos-page/procedimentos-page-types";
import {
  TermoHistoricoVersoesModal,
  TermoVersaoConteudoModal,
} from "./TermoHistoricoVersoesModal";
import { TermosConsentimentoListView, type TermoListAction } from "./TermosConsentimentoListView";
import { ModalLogoAssinaturaTermo } from "./ModalLogoAssinaturaTermo";
import { buildTermoNovoPath } from "./termos-consentimento-utils";

type SituacaoFiltro = "ativos" | "arquivados" | "todos";

export function TermosConsentimentoPageContent() {
  const params = useParams();
  const router = useRouter();
  const toast = useToast();
  const slug = params.slug as string;

  const [pdfCabecalho, setPdfCabecalho] = useState<"logo" | "timbrado">("logo");
  const [logoAberta, setLogoAberta] = useState(false);
  const [busca, setBusca] = useState("");
  const [buscaDebounced, setBuscaDebounced] = useState("");
  const [filtroTipo, setFiltroTipo] = useState("");
  const [filtroObrigatorio, setFiltroObrigatorio] = useState("");
  const [filtroVinculo, setFiltroVinculo] = useState("");
  const [filtroSituacao, setFiltroSituacao] = useState<SituacaoFiltro>("ativos");
  const [filtrosAbertos, setFiltrosAbertos] = useState(false);
  const [resumo, setResumo] = useState<TermoConsentimentoResumo | null>(null);
  const [expandidoId, setExpandidoId] = useState<number | null>(null);

  const [arquivarTarget, setArquivarTarget] = useState<{
    termo: TermoConsentimentoTemplateItem;
    procedimentos: { id: number; nome: string }[];
  } | null>(null);
  const [excluirTarget, setExcluirTarget] = useState<TermoConsentimentoTemplateItem | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  const [historicoTermoId, setHistoricoTermoId] = useState<number | null>(null);
  const [versoes, setVersoes] = useState<TermoConsentimentoVersaoItem[]>([]);
  const [versaoAtual, setVersaoAtual] = useState<number | null>(null);
  const [versaoDetalhe, setVersaoDetalhe] = useState<TermoConsentimentoVersaoItem | null>(null);
  const [baixandoVersao, setBaixandoVersao] = useState<number | null>(null);
  const [visualizandoVersao, setVisualizandoVersao] = useState<number | null>(null);

  useEffect(() => {
    const t = window.setTimeout(() => setBuscaDebounced(busca.trim()), 300);
    return () => window.clearTimeout(t);
  }, [busca]);

  const filtrosAvancadosCount = useMemo(
    () => [filtroTipo, filtroObrigatorio, filtroVinculo].filter(Boolean).length,
    [filtroTipo, filtroObrigatorio, filtroVinculo],
  );
  const filtrosAvancadosAtivos = filtrosAvancadosCount > 0;

  const queryParams = useMemo(() => {
    const active =
      filtroSituacao === "ativos" ? "true" : filtroSituacao === "arquivados" ? "false" : "all";
    return {
      q: buscaDebounced || undefined,
      tipo: filtroTipo || undefined,
      obrigatorio: filtroObrigatorio || undefined,
      vinculo: filtroVinculo || undefined,
      active,
    };
  }, [buscaDebounced, filtroTipo, filtroObrigatorio, filtroVinculo, filtroSituacao]);

  const { list, loading, load, page, setPage, totalPages, pageSize, totalCount } =
    useClinicaBelezaPaginatedList<TermoConsentimentoTemplateItem>({
      path: "/termos-consentimento/",
      queryParams,
      reloadDeps: [queryParams],
    });

  const limparFiltrosAvancados = useCallback(() => {
    setFiltroTipo("");
    setFiltroObrigatorio("");
    setFiltroVinculo("");
    setPage(1);
  }, [setPage]);

  const carregarResumo = useCallback(() => {
    ClinicaBelezaAPI.termosConsentimento
      .resumo()
      .then(setResumo)
      .catch(() => setResumo(null));
  }, []);

  useEffect(() => {
    carregarResumo();
  }, [carregarResumo]);

  useEffect(() => {
    ClinicaBelezaAPI.termosConsentimento
      .getConfig()
      .then((cfg) => setPdfCabecalho(cfg.pdf_cabecalho === "timbrado" ? "timbrado" : "logo"))
      .catch(() => undefined);
  }, []);

  const salvarCabecalho = useCallback(
    async (value: "logo" | "timbrado") => {
      setPdfCabecalho(value);
      try {
        await ClinicaBelezaAPI.termosConsentimento.saveConfig({ pdf_cabecalho: value });
      } catch {
        toast.error("Não foi possível salvar o cabeçalho do PDF.");
      }
    },
    [toast],
  );

  const abrirHistorico = useCallback(async (id: number) => {
    try {
      const data = await ClinicaBelezaAPI.termosConsentimento.listVersoes(id);
      setVersoes(data.results || []);
      setVersaoAtual(data.versao_atual ?? null);
      setHistoricoTermoId(id);
    } catch {
      toast.error("Não foi possível carregar o histórico de versões.");
    }
  }, [toast]);

  const visualizarPdf = useCallback(async (t: TermoConsentimentoTemplateItem) => {
    setBusyId(t.id);
    try {
      const blob = await ClinicaBelezaAPI.termosConsentimento.previewPdf({
        nome: t.nome,
        tipo: t.tipo,
        introducao: t.introducao,
        conteudo: t.conteudo,
        secoes: t.secoes,
        procedimento_nomes: (t.procedimentos || []).map((p) => p.nome),
      });
      const url = URL.createObjectURL(blob);
      window.open(url, "_blank", "noopener,noreferrer");
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch {
      toast.error("Não foi possível gerar a pré-visualização do PDF.");
    } finally {
      setBusyId(null);
    }
  }, [toast]);

  const tentarArquivar = useCallback(async (t: TermoConsentimentoTemplateItem) => {
    setBusyId(t.id);
    try {
      await ClinicaBelezaAPI.termosConsentimento.arquivar(t.id, {});
      toast.success("Termo arquivado.");
      load();
      carregarResumo();
    } catch (err) {
      const body = err as {
        precisa_revisao_vinculos?: boolean;
        procedimentos?: { id: number; nome: string }[];
        error?: string;
      };
      if (body?.precisa_revisao_vinculos) {
        setArquivarTarget({
          termo: t,
          procedimentos: body.procedimentos || t.procedimentos || [],
        });
      } else {
        toast.error(body?.error || "Não foi possível arquivar o termo.");
      }
    } finally {
      setBusyId(null);
    }
  }, [carregarResumo, load, toast]);

  const confirmarArquivarDesvinculando = useCallback(async () => {
    if (!arquivarTarget) return;
    setBusyId(arquivarTarget.termo.id);
    try {
      await ClinicaBelezaAPI.termosConsentimento.arquivar(arquivarTarget.termo.id, {
        confirmar_revisao_vinculos: true,
        desvincular: true,
      });
      setArquivarTarget(null);
      toast.success("Termo arquivado e procedimentos desvinculados.");
      load();
      carregarResumo();
    } catch (err) {
      const body = err as { error?: string };
      toast.error(body?.error || "Não foi possível arquivar o termo.");
    } finally {
      setBusyId(null);
    }
  }, [arquivarTarget, carregarResumo, load, toast]);

  const confirmarExcluir = useCallback(async () => {
    if (!excluirTarget) return;
    setBusyId(excluirTarget.id);
    try {
      await ClinicaBelezaAPI.termosConsentimento.delete(excluirTarget.id);
      setExcluirTarget(null);
      toast.success("Termo excluído.");
      load();
      carregarResumo();
    } catch (err) {
      const body = err as { error?: string; pode_arquivar?: boolean };
      toast.error(body?.error || "Não foi possível excluir o termo.");
      if (body?.pode_arquivar) {
        setExcluirTarget(null);
        void tentarArquivar(excluirTarget);
      }
    } finally {
      setBusyId(null);
    }
  }, [carregarResumo, excluirTarget, load, tentarArquivar, toast]);

  const onAction = useCallback(
    async (action: TermoListAction, t: TermoConsentimentoTemplateItem) => {
      if (action === "edit") {
        router.push(buildTermoNovoPath(slug, t.id));
        return;
      }
      if (action === "pdf") {
        void visualizarPdf(t);
        return;
      }
      if (action === "historico") {
        void abrirHistorico(t.id);
        return;
      }
      if (action === "procedimentos") {
        setExpandidoId((cur) => (cur === t.id ? null : t.id));
        return;
      }
      if (action === "duplicar") {
        setBusyId(t.id);
        try {
          const novo = await ClinicaBelezaAPI.termosConsentimento.duplicar(t.id);
          toast.success("Modelo duplicado. Vincule os procedimentos e salve.");
          load();
          carregarResumo();
          router.push(buildTermoNovoPath(slug, novo.id));
        } catch {
          toast.error("Não foi possível duplicar o modelo.");
        } finally {
          setBusyId(null);
        }
        return;
      }
      if (action === "arquivar") {
        void tentarArquivar(t);
        return;
      }
      if (action === "reativar") {
        setBusyId(t.id);
        try {
          await ClinicaBelezaAPI.termosConsentimento.reativar(t.id);
          toast.success("Termo reativado.");
          load();
          carregarResumo();
        } catch {
          toast.error("Não foi possível reativar o termo.");
        } finally {
          setBusyId(null);
        }
        return;
      }
      if (action === "excluir") {
        if (t.pode_excluir === false) {
          toast.error("Este modelo possui histórico de atendimento. Use Arquivar.");
          return;
        }
        setExcluirTarget(t);
      }
    },
    [abrirHistorico, carregarResumo, load, router, slug, tentarArquivar, toast, visualizarPdf],
  );

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title="Termos de Consentimento"
        subtitle="Gerencie os modelos de consentimento e seus procedimentos vinculados."
        icon={ScrollText}
        newLabel="Novo termo"
        onNew={() => router.push(buildTermoNovoPath(slug))}
        extraActions={
          <button
            type="button"
            onClick={() => setLogoAberta(true)}
            className="flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-lg border border-gray-300 dark:border-neutral-600 text-xs sm:text-sm font-medium text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-neutral-800"
          >
            <Image className="w-4 h-4 shrink-0" />
            <span className="hidden sm:inline">Logo da assinatura</span>
          </button>
        }
      />
      <ClinicaBelezaPageContent>
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-2 mb-4">
          {[
            { label: "Total", value: resumo?.total },
            { label: "Obrigatórios", value: resumo?.obrigatorios },
            { label: "Informativos", value: resumo?.informativos },
            { label: "Sem procedimentos", value: resumo?.sem_procedimentos },
          ].map((card) => (
            <div
              key={card.label}
              className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 px-3 py-2.5"
            >
              <p className="text-[11px] uppercase tracking-wide text-gray-500">{card.label}</p>
              <p className="text-xl font-semibold text-gray-900 dark:text-gray-100 tabular-nums">
                {card.value ?? "—"}
              </p>
            </div>
          ))}
        </div>

        <div className="mb-4 rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 px-4 py-3 space-y-3">
          <div className="flex flex-col lg:flex-row lg:items-start gap-4 lg:gap-6">
            <div className="min-w-0 lg:flex-1">
              <p className="text-sm font-medium text-gray-800 dark:text-gray-200 mb-2">Cabeçalho do PDF</p>
              <div className="flex flex-wrap gap-4 text-sm text-gray-700 dark:text-gray-300">
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input
                    type="radio"
                    name="pdf_cabecalho"
                    checked={pdfCabecalho === "logo"}
                    onChange={() => void salvarCabecalho("logo")}
                  />
                  Logomarca da clínica
                </label>
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input
                    type="radio"
                    name="pdf_cabecalho"
                    checked={pdfCabecalho === "timbrado"}
                    onChange={() => void salvarCabecalho("timbrado")}
                  />
                  Papel timbrado
                </label>
              </div>
              <p className="text-xs text-gray-500 mt-1">
                Vale para termo simples e TCLE Interativo. O papel timbrado é o mesmo da Memed/prontuário.
              </p>
            </div>

            <div className="min-w-0 lg:flex-1 lg:pt-0.5">
              <div className="flex flex-wrap items-center gap-2 lg:justify-end">
                <input
                  value={busca}
                  onChange={(e) => {
                    setBusca(e.target.value);
                    setPage(1);
                  }}
                  className={`${FORM_INPUT_CLASS} w-full sm:w-[220px] lg:w-[240px]`}
                  placeholder="Pesquisar por nome…"
                />
                <select
                  value={filtroSituacao}
                  onChange={(e) => {
                    setFiltroSituacao(e.target.value as SituacaoFiltro);
                    setPage(1);
                  }}
                  className={`${FORM_INPUT_CLASS} w-full sm:w-auto sm:min-w-[9.5rem]`}
                >
                  <option value="ativos">Ativos</option>
                  <option value="arquivados">Arquivados</option>
                  <option value="todos">Todos</option>
                </select>
                <button
                  type="button"
                  onClick={() => setFiltrosAbertos((v) => !v)}
                  className={`inline-flex items-center gap-1.5 px-3 py-2.5 rounded-lg border text-sm font-medium ${
                    filtrosAvancadosAtivos || filtrosAbertos
                      ? "border-gray-400 dark:border-neutral-500 bg-gray-50 dark:bg-neutral-800 text-gray-900 dark:text-gray-100"
                      : "border-gray-300 dark:border-neutral-600 text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-neutral-800"
                  }`}
                  aria-expanded={filtrosAbertos}
                >
                  <Filter size={15} />
                  Filtros
                  {filtrosAvancadosCount > 0 ? (
                    <span className="ml-0.5 inline-flex min-w-[1.25rem] h-5 items-center justify-center rounded-full bg-gray-900 dark:bg-gray-100 text-white dark:text-gray-900 text-[11px] px-1.5 tabular-nums">
                      {filtrosAvancadosCount}
                    </span>
                  ) : null}
                </button>
                {filtrosAvancadosAtivos ? (
                  <button
                    type="button"
                    onClick={limparFiltrosAvancados}
                    className="inline-flex items-center gap-1 px-2.5 py-2 text-xs font-medium text-gray-600 dark:text-gray-300 hover:text-gray-900 dark:hover:text-white"
                  >
                    <X size={13} />
                    Limpar filtros
                  </button>
                ) : null}
              </div>
            </div>
          </div>

          {filtrosAbertos ? (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-1 border-t border-gray-100 dark:border-neutral-800">
              <select
                value={filtroTipo}
                onChange={(e) => {
                  setFiltroTipo(e.target.value);
                  setPage(1);
                }}
                className={FORM_INPUT_CLASS}
              >
                <option value="">Tipo de termo</option>
                <option value="simples">Termo simples</option>
                <option value="interativo">TCLE Interativo</option>
              </select>
              <select
                value={filtroObrigatorio}
                onChange={(e) => {
                  setFiltroObrigatorio(e.target.value);
                  setPage(1);
                }}
                className={FORM_INPUT_CLASS}
              >
                <option value="">Obrigatoriedade</option>
                <option value="true">Obrigatório</option>
                <option value="false">Informativo</option>
              </select>
              <select
                value={filtroVinculo}
                onChange={(e) => {
                  setFiltroVinculo(e.target.value);
                  setPage(1);
                }}
                className={FORM_INPUT_CLASS}
              >
                <option value="">Vínculos</option>
                <option value="com">Com procedimentos</option>
                <option value="sem">Sem procedimentos</option>
              </select>
            </div>
          ) : null}
        </div>

        <TermosConsentimentoListView
          termos={list}
          loading={loading || busyId !== null}
          page={page}
          totalPages={totalPages}
          pageSize={pageSize}
          totalCount={totalCount ?? 0}
          onPageChange={setPage}
          onAction={(a, t) => void onAction(a, t)}
          expandidoId={expandidoId}
          onToggleProcedimentos={setExpandidoId}
        />
      </ClinicaBelezaPageContent>

      {logoAberta && <ModalLogoAssinaturaTermo onClose={() => setLogoAberta(false)} />}

      {historicoTermoId ? (
        <TermoHistoricoVersoesModal
          versaoAtual={versaoAtual}
          versoes={versoes}
          onClose={() => setHistoricoTermoId(null)}
          onVerConteudo={async (v) => {
            setVisualizandoVersao(v);
            try {
              const detalhe = await ClinicaBelezaAPI.termosConsentimento.getVersao(historicoTermoId, v);
              setVersaoDetalhe(detalhe);
            } catch {
              toast.error("Não foi possível carregar o conteúdo desta versão.");
            } finally {
              setVisualizandoVersao(null);
            }
          }}
          onBaixarPdf={async (v) => {
            setBaixandoVersao(v);
            try {
              const { blob, filename } = await ClinicaBelezaAPI.termosConsentimento.downloadVersaoPdf(
                historicoTermoId,
                v,
              );
              const url = URL.createObjectURL(blob);
              const a = document.createElement("a");
              a.href = url;
              a.download = filename;
              document.body.appendChild(a);
              a.click();
              a.remove();
              setTimeout(() => URL.revokeObjectURL(url), 60_000);
            } catch {
              toast.error("Não foi possível baixar o PDF desta versão.");
            } finally {
              setBaixandoVersao(null);
            }
          }}
          baixandoVersao={baixandoVersao}
          visualizandoVersao={visualizandoVersao}
        />
      ) : null}
      {versaoDetalhe ? (
        <TermoVersaoConteudoModal versao={versaoDetalhe} onClose={() => setVersaoDetalhe(null)} />
      ) : null}

      {arquivarTarget ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="bg-white dark:bg-neutral-900 rounded-xl p-5 max-w-md w-full shadow-xl space-y-3">
            <p className="text-sm font-semibold text-gray-900 dark:text-gray-100">
              Revisar vínculos antes de arquivar
            </p>
            <p className="text-sm text-gray-700 dark:text-gray-300">
              “{arquivarTarget.termo.nome}” ainda está vinculado a procedimentos. O arquivamento não remove
              automaticamente as exigências — ao confirmar, os vínculos abaixo serão desfeitos.
            </p>
            <ul className="max-h-40 overflow-y-auto text-xs text-gray-600 dark:text-gray-300 space-y-1 border border-gray-100 dark:border-neutral-800 rounded-lg p-2">
              {arquivarTarget.procedimentos.map((p) => (
                <li key={p.id}>· {p.nome}</li>
              ))}
            </ul>
            <div className="flex justify-end gap-2 pt-1">
              <button type="button" className="px-3 py-1.5 text-sm" onClick={() => setArquivarTarget(null)}>
                Cancelar
              </button>
              <button
                type="button"
                className="px-3 py-1.5 text-sm rounded-lg bg-amber-600 text-white"
                onClick={() => void confirmarArquivarDesvinculando()}
              >
                Desvincular e arquivar
              </button>
            </div>
          </div>
        </div>
      ) : null}

      {excluirTarget ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="bg-white dark:bg-neutral-900 rounded-xl p-5 max-w-sm w-full shadow-xl">
            <p className="text-sm text-gray-800 dark:text-gray-200 mb-4">
              Excluir definitivamente o termo “{excluirTarget.nome}”? Só é permitido se não houver documentos
              de atendimento. Prefira arquivar quando houver histórico.
            </p>
            <div className="flex justify-end gap-2">
              <button type="button" className="px-3 py-1.5 text-sm" onClick={() => setExcluirTarget(null)}>
                Cancelar
              </button>
              <button
                type="button"
                className="px-3 py-1.5 text-sm rounded-lg bg-red-600 text-white"
                onClick={() => void confirmarExcluir()}
              >
                Excluir
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}
