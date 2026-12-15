"use client";

import { useCallback, useEffect, useState } from "react";
import { Download, Eye, FilePlus2, History, Mail, MessageCircle, RotateCw, ShieldCheck } from "lucide-react";
import { Cartao } from "@/components/lwk-saude/SaudeShell";
import { mensagemErro, RelatorioHistoricoAPI, type RelatorioHistorico } from "@/lib/lwk-saude-api";

const ORIGEM = { automatico: "Automático", manual: "Enviar agora", reenvio: "Reenvio" } as const;
const COR: Record<string, string> = {
  enviado: "bg-sky-50 text-sky-800",
  aguardando: "bg-amber-50 text-amber-800",
  enviando: "bg-amber-50 text-amber-800",
  falhou: "bg-red-50 text-red-800",
  expirado: "bg-red-100 text-red-900",
  cancelado: "bg-gray-100 text-gray-700",
};

function dh(iso: string | null) {
  return iso ? new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "—";
}

function dia(iso: string) {
  return new Date(iso).toLocaleDateString("pt-BR");
}

/** Histórico dos relatórios enviados da pessoa: situação por contato e canal, ver/baixar PDF e reenviar. */
export function HistoricoRelatorios({ pessoaId }: { pessoaId: number | null }) {
  const [lista, setLista] = useState<RelatorioHistorico[] | null>(null);
  const [aberto, setAberto] = useState<number | null>(null);
  const [ocupado, setOcupado] = useState<number | null>(null);
  const [erro, setErro] = useState("");
  const [aviso, setAviso] = useState("");

  const carregar = useCallback(async () => {
    if (!pessoaId) return;
    try {
      setLista(await RelatorioHistoricoAPI.listar(pessoaId));
    } catch (e) {
      setErro(mensagemErro(e, "Não foi possível carregar o histórico."));
    }
  }, [pessoaId]);

  useEffect(() => {
    setLista(null);
    carregar();
  }, [carregar]);

  async function acao(id: number, fazer: () => Promise<unknown>) {
    setOcupado(id);
    setErro("");
    try {
      await fazer();
      await carregar();
    } catch (e) {
      setErro(mensagemErro(e, "Não foi possível concluir."));
    } finally {
      setOcupado(null);
    }
  }

  return (
    <Cartao className="space-y-3">
      <div>
        <h2 className="flex items-center gap-2 font-semibold"><History size={18} /> Histórico de envios</h2>
        <p className="text-sm text-gray-500">Cada relatório enviado, com a situação por contato e canal. O PDF é gerado de novo com o mesmo período e indicadores.</p>
      </div>
      {erro ? <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
      {aviso ? <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">{aviso}</p> : null}
      {lista === null ? <p className="text-sm text-gray-500">Carregando…</p> : null}
      {lista?.length === 0 ? <p className="text-sm text-gray-500">Nenhum relatório enviado ainda.</p> : null}
      <ul className="divide-y divide-[#E2E8EC]">
        {lista?.map((r) => {
          const ok = r.itens.filter((i) => i.estado === "enviado").length;
          return (
            <li key={r.id} className="py-3">
              <div className="flex flex-col gap-2 lg:flex-row lg:items-start">
                <button type="button" onClick={() => setAberto((a) => (a === r.id ? null : r.id))} className="min-w-0 flex-1 text-left text-sm">
                  <p className="font-semibold text-gray-900">
                    {r.tipo} · {dia(r.desde)} a {dia(r.ate)}
                    {r.versao > 1 ? <span className="ml-2 rounded-full bg-indigo-50 px-2 py-0.5 text-xs font-normal text-indigo-800">versão {r.versao}</span> : null}
                    <span className="ml-2 rounded-full bg-gray-100 px-2 py-0.5 text-xs font-normal text-gray-600">{ORIGEM[r.origem]}</span>
                  </p>
                  <p className="text-xs text-gray-500">
                    Gerado em {dh(r.gerado_em)}{r.usuario ? ` por ${r.usuario}` : ""} · {ok} de {r.itens.length} envios aceitos
                  </p>
                  {r.documento ? (
                    <p className="mt-0.5 inline-flex items-center gap-1 text-xs text-emerald-800">
                      <ShieldCheck size={12} /> Documento original guardado · código {r.documento.sha256.slice(0, 12)}
                    </p>
                  ) : (
                    <p className="mt-0.5 text-xs text-amber-800">Documento original não armazenado (envio anterior a 15/12/2026).</p>
                  )}
                </button>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      acao(r.id, async () => {
                        const original = await RelatorioHistoricoAPI.pdf(r.id, true);
                        setAviso(original ? "" : "Documento original não armazenado. Esta visualização foi gerada novamente com os dados disponíveis.");
                      })
                    }
                    disabled={ocupado !== null}
                    className="inline-flex min-h-[44px] items-center gap-1 rounded-xl border border-[#E2E8EC] px-3 text-sm disabled:opacity-50"
                  >
                    <Eye size={14} /> Ver
                  </button>
                  <button type="button" onClick={() => acao(r.id, () => RelatorioHistoricoAPI.pdf(r.id, false))} disabled={ocupado !== null} className="inline-flex min-h-[44px] items-center gap-1 rounded-xl border border-[#E2E8EC] px-3 text-sm disabled:opacity-50">
                    <Download size={14} /> PDF
                  </button>
                  <button
                    type="button"
                    disabled={ocupado !== null || !r.itens.length}
                    onClick={() => {
                      if (window.confirm("Reenviar este relatório para os mesmos contatos e canais (se ainda autorizados)?")) acao(r.id, () => RelatorioHistoricoAPI.reenviar(r.id));
                    }}
                    className="inline-flex min-h-[44px] items-center gap-1 rounded-xl border border-[#E2E8EC] px-3 text-sm disabled:opacity-50"
                  >
                    <RotateCw size={14} /> {ocupado === r.id ? "Aguarde…" : "Reenviar"}
                  </button>
                  <button
                    type="button"
                    disabled={ocupado !== null}
                    onClick={() => {
                      if (window.confirm("Gerar uma nova versão com os dados atuais? O documento original continua guardado e não é enviado automaticamente.")) {
                        acao(r.id, () => RelatorioHistoricoAPI.novaVersao(r.id));
                      }
                    }}
                    className="inline-flex min-h-[44px] items-center gap-1 rounded-xl border border-[#E2E8EC] px-3 text-sm disabled:opacity-50"
                  >
                    <FilePlus2 size={14} /> Nova versão
                  </button>
                </div>
              </div>
              {aberto === r.id ? (
                <ul className="mt-2 space-y-1.5">
                  {r.itens.map((i, n) => (
                    <li key={n} className="flex flex-wrap items-center gap-2 rounded-xl bg-[#F8FAFB] px-3 py-2 text-xs">
                      {i.canal === "whatsapp" ? <MessageCircle size={13} className="text-emerald-700" /> : <Mail size={13} className="text-sky-700" />}
                      <b>{i.contato}</b>
                      <span className={`rounded-full px-2 py-0.5 font-semibold ${COR[i.estado] ?? "bg-gray-100"}`}>{i.estado_nome}</span>
                      <span className="text-gray-500">
                        {i.tentativas} tentativa(s){i.enviado_em ? ` · enviado ${dh(i.enviado_em)}` : ""}
                        {i.proxima_tentativa_em ? ` · próxima ${dh(i.proxima_tentativa_em)}` : ""}
                      </span>
                      {i.erro ? <span className="w-full text-red-700">{i.erro}</span> : null}
                    </li>
                  ))}
                  {!r.itens.length ? <li className="text-xs text-gray-500">Sem destinatários com o canal escolhido.</li> : null}
                </ul>
              ) : null}
            </li>
          );
        })}
      </ul>
    </Cartao>
  );
}
