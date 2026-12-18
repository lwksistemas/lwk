"use client";

import { useEffect } from "react";
import { useParams } from "next/navigation";
import { PrefetchClinicaAgenda } from "@/hooks/clinica-beleza/agenda-data/PrefetchClinicaAgenda";
import { registrarSincronizacaoAoVoltarOnline } from "@/lib/offline-sync";

/** Agenda e fila offline da clínica. Só entra nas telas da clínica, não no layout dos outros apps. */
export function EfeitosDaClinica() {
  const slug = (useParams().slug as string) || "";

  useEffect(() => {
    registrarSincronizacaoAoVoltarOnline();
  }, []);

  return <PrefetchClinicaAgenda slug={slug} />;
}
