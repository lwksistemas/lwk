import { useCallback, useEffect, useState } from "react";
import { ClinicaBelezaAPI, type LocalAtendimentoItem } from "@/lib/clinica-beleza-api";
import { extractLocaisAtendimentoError } from "./locais-atendimento-utils";

export function useLocaisAtendimento(open: boolean) {
  const [locais, setLocais] = useState<LocalAtendimentoItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [isCreating, setIsCreating] = useState(false);
  const [formNome, setFormNome] = useState("");
  const [error, setError] = useState("");

  const loadLocais = useCallback(async () => {
    setLoading(true);
    try {
      const data = await ClinicaBelezaAPI.locaisAtendimento.list();
      setLocais(Array.isArray(data) ? data : []);
    } catch {
      setError("Erro ao carregar locais de atendimento.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (open) {
      void loadLocais();
      setIsCreating(false);
      setEditingId(null);
      setFormNome("");
      setError("");
    }
  }, [open, loadLocais]);

  const resetForm = () => {
    setFormNome("");
    setEditingId(null);
    setIsCreating(false);
    setError("");
  };

  const startEdit = (local: LocalAtendimentoItem) => {
    setIsCreating(false);
    setEditingId(local.id);
    setFormNome(local.nome);
    setError("");
  };

  const startNew = () => {
    setEditingId(null);
    setFormNome("");
    setIsCreating(true);
    setError("");
  };

  const handleSave = async () => {
    const nome = formNome.trim();

    if (!nome) {
      setError("O nome do local é obrigatório.");
      return;
    }

    setSaving(true);
    setError("");
    try {
      if (editingId) {
        await ClinicaBelezaAPI.locaisAtendimento.update(editingId, { nome });
      } else {
        await ClinicaBelezaAPI.locaisAtendimento.create({ nome });
      }
      resetForm();
      await loadLocais();
    } catch (err) {
      setError(extractLocaisAtendimentoError(err, "Erro ao salvar local de atendimento."));
    } finally {
      setSaving(false);
    }
  };

  const handleSetPadrao = async (id: number) => {
    try {
      await ClinicaBelezaAPI.locaisAtendimento.update(id, { is_padrao: true });
      await loadLocais();
    } catch (err) {
      setError(extractLocaisAtendimentoError(err, "Erro ao definir padrão."));
    }
  };

  const handleDelete = async (id: number) => {
    if (!confirm("Deseja realmente excluir este local de atendimento?")) return;
    try {
      await ClinicaBelezaAPI.locaisAtendimento.delete(id);
      if (editingId === id) resetForm();
      await loadLocais();
    } catch (err) {
      setError(extractLocaisAtendimentoError(err, "Erro ao excluir local de atendimento."));
    }
  };

  const formBusy = isCreating || editingId !== null;

  return {
    locais,
    loading,
    saving,
    editingId,
    isCreating,
    formNome,
    error,
    formBusy,
    setFormNome,
    resetForm,
    startEdit,
    startNew,
    handleSave,
    handleSetPadrao,
    handleDelete,
  };
}
