"use client";

import Link from "next/link";
import {
  AlertTriangle,
  CalendarDays,
  ClipboardList,
  Phone,
  UserRound,
} from "lucide-react";
import { PacienteAvatar } from "@/components/clinica-beleza/PacienteAvatar";
import { formatTelefone } from "@/lib/format-br";
import {
  calcularIdadeAnos,
  formatarDataCurtaBr,
  formatarDataHoraBr,
  tipoAlertaAlergia,
} from "./prontuario-utils";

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
  compact?: boolean;
  totalAtendimentos: number;
  ultimoAtendimentoEm?: string | null;
  proximoAtendimentoEm?: string | null;
  alergiasTexto?: string | null;
};

function MetaItem({
  icon: Icon,
  label,
  value,
}: {
  icon: typeof Phone;
  label: string;
  value: string;
}) {
  return (
    <div className="min-w-0">
      <p className="flex items-center gap-1 text-[11px] font-medium uppercase tracking-wide text-gray-500 dark:text-gray-400">
        <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden />
        {label}
      </p>
      <p className="mt-0.5 truncate text-sm font-semibold text-gray-900 dark:text-gray-100">
        {value}
      </p>
    </div>
  );
}

export function ProntuarioPacienteHeader({
  slug,
  paciente,
  loading = false,
  compact = false,
  totalAtendimentos,
  ultimoAtendimentoEm,
  proximoAtendimentoEm,
  alergiasTexto,
}: Props) {
  const nome = paciente?.nome || "Paciente";
  const telefoneRaw = paciente?.telefone || paciente?.phone || "";
  const telefone = telefoneRaw ? formatTelefone(telefoneRaw) : "";
  const nasc = paciente?.data_nascimento || paciente?.birth_date || null;
  const idade = calcularIdadeAnos(nasc);
  const cadastro = formatarDataCurtaBr(paciente?.created_at);
  const ultimo = formatarDataCurtaBr(ultimoAtendimentoEm);
  const proximo = formatarDataHoraBr(proximoAtendimentoEm);
  const alertaAlergia = tipoAlertaAlergia(alergiasTexto);
  const cadastroHref = paciente?.id
    ? `/loja/${slug}/clinica-beleza/pacientes/${paciente.id}`
    : `/loja/${slug}/clinica-beleza/pacientes`;

  if (loading && !paciente) {
    return (
      <div className="animate-pulse rounded-2xl border border-gray-200 bg-white p-4 dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex gap-4">
          <div className="h-14 w-14 rounded-full bg-gray-200 dark:bg-neutral-700" />
          <div className="flex-1 space-y-2">
            <div className="h-5 w-48 rounded bg-gray-200 dark:bg-neutral-700" />
            <div className="h-4 w-72 rounded bg-gray-100 dark:bg-neutral-800" />
          </div>
        </div>
      </div>
    );
  }

  if (compact) {
    return (
      <section className="rounded-xl border border-gray-200/90 bg-white px-3 py-2 shadow-sm dark:border-neutral-800 dark:bg-neutral-900">
        <div className="flex items-center gap-3">
          <PacienteAvatar fotoUrl={paciente?.foto_url} name={nome} size="md" />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="truncate text-base font-bold tracking-tight text-gray-900 dark:text-gray-50 sm:text-lg">
                {nome}
              </h2>
              {idade != null ? (
                <span className="rounded-full bg-gray-100 px-2 py-0.5 text-[11px] font-semibold text-gray-700 dark:bg-neutral-800 dark:text-gray-200">
                  {idade} {idade === 1 ? "ano" : "anos"}
                </span>
              ) : null}
            </div>
            {alertaAlergia ? (
              <p
                className={`mt-1 truncate text-[11px] font-medium ${
                  alertaAlergia.tipo === "alerta"
                    ? "text-amber-800 dark:text-amber-200"
                    : "text-emerald-800 dark:text-emerald-200"
                }`}
                title={alertaAlergia.texto}
              >
                <AlertTriangle className="mr-1 inline h-3 w-3" aria-hidden />
                {alertaAlergia.tipo === "alerta" ? "Alergia: " : "Alergias: "}
                {alertaAlergia.texto}
              </p>
            ) : null}
          </div>
          <Link
            href={cadastroHref}
            className="inline-flex min-h-9 shrink-0 items-center justify-center gap-1.5 rounded-full border border-gray-200 bg-white px-3 text-xs font-semibold text-gray-800 transition hover:bg-gray-50 dark:border-neutral-700 dark:bg-neutral-900 dark:text-gray-100 dark:hover:bg-neutral-800"
            style={{ color: "var(--cb-primary, #8B3D52)" }}
          >
            <UserRound className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Cadastro</span>
          </Link>
        </div>
      </section>
    );
  }

  return (
    <section className="rounded-2xl border border-gray-200/90 bg-white p-4 shadow-sm dark:border-neutral-800 dark:bg-neutral-900 sm:p-5">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex min-w-0 items-start gap-3 sm:gap-4">
          <PacienteAvatar fotoUrl={paciente?.foto_url} name={nome} size="lg" />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="truncate text-xl font-bold tracking-tight text-gray-900 dark:text-gray-50 sm:text-2xl">
                {nome}
              </h2>
              {idade != null ? (
                <span className="rounded-full bg-gray-100 px-2.5 py-0.5 text-xs font-semibold text-gray-700 dark:bg-neutral-800 dark:text-gray-200">
                  {idade} {idade === 1 ? "ano" : "anos"}
                </span>
              ) : null}
            </div>

            <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-5">
              <MetaItem
                icon={Phone}
                label="Telefone"
                value={telefone || "Não informado"}
              />
              <MetaItem
                icon={CalendarDays}
                label="Cadastro"
                value={cadastro || "Não informado"}
              />
              <MetaItem
                icon={CalendarDays}
                label="Último atendimento"
                value={ultimo || "Sem atendimentos"}
              />
              <MetaItem
                icon={CalendarDays}
                label="Próximo atendimento"
                value={proximo || "Sem agendamento"}
              />
              <MetaItem
                icon={ClipboardList}
                label="Atendimentos realizados"
                value={String(totalAtendimentos)}
              />
            </div>

            {alertaAlergia ? (
              <div
                className={`mt-3 flex items-start gap-2 rounded-xl border px-3 py-2 text-sm ${
                  alertaAlergia.tipo === "alerta"
                    ? "border-amber-200 bg-amber-50 text-amber-950 dark:border-amber-900/60 dark:bg-amber-950/40 dark:text-amber-100"
                    : "border-emerald-200 bg-emerald-50 text-emerald-900 dark:border-emerald-900/50 dark:bg-emerald-950/30 dark:text-emerald-100"
                }`}
              >
                <AlertTriangle
                  className={`mt-0.5 h-4 w-4 shrink-0 ${
                    alertaAlergia.tipo === "alerta" ? "text-amber-600" : "text-emerald-600"
                  }`}
                />
                <div className="min-w-0">
                  <p className="text-[11px] font-semibold uppercase tracking-wide opacity-80">
                    {alertaAlergia.tipo === "alerta" ? "Alergia registrada" : "Alergias"}
                  </p>
                  <p className="break-words font-medium">{alertaAlergia.texto}</p>
                </div>
              </div>
            ) : null}
          </div>
        </div>

        <Link
          href={cadastroHref}
          className="inline-flex min-h-10 shrink-0 items-center justify-center gap-2 rounded-full border border-gray-200 bg-white px-4 text-sm font-semibold text-gray-800 transition hover:bg-gray-50 dark:border-neutral-700 dark:bg-neutral-900 dark:text-gray-100 dark:hover:bg-neutral-800"
          style={{ color: "var(--cb-primary, #8B3D52)" }}
        >
          <UserRound className="h-4 w-4" />
          Abrir cadastro
        </Link>
      </div>
    </section>
  );
}
