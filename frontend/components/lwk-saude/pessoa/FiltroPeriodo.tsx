"use client";

import { useState } from "react";
import { CalendarRange } from "lucide-react";
import { COR_SAUDE } from "@/components/lwk-saude/SaudeShell";
import type { Periodo } from "@/lib/lwk-saude-api";

const RAPIDOS = [
  { dias: 1, nome: "24 h" },
  { dias: 7, nome: "7 dias" },
  { dias: 30, nome: "30 dias" },
];

function hojeIso(deslocamento = 0) {
  const d = new Date();
  d.setDate(d.getDate() + deslocamento);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function rotuloPeriodo(p: Periodo): string {
  if ("dias" in p) return RAPIDOS.find((r) => r.dias === p.dias)?.nome ?? `${p.dias} dias`;
  const fmt = (iso: string) => iso.split("-").reverse().slice(0, 2).join("/");
  return `${fmt(p.desde)} a ${fmt(p.ate)}`;
}

/** 24 h · 7 dias · 30 dias · período personalizado (até 92 dias). */
export function FiltroPeriodo({ valor, aoMudar }: { valor: Periodo; aoMudar: (p: Periodo) => void }) {
  const personalizado = !("dias" in valor);
  const [aberto, setAberto] = useState(false);
  const [desde, setDesde] = useState(personalizado ? valor.desde : hojeIso(-6));
  const [ate, setAte] = useState(personalizado ? valor.ate : hojeIso());

  return (
    <div className="flex flex-wrap items-center gap-2">
      <div className="flex gap-1 rounded-xl bg-white p-1 text-sm shadow-sm ring-1 ring-[#E2E8EC]">
        {RAPIDOS.map((p) => {
          const ativo = "dias" in valor && valor.dias === p.dias;
          return (
            <button
              key={p.dias}
              type="button"
              onClick={() => {
                setAberto(false);
                aoMudar({ dias: p.dias });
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
        <CalendarRange size={16} /> {personalizado ? rotuloPeriodo(valor) : "Período personalizado"}
      </button>
      {aberto ? (
        <form
          className="flex flex-wrap items-center gap-2 rounded-xl bg-white p-2 text-sm shadow-sm ring-1 ring-[#E2E8EC]"
          onSubmit={(e) => {
            e.preventDefault();
            if (!desde || !ate) return;
            setAberto(false);
            aoMudar(desde <= ate ? { desde, ate } : { desde: ate, ate: desde });
          }}
        >
          <input type="date" value={desde} max={hojeIso()} onChange={(e) => setDesde(e.target.value)} className="rounded-lg border border-[#E2E8EC] px-2 py-1" />
          <span className="text-gray-500">até</span>
          <input type="date" value={ate} max={hojeIso()} onChange={(e) => setAte(e.target.value)} className="rounded-lg border border-[#E2E8EC] px-2 py-1" />
          <button type="submit" className="rounded-lg px-3 py-1 font-semibold text-white" style={{ background: COR_SAUDE }}>Aplicar</button>
          <span className="text-xs text-gray-500">até 92 dias</span>
        </form>
      ) : null}
    </div>
  );
}
