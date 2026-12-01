"use client";

import { useMemo, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";

const MESES = [
  "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
  "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
];
const SEMANA = ["Dom", "Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"];

function pad(n: number) {
  return String(n).padStart(2, "0");
}

export function ymd(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function parseYmd(s: string): Date {
  const [y, m, d] = s.split("-").map(Number);
  return new Date(y, (m || 1) - 1, d || 1);
}

function chaveMes(ano: number, mes: number, dia: number) {
  return `${ano}-${pad(mes + 1)}-${pad(dia)}`;
}

export function Calendario({
  diasDisponiveis,
  selecionado,
  onSelect,
}: {
  diasDisponiveis: string[];
  selecionado: string;
  onSelect: (dia: string) => void;
}) {
  const disponiveis = useMemo(() => new Set(diasDisponiveis), [diasDisponiveis]);
  const primeiro = diasDisponiveis[0] ? parseYmd(diasDisponiveis[0]) : new Date();
  const ultimo = diasDisponiveis.length
    ? parseYmd(diasDisponiveis[diasDisponiveis.length - 1])
    : primeiro;
  const [cursor, setCursor] = useState(() =>
    selecionado
      ? new Date(parseYmd(selecionado).getFullYear(), parseYmd(selecionado).getMonth(), 1)
      : new Date(primeiro.getFullYear(), primeiro.getMonth(), 1),
  );

  const ano = cursor.getFullYear();
  const mes = cursor.getMonth();
  const inicioSemana = new Date(ano, mes, 1).getDay();
  const diasNoMes = new Date(ano, mes + 1, 0).getDate();
  const hojeChave = ymd(new Date());
  const prefixoMes = `${ano}-${pad(mes + 1)}-`;

  /** Primeiro dia útil deste mês (disponível); dias anteriores ficam ocultos. */
  const primeiroDoMes = useMemo(() => {
    const noMes = diasDisponiveis.filter((d) => d.startsWith(prefixoMes));
    return noMes[0] || null;
  }, [diasDisponiveis, prefixoMes]);

  const ultimoDoMes = useMemo(() => {
    const noMes = diasDisponiveis.filter((d) => d.startsWith(prefixoMes));
    return noMes.length ? noMes[noMes.length - 1] : null;
  }, [diasDisponiveis, prefixoMes]);

  const podeVoltar =
    ano > primeiro.getFullYear() || (ano === primeiro.getFullYear() && mes > primeiro.getMonth());
  const podeAvancar =
    ano < ultimo.getFullYear() || (ano === ultimo.getFullYear() && mes < ultimo.getMonth());

  const celulas = useMemo(() => {
    const raw: (number | null)[] = [
      ...Array.from({ length: inicioSemana }, () => null),
      ...Array.from({ length: diasNoMes }, (_, i) => i + 1),
    ];

    // Oculta dias antes do primeiro com horário neste mês
    const comOcultos = raw.map((dia) => {
      if (dia === null) return null;
      const chave = chaveMes(ano, mes, dia);
      if (primeiroDoMes && chave < primeiroDoMes) return null;
      // Também não mostra dias depois do último disponível do mês (folga no fim)
      if (ultimoDoMes && chave > ultimoDoMes) return null;
      return dia;
    });

    // Remove semanas inteiras vazias no início e no fim
    const semanas: (number | null)[][] = [];
    for (let i = 0; i < comOcultos.length; i += 7) {
      semanas.push(comOcultos.slice(i, i + 7));
    }
    while (semanas.length && semanas[0].every((c) => c === null)) semanas.shift();
    while (semanas.length && semanas[semanas.length - 1].every((c) => c === null)) semanas.pop();

    return semanas.flat();
  }, [ano, mes, inicioSemana, diasNoMes, primeiroDoMes, ultimoDoMes]);

  return (
    <div className="overflow-hidden rounded-2xl border border-pink-100/90 bg-white shadow-[0_10px_28px_-16px_rgba(190,24,93,0.28)]">
      <div
        className="flex min-h-[3.25rem] items-center justify-between gap-2 px-2.5 py-2.5 sm:min-h-[3.5rem] sm:px-3"
        style={{
          background:
            "linear-gradient(135deg, color-mix(in srgb, var(--ao-primary) 12%, white) 0%, color-mix(in srgb, var(--ao-secondary) 8%, white) 100%)",
        }}
      >
        <button
          type="button"
          onClick={() => setCursor(new Date(ano, mes - 1, 1))}
          disabled={!podeVoltar}
          aria-label="Mês anterior"
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white/80 text-gray-700 shadow-sm ring-1 ring-pink-100 transition hover:bg-white disabled:opacity-30"
        >
          <ChevronLeft className="h-4 w-4" />
        </button>
        <div className="min-w-0 flex-1 px-1 text-center">
          <p className="truncate text-sm font-bold leading-tight tracking-tight text-gray-900 sm:text-base">
            {MESES[mes]}
          </p>
          <p className="text-[11px] font-medium leading-tight text-gray-500">{ano}</p>
        </div>
        <button
          type="button"
          onClick={() => setCursor(new Date(ano, mes + 1, 1))}
          disabled={!podeAvancar}
          aria-label="Próximo mês"
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white/80 text-gray-700 shadow-sm ring-1 ring-pink-100 transition hover:bg-white disabled:opacity-30"
        >
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>

      <div className="px-2 pb-2 pt-2 sm:px-3 sm:pb-2.5">
        <div className="mb-1 grid grid-cols-7 gap-0.5 text-center text-[10px] font-semibold uppercase tracking-wide text-gray-400 sm:gap-1">
          {SEMANA.map((d, i) => (
            <span key={i} className="py-0.5">
              {d}
            </span>
          ))}
        </div>
        <div className="grid grid-cols-7 gap-0.5 sm:gap-1">
          {celulas.map((dia, i) => {
            if (dia === null) return <span key={`v-${i}`} className="aspect-square max-h-8 sm:max-h-9" />;
            const chave = chaveMes(ano, mes, dia);
            const livre = disponiveis.has(chave);
            const ativo = chave === selecionado;
            const hoje = chave === hojeChave;
            return (
              <button
                key={chave}
                type="button"
                disabled={!livre}
                onClick={() => onSelect(chave)}
                aria-pressed={ativo}
                aria-label={`${dia} de ${MESES[mes]}${livre ? "" : " (indisponível)"}`}
                className={`relative mx-auto flex aspect-square w-full max-h-8 max-w-[2rem] flex-col items-center justify-center rounded-lg text-xs font-semibold transition sm:max-h-9 sm:max-w-[2.25rem] sm:rounded-xl sm:text-[13px] ${
                  ativo
                    ? "text-white shadow-md"
                    : livre
                      ? "text-gray-900 hover:bg-pink-50"
                      : "cursor-not-allowed text-gray-300"
                }`}
                style={
                  ativo
                    ? {
                        background:
                          "linear-gradient(145deg, var(--ao-primary) 0%, var(--ao-secondary) 100%)",
                      }
                    : livre
                      ? {
                          boxShadow:
                            "inset 0 0 0 1.5px color-mix(in srgb, var(--ao-primary) 40%, white)",
                          background:
                            "color-mix(in srgb, var(--ao-primary) 4%, white)",
                        }
                      : undefined
                }
              >
                <span className="leading-none">{dia}</span>
                {livre && !ativo ? (
                  <span
                    className="mt-0.5 h-1 w-1 rounded-full"
                    style={{ backgroundColor: "var(--ao-primary)" }}
                    aria-hidden
                  />
                ) : null}
                {hoje && !ativo ? (
                  <span className="sr-only">Hoje</span>
                ) : null}
              </button>
            );
          })}
        </div>

        <div className="mt-2 flex flex-wrap items-center justify-center gap-3 border-t border-pink-50 pt-2 text-[10px] text-gray-500 sm:text-[11px]">
          <span className="inline-flex items-center gap-1.5">
            <span
              className="flex h-4 w-4 items-center justify-center rounded-md"
              style={{
                boxShadow: "inset 0 0 0 1.5px color-mix(in srgb, var(--ao-primary) 40%, white)",
                background: "color-mix(in srgb, var(--ao-primary) 4%, white)",
              }}
            >
              <span className="h-1 w-1 rounded-full" style={{ backgroundColor: "var(--ao-primary)" }} />
            </span>
            Com horário
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="flex h-4 w-4 items-center justify-center rounded-md text-[9px] font-semibold text-gray-300">
              12
            </span>
            Indisponível
          </span>
        </div>
      </div>
    </div>
  );
}
