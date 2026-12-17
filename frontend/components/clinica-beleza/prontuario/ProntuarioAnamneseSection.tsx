"use client";

import { useState } from "react";
import { AlertTriangle, Eye } from "lucide-react";
import { ClinicaBelezaPanel } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import type { ProntuarioAnamneseItem } from "@/lib/clinica-beleza-api";
import {
  extractAnamneseDisplayFields,
  tipoAlertaAlergia,
} from "./prontuario-utils";

function dataCriacao(iso: string | null): string {
  if (!iso) return "—";
  const data = new Date(iso);
  if (Number.isNaN(data.getTime())) return "—";
  return data.toLocaleDateString("pt-BR");
}

interface ProntuarioAnamneseSectionProps {
  anamneses: ProntuarioAnamneseItem[];
}

function FichaAnamnese({ anamnese }: { anamnese: ProntuarioAnamneseItem }) {
  const [completo, setCompleto] = useState(false);

  const fieldsResumo = extractAnamneseDisplayFields(anamnese);
  const fieldsCompletos = extractAnamneseDisplayFields(anamnese, { incluirVazios: true });
  const alertaAlergia = tipoAlertaAlergia(anamnese.alergias);
  const condicoes = String(anamnese.condicoes_clinicas || "").trim();
  const situacao = anamnese.situacao_preenchimento || "Em branco";
  const historica = Boolean(anamnese.cadastro_origem_codigo);
  const codigoOrigem = historica ? anamnese.cadastro_origem_codigo : anamnese.codigo_cadastro;
  const camposExibidos = completo ? fieldsCompletos : fieldsResumo.slice(0, 4);
  const criadaEm = dataCriacao(anamnese.created_at);

  return (
    <article className="rounded-2xl border border-gray-200/90 bg-white p-4 shadow-sm dark:border-neutral-800 dark:bg-neutral-900 sm:p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-sm font-semibold text-gray-900 dark:text-gray-50">
                Anamnese {anamnese.id}
              </h3>
              <span
                className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                  historica
                    ? "bg-orange-50 text-orange-700 dark:bg-orange-900/30 dark:text-orange-300"
                    : "bg-emerald-50 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300"
                }`}
              >
                {historica ? "Histórica" : "Atual"}
              </span>
              <span className="rounded-full bg-gray-100 px-2 py-0.5 text-[11px] font-semibold text-gray-700 dark:bg-neutral-800 dark:text-gray-200">
                {situacao}
              </span>
            </div>
            <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
              Criada em {criadaEm}
              {codigoOrigem ? ` · Origem ${codigoOrigem}` : ""}
              {anamnese.professional_name ? ` · ${anamnese.professional_name}` : ""}
            </p>
            <p className={`mt-1 text-xs ${historica ? "text-orange-800 dark:text-orange-200" : "text-gray-600 dark:text-gray-300"}`}>
              {historica
                ? "Ficha histórica preservada para consulta. Não permite edição."
                : "Ficha atual utilizada nos novos atendimentos."}
            </p>
          </div>
          <button
            type="button"
            onClick={() => setCompleto((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold text-white"
            style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
          >
            <Eye size={14} />
            {completo ? "Recolher" : "Visualizar ficha completa"}
          </button>
        </div>

        {(alertaAlergia || condicoes) && (
          <div className="mt-4 space-y-2">
            {alertaAlergia ? (
              <div
                className={`flex items-start gap-2 rounded-xl border px-3 py-2 text-sm ${
                  alertaAlergia.tipo === "alerta"
                    ? "border-amber-200 bg-amber-50 text-amber-950 dark:border-amber-900/60 dark:bg-amber-950/40 dark:text-amber-100"
                    : "border-emerald-200 bg-emerald-50 text-emerald-900 dark:border-emerald-900/50 dark:bg-emerald-950/30 dark:text-emerald-100"
                }`}
              >
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-wide opacity-80">
                    {alertaAlergia.tipo === "alerta" ? "Alergia registrada" : "Alergias"}
                  </p>
                  <p className="font-medium">{alertaAlergia.texto}</p>
                </div>
              </div>
            ) : null}
            {condicoes ? (
              <div className="flex items-start gap-2 rounded-xl border border-orange-200 bg-orange-50 px-3 py-2 text-sm text-orange-950 dark:border-orange-900/50 dark:bg-orange-950/30 dark:text-orange-100">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-wide opacity-80">
                    Condições clínicas / contraindicações
                  </p>
                  <p className="font-medium whitespace-pre-wrap">{condicoes}</p>
                </div>
              </div>
            ) : null}
          </div>
        )}

        {fieldsResumo.length === 0 && !completo ? (
          <p className="mt-4 text-sm italic text-gray-400 dark:text-gray-500">Sem respostas registradas.</p>
        ) : null}
        <div className="mt-4 space-y-4">
          {camposExibidos.map(({ label, value, vazio }) => (
            <div key={label}>
              <p className="mb-1 text-xs font-medium uppercase tracking-wide text-gray-500 dark:text-gray-400">
                {label}
              </p>
              <p
                className={`text-sm whitespace-pre-wrap ${
                  vazio
                    ? "italic text-gray-400 dark:text-gray-500"
                    : "text-gray-700 dark:text-gray-300"
                }`}
              >
                {value}
              </p>
            </div>
          ))}
        </div>
    </article>
  );
}

/**
 * O prontuário lista cada ficha clínica. A unificação traz a anamnese do outro
 * cadastro sem misturar as respostas.
 */
export function ProntuarioAnamneseSection({ anamneses }: ProntuarioAnamneseSectionProps) {
  if (!anamneses.length) {
    return (
      <ClinicaBelezaPanel className="p-12 text-center text-sm text-gray-500 dark:text-gray-400">
        Nenhuma anamnese registrada para este paciente.
      </ClinicaBelezaPanel>
    );
  }

  return (
    <div className="space-y-4">
      <p className="text-xs text-gray-500 dark:text-gray-400">
        Histórico clínico em consulta. O preenchimento e a edição ocorrem no fluxo do atendimento.
        Cada ficha permanece separada.
      </p>
      {anamneses.map((anamnese) => (
        <FichaAnamnese key={anamnese.id} anamnese={anamnese} />
      ))}
    </div>
  );
}
