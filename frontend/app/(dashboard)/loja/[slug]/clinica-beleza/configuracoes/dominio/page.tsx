"use client";

import { useParams } from "next/navigation";
import { DominioProprioConfigPage } from "@/components/clinica-beleza/dominio-proprio/DominioProprioConfigPage";

export default function ClinicaBelezaDominioConfigPage() {
  const slug = (useParams()?.slug as string) ?? "";
  return <DominioProprioConfigPage voltarHref={`/loja/${slug}/clinica-beleza/configuracoes`} />;
}
