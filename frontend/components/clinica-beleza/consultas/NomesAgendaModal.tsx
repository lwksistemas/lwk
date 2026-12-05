"use client";

import { CalendarDays, Loader2, Plus } from "lucide-react";
import { ClinicaBelezaPortraitModal } from "@/components/clinica-beleza/ClinicaBelezaPortraitModal";
import { isTipoAgendaSistema } from "@/lib/clinica-beleza-tipo-agenda";
import { NomeAgendaFormSection } from "./nomes-agenda/NomeAgendaFormSection";
import { modoCobrancaTipo } from "./nomes-agenda/nomes-agenda-utils";
import { NomeAgendaListItem } from "./nomes-agenda/NomeAgendaListItem";
import { useNomesAgenda } from "./nomes-agenda/useNomesAgenda";

interface NomesAgendaModalProps {
  open: boolean;
  onClose: () => void;
}

export function NomesAgendaModal({ open, onClose }: NomesAgendaModalProps) {
  const {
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
  } = useNomesAgenda(open);
  const editando = nomes.find((item) => item.id === editingId);
  const modo = modoCobrancaTipo(editando?.nome || formNome);
  const nomeTravado = Boolean(editando && isTipoAgendaSistema(editando.nome));

  return (
    <ClinicaBelezaPortraitModal
      open={open}
      onClose={onClose}
      layout="landscape"
      title="Tipos de agenda"
      subtitle="Consulta, Retorno, Pacote e Protocolo já vêm no sistema. A taxa fica neste cadastro."
      icon={<CalendarDays size={20} style={{ color: "var(--cb-primary, #8B3D52)" }} className="shrink-0 mt-0.5" />}
      footer={
        <div className="flex justify-between gap-2">
          {!formBusy && (
            <button
              type="button"
              onClick={startNew}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium text-white"
              style={{ backgroundColor: 'var(--cb-primary, #8B3D52)' }}
            >
              <Plus size={14} />
              Novo tipo
            </button>
          )}
          <button
            type="button"
            onClick={onClose}
            className="px-3 py-1.5 rounded-lg text-sm font-medium text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-neutral-800 ml-auto"
          >
            Fechar
          </button>
        </div>
      }
    >
      {error && (
        <div className="mb-3 p-3 rounded-lg bg-red-50 dark:bg-red-900/20 text-red-600 dark:text-red-400 text-sm">
          {error}
        </div>
      )}

      {showForm && (
        <NomeAgendaFormSection
          formNome={formNome}
          nomeTravado={nomeTravado}
          modo={modo}
          formCobra={formCobra}
          formValor={formValor}
          formJunto={formJunto}
          formPadrao={formPadrao}
          editingId={editingId}
          saving={saving}
          onNomeChange={setFormNome}
          onCobraChange={setFormCobra}
          onValorChange={setFormValor}
          onJuntoChange={setFormJunto}
          onPadraoChange={setFormPadrao}
          onSave={() => void handleSave()}
          onCancel={resetForm}
        />
      )}

      {loading ? (
        <div className="text-center py-8 text-gray-500">
          <Loader2 size={24} className="animate-spin mx-auto mb-2" />
          Carregando...
        </div>
      ) : nomes.length === 0 && !isCreating ? (
        <p className="text-center text-gray-500 text-sm py-8">Nenhum nome cadastrado.</p>
      ) : (
        <ul className="space-y-2">
          {nomes.map((item) => (
            <NomeAgendaListItem
              key={item.id}
              item={item}
              isEditing={editingId === item.id}
              formBusy={formBusy}
              onSetPadrao={(id) => void handleSetPadrao(id)}
              onStartEdit={startEdit}
              onDelete={(id) => void handleDelete(id)}
            />
          ))}
        </ul>
      )}
    </ClinicaBelezaPortraitModal>
  );
}
