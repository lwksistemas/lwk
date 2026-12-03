import { useCallback, useEffect, useRef, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api";
import type { TemplateFormState } from "./template-form-page-types";
import {
  buildTemplatesListPath,
  extractTemplateLoadError,
  extractTemplateSaveError,
  parseTemplateEditId,
  validateTemplateForm,
} from "./template-form-page-utils";

const emptyForm: TemplateFormState = {
  nome: "",
  tipo: "receituario",
  descricao: "",
  conteudo: "",
  is_active: true,
};

export function useTemplateFormPage() {
  const params = useParams();
  const router = useRouter();
  const searchParams = useSearchParams();
  const slug = params.slug as string;
  const editIdParam = searchParams.get("id");
  const editId = parseTemplateEditId(editIdParam);
  const isEditing = editId !== null;

  const [form, setForm] = useState<TemplateFormState>(emptyForm);
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewTexto, setPreviewTexto] = useState("");
  const [previewResiduais, setPreviewResiduais] = useState<string[]>([]);
  const [previewLoading, setPreviewLoading] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const selectionRef = useRef<{ start: number; end: number }>({ start: 0, end: 0 });

  useEffect(() => {
    if (editId === null) return;
    setLoading(true);
    setError("");
    ClinicaBelezaAPI.templates
      .get(editId)
      .then((template) => {
        setForm({
          nome: template.nome || "",
          tipo: template.tipo || "receituario",
          descricao: template.descricao || "",
          conteudo: template.conteudo || "",
          is_active: template.is_active !== false,
        });
      })
      .catch((e: { detail?: string; message?: string }) => setError(extractTemplateLoadError(e)))
      .finally(() => setLoading(false));
  }, [editId]);

  const set = useCallback(<K extends keyof TemplateFormState>(field: K, value: TemplateFormState[K]) => {
    setForm((f) => ({ ...f, [field]: value }));
  }, []);

  const voltarLista = useCallback(() => {
    router.push(buildTemplatesListPath(slug));
  }, [router, slug]);

  const rememberSelection = useCallback(() => {
    const el = textareaRef.current;
    if (!el) return;
    selectionRef.current = { start: el.selectionStart, end: el.selectionEnd };
  }, []);

  const inserirNoConteudo = useCallback((texto: string) => {
    setForm((f) => {
      const start = selectionRef.current.start;
      const end = selectionRef.current.end;
      const before = f.conteudo.slice(0, start);
      const after = f.conteudo.slice(end);
      const next = before + texto + after;
      const cursor = start + texto.length;
      queueMicrotask(() => {
        const el = textareaRef.current;
        if (!el) return;
        el.focus();
        el.setSelectionRange(cursor, cursor);
        selectionRef.current = { start: cursor, end: cursor };
      });
      return { ...f, conteudo: next };
    });
  }, []);

  const inserirPlaceholder = useCallback(
    (tag: string) => {
      rememberSelection();
      inserirNoConteudo(tag);
    },
    [inserirNoConteudo, rememberSelection],
  );

  const aplicarMarkdown = useCallback(
    (tipo: "bold" | "italic" | "list") => {
      rememberSelection();
      const { start, end } = selectionRef.current;
      const selected = form.conteudo.slice(start, end) || "texto";
      if (tipo === "bold") inserirNoConteudo(`**${selected}**`);
      else if (tipo === "italic") inserirNoConteudo(`*${selected}*`);
      else inserirNoConteudo(`- ${selected}`);
    },
    [form.conteudo, inserirNoConteudo, rememberSelection],
  );

  const abrirPreview = useCallback(async () => {
    setPreviewOpen(true);
    setPreviewLoading(true);
    setPreviewResiduais([]);
    try {
      const data = await ClinicaBelezaAPI.templates.preview({ conteudo: form.conteudo });
      setPreviewTexto(data.conteudo);
      setPreviewResiduais(data.residuais ?? []);
    } catch {
      setPreviewTexto(form.conteudo);
      setPreviewResiduais([]);
      setError("Não foi possível gerar a prévia. Exibindo o texto bruto.");
    } finally {
      setPreviewLoading(false);
    }
  }, [form.conteudo]);

  const salvar = useCallback(async () => {
    const validationError = validateTemplateForm(form);
    if (validationError) {
      setError(validationError);
      return;
    }
    setSaving(true);
    setError("");
    try {
      try {
        const preview = await ClinicaBelezaAPI.templates.preview({ conteudo: form.conteudo });
        const residuais = preview.residuais ?? [];
        if (residuais.length > 0) {
          const ok = window.confirm(
            `Há campos inválidos ou desconhecidos: ${residuais.join(", ")}.\n\n` +
              "Eles não serão preenchidos automaticamente. Deseja salvar mesmo assim?",
          );
          if (!ok) {
            setSaving(false);
            return;
          }
        }
      } catch {
        // prévia indisponível não bloqueia o salvamento
      }
      const payload = {
        nome: form.nome.trim(),
        tipo: form.tipo,
        descricao: form.descricao.trim(),
        conteudo: form.conteudo,
        is_active: form.is_active,
      };
      if (isEditing && editId !== null) {
        await ClinicaBelezaAPI.templates.update(editId, payload);
      } else {
        await ClinicaBelezaAPI.templates.create(payload);
      }
      voltarLista();
    } catch (e) {
      setError(extractTemplateSaveError(e));
    } finally {
      setSaving(false);
    }
  }, [editId, form, isEditing, voltarLista]);

  return {
    isEditing,
    form,
    set,
    saving,
    loading,
    error,
    voltarLista,
    salvar,
    inserirPlaceholder,
    aplicarMarkdown,
    textareaRef,
    rememberSelection,
    previewOpen,
    previewTexto,
    previewResiduais,
    previewLoading,
    abrirPreview,
    fecharPreview: () => {
      setPreviewOpen(false);
      setPreviewResiduais([]);
    },
  };
}
