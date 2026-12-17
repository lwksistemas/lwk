"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { AlertTriangle, Plus, UserRound } from "lucide-react";
import { PacienteAvatar } from "@/components/clinica-beleza/PacienteAvatar";
import { formatCodigoCliente } from "@/lib/codigo-cliente";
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
  /** Baixar PDF e Pacotes e protocolos, na mesma linha do nome. */
  acoes?: ReactNode;
  /** Botão da aba, ao lado de Cadastro. Receita e exame abrem manual ou modelo. */
  acaoCabecalho?:
    | { tipo: "documento"; label: string; onManual: () => void; onModelo: () => void }
    | { tipo: "direto"; label: string; onClick: () => void };
};

function BotaoCabecalho({
  children,
  onClick,
}: {
  children: ReactNode;
  onClick?: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="inline-flex min-h-9 shrink-0 items-center justify-center gap-1.5 rounded-xl border border-gray-200 bg-white px-3 text-sm font-semibold transition hover:bg-gray-50 dark:border-neutral-700 dark:bg-neutral-900 dark:hover:bg-neutral-800"
      style={{ color: "var(--cb-primary, #8B3D52)" }}
    >
      {children}
    </button>
  );
}

function MenuDocumento({
  label,
  onManual,
  onModelo,
}: {
  label: string;
  onManual: () => void;
  onModelo: () => void;
}) {
  const [aberto, setAberto] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!aberto) return;
    const fechar = (event: MouseEvent) => {
      if (!ref.current?.contains(event.target as Node)) setAberto(false);
    };
    document.addEventListener("mousedown", fechar);
    return () => document.removeEventListener("mousedown", fechar);
  }, [aberto]);

  return (
    <div className="relative" ref={ref}>
      <BotaoCabecalho onClick={() => setAberto((v) => !v)}>
        <Plus className="h-4 w-4" />
        {label}
      </BotaoCabecalho>
      {aberto ? (
        <div className="absolute right-0 z-30 mt-1 w-52 overflow-hidden rounded-xl border border-gray-200 bg-white py-1 shadow-lg dark:border-neutral-700 dark:bg-neutral-900">
          <button
            type="button"
            className="block w-full px-3 py-2 text-left text-sm text-gray-800 hover:bg-gray-50 dark:text-gray-100 dark:hover:bg-neutral-800"
            onClick={() => {
              setAberto(false);
              onManual();
            }}
          >
            Digitar manualmente
          </button>
          <button
            type="button"
            className="block w-full px-3 py-2 text-left text-sm text-gray-800 hover:bg-gray-50 dark:text-gray-100 dark:hover:bg-neutral-800"
            onClick={() => {
              setAberto(false);
              onModelo();
            }}
          >
            Usar modelo
          </button>
        </div>
      ) : null}
    </div>
  );
}

export function ProntuarioPacienteHeader({
  slug,
  paciente,
  loading = false,
  alergiasTexto,
  acoes,
  acaoCabecalho,
}: Props) {
  const nome = paciente?.nome || "Paciente";
  const alertaAlergia = tipoAlertaAlergia(alergiasTexto);
  const cadastroHref = paciente?.id
    ? `/loja/${slug}/clinica-beleza/pacientes?id=${paciente.id}`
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
      <div className="flex flex-wrap items-center gap-y-2 lg:flex-nowrap">
        <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-[24px] gap-y-2 lg:flex-nowrap">
          <div className="flex min-w-0 items-center gap-3">
            <PacienteAvatar fotoUrl={paciente?.foto_url} name={nome} size="md" className="shrink-0" />
            <div className="min-w-0">
              <h2
                className="truncate text-base font-bold tracking-tight text-gray-900 dark:text-gray-50 sm:text-lg"
                title={nome}
              >
                {nome}
              </h2>
              {paciente?.id && paciente.id > 0 ? (
                <p className="text-xs font-medium tabular-nums text-gray-500 dark:text-gray-400">
                  {formatCodigoCliente(paciente.id)}
                </p>
              ) : null}
            </div>
          </div>
          {acoes ? (
            <div className="flex shrink-0 flex-wrap items-center gap-[10px]">{acoes}</div>
          ) : null}
        </div>
        <div className="ms-auto flex shrink-0 items-center gap-2 self-center">
          {acaoCabecalho?.tipo === "documento" ? (
            <MenuDocumento
              label={acaoCabecalho.label}
              onManual={acaoCabecalho.onManual}
              onModelo={acaoCabecalho.onModelo}
            />
          ) : null}
          {acaoCabecalho?.tipo === "direto" ? (
            <BotaoCabecalho onClick={acaoCabecalho.onClick}>
              <Plus className="h-4 w-4" />
              {acaoCabecalho.label}
            </BotaoCabecalho>
          ) : null}
          <Link
            href={cadastroHref}
            className="inline-flex min-h-9 shrink-0 items-center justify-center gap-1.5 rounded-xl border border-gray-200 bg-white px-3 text-sm font-semibold transition hover:bg-gray-50 dark:border-neutral-700 dark:bg-neutral-900 dark:hover:bg-neutral-800"
            style={{ color: "var(--cb-primary, #8B3D52)" }}
          >
            <UserRound className="h-4 w-4" />
            Cadastro
          </Link>
        </div>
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
