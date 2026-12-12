"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { CardCelular, CardRelogio } from "@/components/lwk-saude/pessoa/DispositivosVinculados";
import { Cartao, Titulo } from "@/components/lwk-saude/SaudeShell";
import { mensagemErro, SaudeAPI } from "@/lib/lwk-saude-api";

type Item = Awaited<ReturnType<typeof SaudeAPI.dispositivos>>[number];

export default function DispositivosSaudePage() {
  const { slug } = useParams<{ slug: string }>();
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
    if (!window.confirm("Desconectar este celular? Ele para de enviar dados até ser pareado de novo.")) return;
    try {
      await SaudeAPI.revogar(id);
      carregar();
    } catch (e) {
      setErro(mensagemErro(e));
    }
  }

  const ativos = (itens ?? []).filter((d) => d.ativo);
  const antigos = (itens ?? []).filter((d) => !d.ativo);

  return (
    <>
      <Titulo titulo="Dispositivos" subtitulo="Celulares pareados e relógios de cada pessoa. O celular comunicar não quer dizer que o relógio esteja medindo." />
      {erro ? <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
      {itens === null && !erro ? <p className="text-sm text-gray-500">Carregando…</p> : null}
      {itens?.length === 0 ? (
        <Cartao><p className="text-sm text-gray-500">Nenhum celular pareado. Abra a pessoa monitorada e toque em “Parear celular”.</p></Cartao>
      ) : null}
      <div className="space-y-4">
        {ativos.map((d) => (
          <div key={d.id} className="rounded-2xl border border-[#E2E8EC] bg-[#F8FAFB] p-4">
            <Link href={`/loja/${slug}/lwk-saude/pessoas/${d.pessoa_id}`} className="mb-3 inline-block font-semibold text-[#0F766E] hover:underline">{d.pessoa}</Link>
            <div className="grid grid-cols-1 gap-3 [&>*]:min-w-0 md:grid-cols-2">
              <CardCelular d={d} minimo={d.bateria_minima} aoDesconectar={() => desconectar(d.id)} />
              <CardRelogio d={d} ultimaDoRelogio={d.ultima_do_relogio} minimo={d.bateria_minima} semMedirHoras={d.sem_medicao_horas} />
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
