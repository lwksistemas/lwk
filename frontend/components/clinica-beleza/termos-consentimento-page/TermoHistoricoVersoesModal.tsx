"use client";

import { Download, Eye, Loader2, X } from "lucide-react";
import type { TermoConsentimentoVersaoItem } from "@/lib/clinica-beleza-api";

type Props = {
  versaoAtual: number | null;
  versoes: TermoConsentimentoVersaoItem[];
  onClose: () => void;
  onVerConteudo: (versao: number) => void;
  onBaixarPdf: (versao: number) => void;
  baixandoVersao: number | null;
  visualizandoVersao: number | null;
};

function formatarData(iso?: string) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("pt-BR");
  } catch {
    return iso;
  }
}

export function TermoHistoricoVersoesModal({
  versaoAtual,
  versoes,
  onClose,
  onVerConteudo,
  onBaixarPdf,
  baixandoVersao,
  visualizandoVersao,
}: Props) {
  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
      <div className="w-full max-w-lg rounded-xl bg-white dark:bg-neutral-950 shadow-xl border border-gray-200 dark:border-neutral-800">
        <div className="flex items-center justify-between px-4 py-3 border-b border-gray-200 dark:border-neutral-800">
          <div>
            <p className="text-sm font-semibold text-gray-900 dark:text-gray-100">Histórico de versões</p>
            {versaoAtual ? (
              <p className="text-xs text-gray-500">Versão atual: {versaoAtual}</p>
            ) : null}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-gray-400 hover:text-gray-700"
            aria-label="Fechar"
          >
            <X size={18} />
          </button>
        </div>
        <ul className="max-h-[28rem] overflow-y-auto divide-y divide-gray-100 dark:divide-neutral-800">
          {versoes.length === 0 ? (
            <li className="p-4 text-sm text-gray-500">Nenhuma versão registrada.</li>
          ) : (
            versoes.map((v) => {
              const atual = Boolean(v.is_atual) || versaoAtual === v.versao;
              return (
                <li key={v.id} className="px-4 py-3 text-sm">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-medium text-gray-900 dark:text-gray-100">
                          Versão {v.versao}
                        </span>
                        {atual ? (
                          <span className="text-[10px] uppercase tracking-wide text-emerald-700">
                            atual
                          </span>
                        ) : null}
                      </div>
                      <p className="text-xs text-gray-500 mt-0.5">
                        {formatarData(v.created_at)}
                        {v.created_by_nome ? ` · ${v.created_by_nome}` : ""}
                      </p>
                      {v.descricao_alteracao ? (
                        <p className="text-xs text-gray-600 dark:text-gray-300 mt-1">
                          {v.descricao_alteracao}
                        </p>
                      ) : null}
                      {v.nome ? (
                        <p className="text-[11px] text-gray-400 mt-0.5 truncate">{v.nome}</p>
                      ) : null}
                    </div>
                    <div className="flex shrink-0 items-center gap-1">
                      <button
                        type="button"
                        title="Visualizar conteúdo"
                        onClick={() => onVerConteudo(v.versao)}
                        disabled={visualizandoVersao === v.versao}
                        className="p-1.5 rounded text-gray-500 hover:text-gray-900 hover:bg-gray-100 dark:hover:bg-neutral-800 disabled:opacity-50"
                      >
                        {visualizandoVersao === v.versao ? (
                          <Loader2 size={15} className="animate-spin" />
                        ) : (
                          <Eye size={15} />
                        )}
                      </button>
                      <button
                        type="button"
                        title="Baixar PDF do modelo (sem assinatura)"
                        onClick={() => onBaixarPdf(v.versao)}
                        disabled={baixandoVersao === v.versao}
                        className="p-1.5 rounded text-gray-500 hover:text-gray-900 hover:bg-gray-100 dark:hover:bg-neutral-800 disabled:opacity-50"
                      >
                        {baixandoVersao === v.versao ? (
                          <Loader2 size={15} className="animate-spin" />
                        ) : (
                          <Download size={15} />
                        )}
                      </button>
                    </div>
                  </div>
                </li>
              );
            })
          )}
        </ul>
        <p className="px-4 py-3 text-[11px] text-gray-500 border-t border-gray-100 dark:border-neutral-800">
          Somente consulta. Documentos já enviados ou assinados permanecem com a versão congelada no momento do envio. O PDF baixado aqui é o modelo sem assinatura.
        </p>
      </div>
    </div>
  );
}

type ConteudoProps = {
  versao: TermoConsentimentoVersaoItem;
  onClose: () => void;
};

export function TermoVersaoConteudoModal({ versao, onClose }: ConteudoProps) {
  return (
    <div className="fixed inset-0 z-[60] bg-black/50 flex items-center justify-center p-4">
      <div className="w-full max-w-2xl max-h-[90vh] rounded-xl bg-white dark:bg-neutral-950 shadow-xl border border-gray-200 dark:border-neutral-800 flex flex-col">
        <div className="flex items-center justify-between px-4 py-3 border-b border-gray-200 dark:border-neutral-800">
          <div>
            <p className="text-sm font-semibold text-gray-900 dark:text-gray-100">
              Conteúdo — versão {versao.versao}
              {versao.is_atual ? (
                <span className="ml-2 text-[10px] uppercase tracking-wide text-emerald-700">atual</span>
              ) : null}
            </p>
            <p className="text-xs text-gray-500">Somente leitura</p>
          </div>
          <button type="button" onClick={onClose} className="text-gray-400 hover:text-gray-700" aria-label="Fechar">
            <X size={18} />
          </button>
        </div>
        <div className="overflow-y-auto p-4 space-y-3 text-sm">
          <div>
            <p className="text-xs font-semibold text-gray-500 uppercase">Nome</p>
            <p className="text-gray-900 dark:text-gray-100">{versao.nome || "—"}</p>
          </div>
          <div>
            <p className="text-xs font-semibold text-gray-500 uppercase">Tipo</p>
            <p className="text-gray-900 dark:text-gray-100">
              {versao.tipo === "interativo" ? "TCLE Interativo" : "Termo simples"}
            </p>
          </div>
          {versao.tipo === "interativo" ? (
            <>
              {versao.introducao ? (
                <div>
                  <p className="text-xs font-semibold text-gray-500 uppercase">Introdução</p>
                  <pre className="whitespace-pre-wrap font-sans text-[13px] leading-relaxed text-gray-800 dark:text-gray-200 mt-1">
                    {versao.introducao}
                  </pre>
                </div>
              ) : null}
              {(versao.secoes || []).map((s, idx) => (
                <div key={s.id || idx} className="rounded-lg border border-gray-100 dark:border-neutral-800 p-3">
                  <p className="text-xs font-semibold text-gray-700 dark:text-gray-300">
                    {[s.codigo, s.titulo].filter(Boolean).join(". ") || `Seção ${idx + 1}`}
                  </p>
                  <pre className="whitespace-pre-wrap font-sans text-[13px] leading-relaxed text-gray-800 dark:text-gray-200 mt-1">
                    {s.texto || ""}
                  </pre>
                </div>
              ))}
            </>
          ) : (
            <div>
              <p className="text-xs font-semibold text-gray-500 uppercase">Texto</p>
              <pre className="whitespace-pre-wrap font-sans text-[13px] leading-relaxed text-gray-800 dark:text-gray-200 mt-1">
                {versao.conteudo || "—"}
              </pre>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
