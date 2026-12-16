"use client";

import { useMemo, useState } from "react";
import { dataHoraCurta } from "@/lib/whatsapp-painel-utils";

export type LinhaFalha = {
  data: string;
  aplicativo: string;
  categoria: string | null;
  categoria_nome?: string;
  tentativas_com_falha?: number;
  mensagem_id: string | null;
  codigo: string;
  motivo: string;
  tentativas: number;
  proxima_tentativa: string | null;
  situacao: string;
  recuperada: boolean | null;
  entrega_posterior: string | null;
  antiga: boolean;
  telefone: string;
};

export type RelatorioFalhas = {
  loja_id: number;
  loja_nome: string;
  total: number;
  dias: number;
  fonte: "tarefas_de_envio" | "tentativas" | null;
  por_situacao: Record<string, number>;
  por_categoria?: Record<string, number>;
  conciliacao?: {
    tentativas_com_falha: number;
    em_mensagens_de_alerta: number;
    em_relatorios: number;
    em_testes_de_contato: number;
    nao_classificadas: number;
  } | null;
  antigas?: number;
  por_motivo: { motivo: string; qtd: number }[];
  recentes: LinhaFalha[];
};

const SITUACAO: Record<string, [string, string]> = {
  recuperada_entregue: ["Recuperada · entregue", "text-green-700 dark:text-green-300"],
  recuperada_aceita: ["Recuperada · aceita, sem confirmação de entrega", "text-green-700 dark:text-green-300"],
  pendente: ["Pendente", "text-amber-700 dark:text-amber-300"],
  incerta: ["Resultado incerto", "text-amber-700 dark:text-amber-300"],
  expirada: ["Expirada", "text-gray-600 dark:text-gray-300"],
  definitiva: ["Falha definitiva", "text-red-600 dark:text-red-400"],
  nao_informado: ["Situação final não informada", "text-gray-600 dark:text-gray-300"],
};

const ABAS: [string, string, (l: LinhaFalha) => boolean][] = [
  ["todas", "Todas", () => true],
  ["definitivas", "Definitivas", (l) => l.situacao === "definitiva"],
  ["recuperadas", "Recuperadas", (l) => !!l.recuperada],
  ["pendentes", "Pendentes", (l) => l.situacao === "pendente" || l.situacao === "incerta"],
  ["antigas", "Antigas (7+ dias)", (l) => l.antiga],
];

const CATEGORIAS: [string, string][] = [
  ["alerta_prioritario", "Alertas prioritários"],
  ["aviso_tecnico", "Avisos técnicos"],
  ["mensagem_comum", "Mensagens comuns"],
  ["relatorio", "Relatórios"],
  ["teste_contato", "Testes de contato"],
];

export default function FalhasLoja({ dados, carregando }: { dados: RelatorioFalhas | null; carregando: boolean }) {
  const [aba, setAba] = useState("todas");
  const [categoria, setCategoria] = useState("");
  const linhas = useMemo(() => {
    const filtro = ABAS.find((a) => a[0] === aba)?.[2] ?? (() => true);
    return (dados?.recentes ?? []).filter(filtro).filter((l) => !categoria || l.categoria === categoria);
  }, [dados, aba, categoria]);

  if (carregando) return <p className="text-xs text-gray-500">Carregando relatório...</p>;
  if (!dados) return <p className="text-xs text-red-600">Não foi possível carregar as falhas.</p>;
  if (dados.total === 0) return <p className="text-xs text-gray-500">Sem falhas nos últimos {dados.dias} dias.</p>;

  return (
    <div className="space-y-3">
      <p className="text-xs text-gray-600 dark:text-gray-300">
        <span className="font-semibold">{dados.total}</span>{" "}
        {dados.fonte === "tentativas" ? "tentativas com falha" : "mensagens com falha em alguma tentativa"} nos últimos {dados.dias} dias
      </p>
      {dados.fonte === "tentativas" && (
        <p className="text-[11px] text-gray-500">
          Este aplicativo registra cada tentativa, sem recibo de entrega: recuperação e entrega aparecem como não informadas.
        </p>
      )}
      <div className="flex flex-wrap gap-1.5">
        {ABAS.map(([id, nome, filtro]) => (
          <button
            key={id}
            type="button"
            onClick={() => setAba(id)}
            className={`text-xs px-2.5 py-1 rounded-full ${
              aba === id ? "bg-green-800 text-white" : "bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-200"
            }`}
          >
            {nome} {(dados.recentes ?? []).filter(filtro).length}
          </button>
        ))}
      </div>
      {dados.por_categoria && Object.keys(dados.por_categoria).length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          <button type="button" onClick={() => setCategoria("")} className={`text-xs px-2.5 py-1 rounded-full ${!categoria ? "bg-green-800 text-white" : "bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-200"}`}>
            Todas as categorias
          </button>
          {CATEGORIAS.filter(([id]) => dados.por_categoria?.[id]).map(([id, nome]) => (
            <button key={id} type="button" onClick={() => setCategoria(id)} className={`text-xs px-2.5 py-1 rounded-full ${categoria === id ? "bg-green-800 text-white" : "bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-200"}`}>
              {nome} {dados.por_categoria?.[id]}
            </button>
          ))}
        </div>
      )}
      {dados.conciliacao && (
        <p className="text-[11px] text-gray-500">
          Tentativas com falha registradas: {dados.conciliacao.tentativas_com_falha} = {dados.conciliacao.em_mensagens_de_alerta} em mensagens de alerta
          {" + "}{dados.conciliacao.em_relatorios} em relatórios{" + "}{dados.conciliacao.em_testes_de_contato} em testes de contato
          {dados.conciliacao.nao_classificadas > 0 ? ` + ${dados.conciliacao.nao_classificadas} não classificadas` : ""}. A tabela lista mensagens, não tentativas.
        </p>
      )}
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-gray-500">
              <th className="py-1 pr-2 font-medium">Data</th>
              <th className="py-1 pr-2 font-medium">Aplicativo · categoria</th>
              <th className="py-1 pr-2 font-medium">Mensagem</th>
              <th className="py-1 pr-2 font-medium">Código · motivo</th>
              <th className="py-1 pr-2 font-medium">Tent.</th>
              <th className="py-1 pr-2 font-medium">Próxima</th>
              <th className="py-1 font-medium">Situação atual</th>
            </tr>
          </thead>
          <tbody>
            {linhas.slice(0, 50).map((l, i) => {
              const [rotulo, cor] = SITUACAO[l.situacao] ?? [l.situacao, ""];
              return (
                <tr key={`${l.data}-${i}`} className="border-t border-gray-100 dark:border-gray-700 align-top">
                  <td className="py-1 pr-2 whitespace-nowrap text-gray-500">{dataHoraCurta(l.data)}</td>
                  <td className="py-1 pr-2">
                    {l.aplicativo || "—"}
                    {l.categoria_nome || l.categoria ? ` · ${l.categoria_nome || l.categoria}` : ""}
                    {(l.tentativas_com_falha ?? 0) > 1 ? ` · ${l.tentativas_com_falha} tentativas com falha` : ""}
                  </td>
                  <td className="py-1 pr-2 font-mono">{l.mensagem_id || "—"}</td>
                  <td className="py-1 pr-2">
                    <span className="font-mono text-gray-500">{l.codigo}</span> · {l.motivo}
                  </td>
                  <td className="py-1 pr-2 tabular-nums">{l.tentativas}</td>
                  <td className="py-1 pr-2 whitespace-nowrap">{l.proxima_tentativa ? dataHoraCurta(l.proxima_tentativa) : "—"}</td>
                  <td className={`py-1 ${cor}`}>
                    {rotulo}
                    {l.entrega_posterior ? ` ${dataHoraCurta(l.entrega_posterior)}` : ""}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {dados.por_motivo.length > 0 && (
        <div>
          <p className="text-[11px] font-medium text-gray-500 mb-1">Por motivo</p>
          <ul className="space-y-0.5">
            {dados.por_motivo.map((m) => (
              <li key={m.motivo} className="flex justify-between text-xs text-gray-700 dark:text-gray-200">
                <span>{m.motivo}</span>
                <span className="tabular-nums font-semibold">{m.qtd}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
