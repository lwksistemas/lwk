import { CheckCircle2 } from "lucide-react";

export function ConsultaDetailHeaderActions({
  consultaAtiva,
  onFinalizar,
  onCancelar,
}: {
  consultaAtiva: boolean;
  onFinalizar: () => void;
  onCancelar: () => void;
}) {
  if (!consultaAtiva) return null;

  return (
    <>
      <button
        type="button"
        onClick={onCancelar}
        className="inline-flex items-center gap-1 px-2.5 sm:px-3 py-1.5 rounded-lg text-xs sm:text-sm font-medium border border-red-300 dark:border-red-700 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20"
      >
        <span>Cancelar</span>
      </button>
      <button
        type="button"
        onClick={onFinalizar}
        className="inline-flex items-center gap-1 px-2.5 sm:px-3 py-1.5 rounded-lg text-white text-xs sm:text-sm font-medium"
        style={{ backgroundColor: 'var(--cb-primary, #8B3D52)' }}
      >
        <CheckCircle2 size={15} />
        <span className="hidden sm:inline">Finalizar atendimento</span>
        <span className="sm:hidden">Finalizar</span>
      </button>
    </>
  );
}
