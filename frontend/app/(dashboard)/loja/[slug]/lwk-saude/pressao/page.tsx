"use client";

import { useEffect, useState } from "react";
import { EscolherPessoa, usePessoas } from "@/components/lwk-saude/EscolherPessoa";
import { GraficoPressao } from "@/components/lwk-saude/Graficos";
import { FiltroPeriodo } from "@/components/lwk-saude/pessoa/FiltroPeriodo";
import { quando } from "@/components/lwk-saude/pessoa/situacao";
import { Cartao, COR_SAUDE, Titulo } from "@/components/lwk-saude/SaudeShell";
import { mensagemErro, SaudeAPI, type MedicaoDetalhe, type Periodo, type ResumoPessoa } from "@/lib/lwk-saude-api";

export default function PressaoSaudePage() {
  const { pessoas, escolhida, escolher } = usePessoas();
  const [periodo, setPeriodo] = useState<Periodo>({ dias: 30 });
  const [resumo, setResumo] = useState<ResumoPessoa | null>(null);
  const [medicoes, setMedicoes] = useState<MedicaoDetalhe[] | null>(null);
  const [erro, setErro] = useState("");

  useEffect(() => {
    if (!escolhida) return;
    setResumo(null);
    setMedicoes(null);
    Promise.all([SaudeAPI.resumo(escolhida, periodo), SaudeAPI.medicoes(escolhida, "pressao", periodo)])
      .then(([r, m]) => {
        setResumo(r);
        setMedicoes(m.results);
      })
      .catch((e) => setErro(mensagemErro(e)));
  }, [escolhida, periodo]);

  return (
    <>
      <Titulo
        titulo="Pressão arterial"
        subtitulo="Medições recebidas pelo Health Connect. O registro manual (aparelho comum de pressão) entra na Etapa 4."
        acao={pessoas ? <EscolherPessoa pessoas={pessoas} escolhida={escolhida} aoEscolher={escolher} /> : null}
      />
      <div className="mb-4"><FiltroPeriodo valor={periodo} aoMudar={setPeriodo} /></div>
      {erro ? <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
      {resumo ? (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <Cartao><p className="text-sm text-gray-500">Última medição</p><p className="mt-1 text-2xl font-bold">{resumo.ultimos.pressao?.valor ?? "Sem dados"}</p><p className="text-xs text-gray-500">{quando(resumo.ultimos.pressao?.em)}</p></Cartao>
            <Cartao><p className="text-sm text-gray-500">Medições no período</p><p className="mt-1 text-2xl font-bold">{medicoes?.length ?? "—"}</p></Cartao>
          </div>
          {resumo.series.pressao?.length ? (
            <GraficoPressao serie={resumo.series.pressao} desde={resumo.desde} ate={resumo.ate} dias={resumo.dias} />
          ) : (
            <Cartao><p className="text-sm text-gray-500">Nenhuma pressão no período. O Galaxy Watch mede pressão só depois de calibrado com um aparelho de braço no app Samsung Health Monitor.</p></Cartao>
          )}
          {medicoes?.length ? (
            <div className="overflow-x-auto rounded-2xl border border-[#E2E8EC] bg-white">
              <table className="w-full text-sm">
                <thead className="text-left text-xs text-white" style={{ background: COR_SAUDE }}>
                  <tr><th className="px-4 py-2">Data e hora</th><th className="px-4 py-2">Pressão</th><th className="px-4 py-2">Origem</th></tr>
                </thead>
                <tbody>
                  {medicoes.map((m) => (
                    <tr key={m.id} className="border-t border-[#E2E8EC]">
                      <td className="px-4 py-2">{quando(m.em)}</td>
                      <td className="px-4 py-2 font-semibold">{m.valor}</td>
                      <td className="px-4 py-2 text-xs text-gray-600">{m.origem || "Health Connect"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </div>
      ) : escolhida ? <p className="text-sm text-gray-500">Carregando…</p> : null}
    </>
  );
}
