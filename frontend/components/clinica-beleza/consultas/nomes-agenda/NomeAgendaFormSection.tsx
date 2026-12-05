import { Loader2 } from "lucide-react";
import type { ModoCobrancaTipo } from "./nomes-agenda-utils";
import { taxaParaCampo } from "./nomes-agenda-utils";

const CAMPO =
  "mt-1 w-full px-3 py-2 rounded-lg border border-gray-300 dark:border-neutral-600 bg-white dark:bg-neutral-800 text-sm disabled:opacity-70";

export function NomeAgendaFormSection({
  formNome,
  nomeTravado,
  modo,
  formCobra,
  formValor,
  formJunto,
  formPadrao,
  editingId,
  saving,
  onNomeChange,
  onCobraChange,
  onValorChange,
  onJuntoChange,
  onPadraoChange,
  onSave,
  onCancel,
}: {
  formNome: string;
  nomeTravado: boolean;
  modo: ModoCobrancaTipo;
  formCobra: boolean;
  formValor: string;
  formJunto: boolean;
  formPadrao: boolean;
  editingId: number | null;
  saving: boolean;
  onNomeChange: (v: string) => void;
  onCobraChange: (v: boolean) => void;
  onValorChange: (v: string) => void;
  onJuntoChange: (v: boolean) => void;
  onPadraoChange: (v: boolean) => void;
  onSave: () => void;
  onCancel: () => void;
}) {
  return (
    <div className="mb-4 p-3 rounded-lg border border-gray-200 dark:border-neutral-700 space-y-3">
      <label className="block text-xs font-medium text-gray-600 dark:text-gray-400">
        Nome do tipo de agenda
        <input
          type="text"
          value={formNome}
          disabled={nomeTravado}
          onChange={(e) => onNomeChange(e.target.value)}
          placeholder="Ex: Avaliação, Atendimento..."
          className={CAMPO}
          autoFocus
        />
      </label>
      {modo === "retorno" ? (
        <p className="text-sm text-gray-600 dark:text-gray-300">Conforme a regra de retorno gratuito.</p>
      ) : null}
      {modo === "contrato" ? (
        <p className="text-sm text-gray-600 dark:text-gray-300">Conforme o valor contratado. Esta tela não cria outra taxa.</p>
      ) : null}
      {modo === "taxa" ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-3">
          <fieldset className="space-y-2 min-w-0">
            <legend className="text-xs font-medium text-gray-600 dark:text-gray-400">Cobrar taxa de atendimento</legend>
            <div className="flex gap-3 text-sm text-gray-800 dark:text-gray-200">
              <label className="inline-flex items-center gap-1.5">
                <input type="radio" checked={formCobra} onChange={() => onCobraChange(true)} />
                Sim
              </label>
              <label className="inline-flex items-center gap-1.5">
                <input type="radio" checked={!formCobra} onChange={() => onCobraChange(false)} />
                Não
              </label>
            </div>
          </fieldset>
          {formCobra ? (
            <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 min-w-0">
              Valor da taxa (R$)
              <input
                type="text"
                inputMode="decimal"
                value={formValor}
                onChange={(e) => onValorChange(e.target.value)}
                onBlur={() => onValorChange(taxaParaCampo(formValor))}
                placeholder="0,00"
                className={`${CAMPO} tabular-nums`}
              />
            </label>
          ) : (
            <p className="text-sm text-gray-600 dark:text-gray-300 sm:pt-5">
              Sem taxa. Os procedimentos continuam sendo cobrados.
            </p>
          )}
          {formCobra ? (
            <fieldset className="space-y-2 min-w-0">
              <legend className="text-xs font-medium text-gray-600 dark:text-gray-400">
                Cobrar taxa junto com o procedimento
              </legend>
              <div className="flex gap-3 text-sm text-gray-800 dark:text-gray-200">
                <label className="inline-flex items-center gap-1.5">
                  <input type="radio" checked={formJunto} onChange={() => onJuntoChange(true)} />
                  Sim
                </label>
                <label className="inline-flex items-center gap-1.5">
                  <input type="radio" checked={!formJunto} onChange={() => onJuntoChange(false)} />
                  Não
                </label>
              </div>
            </fieldset>
          ) : null}
          <label className={`inline-flex items-center gap-2 text-sm text-gray-700 dark:text-gray-300 ${formCobra ? "sm:pt-5" : ""}`}>
            <input type="checkbox" checked={formPadrao} onChange={(e) => onPadraoChange(e.target.checked)} />
            Definir como padrão
          </label>
        </div>
      ) : (
        <label className="inline-flex items-center gap-2 text-sm text-gray-700 dark:text-gray-300">
          <input type="checkbox" checked={formPadrao} onChange={(e) => onPadraoChange(e.target.checked)} />
          Definir como padrão
        </label>
      )}
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={onSave}
          disabled={saving}
          className="flex items-center gap-1.5 px-3 py-1.5 text-white rounded-lg text-sm font-medium disabled:opacity-50"
          style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
        >
          {saving ? <Loader2 size={14} className="animate-spin" /> : null}
          {editingId ? "Salvar" : "Adicionar"}
        </button>
        <button type="button" onClick={onCancel} className="px-3 py-1.5 text-sm text-gray-600 dark:text-gray-400">
          Cancelar
        </button>
      </div>
    </div>
  );
}
