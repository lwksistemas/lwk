"use client";

import { useEffect, useState } from "react";
import { ChevronDown } from "lucide-react";
import { EscolherPessoa, usePessoas } from "@/components/lwk-saude/EscolherPessoa";
import { GraficoSono } from "@/components/lwk-saude/Graficos";
import { FiltroPeriodo } from "@/components/lwk-saude/pessoa/FiltroPeriodo";
import { quando } from "@/components/lwk-saude/pessoa/situacao";
import { Cartao, Titulo } from "@/components/lwk-saude/SaudeShell";
import { TabelaResponsiva, type Coluna } from "@/components/lwk-saude/TabelaResponsiva";
import { horasMinutos, mensagemErro, SaudeAPI, type NoiteSono, type Periodo, type ResumoPessoa, type SonoResumo } from "@/lib/lwk-saude-api";

function dataNoite(iso: string) {
  const d = new Date(`${iso}T12:00:00`);
  return d.toLocaleDateString("pt-BR", { weekday: "short", day: "2-digit", month: "2-digit" }).replace(".", "");
}

export default function SonoSaudePage() {
  const { pessoas, escolhida, escolher } = usePessoas();
  const [periodo, setPeriodo] = useState<Periodo>({ dias: 30 });
  const [resumo, setResumo] = useState<ResumoPessoa | null>(null);
  const [sono, setSono] = useState<SonoResumo | null>(null);
  const [aberta, setAberta] = useState<string | null>(null);
  const [erro, setErro] = useState("");

  useEffect(() => {
    if (!escolhida) return;
    setResumo(null);
    setSono(null);
    Promise.all([SaudeAPI.resumo(escolhida, periodo), SaudeAPI.sono(escolhida, periodo)])
      .then(([r, s]) => {
        setResumo(r);
        setSono(s);
      })
      .catch((e) => setErro(mensagemErro(e)));
  }, [escolhida, periodo]);

  const colunas: Coluna<NoiteSono>[] = [
    {
      titulo: "Noite",
      celular: "titulo",
      render: (n) => (
        <span className="flex items-center justify-between gap-2">
          <span className="capitalize">{dataNoite(n.noite)}</span>
          <ChevronDown size={16} className={`text-gray-400 transition md:hidden ${aberta === n.noite ? "rotate-180" : ""}`} />
        </span>
      ),
    },
    { titulo: "Dormiu", render: (n) => quando(n.dormiu) },
    { titulo: "Acordou", render: (n) => quando(n.acordou) },
    { titulo: "Tempo de sono", render: (n) => <b>{horasMinutos(n.total_min)}</b> },
    {
      titulo: "Situação",
      render: (n) =>
        n.parcial ? (
          <span className="rounded-full bg-amber-50 px-2 py-0.5 text-xs font-semibold text-amber-800" title="Menos de 3 horas registradas: sessão curta ou relógio tirado durante a noite.">Parcial</span>
        ) : (
          <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-800">Completa</span>
        ),
    },
    { titulo: "Sessões", render: (n) => n.sessoes.length },
  ];

  const noitesPeriodo = resumo?.por_dia.length ?? 0;

  return (
    <>
      <Titulo
        titulo="Sono"
        subtitulo="Noites registradas pelo relógio. Informativo: não é diagnóstico de distúrbio do sono."
        acao={pessoas ? <EscolherPessoa pessoas={pessoas} escolhida={escolhida} aoEscolher={escolher} /> : null}
      />
      <div className="mb-4"><FiltroPeriodo valor={periodo} aoMudar={setPeriodo} /></div>
      {erro ? <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
      {pessoas?.length === 0 ? <Cartao><p className="text-sm text-gray-500">Cadastre uma pessoa monitorada primeiro.</p></Cartao> : null}
      {resumo && sono ? (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Cartao className="p-4"><p className="text-xs text-gray-500">Noites com registro</p><p className="mt-1 text-xl font-bold sm:text-2xl">{sono.noites_com_dados} de {noitesPeriodo}</p></Cartao>
            <Cartao className="p-4"><p className="text-xs text-gray-500">Noites sem dados</p><p className="mt-1 text-xl font-bold sm:text-2xl">{Math.max(0, noitesPeriodo - sono.noites_com_dados)}</p></Cartao>
            <Cartao className="p-4"><p className="text-xs text-gray-500">Média nas noites registradas</p><p className="mt-1 text-xl font-bold sm:text-2xl">{sono.media_min === null ? "—" : horasMinutos(sono.media_min)}</p></Cartao>
            <Cartao className="p-4"><p className="text-xs text-gray-500">Última noite</p><p className="mt-1 text-xl font-bold sm:text-2xl">{sono.noites[0] ? horasMinutos(sono.noites[0].total_min) : "Sem dados"}</p><p className="text-xs text-gray-500">{sono.noites[0] ? quando(sono.noites[0].acordou) : ""}</p></Cartao>
          </div>
          <GraficoSono dias={resumo.por_dia} />
          <p className="text-xs text-gray-500">Dias sem barra = noite sem dados (não é zero hora dormida).</p>
          <TabelaResponsiva
            colunas={colunas}
            itens={sono.noites}
            chave={(n) => n.noite}
            vazio="Nenhuma noite registrada no período."
            aoClicar={(n) => setAberta(aberta === n.noite ? null : n.noite)}
            detalhe={(n) =>
              aberta === n.noite ? (
                <div className="space-y-2 text-xs">
                  <p className="font-semibold text-gray-700">Sessões desta noite</p>
                  <ul className="space-y-1">
                    {n.sessoes.map((s) => (
                      <li key={s.id} className="flex flex-wrap justify-between gap-2 rounded-lg bg-white px-2 py-1">
                        <span>{quando(s.inicio)} → {quando(s.fim)}</span>
                        <b>{horasMinutos(s.min)}</b>
                        <span className="text-gray-500">{s.origem}</span>
                      </li>
                    ))}
                  </ul>
                  <p className="text-gray-600">
                    Fases (leve, profundo, REM e despertares): {n.fases ? `${n.fases} registrados.` : "não disponibilizadas pela integração para esta noite."}
                  </p>
                </div>
              ) : null
            }
          />
        </div>
      ) : escolhida ? <p className="text-sm text-gray-500">Carregando…</p> : null}
    </>
  );
}
