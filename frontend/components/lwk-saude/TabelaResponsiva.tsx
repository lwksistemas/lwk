"use client";

import { Fragment } from "react";
import { COR_SAUDE } from "@/components/lwk-saude/SaudeShell";

export type Coluna<T> = {
  titulo: string;
  render: (item: T) => React.ReactNode;
  /** Classe da célula na tabela (computador e tablet). */
  classe?: string;
  /** No card do celular: "titulo" vira o cabeçalho do card; "oculta" não aparece. */
  celular?: "titulo" | "oculta";
};

/**
 * Tabela a partir de 768 px; abaixo disso cada linha vira um card (rótulo + valor).
 * Uma única definição de colunas serve os dois formatos.
 */
export function TabelaResponsiva<T>({
  colunas,
  itens,
  chave,
  vazio = "Sem dados.",
  carregando = false,
  destaque,
  aoClicar,
  detalhe,
}: {
  colunas: Coluna<T>[];
  itens: T[] | null;
  chave: (item: T) => string | number;
  vazio?: string;
  carregando?: boolean;
  /** Linha em vermelho (ex.: fora do limite). */
  destaque?: (item: T) => boolean;
  aoClicar?: (item: T) => void;
  /** Conteúdo extra abaixo da linha/card (ex.: detalhes abertos). */
  detalhe?: (item: T) => React.ReactNode;
}) {
  const titulo = colunas.find((c) => c.celular === "titulo");
  const resto = colunas.filter((c) => c.celular !== "titulo" && c.celular !== "oculta");
  const status = carregando || itens === null ? "Carregando…" : itens.length === 0 ? vazio : null;

  return (
    <>
      <div className="hidden w-full min-w-0 overflow-hidden rounded-2xl border border-[#E2E8EC] bg-white md:block">
        <table className="w-full table-fixed text-sm">
          <thead className="text-left text-xs text-white" style={{ background: COR_SAUDE }}>
            <tr>{colunas.map((c) => <th key={c.titulo} className="px-4 py-2.5 font-semibold">{c.titulo}</th>)}</tr>
          </thead>
          <tbody>
            {status ? <tr><td colSpan={colunas.length} className="px-4 py-3 text-gray-500">{status}</td></tr> : null}
            {itens?.map((item) => {
              const extra = detalhe?.(item);
              return (
                <Fragment key={chave(item)}>
                  <tr
                    onClick={aoClicar ? () => aoClicar(item) : undefined}
                    className={`border-t border-[#E2E8EC] align-top ${destaque?.(item) ? "bg-red-50" : ""} ${aoClicar ? "cursor-pointer hover:bg-gray-50" : ""}`}
                  >
                    {colunas.map((c) => <td key={c.titulo} className={`break-words px-4 py-2.5 ${c.classe ?? ""}`}>{c.render(item)}</td>)}
                  </tr>
                  {extra ? <tr className="bg-[#F8FAFB]"><td colSpan={colunas.length} className="px-4 py-3">{extra}</td></tr> : null}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="space-y-2 md:hidden">
        {status ? <p className="rounded-2xl border border-[#E2E8EC] bg-white px-4 py-3 text-sm text-gray-500">{status}</p> : null}
        {itens?.map((item) => {
          const extra = detalhe?.(item);
          return (
            <div
              key={chave(item)}
              onClick={aoClicar ? () => aoClicar(item) : undefined}
              className={`rounded-2xl border p-3 text-sm ${destaque?.(item) ? "border-red-200 bg-red-50" : "border-[#E2E8EC] bg-white"} ${aoClicar ? "cursor-pointer" : ""}`}
            >
              {titulo ? <div className="mb-2 font-semibold text-gray-900">{titulo.render(item)}</div> : null}
              <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1">
                {resto.map((c) => (
                  <Fragment key={c.titulo}>
                    <dt className="text-xs text-gray-500">{c.titulo}</dt>
                    <dd className="min-w-0 break-words text-right">{c.render(item)}</dd>
                  </Fragment>
                ))}
              </dl>
              {extra ? <div className="mt-2 border-t border-[#E2E8EC] pt-2">{extra}</div> : null}
            </div>
          );
        })}
      </div>
    </>
  );
}
