"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { AlertTriangle, UserRound } from "lucide-react";
import { PacienteAvatar } from "@/components/clinica-beleza/PacienteAvatar";
import { tipoAlertaAlergia } from "./prontuario-utils";

export type ProntuarioPacienteHeaderData = {
  id: number;
  nome: string;
  foto_url?: string | null;
  telefone?: string | null;
  phone?: string | null;
  data_nascimento?: string | null;
  birth_date?: string | null;
  created_at?: string | null;
};

type Props = {
  slug: string;
  paciente: ProntuarioPacienteHeaderData | null;
  loading?: boolean;
  alergiasTexto?: string | null;
  /** Baixar PDF e Protocolo personalizado, na mesma linha do nome. */
  acoes?: ReactNode;
};

export function ProntuarioPacienteHeader({
  slug,
  paciente,
  loading = false,
  alergiasTexto,
  acoes,
}: Props) {
  const nome = paciente?.nome || "Paciente";
  const alertaAlergia = tipoAlertaAlergia(alergiasTexto);
  const cadastroHref = paciente?.id
    ? `/loja/${slug}/clinica-beleza/pacientes/${paciente.id}`
    : `/loja/${slug}/clinica-beleza/pacientes`;

  if (loading && !paciente) {
    return (
      <div className="animate-pulse rounded-xl border border-gray-200 bg-white px-3 py-2 dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-full bg-gray-200 dark:bg-neutral-700" />
          <div className="h-5 w-48 rounded bg-gray-200 dark:bg-neutral-700" />
        </div>
      </div>
    );
  }

  return (
    <section>
      <div className="flex flex-wrap items-center gap-2 lg:flex-nowrap">
        <PacienteAvatar fotoUrl={paciente?.foto_url} name={nome} size="md" className="shrink-0" />
        <h2 className="min-w-0 truncate text-base font-bold tracking-tight text-gray-900 dark:text-gray-50 sm:text-lg">
          {nome}
        </h2>
        {acoes ? <div className="flex flex-wrap items-center gap-2">{acoes}</div> : null}
        <Link
          href={cadastroHref}
          className="ms-auto inline-flex min-h-9 shrink-0 items-center justify-center gap-1.5 rounded-xl border border-gray-200 bg-white px-3 text-sm font-semibold transition hover:bg-gray-50 dark:border-neutral-700 dark:bg-neutral-900 dark:hover:bg-neutral-800"
          style={{ color: "var(--cb-primary, #8B3D52)" }}
        >
          <UserRound className="h-4 w-4" />
          Cadastro
        </Link>
      </div>

      {alertaAlergia ? (
        <p
          className={`mt-2 truncate text-xs font-medium ${
            alertaAlergia.tipo === "alerta"
              ? "text-amber-800 dark:text-amber-200"
              : "text-emerald-800 dark:text-emerald-200"
          }`}
          title={alertaAlergia.texto}
        >
          <AlertTriangle className="mr-1 inline h-3.5 w-3.5" aria-hidden />
          {alertaAlergia.tipo === "alerta" ? "Alergia: " : "Alergias: "}
          {alertaAlergia.texto}
        </p>
      ) : null}
    </section>
  );
}
