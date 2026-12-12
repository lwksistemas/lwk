"use client";

import { useEffect, useState } from "react";
import { Bluetooth, ChevronDown } from "lucide-react";

const MARCAS = [
  {
    nome: "OMRON",
    app: "OMRON connect",
    modelos: "Medidores de braço com Bluetooth compatíveis com o app OMRON connect (confira “Bluetooth” e “OMRON connect” na caixa).",
    observacao: "",
  },
  {
    nome: "Withings",
    app: "Withings",
    modelos: "BPM Connect, BPM Core e BPM Vision.",
    observacao: "Contas Withings criadas a partir de 13/10/2026 precisam da assinatura Withings+ para enviar ao Health Connect.",
  },
  {
    nome: "Galaxy Watch",
    app: "Samsung Health Monitor",
    modelos: "Estimativa de pressão do relógio, depois de calibrado com um medidor de braço.",
    observacao: "É estimativa, não substitui o medidor de braço. Disponibilidade depende do país e do modelo.",
  },
];

/** Aviso: quais aparelhos mandam a pressão sozinhos (via Health Connect) e como ligar. */
export function AparelhosPressao() {
  const [aberto, setAberto] = useState(true);
  useEffect(() => setAberto(window.localStorage.getItem("saude-aparelhos-pressao") !== "fechado"), []);
  function alternar() {
    setAberto((v) => {
      window.localStorage.setItem("saude-aparelhos-pressao", v ? "fechado" : "aberto");
      return !v;
    });
  }
  return (
    <div className="rounded-2xl border border-sky-200 bg-sky-50">
      <button type="button" onClick={alternar} className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left">
        <span className="flex items-center gap-2 font-semibold text-sky-900">
          <Bluetooth size={18} /> Medidores que enviam a pressão automaticamente
        </span>
        <ChevronDown size={18} className={`shrink-0 text-sky-900 transition ${aberto ? "rotate-180" : ""}`} />
      </button>
      {aberto ? (
        <div className="space-y-3 px-4 pb-4 text-sm text-sky-950">
          <p>
            Qualquer medidor com Bluetooth cujo app grave a pressão no <b>Health Connect</b> do celular aparece aqui sozinho, sem digitar.
            Os outros aparelhos (sem Bluetooth) continuam pelo botão <b>Registrar pressão arterial</b>.
          </p>
          <div className="grid gap-2 md:grid-cols-3">
            {MARCAS.map((m) => (
              <div key={m.nome} className="rounded-xl bg-white p-3">
                <p className="font-semibold">{m.nome}</p>
                <p className="text-xs text-gray-500">App: {m.app}</p>
                <p className="mt-1 text-xs text-gray-700">{m.modelos}</p>
                {m.observacao ? <p className="mt-1 text-xs text-amber-700">{m.observacao}</p> : null}
              </div>
            ))}
          </div>
          <ol className="list-decimal space-y-1 pl-5 text-xs text-sky-950">
            <li>Instale o app do fabricante no celular da pessoa monitorada e pareie o medidor por Bluetooth.</li>
            <li>No app do fabricante, ative o envio de <b>pressão arterial</b> para o <b>Health Connect</b>.</li>
            <li>No app LWK Saúde, deixe a permissão de pressão arterial liberada (já vem nas permissões de leitura).</li>
            <li>Depois de cada medição, o valor chega ao painel em até cerca de 15 minutos, com a origem identificada.</li>
          </ol>
          <p className="text-xs text-gray-600">
            A lista é uma referência: confirme no site do fabricante se o modelo e o app funcionam no Brasil antes de comprar.
          </p>
        </div>
      ) : null}
    </div>
  );
}
