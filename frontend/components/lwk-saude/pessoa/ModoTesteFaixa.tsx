"use client";

import { useEffect, useState } from "react";
import { FlaskConical } from "lucide-react";
import type { ModoTesteSaude } from "@/lib/lwk-saude-api";

function horaCurta(iso?: string | null) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}

function restante(ate: string | undefined, agora: number) {
  if (!ate) return "—";
  const min = Math.max(0, Math.ceil((new Date(ate).getTime() - agora) / 60_000));
  if (min < 60) return `${min} min`;
  return `${Math.floor(min / 60)} h ${min % 60} min`;
}

/** Faixa visível do modo de teste. Não aparece com o modo desligado. */
export function ModoTesteFaixa({ modo, aoEncerrar }: { modo?: ModoTesteSaude; aoEncerrar: () => Promise<void> }) {
  const [agora, setAgora] = useState(() => Date.now());
  const [encerrando, setEncerrando] = useState(false);

  useEffect(() => {
    if (!modo?.ativo) return;
    const t = window.setInterval(() => setAgora(Date.now()), 30_000);
    return () => window.clearInterval(t);
  }, [modo?.ativo]);

  if (!modo?.ativo) return null;
  const contatos = modo.contatos_teste?.length ? modo.contatos_teste.join(", ") : "nenhum configurado";

  async function encerrar() {
    if (!window.confirm("Encerrar o modo de teste agora? Os avisos técnicos voltam a ir para todos os contatos e as situações reais ainda ativas serão comunicadas a eles.")) return;
    setEncerrando(true);
    try {
      await aoEncerrar();
    } finally {
      setEncerrando(false);
    }
  }

  return (
    <div role="status" className="flex flex-wrap items-start justify-between gap-3 rounded-2xl border-2 border-indigo-400 bg-indigo-50 p-4 text-sm text-indigo-900">
      <div className="min-w-0 flex-1 space-y-1">
        <p className="flex items-center gap-2 font-semibold"><FlaskConical size={18} /> Modo de teste ativo</p>
        <p>
          Início: {horaCurta(modo.inicio)} · Encerramento automático: {horaCurta(modo.ate)} · Restam {restante(modo.ate, agora)}
          {modo.responsavel ? ` · Responsável: ${modo.responsavel}` : ""}
        </p>
        <p>Contatos de teste: {contatos}.</p>
        <p className="text-xs text-indigo-800">
          Alertas de saúde e de área segura vão para todos os contatos. Falha técnica grave não prevista pelo teste vai para todos na hora; as demais
          ficam primeiro com os contatos de teste e, se continuarem ativas, vão para todos depois de {modo.retencao_grave_min ?? 15} a{" "}
          {modo.retencao_maxima_min ?? 30} min ou no fim do modo.
        </p>
      </div>
      <button
        type="button"
        onClick={encerrar}
        disabled={encerrando}
        className="inline-flex min-h-[44px] items-center rounded-xl border border-indigo-400 bg-white px-4 font-semibold text-indigo-800 disabled:opacity-50"
      >
        {encerrando ? "Encerrando…" : "Encerrar agora"}
      </button>
    </div>
  );
}
