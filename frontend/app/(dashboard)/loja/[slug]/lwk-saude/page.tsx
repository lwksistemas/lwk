"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { AlertTriangle, Droplet, Heart, Plus, Smartphone, UserRound } from "lucide-react";
import { BateriaTexto } from "@/components/lwk-saude/BateriaTexto";
import { AvisoWhatsApp, Cartao, ComoParear, COR_SAUDE, LinkPrimario, Titulo } from "@/components/lwk-saude/SaudeShell";
import { mensagemErro, relativo, SaudeAPI, type PessoaPainel } from "@/lib/lwk-saude-api";

/** Sem envio do celular há mais de 1 hora: algo parou (internet, bateria, permissão). */
const UMA_HORA = 60 * 60 * 1000;

function situacao(p: PessoaPainel): { texto: string; cor: string } {
  if (!p.ativo) return { texto: "Desativada", cor: "#6B7280" };
  if (!p.pareado) return { texto: "Celular não pareado", cor: "#B45309" };
  if (!p.ultimo_contato || Date.now() - new Date(p.ultimo_contato).getTime() > UMA_HORA) {
    return { texto: "Sem envio recente", cor: "#B45309" };
  }
  return { texto: "Recebendo dados", cor: COR_SAUDE };
}

export default function PainelSaudePage() {
  const { slug } = useParams<{ slug: string }>();
  const base = `/loja/${slug}/lwk-saude`;
  const [pessoas, setPessoas] = useState<PessoaPainel[] | null>(null);
  const [erro, setErro] = useState("");

  useEffect(() => {
    let ativo = true;
    const carregar = () =>
      SaudeAPI.painel()
        .then((dados) => ativo && setPessoas(dados))
        .catch((e) => ativo && setErro(mensagemErro(e, "Não foi possível carregar o painel.")));
    carregar();
    const timer = window.setInterval(carregar, 60_000);
    return () => {
      ativo = false;
      window.clearInterval(timer);
    };
  }, []);

  return (
    <>
      <Titulo
        titulo="Painel"
        subtitulo="Atualiza sozinho a cada minuto."
        acao={
          <LinkPrimario href={`${base}/pessoas/nova`}>
              <Plus size={16} /> Cadastrar pessoa
            </LinkPrimario>
        }
      />
      <AvisoWhatsApp />
      {erro ? <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
      {pessoas === null && !erro ? <p className="text-sm text-gray-500">Carregando…</p> : null}
      {pessoas?.length === 0 ? (
        <Cartao className="text-center">
          <UserRound className="mx-auto mb-3 text-gray-400" size={40} />
          <p className="font-medium">Nenhuma pessoa monitorada ainda.</p>
          <p className="mt-1 text-sm text-gray-500">
            Cadastre quem vai usar o relógio e depois leia o QR code com o celular dela.
          </p>
          <div className="mt-4"><LinkPrimario href={`${base}/pessoas/nova`}>
              <Plus size={16} /> Cadastrar pessoa
            </LinkPrimario></div>
        </Cartao>
      ) : null}
      {pessoas?.some((p) => p.ativo && !p.pareado) ? (
        <Cartao className="mb-4">
          <h2 className="mb-3 font-semibold">Como ligar o celular da pessoa ao painel</h2>
          <ComoParear />
        </Cartao>
      ) : null}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5">
        {pessoas?.map((p) => {
          const s = situacao(p);
          return (
            <Link key={p.id} href={`${base}/pessoas/${p.id}`}>
              <Cartao className="h-full transition hover:shadow-md">
                <div className="flex items-start justify-between gap-2">
                  <p className="text-lg font-semibold text-gray-900">{p.nome}</p>
                  <span className="rounded-full px-2.5 py-1 text-xs font-medium" style={{ color: s.cor, background: `${s.cor}1A` }}>
                    {s.texto}
                  </span>
                </div>
                <div className="mt-4 grid grid-cols-2 gap-3">
                  <div className="rounded-xl bg-[#F3F6F8] p-3">
                    <p className="flex items-center gap-1 text-xs text-gray-500"><Heart size={14} /> Frequência cardíaca</p>
                    <p className="mt-1 text-xl font-bold">{p.ultima_fc?.valor ?? "—"}</p>
                    <p className="text-xs text-gray-500">{relativo(p.ultima_fc?.em)}</p>
                  </div>
                  <div className="rounded-xl bg-[#F3F6F8] p-3">
                    <p className="flex items-center gap-1 text-xs text-gray-500"><Droplet size={14} /> SpO2</p>
                    <p className="mt-1 text-xl font-bold">{p.ultima_spo2?.valor ?? "—"}</p>
                    <p className="text-xs text-gray-500">{relativo(p.ultima_spo2?.em)}</p>
                  </div>
                </div>
                <div className="mt-3">
                  <BateriaTexto bateria={p.bateria} minimo={p.bateria_minima} />
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-gray-500">
                  <span className="flex items-center gap-1"><Smartphone size={14} /> Último envio {relativo(p.ultimo_contato)}</span>
                  {p.fora_do_limite_24h ? (
                    <span className="flex items-center gap-1 font-medium text-red-700">
                      <AlertTriangle size={14} /> {p.fora_do_limite_24h} fora do limite em 24 h
                    </span>
                  ) : null}
                </div>
              </Cartao>
            </Link>
          );
        })}
      </div>
    </>
  );
}
