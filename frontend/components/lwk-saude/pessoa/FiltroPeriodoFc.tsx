"use client";

import { useState } from "react";
import { CalendarRange } from "lucide-react";
import { COR_SAUDE } from "@/components/lwk-saude/SaudeShell";
import type { PeriodoFc, RecorteFc } from "@/lib/lwk-saude-api";

const RAPIDOS: { recorte: RecorteFc; nome: string }[] = [
  { recorte: "hoje", nome: "Hoje" },
  { recorte: "ontem", nome: "Ontem" },
  { recorte: "24h", nome: "Últimas 24 horas" },
  { recorte: "48h", nome: "Últimas 48 horas" },
  { recorte: "7d", nome: "Últimos 7 dias" },
  { recorte: "15d", nome: "Últimos 15 dias" },
  { recorte: "30d", nome: "Últimos 30 dias" },
];

function hojeIso(deslocamento = 0) {
  const d = new Date();
  d.setDate(d.getDate() + deslocamento);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function FiltroPeriodoFc({ valor, aoMudar }: { valor: PeriodoFc; aoMudar: (p: PeriodoFc) => void }) {
  const personalizado = valor.recorte === "personalizado";
  const [aberto, setAberto] = useState(false);
  const [desde, setDesde] = useState(valor.desde ?? hojeIso(-6));
  const [ate, setAte] = useState(valor.ate ?? hojeIso());

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex flex-wrap gap-1 rounded-xl bg-white p-1 text-sm shadow-sm ring-1 ring-[#E2E8EC]">
          {RAPIDOS.map((p) => {
            const ativo = valor.recorte === p.recorte;
            return (
              <button
                key={p.recorte}
                type="button"
                onClick={() => {
                  setAberto(false);
                  aoMudar({ recorte: p.recorte });
                }}
                className={`rounded-lg px-3 py-1.5 ${ativo ? "font-semibold text-white" : "text-gray-600 hover:bg-gray-100"}`}
                style={ativo ? { background: COR_SAUDE } : undefined}
              >
                {p.nome}
              </button>
            );
          })}
        </div>
        <button
          type="button"
          onClick={() => setAberto((v) => !v)}
          className={`inline-flex items-center gap-2 rounded-xl px-3 py-2 text-sm shadow-sm ring-1 ring-[#E2E8EC] ${personalizado ? "font-semibold text-white" : "bg-white text-gray-700"}`}
          style={personalizado ? { background: COR_SAUDE } : undefined}
        >
          <CalendarRange size={16} /> Período personalizado
        </button>
      </div>
      {aberto ? (
        <div className="flex flex-wrap items-end gap-2 rounded-xl bg-white p-3 ring-1 ring-[#E2E8EC]">
          <label className="text-sm">De <input type="date" value={desde} onChange={(e) => setDesde(e.target.value)} className="ml-1 rounded-lg border px-2 py-1" /></label>
          <label className="text-sm">Até <input type="date" value={ate} onChange={(e) => setAte(e.target.value)} className="ml-1 rounded-lg border px-2 py-1" /></label>
          <button type="button" className="rounded-lg px-3 py-1.5 text-sm font-semibold text-white" style={{ background: COR_SAUDE }} onClick={() => { aoMudar({ recorte: "personalizado", desde, ate }); setAberto(false); }}>
            Aplicar
          </button>
        </div>
      ) : null}
      <p className="text-xs text-gray-500">Hoje e ontem são dias civis. Últimas 24 horas e 48 horas são janelas móveis e não coincidem com o dia civil.</p>
    </div>
  );
}
