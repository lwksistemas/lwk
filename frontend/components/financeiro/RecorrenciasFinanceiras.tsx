"use client";

import { useEffect, useState } from "react";
import apiClient from "@/lib/api-client";
import { dinheiro } from "@/lib/financeiro-tipos";
import { MarcaInstituicao } from "./ContaFormulario";
import { JanelaFinanceira } from "./JanelaFinanceira";
import { CampoDataFinanceira } from "./CampoDataFinanceira";

type Serie = {
  id: number; modalidade: string; tipo: string; descricao: string; valor: string; valor_modo: string;
  frequencia: string; intervalo: number; unidade: string; situacao: string; conta: string;
  instituicao: string; instituicao_codigo: string; categoria: string; subcategoria: string;
  proximo_vencimento: string;
};
type Resumo = {
  ativas: number; pausadas: number; encerradas: number; receitas_mensais: string; despesas_mensais: string; series: Serie[];
};
type Afetada = { id: number; numero: number; descricao: string; vencimento: string; valor: string };
type Historico = {
  id: number; quando: string; usuario: string; operacao: string; alcance: string;
  mudancas: { campo: string; antes: unknown; depois: unknown }[];
  alteradas: number[]; preservadas: { id: number; motivo: string }[];
};

function rotuloCampo(campo: string) {
  const nomes: Record<string, string> = { descricao: "Descrição", valor: "Valor", valor_modo: "Modo do valor", frequencia: "Frequência", intervalo: "Intervalo", unidade: "Unidade", termino: "Término", quantidade: "Quantidade", data_fim: "Data final", situacao: "Situação" };
  return nomes[campo] || campo;
}

function valorHistorico(campo: string, valor: unknown) {
  if (valor == null || valor === "") return "—";
  const texto = String(valor);
  if (campo === "valor") return dinheiro(texto);
  if (campo === "data_fim" && texto.includes("-")) return texto.split("-").reverse().join("/");
  return texto;
}

const FREQUENCIA: Record<string, string> = {
  diaria: "Diária", semanal: "Semanal", quinzenal: "Quinzenal", mensal: "Mensal", anual: "Anual", personalizada: "Personalizada",
};

export function RecorrenciasFinanceiras({ onAtualizado }: { onAtualizado?: () => void }) {
  const [resumo, setResumo] = useState<Resumo | null>(null);
  const [erro, setErro] = useState("");
  const [afetadas, setAfetadas] = useState<{ serie: Serie; acao: "pausar" | "encerrar"; itens: Afetada[] } | null>(null);
  const [retomada, setRetomada] = useState("");
  const [historico, setHistorico] = useState<{ descricao: string; itens: Historico[] } | null>(null);

  function quando(iso: string): string {
    const data = new Date(iso);
    if (Number.isNaN(data.getTime())) return "—";
    return data.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
  }

  function carregar() {
    apiClient.get<Resumo>("/financeiro/series/").then((resposta) => setResumo(resposta.data)).catch(() => setErro("Não foi possível carregar as recorrências."));
  }

  useEffect(() => { carregar(); }, []);

  async function preparar(serie: Serie, acao: "pausar" | "encerrar") {
    const resposta = await apiClient.post<{ afetadas: Afetada[] }>(`/financeiro/series/${serie.id}/${acao}/`, {});
    setAfetadas({ serie, acao, itens: resposta.data.afetadas || [] });
  }

  async function confirmar() {
    if (!afetadas) return;
    await apiClient.post(`/financeiro/series/${afetadas.serie.id}/${afetadas.acao}/`, { confirmar: true });
    setAfetadas(null);
    carregar();
    onAtualizado?.();
  }

  async function reativar(serie: Serie) {
    if (!retomada) return;
    await apiClient.post(`/financeiro/series/${serie.id}/reativar/`, { data_retomada: retomada });
    setRetomada("");
    carregar();
    onAtualizado?.();
  }

  return (
    <div className="min-w-0 space-y-4">
      <h1 className="text-2xl font-bold">Lançamentos recorrentes</h1>
      {erro && <p className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-800">{erro}</p>}
      <section className="grid grid-cols-2 gap-2 lg:grid-cols-5">
        {[
          ["Ativas", resumo?.ativas],
          ["Pausadas", resumo?.pausadas],
          ["Encerradas", resumo?.encerradas],
          ["Receitas mensais", dinheiro(resumo?.receitas_mensais)],
          ["Despesas mensais", dinheiro(resumo?.despesas_mensais)],
        ].map(([titulo, valor]) => (
          <article key={String(titulo)} className="rounded-2xl border border-slate-200 bg-white p-3">
            <p className="text-xs text-slate-500">{titulo}</p>
            <p className="text-lg font-bold">{valor ?? "—"}</p>
          </article>
        ))}
      </section>
      <section className="w-full max-w-full overflow-x-auto rounded-3xl border border-slate-200 bg-white">
        <table data-col-ajuste="conteudo" className="w-full min-w-[1360px] text-sm">
          <thead className="text-left text-xs text-slate-500"><tr><th className="px-4 py-3">Descrição</th><th className="px-4 py-3">Tipo</th><th className="px-4 py-3">Categoria</th><th className="min-w-[13rem] px-4 py-3">Conta</th><th className="min-w-[8.5rem] px-4 py-3">Frequência</th><th className="col-valor-completo min-w-[11rem] whitespace-nowrap px-4 py-3" data-col-min="168">Valor</th><th className="px-4 py-3">Próximo</th><th className="px-4 py-3">Situação</th><th className="min-w-[16rem] px-4 py-3" /></tr></thead>
          <tbody>
            {resumo?.series.map((serie) => (
              <tr key={serie.id} className="border-t border-slate-100">
                <td className="px-4 py-3 font-medium">{serie.descricao}</td>
                <td className="px-4 py-3">{serie.tipo === "receita" ? "Receita" : "Despesa"}</td>
                <td className="px-4 py-3">{serie.categoria || "—"}{serie.subcategoria ? ` · ${serie.subcategoria}` : ""}</td>
                <td className="min-w-[12rem] px-4 py-3"><span className="inline-flex items-center gap-2 whitespace-nowrap"><MarcaInstituicao codigo={serie.instituicao_codigo} nome={serie.instituicao || serie.conta} />{serie.conta}</span></td>
                <td className="min-w-[8rem] whitespace-nowrap px-4 py-3">{FREQUENCIA[serie.frequencia] || serie.frequencia}</td>
                <td className="col-valor-completo min-w-[11rem] whitespace-nowrap px-4 py-3">{dinheiro(serie.valor)}<br /><span className="text-xs text-slate-500">{serie.valor_modo === "variavel" ? "Variável" : "Fixo"}</span></td>
                <td className="whitespace-nowrap px-4 py-3">{serie.proximo_vencimento ? serie.proximo_vencimento.split("-").reverse().join("/") : "—"}</td>
                <td className="px-4 py-3">{serie.situacao}</td>
                <td className="min-w-[16rem] space-x-3 whitespace-nowrap px-4 py-3">
                  {serie.situacao === "ativa" && <button type="button" className="font-semibold text-amber-800" onClick={() => void preparar(serie, "pausar")}>Pausar</button>}
                  {serie.situacao === "pausada" && (
                    <span className="inline-flex items-center gap-1">
                      <CampoDataFinanceira rotulo={`Retomada de ${serie.descricao}`} valor={retomada} onChange={setRetomada} className="rounded border px-1 py-0.5 text-xs" />
                      <button type="button" className="font-semibold text-emerald-700" onClick={() => void reativar(serie)}>Reativar</button>
                    </span>
                  )}
                  {serie.situacao !== "encerrada" && <button type="button" className="font-semibold text-rose-700" onClick={() => void preparar(serie, "encerrar")}>Encerrar</button>}
                  <button type="button" className="font-semibold text-slate-700" onClick={() => void apiClient.get<{ descricao: string; historico: Historico[] }>(`/financeiro/series/${serie.id}/`).then((resposta) => setHistorico({ descricao: resposta.data.descricao, itens: resposta.data.historico || [] }))}>Histórico</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {resumo && resumo.series.length === 0 && <p className="p-6 text-center text-sm text-slate-500">Nenhuma recorrência cadastrada.</p>}
      </section>
      {historico && (
        <JanelaFinanceira titulo={`Histórico · ${historico.descricao}`} onFechar={() => setHistorico(null)}>
          {historico.itens.length === 0 ? <p className="text-sm text-slate-500">Nenhuma alteração registrada nesta série.</p> : (
            <ol className="space-y-3">
              {historico.itens.map((item) => (
                <li key={item.id} className="rounded-xl border border-slate-200 p-3 text-sm">
                  <p className="font-semibold">{item.operacao}</p>
                  <p className="text-slate-500">{quando(item.quando)} · {item.usuario || "Sistema"} · {item.alcance}</p>
                  {item.mudancas.length > 0 && (
                    <ul className="mt-2 space-y-1">
                      {item.mudancas.map((mudanca) => <li key={mudanca.campo}>{rotuloCampo(mudanca.campo)}: {valorHistorico(mudanca.campo, mudanca.antes)} → {valorHistorico(mudanca.campo, mudanca.depois)}</li>)}
                    </ul>
                  )}
                  {item.alteradas.length > 0 && <p className="mt-2">{item.operacao === "Criação" ? "Ocorrências criadas" : "Ocorrências alteradas"}: {item.alteradas.map((id) => `nº ${id}`).join(", ")}</p>}
                  {item.preservadas.length > 0 && <p>Preservadas: {item.preservadas.map((ocorrencia) => `nº ${ocorrencia.id} (${ocorrencia.motivo})`).join(", ")}</p>}
                </li>
              ))}
            </ol>
          )}
        </JanelaFinanceira>
      )}
      {afetadas && (
        <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm">
          <p className="font-semibold">{afetadas.acao === "pausar" ? "Pausar" : "Encerrar"} {afetadas.serie.descricao}</p>
          <p className="mt-1">Ocorrências futuras em aberto que serão {afetadas.acao === "pausar" ? "suspensas" : "canceladas"}:</p>
          <ul className="mt-2 max-h-40 overflow-y-auto">
            {afetadas.itens.length === 0 && <li>Nenhuma ocorrência futura em aberto.</li>}
            {afetadas.itens.map((item) => <li key={item.id}>nº {item.numero} · {item.vencimento.split("-").reverse().join("/")} · {dinheiro(item.valor)}</li>)}
          </ul>
          <div className="mt-3 flex gap-2">
            <button type="button" className="rounded-xl bg-slate-900 px-3 py-2 font-semibold text-white" onClick={() => void confirmar()}>Confirmar</button>
            <button type="button" className="rounded-xl border px-3 py-2" onClick={() => setAfetadas(null)}>Voltar</button>
          </div>
        </div>
      )}
    </div>
  );
}
