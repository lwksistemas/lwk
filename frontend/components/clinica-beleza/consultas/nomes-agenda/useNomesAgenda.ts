import { useCallback, useEffect, useState } from "react";
import { ClinicaBelezaAPI, type NomeAgendaItem } from "@/lib/clinica-beleza-api";
import { isTipoAgendaSistema } from "@/lib/clinica-beleza-tipo-agenda";
import { extractNomesAgendaError, modoCobrancaTipo } from "./nomes-agenda-utils";

export function useNomesAgenda(open: boolean) {
  const [nomes, setNomes] = useState<NomeAgendaItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [isCreating, setIsCreating] = useState(false);
  const [formNome, setFormNome] = useState("");
  const [formCobra, setFormCobra] = useState(true);
  const [formValor, setFormValor] = useState("");
  const [formJunto, setFormJunto] = useState(true);
  const [formPadrao, setFormPadrao] = useState(false);
  const [error, setError] = useState("");

  const loadNomes = useCallback(async () => {
    setLoading(true);
    try {
      const data = await ClinicaBelezaAPI.nomesAgenda.list();
      setNomes(Array.isArray(data) ? data : []);
    } catch {
      setError("Erro ao carregar tipos de agenda.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (open) {
      void loadNomes();
      setIsCreating(false);
      setEditingId(null);
      setFormNome("");
      setFormCobra(true);
      setFormValor("");
      setFormJunto(true);
      setFormPadrao(false);
      setError("");
    }
  }, [open, loadNomes]);

  const resetForm = () => {
    setFormNome("");
    setFormCobra(true);
    setFormValor("");
    setFormJunto(true);
    setFormPadrao(false);
    setEditingId(null);
    setIsCreating(false);
    setError("");
  };

  const startNew = () => {
    setEditingId(null);
    setFormNome("");
    setFormCobra(true);
    setFormValor("");
    setFormJunto(true);
    setFormPadrao(false);
    setIsCreating(true);
    setError("");
  };

  const startEdit = (item: NomeAgendaItem) => {
    setIsCreating(false);
    setEditingId(item.id);
    setFormNome(item.nome);
    setFormCobra(item.cobra_taxa !== false);
    setFormValor(item.valor_taxa === null || item.valor_taxa === undefined ? "" : String(item.valor_taxa));
    setFormJunto(item.cobra_taxa_com_procedimento !== false);
    setFormPadrao(Boolean(item.is_padrao));
    setError("");
  };

  const handleSave = async () => {
    const nome = formNome.trim();
    if (!nome) {
      setError("O tipo de agenda é obrigatório.");
      return;
    }
    const modo = modoCobrancaTipo(nome);
    const valor = formValor.trim().replace(",", ".");
    if (modo === "taxa" && formCobra && (valor === "" || Number.isNaN(Number(valor)) || Number(valor) < 0)) {
      setError("Informe o valor da taxa, zero ou maior.");
      return;
    }
    const payload = modo === "taxa"
      ? {
          nome,
          is_padrao: formPadrao,
          cobra_taxa: formCobra,
          valor_taxa: formCobra ? valor : "0",
          cobra_taxa_com_procedimento: formCobra ? formJunto : false,
        }
      : { nome, is_padrao: formPadrao };
    setSaving(true);
    setError("");
    try {
      if (editingId) {
        const atual = nomes.find((item) => item.id === editingId);
        const corpo = atual && isTipoAgendaSistema(atual.nome) ? { ...payload, nome: atual.nome } : payload;
        await ClinicaBelezaAPI.nomesAgenda.update(editingId, corpo);
      } else {
        await ClinicaBelezaAPI.nomesAgenda.create(payload);
      }
      resetForm();
      await loadNomes();
    } catch (err) {
      setError(extractNomesAgendaError(err, "Erro ao salvar tipo de agenda."));
    } finally {
      setSaving(false);
    }
  };

  const handleSetPadrao = async (id: number) => {
    try {
      await ClinicaBelezaAPI.nomesAgenda.update(id, { is_padrao: true });
      await loadNomes();
    } catch (err) {
      setError(extractNomesAgendaError(err, "Erro ao definir padrão."));
    }
  };

  const handleDelete = async (id: number) => {
    const item = nomes.find((n) => n.id === id);
    if (item && isTipoAgendaSistema(item.nome)) {
      setError("Consulta, Retorno, Protocolo e Pacote são tipos padrão do sistema e não podem ser removidos.");
      return;
    }
    if (!confirm("Deseja excluir este tipo de agenda?")) return;
    try {
      await ClinicaBelezaAPI.nomesAgenda.delete(id);
      if (editingId === id) resetForm();
      await loadNomes();
    } catch (err) {
      setError(extractNomesAgendaError(err, "Erro ao excluir."));
    }
  };

  const formBusy = isCreating || editingId !== null;
  const showForm = isCreating || editingId !== null;

  return {
    nomes,
    loading,
    saving,
    editingId,
    isCreating,
    formNome,
    formCobra,
    formValor,
    formJunto,
    formPadrao,
    error,
    formBusy,
    showForm,
    setFormNome,
    setFormCobra,
    setFormValor,
    setFormJunto,
    setFormPadrao,
    resetForm,
    startNew,
    startEdit,
    handleSave,
    handleSetPadrao,
    handleDelete,
  };
}
