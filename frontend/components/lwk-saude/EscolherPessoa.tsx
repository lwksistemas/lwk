"use client";

import { useEffect, useState } from "react";
import { SaudeAPI, type PessoaPainel } from "@/lib/lwk-saude-api";

const EVENTO_PESSOA = "saude-pessoa-mudou";

/** Lista de pessoas para as páginas de módulo (Sono, Pressão, Relatórios). Com uma só, ela já vem escolhida. */
export function usePessoas() {
  const [pessoas, setPessoas] = useState<PessoaPainel[] | null>(null);
  const [escolhida, setEscolhida] = useState<number | null>(null);
  useEffect(() => {
    SaudeAPI.painel()
      .then((lista) => {
        setPessoas(lista);
        const salva = Number(window.sessionStorage.getItem("saude-pessoa") || 0);
        const ativa = lista.find((p) => p.id === salva) ?? lista.find((p) => p.ativo) ?? lista[0];
        if (ativa) setEscolhida(ativa.id);
      })
      .catch(() => setPessoas([]));
  }, []);
  // O menu lateral e as páginas escolhem a mesma pessoa: quem troca avisa os outros.
  useEffect(() => {
    const aoMudar = (e: Event) => setEscolhida(Number((e as CustomEvent).detail));
    window.addEventListener(EVENTO_PESSOA, aoMudar);
    return () => window.removeEventListener(EVENTO_PESSOA, aoMudar);
  }, []);

  function escolher(id: number) {
    window.sessionStorage.setItem("saude-pessoa", String(id));
    window.dispatchEvent(new CustomEvent(EVENTO_PESSOA, { detail: id }));
  }
  return { pessoas, escolhida, escolher };
}

/** Com uma pessoa só, mostra o nome (já escolhida); com várias, um seletor. */
export function EscolherPessoa({ pessoas, escolhida, aoEscolher }: { pessoas: PessoaPainel[]; escolhida: number | null; aoEscolher: (id: number) => void }) {
  if (pessoas.length === 0) return null;
  if (pessoas.length === 1) {
    return (
      <span className="inline-flex min-h-[44px] items-center gap-2 rounded-xl bg-white px-3 text-sm ring-1 ring-[#E2E8EC]">
        <span className="text-gray-500">Pessoa</span> <b>{pessoas[0].nome}</b>
      </span>
    );
  }
  return (
    <label className="flex items-center gap-2 text-sm">
      <span className="text-gray-600">Pessoa</span>
      <select value={escolhida ?? ""} onChange={(e) => aoEscolher(Number(e.target.value))} className="min-h-[44px] w-full rounded-xl border border-[#E2E8EC] bg-white px-3 sm:w-auto">
        {pessoas.map((p) => (
          <option key={p.id} value={p.id}>{p.nome}</option>
        ))}
      </select>
    </label>
  );
}
