"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { EscolherPessoa, usePessoas } from "@/components/lwk-saude/EscolherPessoa";
import { CardCelular, CardRelogio } from "@/components/lwk-saude/pessoa/DispositivosVinculados";
import { Cartao, Titulo } from "@/components/lwk-saude/SaudeShell";
import { mensagemErro, SaudeAPI } from "@/lib/lwk-saude-api";

type Item = Awaited<ReturnType<typeof SaudeAPI.dispositivos>>[number];

export default function DispositivosSaudePage() {
  const { slug } = useParams<{ slug: string }>();
  const { pessoas: listaPessoas, escolhida, escolher } = usePessoas();
  const [itens, setItens] = useState<Item[] | null>(null);
  const [erro, setErro] = useState("");

  const carregar = () =>
    SaudeAPI.dispositivos()
      .then(setItens)
      .catch((e) => setErro(mensagemErro(e, "Não foi possível carregar os dispositivos.")));

  useEffect(() => {
    carregar();
    const timer = window.setInterval(carregar, 60_000);
    return () => window.clearInterval(timer);
  }, []);

  async function desconectar(id: number) {
    const aparelho = itens?.find((d) => d.id === id)?.tipo === "relogio" ? "este relógio" : "este celular";
    if (!window.confirm(`Desconectar ${aparelho}? Ele para de enviar dados até ser pareado de novo.`)) return;
    try {
      await SaudeAPI.revogar(id);
      carregar();
    } catch (e) {
      setErro(mensagemErro(e));
    }
  }

  // Só os aparelhos da pessoa escolhida no menu.
  const daPessoa = (itens ?? []).filter((d) => d.pessoa_id === escolhida);
  const ativos = daPessoa.filter((d) => d.ativo);
  // Uma caixa por pessoa: celular(es) e relógio direto juntos.
  const pessoas = Array.from(new Set(ativos.map((d) => d.pessoa_id))).map((id) => {
    const dela = ativos.filter((d) => d.pessoa_id === id);
    return { id, primeiro: dela[0], celulares: dela.filter((d) => d.tipo !== "relogio"), relogio: dela.find((d) => d.tipo === "relogio") };
  });
  const antigos = daPessoa.filter((d) => !d.ativo);

  return (
    <>
      <Titulo
        titulo="Dispositivos"
        subtitulo="Celular e relógio desta pessoa. O celular comunicar não quer dizer que o relógio esteja medindo."
        acao={listaPessoas ? <EscolherPessoa pessoas={listaPessoas} escolhida={escolhida} aoEscolher={escolher} /> : null}
      />
      {erro ? <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
      {itens === null && !erro ? <p className="text-sm text-gray-500">Carregando…</p> : null}
      {itens !== null && escolhida && daPessoa.length === 0 ? (
        <Cartao><p className="text-sm text-gray-500">Nenhum aparelho pareado para esta pessoa. Abra o Resumo e toque em “Parear celular” ou “Parear relógio”.</p></Cartao>
      ) : null}
      <div className="space-y-4">
        {pessoas.map(({ id, primeiro, celulares, relogio }) => (
          <div key={id} className="rounded-2xl border border-[#E2E8EC] bg-[#F8FAFB] p-4">
            <Link href={`/loja/${slug}/lwk-saude/pessoas/${id}`} className="mb-3 inline-block font-semibold text-[#0F766E] hover:underline">{primeiro.pessoa}</Link>
            <div className="grid grid-cols-1 gap-3 [&>*]:min-w-0 md:grid-cols-2">
              {celulares.map((d) => (
                <CardCelular key={d.id} d={d} minimo={d.bateria_minima} aoDesconectar={() => desconectar(d.id)} />
              ))}
              <CardRelogio
                d={celulares[0]}
                direto={relogio}
                ultimaDoRelogio={primeiro.ultima_do_relogio}
                minimo={primeiro.bateria_minima}
                semMedirHoras={primeiro.sem_medicao_horas}
                aoDesconectar={relogio ? () => desconectar(relogio.id) : undefined}
              />
            </div>
          </div>
        ))}
      </div>
      {antigos.length ? (
        <Cartao className="mt-4">
          <h2 className="mb-2 font-semibold">Desconectados</h2>
          <ul className="divide-y divide-[#E2E8EC] text-sm">
            {antigos.map((d) => (
              <li key={d.id} className="flex justify-between py-2">
                <span>{d.nome} · {d.pessoa}</span>
                <span className="text-xs text-gray-500">pareado em {new Date(d.pareado_em).toLocaleDateString("pt-BR")}</span>
              </li>
            ))}
          </ul>
        </Cartao>
      ) : null}
    </>
  );
}
