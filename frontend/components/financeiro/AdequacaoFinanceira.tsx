"use client";

import { useEffect, useState } from "react";
import apiClient from "@/lib/api-client";
import { CampoResponsavel } from "./CampoResponsavel";

type Item = { id: number; tipo: string; nome: string; responsavel: string };
type Resumo = {
  contas: Item[];
  cartoes: Item[];
  lancamentos: Item[];
  series: Item[];
  compras: Item[];
  total: number;
};

const GRUPOS: { chave: keyof Resumo; rotulo: string }[] = [
  { chave: "contas", rotulo: "Contas" },
  { chave: "cartoes", rotulo: "Cartões" },
  { chave: "lancamentos", rotulo: "Lançamentos" },
  { chave: "series", rotulo: "Séries" },
  { chave: "compras", rotulo: "Compras" },
];

export function AdequacaoFinanceira() {
  const [resumo, setResumo] = useState<Resumo | null>(null);
  const [erro, setErro] = useState("");
  const [aviso, setAviso] = useState("");
  const [escolhidos, setEscolhidos] = useState<Record<string, boolean>>({});
  const [responsavel, setResponsavel] = useState("");
  const [compartilhado, setCompartilhado] = useState(false);
  const [previa, setPrevia] = useState<{ tipo: string; id: number; nome: string; responsavel: string }[] | null>(null);

  function carregar() {
    return apiClient.get<Resumo>("/financeiro/adequacao/").then((resposta) => {
      setResumo(resposta.data);
      setErro("");
    }).catch((falha: { response?: { status?: number } }) => {
      setErro(falha.response?.status === 403 ? "Seu usuário não pode adequar responsáveis." : "Não foi possível listar os registros sem responsável.");
    });
  }

  useEffect(() => { void carregar(); }, []);

  function corpo(confirmar: boolean) {
    const dados: Record<string, unknown> = {
      confirmar,
      compartilhado,
      responsavel_usuario_id: compartilhado ? "" : responsavel,
    };
    for (const grupo of GRUPOS) {
      dados[grupo.chave] = ((resumo?.[grupo.chave] as Item[]) || []).filter((item) => escolhidos[`${item.tipo}:${item.id}`]).map((item) => item.id);
    }
    return dados;
  }

  async function enviar(confirmar: boolean) {
    try {
      const resposta = await apiClient.post("/financeiro/adequacao/", corpo(confirmar));
      if (!confirmar) {
        setPrevia(resposta.data.itens || []);
        return;
      }
      setPrevia(null);
      setEscolhidos({});
      setAviso("Responsável atribuído. Valores, saldos, datas e vínculos permaneceram iguais.");
      await carregar();
    } catch (falha: unknown) {
      const dados = (falha as { response?: { data?: { detail?: string } } }).response?.data;
      setErro(dados?.detail || "Não foi possível aplicar a adequação.");
    }
  }

  return (
    <section className="space-y-4">
      <div>
        <h1 className="text-xl font-bold">Adequação de responsável</h1>
        <p className="mt-1 text-sm text-slate-600">Lista só o que ainda está sem responsável. A atribuição não altera valor, saldo, data, status, comprovante nem vínculo.</p>
      </div>
      {erro && <p className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-800">{erro}</p>}
      {aviso && <p className="rounded-xl bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{aviso}</p>}
      {!erro && <p className="text-sm text-slate-600">{resumo ? `${resumo.total} registro${resumo.total === 1 ? "" : "s"} sem responsável.` : "Carregando…"}</p>}
      {GRUPOS.map((grupo) => {
        const itens = (resumo?.[grupo.chave] as Item[]) || [];
        if (!itens.length) return null;
        return (
          <article key={grupo.chave} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
            <h2 className="font-semibold">{grupo.rotulo}</h2>
            <ul className="mt-2 space-y-2">
              {itens.map((item) => (
                <li key={`${item.tipo}:${item.id}`}>
                  <label className="flex items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={Boolean(escolhidos[`${item.tipo}:${item.id}`])}
                      onChange={(evento) => setEscolhidos({ ...escolhidos, [`${item.tipo}:${item.id}`]: evento.target.checked })}
                    />
                    <span>{item.nome}</span>
                    <span className="text-xs text-slate-500">{item.responsavel}</span>
                  </label>
                </li>
              ))}
            </ul>
          </article>
        );
      })}
      {resumo && !erro && (
        <>
          <CampoResponsavel valor={responsavel} compartilhado={compartilhado} preservarVazio onChange={(proximo) => { setResponsavel(proximo.responsavel_usuario_id); setCompartilhado(proximo.compartilhado); }} />
          <div className="flex flex-wrap gap-2">
            <button type="button" className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold" onClick={() => void enviar(false)}>Prévia</button>
            <button type="button" className="rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white" onClick={() => void enviar(true)} disabled={!previa}>Confirmar atribuição</button>
          </div>
        </>
      )}
      {previa && (
        <article className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm">
          <p className="font-semibold">Prévia da atribuição</p>
          <ul className="mt-2 space-y-1">
            {previa.map((item) => <li key={`${item.tipo}:${item.id}`}>{item.nome} → {item.responsavel}</li>)}
          </ul>
        </article>
      )}
    </section>
  );
}
