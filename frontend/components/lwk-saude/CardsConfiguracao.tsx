"use client";

import Link from "next/link";
import type { LucideIcon } from "lucide-react";
import { Cartao } from "@/components/lwk-saude/SaudeShell";

export type ItemConfiguracao = { icone: LucideIcon; titulo: string; texto: string; href?: string; acao?: () => void; emBreve?: boolean };
export type GrupoConfiguracao = { nome: string; itens: ItemConfiguracao[] };

function CardItem({ item }: { item: ItemConfiguracao }) {
  const { icone: Icone, titulo, texto, emBreve } = item;
  const conteudo = (
    <Cartao className={`h-full p-4 transition ${emBreve ? "opacity-70" : "hover:shadow-md"}`}>
      <div className="flex items-start justify-between gap-2">
        <span className="grid h-10 w-10 place-items-center rounded-xl bg-[#CCFBF1] text-[#0F766E]"><Icone size={20} /></span>
        {emBreve ? <span className="rounded-full bg-gray-100 px-2.5 py-1 text-xs font-semibold text-gray-600">Em breve</span> : null}
      </div>
      <p className="mt-3 font-semibold">{titulo}</p>
      <p className="text-sm text-gray-500">{texto}</p>
    </Cartao>
  );
  if (emBreve) return <div aria-disabled="true">{conteudo}</div>;
  if (item.acao) return <button type="button" onClick={item.acao} className="text-left">{conteudo}</button>;
  return <Link href={item.href ?? "#"}>{conteudo}</Link>;
}

/** Grupos de cartões das telas de configuração (da conta e de cada pessoa). */
export function GruposConfiguracao({ grupos }: { grupos: GrupoConfiguracao[] }) {
  return (
    <div className="space-y-5">
      {grupos.map((g) => (
        <section key={g.nome}>
          <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-gray-500">{g.nome}</h2>
          <div className="grid grid-cols-1 gap-3 [&>*]:min-w-0 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
            {g.itens.map((item) => <CardItem key={item.titulo} item={item} />)}
          </div>
        </section>
      ))}
    </div>
  );
}
