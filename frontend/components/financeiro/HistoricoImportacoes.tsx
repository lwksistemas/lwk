"use client";

import { useEffect, useState } from "react";
import apiClient from "@/lib/api-client";
import { JanelaFinanceira } from "./JanelaFinanceira";

type Importacao = {
  id: number;
  nome_arquivo: string;
  formato: string;
  situacao: string;
  competencia: string;
  cartao: string;
  final?: string;
  usuario: string;
  criado_em: string;
  confirmado_em: string;
  desfeito_em: string;
  arquivo_disponivel: boolean;
  contagens: { criadas: number; conciliadas: number; ignoradas: number; desfeitas: number; linhas: number };
};

function quando(iso: string) {
  if (!iso) return "—";
  const data = new Date(iso);
  return Number.isNaN(data.getTime()) ? iso : data.toLocaleString("pt-BR");
}

export function HistoricoImportacoes({ onFechar, onAtualizado }: { onFechar: () => void; onAtualizado: () => void }) {
  const [itens, setItens] = useState<Importacao[]>([]);
  const [erro, setErro] = useState("");
  const [desfazer, setDesfazer] = useState<Importacao | null>(null);
  const [salvando, setSalvando] = useState(false);

  function carregar() {
    return apiClient.get<{ importacoes: Importacao[] }>("/financeiro/faturas/importacoes/").then((resposta) => setItens(resposta.data.importacoes || []));
  }

  useEffect(() => {
    carregar().catch(() => setErro("Não foi possível carregar o histórico de importações."));
  }, []);

  async function confirmarDesfazer() {
    if (!desfazer) return;
    setSalvando(true);
    setErro("");
    try {
      await apiClient.post(`/financeiro/faturas/importacoes/${desfazer.id}/desfazer/`, {});
      setDesfazer(null);
      await carregar();
      onAtualizado();
    } catch (falha: unknown) {
      const dados = (falha as { response?: { data?: { detail?: string } } }).response?.data;
      setErro(dados?.detail || "Não foi possível desfazer a importação.");
    } finally {
      setSalvando(false);
    }
  }

  return (
    <>
      <JanelaFinanceira titulo="Histórico de importações" larga onFechar={onFechar}>
        {erro && <p className="mb-3 rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-800">{erro}</p>}
        {itens.length === 0 ? <p className="text-sm text-slate-500">Nenhuma importação registrada.</p> : (
          <div className="space-y-2">
            {itens.map((item) => (
              <article key={item.id} className="rounded-xl border border-slate-200 p-3 text-sm">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <p className="font-semibold">{item.nome_arquivo}</p>
                    <p className="text-xs text-slate-500">{item.formato.toUpperCase()} · {item.cartao}{item.final ? ` · ${item.final}` : ""} · {item.competencia}</p>
                  </div>
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold">{item.situacao}</span>
                </div>
                <p className="mt-2 text-xs text-slate-500">{item.usuario || "Sistema"} · {quando(item.confirmado_em || item.criado_em)}</p>
                <p className="mt-1 text-xs text-slate-600">Criadas {item.contagens.criadas} · conciliadas {item.contagens.conciliadas} · ignoradas {item.contagens.ignoradas} · desfeitas {item.contagens.desfeitas}</p>
                {item.situacao === "confirmada" && (
                  <button type="button" className="mt-2 text-sm font-semibold text-rose-700" onClick={() => setDesfazer(item)}>Desfazer importação</button>
                )}
              </article>
            ))}
          </div>
        )}
      </JanelaFinanceira>
      {desfazer && (
        <JanelaFinanceira titulo="Desfazer importação" estreita onFechar={() => setDesfazer(null)} rodape={(
          <div className="flex justify-end gap-2">
            <button type="button" className="rounded-xl border px-4 py-2 text-sm" onClick={() => setDesfazer(null)}>Cancelar</button>
            <button type="button" disabled={salvando} className="rounded-xl bg-rose-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60" onClick={() => void confirmarDesfazer()}>Confirmar desfazer</button>
          </div>
        )}>
          <p className="text-sm text-slate-600">A importação {desfazer.nome_arquivo} será desfeita. Só as compras criadas por ela saem, se ainda estiverem previstas. Compras manuais e vínculos já conciliados permanecem.</p>
        </JanelaFinanceira>
      )}
    </>
  );
}
