"use client";

import { User, Users } from "lucide-react";
import { iniciaisResponsavel, type ItemResponsavel, opcoesFiltroResponsavel } from "@/lib/financeiro-visao";
import { SeletorLista } from "./SeletorLista";

export function FiltroResponsavel({
  valor,
  itens,
  onChange,
}: {
  valor: string;
  itens: ItemResponsavel[];
  onChange: (valor: string) => void;
}) {
  const opcoes = opcoesFiltroResponsavel(itens);
  return (
    <SeletorLista
      rotulo="Responsável"
      valor={valor}
      pesquisar={opcoes.length > 6}
      rotuloBusca="Buscar responsável"
      opcoes={opcoes.map((opcao) => ({
        valor: opcao.valor,
        rotulo: opcao.rotulo,
        icone: opcao.valor === "compartilhada"
          ? <Users className="h-4 w-4 text-emerald-700" />
          : opcao.valor
            ? (
              <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-slate-100 text-[10px] font-bold text-slate-700">
                {iniciaisResponsavel(opcao.rotulo)}
              </span>
            )
            : <User className="h-4 w-4 text-slate-500" />,
      }))}
      onChange={onChange}
    />
  );
}
