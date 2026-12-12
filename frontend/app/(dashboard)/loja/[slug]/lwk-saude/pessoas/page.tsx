"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { Plus, Search } from "lucide-react";
import { Cartao, LinkPrimario, Titulo } from "@/components/lwk-saude/SaudeShell";
import { mensagemErro, SaudeAPI, type PessoaPainel } from "@/lib/lwk-saude-api";

export default function PessoasSaudePage() {
  const { slug } = useParams<{ slug: string }>();
  const base = `/loja/${slug}/lwk-saude`;
  const [pessoas, setPessoas] = useState<PessoaPainel[] | null>(null);
  const [busca, setBusca] = useState("");
  const [erro, setErro] = useState("");

  useEffect(() => {
    SaudeAPI.painel()
      .then(setPessoas)
      .catch((e) => setErro(mensagemErro(e, "Não foi possível carregar as pessoas.")));
  }, []);

  const filtradas = useMemo(() => {
    const termo = busca.trim().toLowerCase();
    return (pessoas ?? []).filter((p) => !termo || p.nome.toLowerCase().includes(termo));
  }, [pessoas, busca]);

  return (
    <>
      <Titulo
        titulo="Pessoas monitoradas"
        subtitulo="Quem usa o relógio. Cada pessoa tem os próprios limites de alerta."
        acao={
          <LinkPrimario href={`${base}/pessoas/nova`}>
              <Plus size={16} /> Cadastrar pessoa
            </LinkPrimario>
        }
      />
      {erro ? <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
      <Cartao>
        <label className="flex items-center gap-2 rounded-xl border border-[#E2E8EC] px-3 py-2">
          <Search size={16} className="text-gray-400" />
          <input
            value={busca}
            onChange={(e) => setBusca(e.target.value)}
            placeholder="Buscar pelo nome"
            className="w-full bg-transparent text-sm outline-none"
          />
        </label>
        <div className="mt-4 divide-y divide-[#E2E8EC]">
          {pessoas === null && !erro ? <p className="py-3 text-sm text-gray-500">Carregando…</p> : null}
          {pessoas !== null && filtradas.length === 0 ? (
            <p className="py-3 text-sm text-gray-500">Nenhuma pessoa encontrada.</p>
          ) : null}
          {filtradas.map((p) => (
            <Link key={p.id} href={`${base}/pessoas/${p.id}`} className="flex items-center justify-between gap-3 py-3 hover:bg-gray-50">
              <div>
                <p className="font-medium text-gray-900">{p.nome}</p>
                <p className="text-xs text-gray-500">
                  FC {p.fc_minima}–{p.fc_maxima} bpm · SpO2 a partir de {p.spo2_minima}%
                </p>
              </div>
              <span className="text-xs text-gray-500">
                {!p.ativo ? "Desativada" : p.pareado ? "Celular pareado" : "Sem celular"}
              </span>
            </Link>
          ))}
        </div>
      </Cartao>
    </>
  );
}
