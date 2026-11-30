"use client";

import { Suspense } from "react";
import { useParams } from "next/navigation";
import { AgendamentoOnlineWizard } from "@/components/agendamento-online-publico/AgendamentoOnlineWizard";

function AgendamentoOnlinePublicoInner() {
  const slug = (useParams()?.slug as string) ?? "";
  return <AgendamentoOnlineWizard slug={slug} />;
}

/** Página pública (sem login) de agendamento online da clínica. */
export default function AgendamentoOnlinePublicoPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-[100dvh] items-center justify-center bg-pink-50/50 text-sm text-gray-500">
          Carregando agendamento…
        </div>
      }
    >
      <AgendamentoOnlinePublicoInner />
    </Suspense>
  );
}
