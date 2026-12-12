"use client";

import { useEffect, useState } from "react";
import { ArrowDown, Bluetooth, HeartPulse, PenLine, Send, Server, Smartphone, Watch, X } from "lucide-react";

type Passo = { icone: typeof Watch; titulo: string; texto: string };

const INTEGRACOES: { chave: string; nome: string; passos: Passo[]; observacao: string }[] = [
  {
    chave: "android",
    nome: "Relógio no Android",
    passos: [
      { icone: Watch, titulo: "Relógio inteligente", texto: "Galaxy Watch, Pixel Watch ou outro relógio que grave no Health Connect." },
      { icone: HeartPulse, titulo: "App do fabricante + Health Connect", texto: "Samsung Health, Fitbit e outros guardam as medições no Health Connect do celular." },
      { icone: Smartphone, titulo: "App LWK Saúde no celular", texto: "Lê o Health Connect em segundo plano e envia ao servidor quando o Android permite." },
      { icone: Server, titulo: "Servidor LWK", texto: "Confere os limites, gera alertas, gráficos e relatórios." },
      { icone: Send, titulo: "WhatsApp e e-mail", texto: "Avisa os contatos cadastrados." },
    ],
    observacao:
      "O Android costuma liberar a leitura em segundo plano a cada 15 minutos ou mais, e o app do fabricante pode demorar para gravar no Health Connect. Por isso o horário de chegada não é garantido e cada medição mostra quando foi feita e quando chegou.",
  },
  {
    chave: "pressao",
    nome: "Medidor de pressão",
    passos: [
      { icone: Bluetooth, titulo: "Medidor com Bluetooth", texto: "O app do fabricante grava a pressão no Health Connect; o LWK Saúde lê como no relógio." },
      { icone: PenLine, titulo: "Medidor comum", texto: "Registre em Pressão arterial › Registrar pressão arterial." },
    ],
    observacao: "A origem de cada medição (manual, Bluetooth ou Health Connect) fica identificada no histórico.",
  },
  {
    chave: "relogio-lwk",
    nome: "App LWK Saúde no relógio",
    passos: [
      { icone: Watch, titulo: "App no relógio (Wear OS)", texto: "Envia a bateria do relógio ao celular pelo Bluetooth." },
      { icone: Smartphone, titulo: "Celular pareado", texto: "Repassa ao servidor junto com as medições." },
    ],
    observacao: "Em teste. Sem ele, a bateria do relógio aparece como indisponível.",
  },
];

/** Ajuda: como os dados chegam, por tipo de integração. */
export function ComoFunciona({ aoFechar }: { aoFechar: () => void }) {
  const [aba, setAba] = useState(INTEGRACOES[0].chave);
  const atual = INTEGRACOES.find((i) => i.chave === aba) ?? INTEGRACOES[0];

  useEffect(() => {
    const fechar = (e: KeyboardEvent) => e.key === "Escape" && aoFechar();
    window.addEventListener("keydown", fechar);
    return () => window.removeEventListener("keydown", fechar);
  }, [aoFechar]);

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/40 p-3" role="dialog" aria-modal="true" aria-label="Como funciona">
      <div className="flex max-h-[92dvh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl bg-white shadow-xl">
        <div className="flex items-center justify-between border-b border-[#E2E8EC] px-5 py-3">
          <h2 className="text-lg font-semibold">Como o LWK Saúde funciona</h2>
          <button type="button" onClick={aoFechar} className="grid h-11 w-11 place-items-center rounded-xl hover:bg-gray-100" aria-label="Fechar"><X size={18} /></button>
        </div>
        <div className="overflow-y-auto p-5">
          <div className="mb-4 flex flex-wrap gap-2">
            {INTEGRACOES.map((i) => (
              <button
                key={i.chave}
                type="button"
                onClick={() => setAba(i.chave)}
                className={`min-h-[40px] rounded-xl px-3 text-sm ${aba === i.chave ? "bg-[#0F766E] font-semibold text-white" : "bg-[#F3F6F8] text-gray-700"}`}
              >
                {i.nome}
              </button>
            ))}
          </div>
          <ol className="space-y-1">
            {atual.passos.map(({ icone: Icone, titulo, texto }, n) => (
              <li key={titulo}>
                <div className="flex items-start gap-3">
                  <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-[#CCFBF1] text-[#0F766E]"><Icone size={18} /></span>
                  <span className="pt-1 text-sm"><b className="block text-gray-900">{titulo}</b><span className="text-gray-600">{texto}</span></span>
                </div>
                {n < atual.passos.length - 1 ? <ArrowDown size={16} className="my-1 ml-3 text-gray-300" /> : null}
              </li>
            ))}
          </ol>
          <p className="mt-4 rounded-xl bg-amber-50 p-3 text-xs text-amber-900">{atual.observacao}</p>
          <p className="mt-3 text-xs text-gray-500">
            O LWK Saúde é informativo: não substitui avaliação médica nem atendimento de emergência. Em emergência, ligue 192 (SAMU).
          </p>
        </div>
      </div>
    </div>
  );
}
