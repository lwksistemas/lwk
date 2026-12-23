"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Check, ChevronDown, User, Users } from "lucide-react";
import type { OpcaoVisao } from "@/lib/financeiro-visao";

export function SeletorVisao({
  valor,
  opcoes,
  onChange,
}: {
  valor: string;
  opcoes: OpcaoVisao[];
  onChange: (valor: string) => void;
}) {
  const [aberto, setAberto] = useState(false);
  const [caixa, setCaixa] = useState<{ topo: number; esquerda: number; largura: number } | null>(null);
  const botao = useRef<HTMLButtonElement>(null);
  const painel = useRef<HTMLDivElement>(null);
  const escolhida = opcoes.find((opcao) => opcao.id === valor) || opcoes[0];

  useLayoutEffect(() => {
    if (!aberto) {
      setCaixa(null);
      return;
    }
    function posicionar() {
      const ancora = botao.current?.getBoundingClientRect();
      if (!ancora) return;
      const margem = 8;
      const largura = Math.min(Math.max(ancora.width, 240), window.innerWidth - margem * 2);
      const esquerda = Math.min(Math.max(margem, ancora.left), window.innerWidth - largura - margem);
      setCaixa({ topo: ancora.bottom + 4, esquerda, largura });
    }
    posicionar();
    window.addEventListener("resize", posicionar);
    window.addEventListener("scroll", posicionar, true);
    return () => {
      window.removeEventListener("resize", posicionar);
      window.removeEventListener("scroll", posicionar, true);
    };
  }, [aberto]);

  useEffect(() => {
    if (!aberto) return;
    function fechar(evento: Event) {
      const alvo = evento.target;
      if (alvo instanceof Node && (botao.current?.contains(alvo) || painel.current?.contains(alvo))) return;
      setAberto(false);
    }
    function tecla(evento: KeyboardEvent) {
      if (evento.key === "Escape") setAberto(false);
    }
    document.addEventListener("mousedown", fechar);
    document.addEventListener("keydown", tecla);
    return () => {
      document.removeEventListener("mousedown", fechar);
      document.removeEventListener("keydown", tecla);
    };
  }, [aberto]);

  return (
    <div className="min-w-0 w-full sm:w-auto">
      <button
        ref={botao}
        type="button"
        aria-label="Visão financeira"
        aria-haspopup="listbox"
        aria-expanded={aberto}
        className="flex w-full min-w-0 max-w-full items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1.5 text-left text-sm font-semibold text-slate-900 sm:w-auto sm:min-w-[13.5rem] sm:max-w-[22rem]"
        onClick={() => setAberto((atual) => !atual)}
      >
        <MarcaVisao id={escolhida?.id || "minha"} />
        <span className="min-w-0 flex-1 truncate">{escolhida?.rotulo || "Minha visão"}</span>
        <ChevronDown className="h-4 w-4 shrink-0 text-slate-500" />
      </button>
      {aberto && createPortal(
        <div
          ref={painel}
          role="listbox"
          aria-label="Visão financeira"
          className="fixed z-[80] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl"
          style={{ top: caixa?.topo ?? -9999, left: caixa?.esquerda ?? 0, width: caixa?.largura ?? 240, visibility: caixa ? "visible" : "hidden" }}
        >
          {opcoes.map((opcao) => {
            const ativa = opcao.id === valor;
            return (
              <button
                key={opcao.id}
                type="button"
                role="option"
                aria-selected={ativa}
                className={`flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-slate-50 ${ativa ? "bg-emerald-50" : ""}`}
                onClick={() => { onChange(opcao.id); setAberto(false); }}
              >
                <MarcaVisao id={opcao.id} />
                <span className="min-w-0 flex-1 truncate font-semibold">{opcao.rotulo}</span>
                {ativa ? <Check className="h-4 w-4 shrink-0 text-emerald-700" /> : null}
              </button>
            );
          })}
        </div>,
        document.body,
      )}
    </div>
  );
}

function MarcaVisao({ id }: { id: string }) {
  const Global = id === "global";
  const Icone = Global ? Users : User;
  return (
    <span className={`inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full ${Global ? "bg-slate-900 text-white" : "bg-emerald-50 text-emerald-700"}`}>
      <Icone className="h-3.5 w-3.5" />
    </span>
  );
}
