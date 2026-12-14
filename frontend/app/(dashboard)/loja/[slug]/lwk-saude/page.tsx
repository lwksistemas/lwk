"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { AlertTriangle, BellRing, ChevronRight, Droplet, Gauge, Heart, MapPin, Moon, Plus, Smartphone, Users, Watch } from "lucide-react";
import { Avatar, NivelBateria, SeloSituacao } from "@/components/lwk-saude/Comuns";
import { frescor, quando, situacaoMonitoramento } from "@/components/lwk-saude/pessoa/situacao";
import { AvisoWhatsApp, Cartao, ComoParear, LinkPrimario, Titulo } from "@/components/lwk-saude/SaudeShell";
import { mensagemErro, SaudeAPI, type PessoaPainel, type TotaisPainel, type ValorPainel } from "@/lib/lwk-saude-api";

function Indicador({ icone: Icone, rotulo, valor, cor }: { icone: typeof Users; rotulo: string; valor: number | string; cor: string }) {
  return (
    <Cartao className="flex flex-col items-start gap-2 p-3 sm:flex-row sm:items-center sm:gap-3 sm:p-4">
      <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl sm:h-11 sm:w-11" style={{ background: `${cor}14`, color: cor }}><Icone size={20} /></span>
      <span className="min-w-0">
        <span className="block whitespace-nowrap text-xl font-bold leading-tight text-gray-900 sm:text-2xl">{valor}</span>
        <span className="block text-xs text-gray-500">{rotulo}</span>
      </span>
    </Cartao>
  );
}

function Sinal({ icone: Icone, rotulo, tipo, dado, cor }: { icone: typeof Heart; rotulo: string; tipo: string; dado: ValorPainel | null; cor: string }) {
  const antigo = dado && frescor(tipo, dado.em) === "antiga";
  return (
    <div className="min-w-0 rounded-xl bg-[#F3F6F8] p-2.5">
      <p className="flex items-center gap-1 truncate text-[11px] text-gray-500"><Icone size={13} style={{ color: cor }} /> {rotulo}</p>
      <p className={`truncate text-base font-bold ${dado ? (antigo ? "text-gray-400" : "text-gray-900") : "text-gray-300"}`}>{dado?.valor ?? "Sem dados"}</p>
      <p className="truncate text-[11px] text-gray-500">{dado ? `${quando(dado.em)}${antigo ? " · antigo" : ""}` : " "}</p>
    </div>
  );
}

function CardPessoa({ p, base }: { p: PessoaPainel; base: string }) {
  const estado = situacaoMonitoramento(p);
  return (
    <Cartao className="flex h-full flex-col gap-3 p-4">
      <div className="flex items-start gap-3">
        <Avatar nome={p.nome} />
        <div className="min-w-0 flex-1">
          <p className="truncate text-lg font-semibold text-gray-900">{p.nome}</p>
          <SeloSituacao estado={estado} comDetalhe />
          {p.fora_da_area_desde ? (
            <p className="mt-1 inline-flex items-center gap-1 rounded-full bg-red-50 px-2.5 py-1 text-xs font-semibold text-red-700">
              <MapPin size={13} /> Fora da área segura desde {quando(p.fora_da_area_desde)}
            </p>
          ) : null}
        </div>
      </div>
      <div className="grid grid-cols-2 gap-2">
        <Sinal icone={Heart} rotulo="Freq. cardíaca" tipo="frequencia_cardiaca" dado={p.ultima_fc} cor="#DC2626" />
        <Sinal icone={Droplet} rotulo="Oxigenação" tipo="spo2" dado={p.ultima_spo2} cor="#0284C7" />
        <Sinal icone={Gauge} rotulo="Pressão" tipo="pressao" dado={p.ultima_pressao} cor="#059669" />
        <Sinal icone={Moon} rotulo="Sono" tipo="sono" dado={p.ultimo_sono} cor="#6366F1" />
      </div>
      <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 text-xs">
        <dt className="flex items-center gap-1 text-gray-500"><Smartphone size={13} /> Celular</dt>
        <dd className="text-right">
          {p.relogio_direto && p.tem_celular === false ? <span className="text-gray-400">não usa</span> : <NivelBateria nivel={p.bateria?.bateria_celular} carregando={p.bateria?.celular_carregando} minimo={p.bateria_minima} />}
        </dd>
        <dt className="flex items-center gap-1 text-gray-500"><Watch size={13} /> Relógio</dt>
        <dd className="text-right"><NivelBateria nivel={p.bateria?.bateria_relogio} carregando={p.bateria?.relogio_carregando} minimo={p.bateria_minima} /></dd>
        <dt className="text-gray-500">Última medição</dt>
        <dd className="text-right">{quando(p.ultima_medicao)}</dd>
        <dt className="text-gray-500">Última comunicação</dt>
        <dd className="text-right">{quando(p.ultimo_contato)}</dd>
      </dl>
      {p.alertas_24h ? (
        <p className="flex items-center gap-1 text-xs font-semibold text-red-700"><AlertTriangle size={14} /> {p.alertas_24h} alerta(s) nas últimas 24 h</p>
      ) : null}
      <Link href={`${base}/pessoas/${p.id}`} className="mt-auto inline-flex min-h-[44px] items-center justify-center gap-1 rounded-xl border border-[#0F766E] text-sm font-semibold text-[#0F766E] hover:bg-[#F0FDFA]">
        Ver acompanhamento <ChevronRight size={16} />
      </Link>
    </Cartao>
  );
}

export default function PainelSaudePage() {
  const { slug } = useParams<{ slug: string }>();
  const base = `/loja/${slug}/lwk-saude`;
  const [pessoas, setPessoas] = useState<PessoaPainel[] | null>(null);
  const [totais, setTotais] = useState<TotaisPainel | null>(null);
  const [erro, setErro] = useState("");
  const semCelular = pessoas?.filter((p) => p.ativo && !p.pareado).length ?? 0;

  useEffect(() => {
    let ativo = true;
    const carregar = () =>
      SaudeAPI.painelCompleto()
        .then((dados) => {
          if (!ativo) return;
          setPessoas(dados.pessoas);
          setTotais(dados.totais);
        })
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
      {totais ? (
        <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Indicador icone={Users} rotulo="Pessoas monitoradas" valor={totais.pessoas} cor="#0F766E" />
          <Indicador icone={Smartphone} rotulo="Aparelhos comunicando" valor={`${totais.celulares_comunicando} de ${totais.pessoas}`} cor="#0284C7" />
          <Indicador icone={AlertTriangle} rotulo="Parcial ou desatualizado" valor={totais.parciais} cor="#B45309" />
          <Indicador icone={BellRing} rotulo="Alertas nas últimas 24 h" valor={totais.alertas_24h} cor="#B91C1C" />
        </div>
      ) : null}
      {pessoas === null && !erro ? <p className="text-sm text-gray-500">Carregando…</p> : null}
      {pessoas?.length === 0 ? (
        <Cartao className="text-center">
          <p className="font-medium">Nenhuma pessoa monitorada ainda.</p>
          <p className="mt-1 text-sm text-gray-500">Cadastre quem vai usar o relógio e depois leia o QR code com o celular dela.</p>
          <div className="mt-4"><LinkPrimario href={`${base}/pessoas/nova`}><Plus size={16} /> Cadastrar pessoa</LinkPrimario></div>
        </Cartao>
      ) : null}
      {semCelular ? (
        <details className="mb-4 rounded-2xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          <summary className="flex min-h-[44px] cursor-pointer items-center gap-2 font-medium">
            <Smartphone size={16} className="shrink-0" />
            {semCelular === 1 ? "1 pessoa ainda sem aparelho pareado." : `${semCelular} pessoas ainda sem aparelho pareado.`}
            <span className="ml-auto shrink-0 text-xs font-semibold underline">Como ligar</span>
          </summary>
          <div className="mt-2 rounded-xl bg-white p-3 text-gray-800"><ComoParear /></div>
        </details>
      ) : null}
      <div className="grid grid-cols-1 gap-4 [&>*]:min-w-0 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
        {pessoas?.map((p) => <CardPessoa key={p.id} p={p} base={base} />)}
      </div>
    </>
  );
}
