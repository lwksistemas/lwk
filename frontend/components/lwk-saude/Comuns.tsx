"use client";

import { BatteryCharging, BatteryLow, BatteryMedium } from "lucide-react";
import { SITUACAO, type EstadoSituacao } from "@/components/lwk-saude/pessoa/situacao";

/** Foto da pessoa (quando houver) ou as iniciais do nome. */
export function Avatar({ nome, foto, tamanho = 48 }: { nome: string; foto?: string | null; tamanho?: number }) {
  const iniciais = nome.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]?.toUpperCase()).join("");
  if (foto) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={foto} alt={nome} width={tamanho} height={tamanho} className="shrink-0 rounded-full object-cover" style={{ width: tamanho, height: tamanho }} />;
  }
  return (
    <span
      className="grid shrink-0 place-items-center rounded-full bg-[#CCFBF1] font-bold text-[#0F766E]"
      style={{ width: tamanho, height: tamanho, fontSize: tamanho * 0.36 }}
      aria-hidden
    >
      {iniciais || "?"}
    </span>
  );
}

export function SeloSituacao({ estado, comDetalhe = false }: { estado: EstadoSituacao; comDetalhe?: boolean }) {
  const s = SITUACAO[estado.tipo];
  return (
    <span className="inline-flex flex-col">
      <span className="w-fit rounded-full px-2.5 py-1 text-xs font-semibold" style={{ color: s.cor, background: s.fundo }} title={estado.detalhe}>
        {estado.texto}
      </span>
      {comDetalhe ? <span className="mt-1 text-xs text-gray-500">{estado.detalhe}</span> : null}
    </span>
  );
}

/** Nível de bateria com ícone; vermelho abaixo do mínimo; "Indisponível" quando não há leitura. */
export function NivelBateria({ nivel, carregando, minimo }: { nivel: number | null | undefined; carregando?: boolean; minimo: number }) {
  if (nivel === null || nivel === undefined) return <span className="text-gray-400">Indisponível</span>;
  const Icone = carregando ? BatteryCharging : nivel < 30 ? BatteryLow : BatteryMedium;
  const baixa = !carregando && nivel < minimo;
  return (
    <span className={`inline-flex items-center gap-1 ${baixa ? "font-semibold text-red-700" : ""}`}>
      <Icone size={14} /> {nivel}%{carregando ? " ⚡" : ""}
    </span>
  );
}
