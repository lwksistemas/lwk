"use client";

import { classeSituacao, mesDoCalendario } from "@/lib/lancamento-financeiro";

type Item = { id: number; descricao: string; tipo: string; situacao: string; data_vencimento: string; valor: string };

export function CalendarioFinanceiro({ referencia, itens, onAbrir }: { referencia: string; itens: Item[]; onAbrir: (id: number) => void }) {
  const { ano, mes } = mesDoCalendario(referencia);
  const primeiro = new Date(ano, mes - 1, 1).getDay();
  const dias = new Date(ano, mes, 0).getDate();
  const casas = Array.from({ length: primeiro + dias }, (_, indice) => indice < primeiro ? 0 : indice - primeiro + 1);
  const porDia = new Map<number, Item[]>();
  const mesGrade = `${ano}-${String(mes).padStart(2, "0")}`;
  itens.forEach((item) => {
    const vencimento = (item.data_vencimento || "").slice(0, 10);
    const dia = Number(vencimento.slice(8, 10));
    if (vencimento.slice(0, 7) !== mesGrade || !dia) return;
    porDia.set(dia, [...(porDia.get(dia) || []), item]);
  });
  return (
    <div className="mt-4 grid grid-cols-7 gap-1 text-xs">
      {["D", "S", "T", "Q", "Q", "S", "S"].map((nome, indice) => <p key={`${nome}-${indice}`} className="text-center font-semibold text-slate-400">{nome}</p>)}
      {casas.map((dia, indice) => (
        <div key={indice} className="min-h-16 rounded-lg border border-slate-100 p-1">
          {dia > 0 && <p className="font-semibold text-slate-500">{dia}</p>}
          {(porDia.get(dia) || []).map((item) => (
            <button key={item.id} type="button" onClick={() => onAbrir(item.id)} className={`mt-1 block w-full truncate rounded px-1 py-0.5 text-left ${item.tipo === "receita" ? "bg-emerald-100 text-emerald-900" : "bg-rose-100 text-rose-900"} ${classeSituacao(item.situacao)}`}>
              {item.descricao}
            </button>
          ))}
        </div>
      ))}
    </div>
  );
}
