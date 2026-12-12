"use client";

import { useState } from "react";
import { X } from "lucide-react";
import { BotaoPrimario } from "@/components/lwk-saude/SaudeShell";
import { mensagemErro, SaudeAPI } from "@/lib/lwk-saude-api";

const ENTRADA = "w-full rounded-xl border border-[#E2E8EC] px-3 py-2 text-sm outline-none focus:border-[#0F766E]";

function agoraLocal() {
  const d = new Date();
  d.setSeconds(0, 0);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

/** Janela para lançar a pressão de um aparelho de braço comum. */
export function RegistrarPressao({ pessoaId, pessoa, aoFechar, aoSalvar }: { pessoaId: number; pessoa: string; aoFechar: () => void; aoSalvar: () => void }) {
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState("");

  async function enviar(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const campo = (n: string) => String(f.get(n) ?? "").trim();
    setSalvando(true);
    setErro("");
    try {
      const local = campo("medido_em");
      await SaudeAPI.registrarPressao(pessoaId, {
        sistolica: campo("sistolica"),
        diastolica: campo("diastolica"),
        frequencia_cardiaca: campo("frequencia_cardiaca"),
        // Envia com o fuso do navegador para o servidor não interpretar errado.
        medido_em: local ? new Date(local).toISOString() : "",
        observacao: campo("observacao"),
      });
      aoSalvar();
    } catch (falha) {
      setErro(mensagemErro(falha));
      setSalvando(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/40 p-3" role="dialog" aria-modal="true">
      <form onSubmit={enviar} className="w-full max-w-lg space-y-4 rounded-2xl bg-white p-5 shadow-xl">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg font-semibold">Registrar pressão arterial</h2>
            <p className="text-xs text-gray-500">{pessoa} · aparelho de pressão comum</p>
          </div>
          <button type="button" onClick={aoFechar} className="rounded-lg p-2 hover:bg-gray-100" aria-label="Fechar"><X size={18} /></button>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <label className="block text-sm">
            <span className="font-medium text-gray-700">Sistólica (máxima)</span>
            <input name="sistolica" type="number" inputMode="numeric" min={50} max={260} required placeholder="120" className={`${ENTRADA} mt-1 text-lg font-semibold`} autoFocus />
          </label>
          <label className="block text-sm">
            <span className="font-medium text-gray-700">Diastólica (mínima)</span>
            <input name="diastolica" type="number" inputMode="numeric" min={30} max={160} required placeholder="80" className={`${ENTRADA} mt-1 text-lg font-semibold`} />
          </label>
          <label className="block text-sm">
            <span className="font-medium text-gray-700">Frequência cardíaca (bpm)</span>
            <input name="frequencia_cardiaca" type="number" inputMode="numeric" min={25} max={250} placeholder="Opcional" className={`${ENTRADA} mt-1`} />
          </label>
          <label className="block text-sm">
            <span className="font-medium text-gray-700">Data e horário</span>
            <input name="medido_em" type="datetime-local" defaultValue={agoraLocal()} max={agoraLocal()} required className={`${ENTRADA} mt-1`} />
          </label>
        </div>
        <label className="block text-sm">
          <span className="font-medium text-gray-700">Observações</span>
          <input name="observacao" maxLength={300} placeholder="Ex.: braço esquerdo, sentado, depois do remédio" className={`${ENTRADA} mt-1`} />
        </label>
        {erro ? <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
        <div className="flex justify-end gap-2">
          <button type="button" onClick={aoFechar} className="rounded-xl px-4 py-2.5 text-sm text-gray-600 hover:bg-gray-100">Cancelar</button>
          <BotaoPrimario type="submit" disabled={salvando}>{salvando ? "Salvando…" : "Salvar"}</BotaoPrimario>
        </div>
      </form>
    </div>
  );
}
