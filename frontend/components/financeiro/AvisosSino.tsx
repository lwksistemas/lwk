"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Bell } from "lucide-react";
import apiClient from "@/lib/api-client";

type Aviso = { id: number; lancamento_id: number; descricao: string; tipo: string; vencimento: string; valor: string; dias_antes: number };
type Resposta = { preferencia: { ativo: boolean; no_dia: boolean; um_dia: boolean; tres_dias: boolean }; avisos: Aviso[] };

export function AvisosSino({ slug }: { slug: string }) {
  const router = useRouter();
  const [aberto, setAberto] = useState(false);
  const [dados, setDados] = useState<Resposta | null>(null);

  function carregar() {
    apiClient.get<Resposta>("/financeiro/avisos/").then((resposta) => setDados(resposta.data)).catch(() => setDados(null));
  }

  useEffect(() => { carregar(); }, []);

  async function salvar(preferencia: Resposta["preferencia"]) {
    const resposta = await apiClient.post<Resposta["preferencia"]>("/financeiro/avisos/", preferencia);
    setDados((atual) => atual ? { ...atual, preferencia: resposta.data } : atual);
    carregar();
  }

  const preferencia = dados?.preferencia;
  const quantidade = dados?.avisos.length || 0;

  return (
    <div className="relative">
      <button type="button" className="relative rounded-full p-2 text-slate-500 hover:bg-slate-100" aria-label="Notificações" onClick={() => { setAberto((valor) => !valor); carregar(); }}>
        <Bell className="h-5 w-5" />
        {quantidade > 0 && <span className="absolute right-1 top-1 h-2 w-2 rounded-full bg-rose-600" />}
      </button>
      {aberto && (
        <div className="absolute right-0 z-40 mt-2 w-80 max-w-[85vw] rounded-2xl border border-slate-200 bg-white p-3 text-sm shadow-xl">
          <p className="font-semibold">Avisos de vencimento</p>
          {preferencia && (
            <div className="mt-2 space-y-1 text-xs text-slate-600">
              <label className="flex items-center gap-2"><input type="checkbox" checked={preferencia.ativo} onChange={(evento) => void salvar({ ...preferencia, ativo: evento.target.checked })} />Avisos ativos</label>
              <label className="flex items-center gap-2"><input type="checkbox" checked={preferencia.no_dia} onChange={(evento) => void salvar({ ...preferencia, no_dia: evento.target.checked })} />No dia do vencimento</label>
              <label className="flex items-center gap-2"><input type="checkbox" checked={preferencia.um_dia} onChange={(evento) => void salvar({ ...preferencia, um_dia: evento.target.checked })} />Um dia antes</label>
              <label className="flex items-center gap-2"><input type="checkbox" checked={preferencia.tres_dias} onChange={(evento) => void salvar({ ...preferencia, tres_dias: evento.target.checked })} />Três dias antes</label>
            </div>
          )}
          <ul className="mt-3 max-h-64 space-y-2 overflow-y-auto">
            {quantidade === 0 && <li className="text-slate-500">Nenhum aviso pendente.</li>}
            {dados?.avisos.map((aviso) => (
              <li key={aviso.id}>
                <button type="button" className="w-full rounded-xl bg-slate-50 px-2 py-2 text-left" onClick={() => { setAberto(false); router.push(`/loja/${slug}/financeiro/lancamentos?lancamento=${aviso.lancamento_id}`); }}>
                  <b>{aviso.descricao}</b>
                  <span className="block text-xs text-slate-500">{aviso.dias_antes === 0 ? "Vence hoje" : `Vence em ${aviso.dias_antes} dia${aviso.dias_antes === 1 ? "" : "s"}`}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
