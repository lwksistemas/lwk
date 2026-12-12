"use client";

import { AlertTriangle } from "lucide-react";
import type { ResumoPessoa } from "@/lib/lwk-saude-api";
import { frescor, PRINCIPAIS, quando, SECUNDARIOS, type Indicador } from "./situacao";

function Card({ ind, resumo, aoAbrir }: { ind: Indicador; resumo: ResumoPessoa; aoAbrir: (tipo: string) => void }) {
  let ultimo = resumo.ultimos[ind.tipo];
  // Passos: o card mostra o total de hoje, não o último bloco de poucos minutos.
  if (ind.tipo === "passos" && ultimo) {
    const hoje = resumo.por_dia[resumo.por_dia.length - 1];
    const ehHoje = hoje && hoje.dia === new Date().toLocaleDateString("sv-SE");
    if (ehHoje && hoje.passos !== null) ultimo = { ...ultimo, valor: `${hoje.passos.toLocaleString("pt-BR")} passos hoje` };
  }
  const estado = frescor(ind.tipo, ultimo?.em);
  const fora = Boolean(ultimo?.fora_do_limite) && estado === "recente";
  const Icone = ind.icone;
  const situacao = !ultimo
    ? { texto: "Sem dados", cor: "#6B7280" }
    : fora
      ? { texto: "Fora do limite", cor: "#B91C1C" }
      : estado === "antiga"
        ? { texto: "Desatualizado", cor: "#B45309" }
        : { texto: "Recente", cor: "#047857" };
  return (
    <button
      type="button"
      onClick={() => aoAbrir(ind.tipo)}
      className={`flex h-full flex-col rounded-2xl border p-4 text-left transition hover:shadow-md ${fora ? "border-red-300" : "border-[#E2E8EC]"}`}
      style={{ background: fora ? "#FEF2F2" : "white" }}
      title={`Abrir histórico de ${ind.nome}`}
    >
      <span className="flex items-center justify-between">
        <span className="grid h-9 w-9 place-items-center rounded-xl" style={{ background: ind.fundo, color: ind.cor }}>
          <Icone size={20} />
        </span>
        <span className="flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium" style={{ color: situacao.cor, background: `${situacao.cor}14` }}>
          {fora ? <AlertTriangle size={12} /> : null}
          {situacao.texto}
        </span>
      </span>
      <span className="mt-3 text-sm font-medium text-gray-600">{ind.curto}</span>
      <span className={`mt-1 text-2xl font-bold ${ultimo ? (estado === "antiga" ? "text-gray-500" : "text-gray-900") : "text-gray-300"}`}>
        {ultimo ? ultimo.valor : "—"}
      </span>
      <span className="mt-auto pt-1 text-xs text-gray-500">{ultimo ? quando(ultimo.em) : "Sem dados"}</span>
    </button>
  );
}

/** Seis indicadores principais sempre visíveis; os demais aparecem quando houver dados. */
export function CardsIndicadores({ resumo, aoAbrir }: { resumo: ResumoPessoa; aoAbrir: (tipo: string) => void }) {
  const extras = SECUNDARIOS.filter((i) => resumo.ultimos[i.tipo]);
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 2xl:grid-cols-6">
        {PRINCIPAIS.map((ind) => (
          <Card key={ind.tipo} ind={ind} resumo={resumo} aoAbrir={aoAbrir} />
        ))}
      </div>
      {extras.length ? (
        <div className="flex flex-wrap gap-2">
          {extras.map((ind) => {
            const u = resumo.ultimos[ind.tipo];
            const Icone = ind.icone;
            return (
              <button key={ind.tipo} type="button" onClick={() => aoAbrir(ind.tipo)} className="inline-flex items-center gap-2 rounded-full border border-[#E2E8EC] bg-white px-3 py-1.5 text-sm hover:shadow">
                <Icone size={14} style={{ color: ind.cor }} />
                <span className="text-gray-600">{ind.curto}:</span>
                <b>{u.valor}</b>
                <span className="text-xs text-gray-500">{quando(u.em)}</span>
              </button>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
