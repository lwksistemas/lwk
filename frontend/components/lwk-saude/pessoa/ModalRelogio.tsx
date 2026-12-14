"use client";

import { useState } from "react";
import { Watch, X } from "lucide-react";
import { BotaoPrimario } from "@/components/lwk-saude/SaudeShell";
import { mensagemErro, SaudeAPI } from "@/lib/lwk-saude-api";

/** Liga o relógio (app LWK Saúde instalado nele) à pessoa: o relógio mostra um código de 8 letras. */
export function ModalRelogio({ pessoaId, pessoa, aoFechar, aoPareado }: { pessoaId: number; pessoa: string; aoFechar: () => void; aoPareado: () => void }) {
  const [codigo, setCodigo] = useState("");
  const [erro, setErro] = useState("");
  const [enviando, setEnviando] = useState(false);
  const limpo = codigo.replace(/[^A-Za-z0-9]/g, "").toUpperCase().slice(0, 8);

  async function parear(e: React.FormEvent) {
    e.preventDefault();
    if (limpo.length !== 8) {
      setErro("O código tem 8 letras e números, como aparece no relógio.");
      return;
    }
    setEnviando(true);
    setErro("");
    try {
      await SaudeAPI.parearRelogio(pessoaId, limpo);
      aoPareado();
    } catch (falha) {
      setErro(mensagemErro(falha, "Não foi possível parear o relógio."));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/40 p-4" role="dialog" aria-modal="true">
      <form onSubmit={parear} className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
        <div className="flex items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 text-lg font-semibold"><Watch size={20} className="text-[#4F46E5]" /> Parear o relógio de {pessoa}</h2>
          <button type="button" onClick={aoFechar} aria-label="Fechar" className="rounded-lg p-1 hover:bg-gray-100"><X size={18} /></button>
        </div>
        <ol className="mt-3 list-decimal space-y-1 pl-5 text-sm text-gray-600">
          <li>No relógio, abra o app <b>LWK Saúde</b> com o Wi-Fi ligado.</li>
          <li>Digite aqui o código que aparece na tela do relógio.</li>
          <li>No relógio, toque em <b>Permitir</b> nas permissões que aparecerem.</li>
        </ol>
        <label className="mt-4 block text-sm font-medium text-gray-700" htmlFor="codigo-relogio">Código do relógio</label>
        <input
          id="codigo-relogio"
          value={limpo.length > 4 ? `${limpo.slice(0, 4)}-${limpo.slice(4)}` : limpo}
          onChange={(e) => setCodigo(e.target.value)}
          autoFocus
          autoComplete="off"
          autoCapitalize="characters"
          inputMode="text"
          placeholder="ABCD-2345"
          className="mt-1 w-full rounded-xl border border-[#CBD5E1] px-3 py-3 text-center font-mono text-2xl tracking-widest uppercase focus:border-[#0F766E] focus:outline-none"
        />
        {erro ? <p className="mt-2 rounded-lg bg-red-50 p-2 text-sm text-red-700">{erro}</p> : null}
        <p className="mt-2 text-xs text-gray-500">O código vale 10 minutos. Se outro relógio já estava ligado a esta pessoa, ele para de enviar.</p>
        <div className="mt-4 flex justify-end gap-2">
          <button type="button" onClick={aoFechar} className="min-h-[44px] rounded-xl px-4 text-sm hover:bg-gray-100">Cancelar</button>
          <BotaoPrimario type="submit" disabled={enviando || limpo.length !== 8}>{enviando ? "Pareando…" : "Parear relógio"}</BotaoPrimario>
        </div>
      </form>
    </div>
  );
}
