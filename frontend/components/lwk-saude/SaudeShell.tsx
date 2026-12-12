"use client";

import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { useEffect } from "react";
import { useState } from "react";
import { BellRing, Contact, HeartPulse, LayoutDashboard, LogOut, MessageCircle, Users } from "lucide-react";
import { useLojaAuth } from "@/hooks/useLojaAuth";
import { aplicarCookieAppLoja } from "@/lib/loja-tipo";
import { AlertasAPI, whatsappConectado } from "@/lib/lwk-saude-api";

/** Cor temática do LWK Saúde (mesma do app Android e do PDF). */
export const COR_SAUDE = "#0F766E";
export const COR_SAUDE_CLARA = "#14B8A6";

const ITENS = [
  { caminho: "", nome: "Painel", icone: LayoutDashboard },
  { caminho: "/pessoas", nome: "Pessoas monitoradas", icone: Users },
  { caminho: "/contatos", nome: "Contatos de alerta", icone: Contact },
  { caminho: "/alertas", nome: "Alertas", icone: BellRing },
] as const;

export function SaudeShell({ children }: { children: React.ReactNode }) {
  const params = useParams();
  const pathname = usePathname();
  const slug = params.slug as string;
  const { handleLogout } = useLojaAuth(slug);
  const base = `/loja/${slug}/lwk-saude`;

  useEffect(() => {
    // Páginas compartilhadas (assinatura, suporte) voltam para este container pelo cookie.
    aplicarCookieAppLoja("LWK Saúde");
  }, []);

  return (
    <div className="min-h-screen bg-[#F3F6F8] text-gray-800">
      <header
        className="sticky top-0 z-20 text-white shadow"
        style={{ background: `linear-gradient(90deg, ${COR_SAUDE}, ${COR_SAUDE_CLARA})` }}
      >
        <div className="flex w-full items-center gap-4 px-4 py-3 sm:px-6 lg:px-8">
          <Link href={base} className="flex items-center gap-2 font-semibold">
            <span className="grid h-9 w-9 place-items-center rounded-full bg-white/20">
              <HeartPulse size={20} />
            </span>
            <span className="text-lg">LWK Saúde</span>
          </Link>
          <nav className="flex flex-1 items-center gap-1 overflow-x-auto">
            {ITENS.map(({ caminho, nome, icone: Icone }) => {
              const href = `${base}${caminho}`;
              const ativo = caminho === "" ? pathname === base : pathname.startsWith(href);
              return (
                <Link
                  key={nome}
                  href={href}
                  className={`flex items-center gap-2 whitespace-nowrap rounded-lg px-3 py-2 text-sm ${ativo ? "bg-white/25" : "hover:bg-white/10"}`}
                >
                  <Icone size={16} />
                  {nome}
                </Link>
              );
            })}
          </nav>
          <Link
            href={`/loja/${slug}/configuracoes/whatsapp`}
            className="flex items-center gap-2 whitespace-nowrap rounded-lg px-3 py-2 text-sm hover:bg-white/10"
          >
            <MessageCircle size={16} />
            <span className="hidden sm:inline">WhatsApp</span>
          </Link>
          <button
            type="button"
            onClick={handleLogout}
            className="flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-white/90 hover:bg-white/10"
          >
            <LogOut size={16} />
            <span className="hidden sm:inline">Sair</span>
          </button>
        </div>
      </header>
      <main className="w-full px-4 py-6 sm:px-6 lg:px-8">{children}</main>
    </div>
  );
}

/** Faixa de aviso quando o WhatsApp da conta não está conectado (alertas só saem por e-mail). */
export function AvisoWhatsApp() {
  const { slug } = useParams<{ slug: string }>();
  const [estado, setEstado] = useState<"carregando" | "ok" | "desconectado">("carregando");
  useEffect(() => {
    AlertasAPI.whatsapp()
      .then((c) => setEstado(whatsappConectado(c) ? "ok" : "desconectado"))
      .catch(() => setEstado("desconectado"));
  }, []);
  if (estado !== "desconectado") return null;
  return (
    <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
      <span>
        <b>WhatsApp não conectado.</b> Enquanto isso, os alertas saem só por e-mail.
      </span>
      <Link href={`/loja/${slug}/configuracoes/whatsapp`} className="rounded-xl bg-amber-700 px-4 py-2 font-semibold text-white">
        Conectar WhatsApp
      </Link>
    </div>
  );
}

export function Cartao({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <div className={`rounded-2xl border border-[#E2E8EC] bg-white p-5 ${className}`}>{children}</div>;
}

export function Titulo({ titulo, subtitulo, acao }: { titulo: string; subtitulo?: string; acao?: React.ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold text-gray-900">{titulo}</h1>
        {subtitulo ? <p className="mt-1 text-sm text-gray-500">{subtitulo}</p> : null}
      </div>
      {acao}
    </div>
  );
}

/** Passo a passo do pareamento: o app LWK Saúde lê o Samsung Health e envia para cá. */
export function ComoParear({ compacto = false }: { compacto?: boolean }) {
  const passos = [
    {
      titulo: "Instale o app LWK Saúde no celular da pessoa",
      texto: "É o app da LWK (não o Samsung Health). Nesta fase de teste, a instalação é feita pela equipe LWK.",
    },
    {
      titulo: "Libere o Samsung Health",
      texto: "No Samsung Health: ⋮ › Configurações › Health Connect, ative todos os dados. No app LWK Saúde, toque em “Liberar” nas permissões.",
    },
    {
      titulo: "Leia o QR code desta tela",
      texto: "No app LWK Saúde, toque em “Ler QR code” e aponte a câmera para o QR. O QR vale 10 minutos e funciona uma vez.",
    },
    {
      titulo: "Pronto",
      texto: "O celular manda os últimos 7 dias na hora e, depois, as medições novas a cada 15 minutos.",
    },
  ];
  return (
    <ol className={`grid gap-3 ${compacto ? "" : "sm:grid-cols-2 xl:grid-cols-4"}`}>
      {passos.map((p, i) => (
        <li key={p.titulo} className="flex gap-3 rounded-xl bg-[#F3F6F8] p-3 text-left">
          <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full text-sm font-bold text-white" style={{ background: COR_SAUDE }}>
            {i + 1}
          </span>
          <span>
            <span className="block text-sm font-semibold text-gray-900">{p.titulo}</span>
            <span className="block text-xs text-gray-600">{p.texto}</span>
          </span>
        </li>
      ))}
    </ol>
  );
}

export function LinkPrimario({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <Link
      href={href}
      className="inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold text-white"
      style={{ background: COR_SAUDE }}
    >
      {children}
    </Link>
  );
}

export function BotaoPrimario(props: React.ButtonHTMLAttributes<HTMLButtonElement>) {
  const { className = "", ...resto } = props;
  return (
    <button
      type="button"
      {...resto}
      className={`inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50 ${className}`}
      style={{ background: COR_SAUDE }}
    />
  );
}
