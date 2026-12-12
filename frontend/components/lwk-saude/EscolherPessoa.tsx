"use client";

import { useEffect, useState } from "react";
import { SaudeAPI, type PessoaPainel } from "@/lib/lwk-saude-api";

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
  function escolher(id: number) {
    window.sessionStorage.setItem("saude-pessoa", String(id));
    setEscolhida(id);
  }
  return { pessoas, escolhida, escolher };
}

export function EscolherPessoa({ pessoas, escolhida, aoEscolher }: { pessoas: PessoaPainel[]; escolhida: number | null; aoEscolher: (id: number) => void }) {
  if (pessoas.length <= 1) return null;
  return (
    <label className="flex items-center gap-2 text-sm">
      <span className="text-gray-600">Pessoa</span>
      <select value={escolhida ?? ""} onChange={(e) => aoEscolher(Number(e.target.value))} className="rounded-xl border border-[#E2E8EC] bg-white px-3 py-2">
        {pessoas.map((p) => (
          <option key={p.id} value={p.id}>{p.nome}</option>
        ))}
      </select>
    </label>
  );
}
