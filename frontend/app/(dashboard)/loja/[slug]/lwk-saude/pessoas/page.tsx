"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { Eye, Pencil, Plus, Search, Smartphone, Watch } from "lucide-react";
import { Avatar, SeloSituacao } from "@/components/lwk-saude/Comuns";
import { quando, situacaoMonitoramento } from "@/components/lwk-saude/pessoa/situacao";
import { Cartao, LinkPrimario, Titulo } from "@/components/lwk-saude/SaudeShell";
import { mensagemErro, SaudeAPI, type PessoaPainel } from "@/lib/lwk-saude-api";

const FILTROS = [
  { chave: "todas", nome: "Todas" },
  { chave: "ok", nome: "Em dia" },
  { chave: "atencao", nome: "Parcial / desatualizado" },
  { chave: "erro", nome: "Sem comunicação" },
  { chave: "neutro", nome: "Desativadas" },
] as const;

export default function PessoasSaudePage() {
  const { slug } = useParams<{ slug: string }>();
  const base = `/loja/${slug}/lwk-saude`;
  const [pessoas, setPessoas] = useState<PessoaPainel[] | null>(null);
  const [busca, setBusca] = useState("");
  const [filtro, setFiltro] = useState<(typeof FILTROS)[number]["chave"]>("todas");
  const [erro, setErro] = useState("");

  useEffect(() => {
    SaudeAPI.painel()
      .then(setPessoas)
      .catch((e) => setErro(mensagemErro(e, "Não foi possível carregar as pessoas.")));
  }, []);

  const lista = useMemo(() => {
    const termo = busca.trim().toLowerCase();
    return (pessoas ?? [])
      .map((p) => ({ p, estado: situacaoMonitoramento(p) }))
      .filter(({ p, estado }) => (!termo || p.nome.toLowerCase().includes(termo)) && (filtro === "todas" || estado.tipo === filtro));
  }, [pessoas, busca, filtro]);

  return (
    <>
      <Titulo
        titulo="Pessoas monitoradas"
        subtitulo={pessoas ? `${pessoas.length} cadastrada(s). Cada pessoa tem os próprios limites de alerta e contatos.` : "Quem usa o relógio."}
        acao={<LinkPrimario href={`${base}/pessoas/nova`}><Plus size={16} /> Cadastrar pessoa</LinkPrimario>}
      />
      {erro ? <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
      <div className="mb-4 flex flex-col gap-3 md:flex-row md:items-center">
        <label className="flex min-h-[44px] flex-1 items-center gap-2 rounded-xl border border-[#E2E8EC] bg-white px-3">
          <Search size={16} className="text-gray-400" />
          <input value={busca} onChange={(e) => setBusca(e.target.value)} placeholder="Buscar pelo nome" className="w-full bg-transparent text-sm outline-none" />
        </label>
        <div className="flex gap-1 overflow-x-auto rounded-xl bg-white p-1 ring-1 ring-[#E2E8EC]">
          {FILTROS.map((f) => (
            <button
              key={f.chave}
              type="button"
              onClick={() => setFiltro(f.chave)}
              className={`min-h-[40px] whitespace-nowrap rounded-lg px-3 text-sm ${filtro === f.chave ? "bg-[#0F766E] font-semibold text-white" : "text-gray-600 hover:bg-gray-100"}`}
            >
              {f.nome}
            </button>
          ))}
        </div>
      </div>
      {pessoas === null && !erro ? <p className="text-sm text-gray-500">Carregando…</p> : null}
      {pessoas !== null && lista.length === 0 ? <Cartao><p className="text-sm text-gray-500">Nenhuma pessoa encontrada.</p></Cartao> : null}
      <div className="grid grid-cols-1 gap-3 [&>*]:min-w-0 md:grid-cols-2 2xl:grid-cols-3">
        {lista.map(({ p, estado }) => (
          <Cartao key={p.id} className="flex flex-col gap-3 p-4">
            <div className="flex items-start gap-3">
              <Avatar nome={p.nome} />
              <div className="min-w-0 flex-1">
                <p className="truncate font-semibold text-gray-900">{p.nome}</p>
                <p className="text-xs text-gray-500">
                  {p.idade != null ? `${p.idade} anos · ` : ""}FC {p.fc_minima}–{p.fc_maxima} bpm · SpO2 ≥ {p.spo2_minima}%
                </p>
                <div className="mt-1"><SeloSituacao estado={estado} /></div>
              </div>
            </div>
            <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 text-xs">
              <dt className="flex items-center gap-1 text-gray-500"><Smartphone size={13} /> Celular</dt>
              <dd className="truncate text-right">{p.pareado ? "pareado" : "não pareado"}</dd>
              <dt className="flex items-center gap-1 text-gray-500"><Watch size={13} /> Relógio</dt>
              <dd className="truncate text-right">{p.bateria?.relogio_nome || (p.ultima_do_relogio ? "medições pelo Health Connect" : "sem dados")}</dd>
              <dt className="text-gray-500">Última comunicação</dt>
              <dd className="text-right">{quando(p.ultimo_contato)}</dd>
            </dl>
            <div className="mt-auto grid grid-cols-2 gap-2">
              <Link href={`${base}/pessoas/${p.id}`} className="inline-flex min-h-[44px] items-center justify-center gap-1 rounded-xl bg-[#0F766E] text-sm font-semibold text-white">
                <Eye size={16} /> Visualizar
              </Link>
              <Link href={`${base}/pessoas/${p.id}/editar`} className="inline-flex min-h-[44px] items-center justify-center gap-1 rounded-xl border border-[#E2E8EC] text-sm">
                <Pencil size={16} /> Editar
              </Link>
            </div>
          </Cartao>
        ))}
      </div>
    </>
  );
}
