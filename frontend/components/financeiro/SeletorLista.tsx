"use client";

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Check, ChevronDown } from "lucide-react";

export type OpcaoSeletor = {
  valor: string;
  rotulo: string;
  titulo?: string;
  detalhe?: string;
  busca?: string;
  cor?: string;
  icone?: ReactNode;
};

export function SeletorLista({
  rotulo,
  valor,
  opcoes,
  onChange,
  desabilitado = false,
  placeholder = "Selecione",
  pesquisar = false,
  rotuloBusca = "Buscar",
  vazio = "Nenhuma opção encontrada.",
}: {
  rotulo: string;
  valor: string;
  opcoes: OpcaoSeletor[];
  onChange: (valor: string) => void;
  desabilitado?: boolean;
  placeholder?: string;
  pesquisar?: boolean;
  rotuloBusca?: string;
  vazio?: string;
}) {
  const [aberto, setAberto] = useState(false);
  const [busca, setBusca] = useState("");
  const [destaque, setDestaque] = useState(0);
  const [caixa, setCaixa] = useState<{ topo: number; esquerda: number; largura: number; maxLista: number } | null>(null);
  const botao = useRef<HTMLButtonElement>(null);
  const painel = useRef<HTMLDivElement>(null);
  const escolhida = opcoes.find((opcao) => opcao.valor === valor);
  const termo = busca.trim().toLocaleLowerCase("pt-BR");
  const visiveis = opcoes.filter((opcao) => `${opcao.rotulo} ${opcao.detalhe || ""} ${opcao.busca || ""}`.toLocaleLowerCase("pt-BR").includes(termo));

  useLayoutEffect(() => {
    if (!aberto) {
      setCaixa(null);
      return;
    }
    function posicionar() {
      const ancora = botao.current?.getBoundingClientRect();
      if (!ancora || ancora.bottom < 0 || ancora.top > window.innerHeight) {
        setAberto(false);
        return;
      }
      const margem = 8;
      const largura = Math.min(Math.max(ancora.width, 240), window.innerWidth - margem * 2);
      const esquerda = Math.min(Math.max(margem, ancora.left), window.innerWidth - largura - margem);
      const abaixo = window.innerHeight - ancora.bottom - margem - 4;
      const acima = ancora.top - margem - 4;
      const abrirAcima = abaixo < 180 && acima > abaixo;
      const espaco = Math.max(120, abrirAcima ? acima : abaixo);
      const buscaAltura = pesquisar ? 56 : 0;
      const maxLista = Math.min(208, Math.max(96, espaco - buscaAltura));
      const altura = Math.min(espaco, buscaAltura + maxLista);
      const topo = abrirAcima ? Math.max(margem, ancora.top - altura - 4) : ancora.bottom + 4;
      setCaixa({ topo, esquerda, largura, maxLista });
    }
    posicionar();
    window.addEventListener("resize", posicionar);
    window.addEventListener("scroll", posicionar, true);
    return () => {
      window.removeEventListener("resize", posicionar);
      window.removeEventListener("scroll", posicionar, true);
    };
  }, [aberto, pesquisar, visiveis.length]);

  useEffect(() => {
    if (!aberto) return;
    function fechar(evento: Event) {
      const alvo = evento.target;
      if (alvo instanceof Node && (botao.current?.contains(alvo) || painel.current?.contains(alvo))) return;
      setAberto(false);
    }
    function tecla(evento: KeyboardEvent) {
      if (evento.key === "Escape") {
        setAberto(false);
        return;
      }
      if (evento.key === "ArrowDown") {
        evento.preventDefault();
        setDestaque((atual) => Math.min(atual + 1, Math.max(visiveis.length - 1, 0)));
      }
      if (evento.key === "ArrowUp") {
        evento.preventDefault();
        setDestaque((atual) => Math.max(atual - 1, 0));
      }
      if (evento.key === "Enter" && visiveis[destaque]) {
        evento.preventDefault();
        onChange(visiveis[destaque].valor);
        setAberto(false);
      }
    }
    document.addEventListener("mousedown", fechar);
    document.addEventListener("keydown", tecla);
    return () => {
      document.removeEventListener("mousedown", fechar);
      document.removeEventListener("keydown", tecla);
    };
  }, [aberto, destaque, onChange, visiveis]);

  function abrir() {
    if (desabilitado) return;
    setBusca("");
    setDestaque(Math.max(0, visiveis.findIndex((opcao) => opcao.valor === valor)));
    setAberto((atual) => !atual);
  }

  return (
    <div className="text-xs font-medium text-slate-600">
      {rotulo}
      <button
        ref={botao}
        type="button"
        aria-label={rotulo}
        aria-haspopup="listbox"
        aria-expanded={aberto}
        disabled={desabilitado}
        className="mt-1 flex w-full items-center gap-2 rounded-xl border border-slate-300 bg-white px-3 py-2 text-left text-sm font-normal text-slate-900 disabled:bg-slate-100"
        onClick={abrir}
        onKeyDown={(evento) => {
          if (evento.key === "ArrowDown" || evento.key === "Enter" || evento.key === " ") {
            evento.preventDefault();
            abrir();
          }
        }}
      >
        {escolhida ? <MarcaOpcao opcao={escolhida} /> : null}
        <span className="min-w-0 flex-1 truncate">{escolhida ? escolhida.rotulo : placeholder}</span>
        <ChevronDown className="h-4 w-4 shrink-0" />
      </button>
      {aberto && !desabilitado && createPortal(
        <div
          ref={painel}
          data-seletor-lista
          role="listbox"
          aria-label={rotulo}
          className="fixed z-[80] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl"
          style={{ top: caixa?.topo ?? -9999, left: caixa?.esquerda ?? 0, width: caixa?.largura ?? 240, visibility: caixa ? "visible" : "hidden" }}
        >
          {pesquisar && (
            <div className="border-b border-slate-100 p-2">
              <input autoFocus={Boolean(caixa)} aria-label={rotuloBusca} value={busca} onChange={(evento) => setBusca(evento.target.value)} placeholder={rotuloBusca} className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
            </div>
          )}
          <div className="overflow-y-auto" style={{ maxHeight: caixa?.maxLista ?? 208 }}>
            {visiveis.map((opcao, indice) => {
              const ativa = opcao.valor === valor;
              return (
                <button
                  key={opcao.valor || "vazio"}
                  type="button"
                  role="option"
                  aria-selected={ativa}
                  className={`flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-slate-50 ${ativa || indice === destaque ? "bg-emerald-50" : ""}`}
                  onClick={() => { onChange(opcao.valor); setAberto(false); }}
                >
                  <MarcaOpcao opcao={opcao} />
                  <span className="min-w-0 flex-1">
                    <b className="block truncate">{opcao.titulo || opcao.rotulo}</b>
                    {opcao.detalhe ? <span className="block truncate text-xs font-normal text-slate-500">{opcao.detalhe}</span> : null}
                  </span>
                  {ativa ? <Check className="h-4 w-4 shrink-0 text-emerald-700" /> : null}
                </button>
              );
            })}
            {visiveis.length === 0 && <p className="px-3 py-3 text-sm text-slate-500">{vazio}</p>}
          </div>
        </div>,
        document.body,
      )}
    </div>
  );
}

function MarcaOpcao({ opcao }: { opcao: OpcaoSeletor }) {
  if (!opcao.icone && !opcao.cor) return null;
  if (opcao.cor) {
    return (
      <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-white" style={{ background: opcao.cor }}>
        {opcao.icone}
      </span>
    );
  }
  return <span className="inline-flex shrink-0 items-center">{opcao.icone}</span>;
}
