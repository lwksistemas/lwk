"use client";

import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { GraficoLinha } from "@/components/lwk-saude/Graficos";
import { TabelaResponsiva } from "@/components/lwk-saude/TabelaResponsiva";
import { mensagemErro, SaudeAPI, type MedicaoDetalhe, type Paginado, type Periodo, type PessoaSaude, type ResumoPessoa } from "@/lib/lwk-saude-api";
import { rotuloPeriodo } from "./FiltroPeriodo";
import { TODOS, quando } from "./situacao";

const UNIDADE: Record<string, string> = {
  frequencia_cardiaca: "bpm", fc_repouso: "bpm", spo2: "%", respiracao: "rpm", hrv: "ms", temp_pele: "°C", temp_corporal: "°C",
  calorias: "kcal", calorias_ativas: "kcal", distancia: "m", andares: "andares", elevacao: "m", vo2: "ml/kg/min",
  peso: "kg", gordura: "%", metabolismo: "kcal", glicemia: "mg/dL", altura: "cm",
};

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
      <div className="flex max-h-[92dvh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl bg-[#F3F6F8] shadow-xl">
        <div className="flex items-center justify-between bg-white px-5 py-3">
          <div>
            <h2 className="text-lg font-semibold">{ind?.nome ?? tipo}</h2>
            <p className="text-xs text-gray-500">{pessoa.nome} · {rotuloPeriodo(periodo)}</p>
          </div>
          <button type="button" onClick={aoFechar} className="grid h-11 w-11 place-items-center rounded-xl hover:bg-gray-100" aria-label="Fechar"><X size={18} /></button>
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
          {erro ? <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
          <TabelaResponsiva
            colunas={[
              {
                titulo: "Medição",
                celular: "titulo",
                render: (m: MedicaoDetalhe) => (
                  <span className="flex flex-col">
                    <span>{quando(m.em)}</span>
                    {m.inicio !== m.fim ? <span className="text-xs font-normal text-gray-500">intervalo {quando(m.inicio)} – {quando(m.fim)}</span> : null}
                  </span>
                ),
              },
              {
                titulo: "Valor",
                render: (m: MedicaoDetalhe) => (
                  <span className={`font-semibold ${m.fora_do_limite ? "text-red-700" : ""}`}>
                    {m.valor}
                    {m.detalhe ? <span className="block text-xs font-normal text-gray-500">{m.detalhe}</span> : null}
                  </span>
                ),
              },
              { titulo: "Origem", render: (m: MedicaoDetalhe) => <span className="text-xs text-gray-600">{m.origem || "—"}</span> },
              {
                titulo: "Chegou ao LWK",
                render: (m: MedicaoDetalhe) => (
                  <span className="text-xs text-gray-600">
                    {quando(m.recebido_em)}
                    {m.importacao ? <span className="ml-1 rounded bg-gray-100 px-1.5 py-0.5">importação</span> : null}
                  </span>
                ),
              },
            ]}
            itens={erro ? [] : dados?.results ?? null}
            chave={(m) => m.id}
            vazio="Sem dados no período."
            destaque={(m) => m.fora_do_limite}
          />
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
