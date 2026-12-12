"use client";

import { useEffect, useState } from "react";
import { RefreshCw, X } from "lucide-react";
import { BotaoPrimario, ComoParear } from "@/components/lwk-saude/SaudeShell";
import type { Pareamento } from "@/lib/lwk-saude-api";

/** QR code de pareamento com contagem regressiva e o passo a passo ao lado. */
export function ModalPareamento({ pessoa, dados, aoFechar, aoGerar }: { pessoa: string; dados: Pareamento | null; aoFechar: () => void; aoGerar: () => void }) {
  const [restante, setRestante] = useState(0);
  useEffect(() => {
    if (!dados) return;
    const atualizar = () => setRestante(Math.max(0, Math.round((new Date(dados.expira_em).getTime() - Date.now()) / 1000)));
    atualizar();
    const timer = window.setInterval(atualizar, 1000);
    return () => window.clearInterval(timer);
  }, [dados]);
  const vencido = dados !== null && restante === 0;
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/40 p-4" role="dialog" aria-modal="true">
      <div className="w-full max-w-4xl rounded-2xl bg-white p-6 shadow-xl">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">Parear o celular de {pessoa}</h2>
          <button type="button" onClick={aoFechar} aria-label="Fechar" className="rounded-lg p-1 hover:bg-gray-100">
            <X size={18} />
          </button>
        </div>
        <div className="mt-4 grid items-start gap-6 md:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
        <div className="text-center">
        <div className="mx-auto grid aspect-square w-full max-w-72 place-items-center rounded-xl border border-[#E2E8EC]">
          {dados && !vencido ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={dados.qr} alt="QR code de pareamento" className="h-full w-full p-2" />
          ) : (
            <p className="px-4 text-sm text-gray-500">{dados ? "Este QR venceu." : "Gerando…"}</p>
          )}
        </div>
        {dados && !vencido ? (
          <p className="mt-3 text-sm text-gray-600">
            Vale por {Math.floor(restante / 60)}:{String(restante % 60).padStart(2, "0")} e funciona uma vez só.
          </p>
        ) : null}
        {vencido ? (
          <BotaoPrimario className="mt-3" onClick={aoGerar}>
            <RefreshCw size={16} /> Gerar outro QR
          </BotaoPrimario>
        ) : null}
        </div>
        <ComoParear compacto />
        </div>
      </div>
    </div>
  );
}
