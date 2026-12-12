"use client";

import { BatteryCharging, BatteryLow, BatteryMedium, Watch, Smartphone } from "lucide-react";
import { relativo, type BateriaSaude } from "@/lib/lwk-saude-api";

function Linha({ icone, nome, nivel, carregando, em, minimo }: { icone: React.ReactNode; nome: string; nivel: number | null; carregando: boolean; em: string | null; minimo: number }) {
  if (nivel === null) return null;
  const baixa = !carregando && nivel < minimo;
  const Icone = carregando ? BatteryCharging : nivel < 30 ? BatteryLow : BatteryMedium;
  return (
    <span className={`flex items-center gap-1 ${baixa ? "font-semibold text-red-700" : ""}`} title={`Lido ${relativo(em)}`}>
      {icone}
      {nome} <Icone size={14} /> {nivel}%{carregando ? " carregando" : ""}
    </span>
  );
}

/** Bateria do relógio e do celular, em vermelho abaixo do mínimo. */
export function BateriaTexto({ bateria, minimo }: { bateria: BateriaSaude | null | undefined; minimo: number }) {
  if (!bateria || (bateria.bateria_relogio === null && bateria.bateria_celular === null)) return null;
  return (
    <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-gray-600">
      <Linha icone={<Watch size={14} />} nome="Relógio" nivel={bateria.bateria_relogio} carregando={bateria.relogio_carregando} em={bateria.bateria_relogio_em} minimo={minimo} />
      <Linha icone={<Smartphone size={14} />} nome="Celular" nivel={bateria.bateria_celular} carregando={bateria.celular_carregando} em={bateria.bateria_celular_em} minimo={minimo} />
    </span>
  );
}
