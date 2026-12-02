import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import {
  ClinicaBelezaAPI,
  type TermoConsentimentoSecao,
  type TermoConsentimentoTipo,
  type TermoConsentimentoVersaoItem,
} from "@/lib/clinica-beleza-api";
import { buildTermoListaPath, novaSecao } from "./termos-consentimento-utils";

export interface ProcedimentoOpcaoTermo {
  id: number;
  nome: string;
  termo_template?: number | null;
  categoria?: string | null;
  categoria_nome?: string | null;
}

export type MomentoBloqueioTermo = "nenhum" | "realizar_procedimento";

export interface TermoFormState {
  nome: string;
  tipo: TermoConsentimentoTipo;
  introducao: string;
  conteudo: string;
  secoes: TermoConsentimentoSecao[];
  procedimentoIds: number[];
  obrigatorio: boolean;
  exigeAssinaturaPaciente: boolean;
  exigeAssinaturaProfissional: boolean;
  momentoBloqueio: MomentoBloqueioTermo;
}

const emptyForm: TermoFormState = {
  nome: "",
  tipo: "interativo",
  introducao: "",
  conteudo: "",
  secoes: [novaSecao()],
  procedimentoIds: [],
  obrigatorio: false,
  exigeAssinaturaPaciente: true,
  exigeAssinaturaProfissional: true,
  momentoBloqueio: "nenhum",
};

function mensagemErroApi(err: unknown): string {
  if (!err || typeof err !== "object") {
    return "Não foi possível salvar. Verifique os campos e tente de novo.";
  }
  const data = err as Record<string, unknown>;
  for (const key of ["procedimento_ids", "procedimento_id", "error", "detail"]) {
    const val = data[key];
    if (Array.isArray(val) && val[0]) return String(val[0]);
    if (typeof val === "string" && val.trim()) return val;
  }
  return "Não foi possível salvar. Verifique os campos e tente de novo.";
}

export function useTermoConsentimentoForm() {
  const params = useParams();
  const router = useRouter();
  const searchParams = useSearchParams();
  const slug = params.slug as string;
  const editId = Number(searchParams.get("id") || 0) || null;
  const isEditing = editId !== null;

  const [form, setForm] = useState<TermoFormState>(emptyForm);
  const [procedimentos, setProcedimentos] = useState<ProcedimentoOpcaoTermo[]>([]);
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [versaoAtual, setVersaoAtual] = useState<number | null>(null);
  const [versoes, setVersoes] = useState<TermoConsentimentoVersaoItem[]>([]);
  const [showHistorico, setShowHistorico] = useState(false);
  const [previewing, setPreviewing] = useState(false);
  const [baixandoVersao, setBaixandoVersao] = useState<number | null>(null);
  const [visualizandoVersao, setVisualizandoVersao] = useState<number | null>(null);
  const [versaoDetalhe, setVersaoDetalhe] = useState<TermoConsentimentoVersaoItem | null>(null);

  useEffect(() => {
    ClinicaBelezaAPI.procedures
      .list({ active: true, all: 1 })
      .then((res) => {
        const list = (Array.isArray(res) ? res : []) as ProcedimentoOpcaoTermo[];
        setProcedimentos(list.map((p) => ({
          id: p.id,
          nome: p.nome,
          termo_template: p.termo_template ?? null,
          categoria: (p as { categoria?: string }).categoria ?? null,
          categoria_nome: (p as { categoria_nome?: string }).categoria_nome ?? null,
        })));
      })
      .catch(() => setProcedimentos([]));
  }, []);

  useEffect(() => {
    if (!editId) return;
    setLoading(true);
    ClinicaBelezaAPI.termosConsentimento
      .get(editId)
      .then((t) => {
        const ids =
          t.procedimento_ids?.length
            ? t.procedimento_ids
            : (t.procedimentos || []).map((p) => p.id);
        setForm({
          nome: t.nome || "",
          tipo: t.tipo === "simples" ? "simples" : "interativo",
          introducao: t.introducao || "",
          conteudo: t.conteudo || "",
          secoes: t.secoes?.length ? t.secoes : [novaSecao()],
          procedimentoIds: ids,
          obrigatorio: Boolean(t.obrigatorio),
          exigeAssinaturaPaciente: t.exige_assinatura_paciente !== false,
          exigeAssinaturaProfissional: t.exige_assinatura_profissional !== false,
          momentoBloqueio:
            t.momento_bloqueio === "realizar_procedimento" ? "realizar_procedimento" : "nenhum",
        });
        setVersaoAtual(t.versao_atual?.versao ?? null);
      })
      .catch(() => setError("Não foi possível carregar o termo."))
      .finally(() => setLoading(false));
  }, [editId]);

  const selecionadosSet = useMemo(() => new Set(form.procedimentoIds), [form.procedimentoIds]);

  const procedimentosDisponiveis = useMemo(
    () =>
      procedimentos.filter(
        (p) => !p.termo_template || p.termo_template === editId || selecionadosSet.has(p.id),
      ),
    [procedimentos, editId, selecionadosSet],
  );

  const nomesSelecionados = useMemo(
    () =>
      procedimentos
        .filter((p) => selecionadosSet.has(p.id))
        .map((p) => p.nome),
    [procedimentos, selecionadosSet],
  );

  const set = useCallback(<K extends keyof TermoFormState>(field: K, value: TermoFormState[K]) => {
    setForm((f) => ({ ...f, [field]: value }));
  }, []);

  const patchSecao = useCallback((idx: number, patch: Partial<TermoConsentimentoSecao>) => {
    setForm((f) => ({
      ...f,
      secoes: f.secoes.map((s, i) => (i === idx ? { ...s, ...patch } : s)),
    }));
  }, []);

  const addSecao = useCallback(() => {
    setForm((f) => ({ ...f, secoes: [...f.secoes, novaSecao()] }));
  }, []);

  const removeSecao = useCallback((idx: number) => {
    setForm((f) => ({ ...f, secoes: f.secoes.filter((_, i) => i !== idx) }));
  }, []);

  const voltarLista = useCallback(() => {
    router.push(buildTermoListaPath(slug));
  }, [router, slug]);

  const payloadPreview = useCallback(() => ({
    nome: form.nome.trim() || "Pré-visualização",
    tipo: form.tipo,
    introducao: form.introducao,
    conteudo: form.conteudo,
    secoes: form.tipo === "interativo" ? form.secoes : [],
    procedimento_nomes: nomesSelecionados.length
      ? nomesSelecionados
      : ["Procedimento exemplo A", "Procedimento exemplo B"],
  }), [form, nomesSelecionados]);

  const visualizarPdf = useCallback(async () => {
    setPreviewing(true);
    setError("");
    try {
      const blob = await ClinicaBelezaAPI.termosConsentimento.previewPdf(payloadPreview());
      const url = URL.createObjectURL(blob);
      window.open(url, "_blank", "noopener,noreferrer");
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch {
      setError("Não foi possível gerar a pré-visualização do PDF.");
    } finally {
      setPreviewing(false);
    }
  }, [payloadPreview]);

  const abrirHistorico = useCallback(async () => {
    if (!editId) return;
    setError("");
    try {
      const data = await ClinicaBelezaAPI.termosConsentimento.listVersoes(editId);
      setVersoes(data.results || []);
      setVersaoAtual(data.versao_atual ?? null);
      setShowHistorico(true);
    } catch {
      setError("Não foi possível carregar o histórico de versões.");
    }
  }, [editId]);

  const verConteudoVersao = useCallback(async (versao: number) => {
    if (!editId) return;
    setVisualizandoVersao(versao);
    setError("");
    try {
      const detalhe = await ClinicaBelezaAPI.termosConsentimento.getVersao(editId, versao);
      setVersaoDetalhe(detalhe);
    } catch {
      setError("Não foi possível carregar o conteúdo desta versão.");
    } finally {
      setVisualizandoVersao(null);
    }
  }, [editId]);

  const baixarPdfVersao = useCallback(async (versao: number) => {
    if (!editId) return;
    setBaixandoVersao(versao);
    setError("");
    try {
      const { blob, filename } = await ClinicaBelezaAPI.termosConsentimento.downloadVersaoPdf(
        editId,
        versao,
      );
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename || `Modelo_termo_v${versao}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch {
      setError("Não foi possível baixar o PDF desta versão.");
    } finally {
      setBaixandoVersao(null);
    }
  }, [editId]);

  const salvar = useCallback(async () => {
    if (!form.nome.trim()) {
      setError("Informe o nome do termo.");
      return;
    }
    if (form.procedimentoIds.length === 0) {
      setError("Selecione ao menos um procedimento vinculado.");
      return;
    }
    setSaving(true);
    setError("");
    const momento =
      form.obrigatorio && form.momentoBloqueio === "nenhum"
        ? "realizar_procedimento"
        : form.momentoBloqueio;
    const payload = {
      nome: form.nome.trim(),
      tipo: form.tipo,
      introducao: form.introducao,
      conteudo: form.conteudo,
      secoes: form.tipo === "interativo" ? form.secoes : [],
      is_active: true,
      procedimento_ids: form.procedimentoIds,
      obrigatorio: form.obrigatorio,
      exige_assinatura_paciente: form.exigeAssinaturaPaciente,
      exige_assinatura_profissional: form.exigeAssinaturaProfissional,
      momento_bloqueio: form.obrigatorio ? momento : "nenhum",
    };
    try {
      if (isEditing && editId) {
        const updated = await ClinicaBelezaAPI.termosConsentimento.update(editId, payload);
        setVersaoAtual(updated.versao_atual?.versao ?? null);
        voltarLista();
      } else {
        await ClinicaBelezaAPI.termosConsentimento.create(payload);
        voltarLista();
      }
    } catch (err) {
      setError(mensagemErroApi(err));
    } finally {
      setSaving(false);
    }
  }, [editId, form, isEditing, voltarLista]);

  return {
    isEditing,
    editId,
    form,
    set,
    procedimentosDisponiveis,
    saving,
    loading,
    error,
    setError,
    voltarLista,
    salvar,
    patchSecao,
    addSecao,
    removeSecao,
    versaoAtual,
    versoes,
    showHistorico,
    setShowHistorico,
    abrirHistorico,
    visualizarPdf,
    previewing,
    verConteudoVersao,
    baixarPdfVersao,
    baixandoVersao,
    visualizandoVersao,
    versaoDetalhe,
    setVersaoDetalhe,
  };
}
