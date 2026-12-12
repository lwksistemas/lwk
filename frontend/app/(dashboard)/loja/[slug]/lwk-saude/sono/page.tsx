"use client";

import { useEffect, useState } from "react";
import { Moon } from "lucide-react";
import { EscolherPessoa, usePessoas } from "@/components/lwk-saude/EscolherPessoa";
import { GraficoSono } from "@/components/lwk-saude/Graficos";
import { FiltroPeriodo } from "@/components/lwk-saude/pessoa/FiltroPeriodo";
import { quando } from "@/components/lwk-saude/pessoa/situacao";
import { Cartao, COR_SAUDE, Titulo } from "@/components/lwk-saude/SaudeShell";
import { horasMinutos, mensagemErro, SaudeAPI, type MedicaoDetalhe, type Periodo, type ResumoPessoa } from "@/lib/lwk-saude-api";

export default function SonoSaudePage() {
  const { pessoas, escolhida, escolher } = usePessoas();
  const [periodo, setPeriodo] = useState<Periodo>({ dias: 30 });
  const [resumo, setResumo] = useState<ResumoPessoa | null>(null);
  const [sessoes, setSessoes] = useState<MedicaoDetalhe[] | null>(null);
  const [erro, setErro] = useState("");

  useEffect(() => {
    if (!escolhida) return;
    setResumo(null);
    setSessoes(null);
    Promise.all([SaudeAPI.resumo(escolhida, periodo), SaudeAPI.medicoes(escolhida, "sono", periodo)])
      .then(([r, m]) => {
        setResumo(r);
        setSessoes(m.results);
      })
      .catch((e) => setErro(mensagemErro(e)));
  }, [escolhida, periodo]);

  const noites = (resumo?.por_dia ?? []).filter((d) => d.sono_min !== null);
  const media = noites.length ? noites.reduce((s, d) => s + (d.sono_min ?? 0), 0) / noites.length : null;

  return (
    <>
      <Titulo
        titulo="Sono"
        subtitulo="Noites registradas pelo relógio no Samsung Health. Informativo: não é diagnóstico de distúrbio do sono."
        acao={pessoas ? <EscolherPessoa pessoas={pessoas} escolhida={escolhida} aoEscolher={escolher} /> : null}
      />
      <div className="mb-4"><FiltroPeriodo valor={periodo} aoMudar={setPeriodo} /></div>
      {erro ? <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
      {pessoas?.length === 0 ? <Cartao><p className="text-sm text-gray-500">Cadastre uma pessoa monitorada primeiro.</p></Cartao> : null}
      {resumo ? (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <Cartao><p className="text-sm text-gray-500">Noites com registro</p><p className="mt-1 text-2xl font-bold">{noites.length} de {resumo.por_dia.length}</p></Cartao>
            <Cartao><p className="text-sm text-gray-500">Média por noite</p><p className="mt-1 text-2xl font-bold">{media === null ? "—" : horasMinutos(media)}</p></Cartao>
            <Cartao><p className="text-sm text-gray-500">Última noite</p><p className="mt-1 text-2xl font-bold">{resumo.ultimos.sono?.valor ?? "Sem dados"}</p><p className="text-xs text-gray-500">{quando(resumo.ultimos.sono?.em)}</p></Cartao>
          </div>
          <GraficoSono dias={resumo.por_dia} />
          <div className="overflow-x-auto rounded-2xl border border-[#E2E8EC] bg-white">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-white" style={{ background: COR_SAUDE }}>
                <tr><th className="px-4 py-2">Dormiu</th><th className="px-4 py-2">Acordou</th><th className="px-4 py-2">Duração</th><th className="px-4 py-2">Fases</th><th className="px-4 py-2">Origem</th></tr>
              </thead>
              <tbody>
                {sessoes === null ? <tr><td colSpan={5} className="px-4 py-3 text-gray-500">Carregando…</td></tr> : null}
                {sessoes?.length === 0 ? <tr><td colSpan={5} className="px-4 py-3 text-gray-500">Nenhuma noite registrada no período.</td></tr> : null}
                {sessoes?.map((s) => (
                  <tr key={s.id} className="border-t border-[#E2E8EC]">
                    <td className="px-4 py-2">{quando(s.inicio)}</td>
                    <td className="px-4 py-2">{quando(s.fim)}</td>
                    <td className="px-4 py-2 font-semibold"><Moon size={14} className="mr-1 inline text-indigo-500" />{s.valor}</td>
                    <td className="px-4 py-2 text-xs text-gray-600">{s.detalhe || "Fases não informadas"}</td>
                    <td className="px-4 py-2 text-xs text-gray-600">{s.origem}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-gray-500">
            Sono leve, profundo, REM e despertares aparecem quando o Samsung Health envia as fases para o Health Connect (próxima etapa).
          </p>
        </div>
      ) : escolhida ? <p className="text-sm text-gray-500">Carregando…</p> : null}
    </>
  );
}
