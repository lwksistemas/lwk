"use client";

import { useEffect, useState } from "react";
import { LogOut, MonitorSmartphone, UserRound } from "lucide-react";
import apiClient from "@/lib/api-client";
import { authService } from "@/lib/auth";
import { DispositivosFinanceiro } from "@/components/financeiro/DispositivosFinanceiro";
import { CreditCard, LifeBuoy } from "lucide-react";

import type { EuVisao } from "@/lib/financeiro-visao";
import { limparVisao } from "@/lib/financeiro-visao";

type Eu = { nome: string; perfil: string; iniciais: string; foto: string | null; assinatura?: boolean; gerenciar_usuarios?: boolean; permissoes?: Record<string, boolean>; visao?: EuVisao };

export function FinanceiroUsuario({ slug, titulo = "LWK Financeiro", onEu }: { slug: string; titulo?: string; onEu?: (eu: Eu | null) => void }) {
  const [eu, setEu] = useState<Eu | null>(null);
  const [aberto, setAberto] = useState(false);
  const [dispositivos, setDispositivos] = useState(false);

  useEffect(() => {
    let ativo = true;
    apiClient
      .get<Eu>("/financeiro/eu/")
      .then((resposta) => {
        if (ativo) setEu(resposta.data);
        onEu?.(resposta.data);
      })
      .catch(() => {
        if (ativo) setEu(null);
        onEu?.(null);
      });
    return () => {
      ativo = false;
    };
  }, [slug]);

  useEffect(() => {
    document.title = titulo;
    const metas: Array<[string, string, string]> = [
      ["meta", "apple-mobile-web-app-title", titulo],
      ["meta", "apple-mobile-web-app-capable", "yes"],
      ["meta", "theme-color", "#0B1F3A"],
    ];
    const criados: HTMLElement[] = [];
    for (const [tag, nome, valor] of metas) {
      const seletor = tag === "meta" && nome.startsWith("apple")
        ? `meta[name="${nome}"]`
        : `meta[name="${nome}"]`;
      let el = document.head.querySelector<HTMLElement>(seletor);
      if (!el) {
        el = document.createElement("meta");
        el.setAttribute("name", nome);
        document.head.appendChild(el);
        criados.push(el);
      }
      el.setAttribute("content", valor);
    }
    let icone = document.head.querySelector<HTMLLinkElement>('link[rel="apple-touch-icon"]');
    const criouIcone = !icone;
    if (!icone) {
      icone = document.createElement("link");
      icone.rel = "apple-touch-icon";
      document.head.appendChild(icone);
    }
    icone.href = "/icons/financeiro-192.png";
    return () => {
      criados.forEach((el) => el.remove());
      if (criouIcone) icone?.remove();
    };
  }, [titulo]);

  const nome = eu?.nome || "Usuário";
  const perfil = eu?.perfil || "";
  const letras = eu?.iniciais || "?";

  return (
    <div className="relative">
      <button
        type="button"
        className="flex items-center gap-2 rounded-full bg-slate-100 py-1 pl-1 pr-2 text-xs font-medium"
        aria-label="Menu do usuário"
        aria-expanded={aberto}
        onClick={() => setAberto((v) => !v)}
      >
        {eu?.foto ? (
          <img src={eu.foto} alt="" className="h-7 w-7 rounded-full object-cover" />
        ) : (
          <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[#0B1F3A] text-[11px] font-bold text-white">
            {letras}
          </span>
        )}
        <span className="max-w-[7rem] truncate sm:max-w-[9rem]">{nome}</span>
      </button>
      {aberto && (
        <>
          <button type="button" className="fixed inset-0 z-30 cursor-default" aria-label="Fechar menu do usuário" onClick={() => setAberto(false)} />
          <div className="absolute right-0 z-40 mt-2 w-56 rounded-xl border border-slate-200 bg-white py-1 shadow-lg">
            <div className="border-b border-slate-100 px-3 py-2">
              <p className="truncate text-sm font-semibold">{nome}</p>
              {perfil && <p className="text-xs text-slate-500">{perfil}</p>}
            </div>
            {eu?.assinatura !== false && (
              <a href={`/loja/${slug}/assinatura`} className="flex items-center gap-2 px-3 py-2 text-sm hover:bg-slate-50" onClick={() => setAberto(false)}>
                <CreditCard className="h-4 w-4" />
                Minha assinatura
              </a>
            )}
            <a href={`/loja/${slug}/suporte`} className="flex items-center gap-2 px-3 py-2 text-sm hover:bg-slate-50" onClick={() => setAberto(false)}>
              <LifeBuoy className="h-4 w-4" />
              Suporte
            </a>
            <a href={`/loja/${slug}/trocar-senha`} className="flex items-center gap-2 px-3 py-2 text-sm hover:bg-slate-50" onClick={() => setAberto(false)}>
              <UserRound className="h-4 w-4" />
              Trocar senha
            </a>
            <button
              type="button"
              className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-slate-50"
              onClick={() => {
                setAberto(false);
                setDispositivos(true);
              }}
            >
              <MonitorSmartphone className="h-4 w-4" />
              Dispositivos conectados
            </button>
            <button
              type="button"
              className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-slate-50"
              onClick={() => {
                setAberto(false);
                limparVisao();
                authService.logout();
                window.location.href = `/loja/${slug}/login`;
              }}
            >
              <LogOut className="h-4 w-4" />
              Sair
            </button>
          </div>
        </>
      )}
      <DispositivosFinanceiro slug={slug} aberto={dispositivos} onFechar={() => setDispositivos(false)} />
    </div>
  );
}
