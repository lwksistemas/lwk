"use client";

import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { GraficoLinha } from "@/components/lwk-saude/Graficos";
import { COR_SAUDE } from "@/components/lwk-saude/SaudeShell";
import { mensagemErro, SaudeAPI, type MedicaoDetalhe, type Paginado, type Periodo, type PessoaSaude, type ResumoPessoa } from "@/lib/lwk-saude-api";
import { rotuloPeriodo } from "./FiltroPeriodo";
import { TODOS, quando } from "./situacao";

const UNIDADE: Record<string, string> = { frequencia_cardiaca: "bpm", fc_repouso: "bpm", spo2: "%", respiracao: "rpm", hrv: "ms", temp_pele: "°C", temp_corporal: "°C" };

/** Janela com o histórico de um indicador no período: gráfico (quando numérico) e a lista das medições. */
export function HistoricoIndicador({
  tipo,
  pessoa,
  resumo,
  periodo,
  aoFechar,
}: {
  tipo: string;
  pessoa: PessoaSaude;
  resumo: ResumoPessoa;
  periodo: Periodo;
  aoFechar: () => void;
}) {
  const ind = TODOS.find((i) => i.tipo === tipo);
  const [pagina, setPagina] = useState(1);
  const [dados, setDados] = useState<Paginado<MedicaoDetalhe> | null>(null);
  const [erro, setErro] = useState("");

  useEffect(() => {
    setDados(null);
    SaudeAPI.medicoes(pessoa.id, tipo, periodo, pagina)
      .then(setDados)
      .catch((e) => setErro(mensagemErro(e)));
  }, [pessoa.id, tipo, periodo, pagina]);

  useEffect(() => {
    const fechar = (e: KeyboardEvent) => e.key === "Escape" && aoFechar();
    window.addEventListener("keydown", fechar);
    return () => window.removeEventListener("keydown", fechar);
  }, [aoFechar]);

  const serie = resumo.series[tipo];
  const limites =
    tipo === "frequencia_cardiaca"
      ? { maximo: pessoa.fc_maxima, minimo: pessoa.fc_minima }
      : tipo === "spo2"
        ? { minimo: pessoa.spo2_minima }
        : {};

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/40 p-3" role="dialog" aria-modal="true">
      <div className="flex max-h-[92vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl bg-[#F3F6F8] shadow-xl">
        <div className="flex items-center justify-between bg-white px-5 py-3">
          <div>
            <h2 className="text-lg font-semibold">{ind?.nome ?? tipo}</h2>
            <p className="text-xs text-gray-500">{pessoa.nome} · {rotuloPeriodo(periodo)}</p>
          </div>
          <button type="button" onClick={aoFechar} className="rounded-lg p-2 hover:bg-gray-100" aria-label="Fechar"><X size={18} /></button>
        </div>
        <div className="space-y-4 overflow-y-auto p-4">
          {serie?.length ? (
            <GraficoLinha
              titulo={ind?.nome ?? tipo}
              unidade={UNIDADE[tipo] ?? ""}
              serie={serie}
              desde={resumo.desde}
              ate={resumo.ate}
              dias={resumo.dias}
              cor={ind?.cor}
              vazio=""
              {...limites}
            />
          ) : null}
          <div className="overflow-x-auto rounded-2xl border border-[#E2E8EC] bg-white">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-white" style={{ background: COR_SAUDE }}>
                <tr>
                  <th className="px-4 py-2">Medição</th>
                  <th className="px-4 py-2">Valor</th>
                  <th className="px-4 py-2">Origem</th>
                  <th className="px-4 py-2">Chegou ao LWK</th>
                </tr>
              </thead>
              <tbody>
                {erro ? <tr><td colSpan={4} className="px-4 py-3 text-red-700">{erro}</td></tr> : null}
                {!dados && !erro ? <tr><td colSpan={4} className="px-4 py-3 text-gray-500">Carregando…</td></tr> : null}
                {dados?.results.length === 0 ? <tr><td colSpan={4} className="px-4 py-3 text-gray-500">Sem dados no período.</td></tr> : null}
                {dados?.results.map((m) => (
                  <tr key={m.id} className={`border-t border-[#E2E8EC] ${m.fora_do_limite ? "bg-red-50" : ""}`}>
                    <td className="whitespace-nowrap px-4 py-2">
                      {quando(m.em)}
                      {m.inicio !== m.fim ? <span className="block text-xs text-gray-500">intervalo {quando(m.inicio)} – {quando(m.fim)}</span> : null}
                    </td>
                    <td className={`px-4 py-2 font-semibold ${m.fora_do_limite ? "text-red-700" : ""}`}>
                      {m.valor}
                      {m.detalhe ? <span className="block text-xs font-normal text-gray-500">{m.detalhe}</span> : null}
                    </td>
                    <td className="px-4 py-2 text-xs text-gray-600">{m.origem || "—"}</td>
                    <td className="whitespace-nowrap px-4 py-2 text-xs text-gray-600">
                      {quando(m.recebido_em)}
                      {m.importacao ? <span className="ml-1 rounded bg-gray-100 px-1.5 py-0.5">importação</span> : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {dados && dados.total_pages > 1 ? (
            <div className="flex items-center justify-end gap-2 text-sm">
              <button type="button" disabled={pagina <= 1} onClick={() => setPagina((p) => p - 1)} className="rounded-lg border border-[#E2E8EC] bg-white px-3 py-1.5 disabled:opacity-40">Anterior</button>
              <span>Página {dados.page} de {dados.total_pages} · {dados.count} medições</span>
              <button type="button" disabled={pagina >= dados.total_pages} onClick={() => setPagina((p) => p + 1)} className="rounded-lg border border-[#E2E8EC] bg-white px-3 py-1.5 disabled:opacity-40">Próxima</button>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}
