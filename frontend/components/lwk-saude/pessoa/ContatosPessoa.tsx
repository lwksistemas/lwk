"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Check, Mail, MessageCircle, Minus, Pencil, Users } from "lucide-react";
import { DestinosPessoa } from "@/components/lwk-saude/DestinosPessoa";
import { AlertasAPI, type ContatoAlerta, type DestinoAlerta } from "@/lib/lwk-saude-api";

function Canal({ ativo, icone }: { ativo: boolean; icone: React.ReactNode }) {
  return (
    <span className={`inline-flex items-center gap-0.5 ${ativo ? "text-emerald-700" : "text-gray-300"}`}>
      {icone}
      {ativo ? <Check size={14} /> : <Minus size={14} />}
    </span>
  );
}

/** Quem recebe os alertas desta pessoa (resumo); "Editar" abre a edição completa. */
export function ContatosPessoa({ pessoaId }: { pessoaId: number }) {
  const { slug } = useParams<{ slug: string }>();
  const [destinos, setDestinos] = useState<DestinoAlerta[] | null>(null);
  const [contatos, setContatos] = useState<Map<number, ContatoAlerta>>(new Map());
  const [editando, setEditando] = useState(false);

  useEffect(() => {
    if (editando) return;
    Promise.all([AlertasAPI.destinos(pessoaId), AlertasAPI.contatos()])
      .then(([ds, cs]) => {
        setDestinos(ds);
        setContatos(new Map(cs.map((c) => [c.id, c])));
      })
      .catch(() => setDestinos([]));
  }, [pessoaId, editando]);

  if (editando) {
    return (
      <div className="space-y-2">
        <DestinosPessoa pessoaId={pessoaId} />
        <button type="button" onClick={() => setEditando(false)} className="text-sm font-medium text-[#0F766E] hover:underline">Fechar edição</button>
      </div>
    );
  }

  return (
    <div className="h-full min-w-0 overflow-hidden rounded-2xl border border-[#E2E8EC] bg-white">
      <div className="flex items-center justify-between bg-[#0F766E] px-4 py-2.5 text-white">
        <h2 className="flex items-center gap-2 font-semibold"><Users size={18} /> Contatos de alerta</h2>
        <span className="flex items-center gap-3 text-xs">
          <button type="button" onClick={() => setEditando(true)} className="inline-flex items-center gap-1 hover:underline"><Pencil size={12} /> Editar</button>
          <Link href={`/loja/${slug}/lwk-saude/contatos`} className="hover:underline">Gerenciar contatos</Link>
        </span>
      </div>
      {destinos === null ? <p className="px-4 py-3 text-sm text-gray-500">Carregando…</p> : null}
      {destinos?.length === 0 ? (
        <p className="px-4 py-3 text-sm text-amber-700">Ninguém recebe os alertas desta pessoa. Toque em Editar para escolher.</p>
      ) : null}
      <ul className="divide-y divide-[#E2E8EC]">
        {destinos?.map((d) => {
          const c = contatos.get(d.contato_id);
          return (
            <li key={d.contato_id} className="flex items-center gap-3 px-4 py-2.5 text-sm">
              <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-[#F3F6F8] text-xs font-bold">{d.ordem}</span>
              <span className="min-w-0 flex-1 truncate">
                <b>{d.nome}</b>
                {c?.observacoes ? <span className="text-gray-500"> ({c.observacoes})</span> : null}
                {!d.ativo ? <span className="text-xs text-gray-500"> · inativo</span> : null}
              </span>
              <Canal ativo={d.por_whatsapp && Boolean(d.whatsapp)} icone={<MessageCircle size={16} />} />
              <Canal ativo={d.por_email && Boolean(d.email)} icone={<Mail size={16} />} />
            </li>
          );
        })}
      </ul>
    </div>
  );
}
