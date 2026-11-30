"use client";

import { useMemo, type CSSProperties } from "react";
import { Clock, Moon, Sun, Sunset } from "lucide-react";

type PeriodoId = "manha" | "tarde" | "noite";

const PERIODOS: {
  id: PeriodoId;
  titulo: string;
  Icon: typeof Sun;
  inclui: (horaMin: number) => boolean;
}[] = [
  { id: "manha", titulo: "Manhã", Icon: Sun, inclui: (m) => m < 12 * 60 },
  { id: "tarde", titulo: "Tarde", Icon: Sunset, inclui: (m) => m >= 12 * 60 && m < 18 * 60 },
  { id: "noite", titulo: "Noite", Icon: Moon, inclui: (m) => m >= 18 * 60 },
];

function minutosDoHorario(h: string): number {
  const [hh, mm] = h.split(":").map(Number);
  return (hh || 0) * 60 + (mm || 0);
}

export function agruparHorariosPorPeriodo(itens: string[]) {
  const grupos = PERIODOS.map((p) => ({
    ...p,
    itens: itens.filter((h) => p.inclui(minutosDoHorario(h))),
  }));
  return grupos.filter((g) => g.itens.length > 0);
}

export function HorariosPorPeriodo({
  itens,
  selecionado,
  onSelect,
  primaryBg,
  primaryText,
  softBg,
}: {
  itens: string[];
  selecionado: string;
  onSelect: (hora: string) => void;
  primaryBg: CSSProperties;
  primaryText: CSSProperties;
  softBg: CSSProperties;
}) {
  const grupos = useMemo(() => agruparHorariosPorPeriodo(itens), [itens]);

  if (grupos.length === 0) {
    return <p className="text-sm text-gray-500">Sem horários livres neste dia. Escolha outra data.</p>;
  }

  return (
    <div className="space-y-4">
      {grupos.map((g) => {
        const Icon = g.Icon;
        return (
          <div key={g.id}>
            <div className="mb-2 flex items-center gap-2">
              <span
                className="flex h-7 w-7 items-center justify-center rounded-xl"
                style={softBg}
              >
                <Icon className="h-3.5 w-3.5" style={primaryText} />
              </span>
              <p className="text-sm font-semibold text-gray-800">{g.titulo}</p>
              <span className="text-[11px] text-gray-400">
                {g.itens.length} {g.itens.length === 1 ? "opção" : "opções"}
              </span>
            </div>
            <div className="grid grid-cols-3 gap-2 sm:grid-cols-4">
              {g.itens.map((h) => {
                const ativo = selecionado === h;
                return (
                  <button
                    key={h}
                    type="button"
                    aria-pressed={ativo}
                    onClick={() => onSelect(h)}
                    className={`inline-flex min-h-11 items-center justify-center gap-1.5 rounded-2xl border text-sm font-semibold transition ${
                      ativo
                        ? "border-transparent text-white shadow-md"
                        : "border-pink-100 bg-white text-gray-800 hover:border-pink-200 hover:bg-pink-50"
                    }`}
                    style={ativo ? primaryBg : undefined}
                  >
                    <Clock className={`h-3.5 w-3.5 ${ativo ? "opacity-90" : "text-gray-400"}`} />
                    {h}
                  </button>
                );
              })}
            </div>
          </div>
        );
      })}
    </div>
  );
}
