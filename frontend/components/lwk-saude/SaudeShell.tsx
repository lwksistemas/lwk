"use client";

import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import {
  ArrowLeft,
  BellRing,
  CircleHelp,
  Contact,
  FileText,
  Gauge,
  HeartPulse,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  MessageCircle,
  Moon,
  Settings,
  SlidersHorizontal,
  User,
  Users,
  Watch,
  X,
} from "lucide-react";
import { usePessoas } from "@/components/lwk-saude/EscolherPessoa";
import { ComoFunciona } from "@/components/lwk-saude/ComoFunciona";
import { useLojaAuth } from "@/hooks/useLojaAuth";
import { aplicarCookieAppLoja } from "@/lib/loja-tipo";
import { AlertasAPI, whatsappConectado } from "@/lib/lwk-saude-api";

/** Cor temática do LWK Saúde (mesma do app Android e do PDF). */
export const COR_SAUDE = "#0F766E";
export const COR_SAUDE_CLARA = "#14B8A6";

/** Da conta toda: o mesmo WhatsApp, os mesmos contatos de alerta e os mesmos aparelhos para todas as pessoas. */
const GERAL = [
  { caminho: "", nome: "Painel", icone: LayoutDashboard },
  { caminho: "/pessoas", nome: "Pessoas monitoradas", icone: Users },
  { caminho: "/configuracoes", nome: "Configurações", icone: Settings },
] as const;

/** De uma pessoa só: mudam quando se escolhe outra pessoa. */
const DA_PESSOA = [
  { caminho: "/contatos", nome: "Contatos de alerta", icone: Contact },
  { caminho: "/alertas", nome: "Alertas", icone: BellRing },
  { caminho: "/relatorios", nome: "Relatórios", icone: FileText },
  { caminho: "/frequencia-cardiaca", nome: "Frequência cardíaca", icone: HeartPulse },
  { caminho: "/sono", nome: "Sono", icone: Moon },
  { caminho: "/pressao", nome: "Pressão arterial", icone: Gauge },
  { caminho: "/localizacao", nome: "Localização", icone: MapPin },
  { caminho: "/dispositivos", nome: "Dispositivos", icone: Watch },
] as const;

type ItemMenu = { href: string; nome: string; icone: typeof Users; ativo: boolean };

function LinkMenu({ item, aoNavegar }: { item: ItemMenu; aoNavegar?: () => void }) {
  const Icone = item.icone;
  return (
    <Link
      href={item.href}
      onClick={aoNavegar}
      aria-current={item.ativo ? "page" : undefined}
      className={`flex min-h-[44px] items-center gap-3 rounded-xl px-3 text-sm ${item.ativo ? "bg-[#CCFBF1] font-semibold text-[#0F766E]" : "text-gray-700 hover:bg-gray-50"}`}
    >
      <Icone size={18} />
      {item.nome}
    </Link>
  );
}

function MenuLateral({ base, pathname, aoNavegar }: { base: string; pathname: string; aoNavegar?: () => void }) {
  const { pessoas, escolhida, escolher } = usePessoas();
  // Dentro de uma pessoa o menu mostra só o que é dela; fora, só o da conta.
  const idNaUrl = Number(pathname.match(new RegExp(`^${base}/pessoas/(\\d+)`))?.[1] ?? 0);
  const emPessoa = idNaUrl > 0 || DA_PESSOA.some(({ caminho }) => pathname.startsWith(`${base}${caminho}`));
  useEffect(() => {
    if (idNaUrl > 0 && idNaUrl !== escolhida) escolher(idNaUrl);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [idNaUrl]);
  const pessoa = pessoas?.find((p) => p.id === (idNaUrl || escolhida)) ?? null;

  if (emPessoa && pessoa) {
    const itens: ItemMenu[] = [
      { href: `${base}/pessoas/${pessoa.id}`, nome: "Resumo", icone: User, ativo: pathname === `${base}/pessoas/${pessoa.id}` },
      ...DA_PESSOA.map(({ caminho, nome, icone }) => ({ href: `${base}${caminho}`, nome, icone, ativo: pathname.startsWith(`${base}${caminho}`) })),
      { href: `${base}/pessoas/${pessoa.id}/editar`, nome: "Editar dados e limites", icone: SlidersHorizontal, ativo: pathname.endsWith("/editar") },
      { href: `${base}/pessoas/${pessoa.id}/configuracoes`, nome: "Configurações", icone: Settings, ativo: pathname.endsWith(`/pessoas/${pessoa.id}/configuracoes`) },
    ];
    return (
      <nav className="rounded-2xl border border-[#E2E8EC] bg-white p-2" aria-label="Menu da pessoa monitorada">
        <Link href={`${base}/pessoas`} onClick={aoNavegar} className="flex min-h-[44px] items-center gap-2 rounded-xl px-3 text-sm text-gray-600 hover:bg-gray-50">
          <ArrowLeft size={16} /> Todas as pessoas
        </Link>
        <div className="px-1 pb-2 pt-1">
          {pessoas && pessoas.length > 1 ? (
            <select
              aria-label="Pessoa monitorada"
              value={pessoa.id}
              onChange={(e) => escolher(Number(e.target.value))}
              className="min-h-[44px] w-full rounded-xl border border-[#99F6E4] bg-[#F0FDFA] px-3 text-sm font-semibold text-[#0F766E]"
            >
              {pessoas.map((p) => (
                <option key={p.id} value={p.id}>{p.nome}</option>
              ))}
            </select>
          ) : (
            <p className="truncate rounded-xl bg-[#F0FDFA] px-3 py-3 text-sm font-semibold text-[#0F766E]">{pessoa.nome}</p>
          )}
        </div>
        {itens.map((item) => (
          <LinkMenu key={item.nome} item={item} aoNavegar={aoNavegar} />
        ))}
      </nav>
    );
  }

  const geral: ItemMenu[] = GERAL.map(({ caminho, nome, icone }) => ({
    href: `${base}${caminho}`,
    nome,
    icone,
    ativo: caminho === "" ? pathname === base : pathname.startsWith(`${base}${caminho}`),
  }));
  return (
    <nav className="rounded-2xl border border-[#E2E8EC] bg-white p-2" aria-label="Menu do sistema">
      <p className="px-3 pb-1 pt-2 text-xs font-semibold uppercase tracking-wide text-gray-400">Menu do sistema</p>
      {geral.map((item) => (
        <LinkMenu key={item.nome} item={item} aoNavegar={aoNavegar} />
      ))}
    </nav>
  );
}

/** Computador (>= 1024 px): menu fixo que recolhe. Abaixo disso: gaveta sobre o conteúdo. */
const DESKTOP = "(min-width: 1024px)";
const CHAVE_MENU = "saude-menu";

export function SaudeShell({ children }: { children: React.ReactNode }) {
  const params = useParams();
  const pathname = usePathname();
  const slug = params.slug as string;
  const { handleLogout } = useLojaAuth(slug);
  const base = `/loja/${slug}/lwk-saude`;
  const [desktop, setDesktop] = useState(false);
  const [menuFixo, setMenuFixo] = useState(true);
  const [gaveta, setGaveta] = useState(false);
  const [ajuda, setAjuda] = useState(false);

  useEffect(() => {
    // Páginas compartilhadas (assinatura, suporte) voltam para este container pelo cookie.
    aplicarCookieAppLoja("LWK Saúde");
    setMenuFixo(window.localStorage.getItem(CHAVE_MENU) !== "oculto");
    const mq = window.matchMedia(DESKTOP);
    const aplicar = () => {
      setDesktop(mq.matches);
      if (mq.matches) setGaveta(false);
    };
    aplicar();
    mq.addEventListener("change", aplicar);
    return () => mq.removeEventListener("change", aplicar);
  }, []);

  // Trocar de página fecha a gaveta (celular e tablet).
  useEffect(() => setGaveta(false), [pathname]);

  function alternarMenu() {
    if (!desktop) {
      setGaveta((v) => !v);
      return;
    }
    setMenuFixo((v) => {
      window.localStorage.setItem(CHAVE_MENU, v ? "oculto" : "visivel");
      return !v;
    });
  }

  const menuVisivel = desktop && menuFixo;

  return (
    <div className="min-h-screen overflow-x-hidden bg-[#F3F6F8] text-gray-800">
      <header
        className="sticky top-0 z-30 text-white shadow"
        style={{ background: `linear-gradient(90deg, ${COR_SAUDE}, ${COR_SAUDE_CLARA})`, paddingTop: "env(safe-area-inset-top)" }}
      >
        <div className="flex w-full items-center gap-2 px-3 py-2 sm:px-5">
          <button
            type="button"
            onClick={alternarMenu}
            className="grid h-11 w-11 place-items-center rounded-xl hover:bg-white/10"
            aria-label={desktop ? (menuFixo ? "Ocultar menu" : "Mostrar menu") : "Abrir menu"}
            aria-expanded={desktop ? menuFixo : gaveta}
          >
            <Menu size={22} />
          </button>
          <Link href={base} className="flex min-w-0 items-center gap-2 font-semibold">
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-white/20"><HeartPulse size={20} /></span>
            <span className="truncate text-lg">LWK Saúde</span>
          </Link>
          <span className="flex-1" />
          <button type="button" onClick={() => setAjuda(true)} className="flex h-11 items-center gap-2 rounded-xl px-3 text-sm hover:bg-white/10" aria-label="Ajuda">
            <CircleHelp size={18} />
            <span className="hidden md:inline">Ajuda</span>
          </button>
          <Link href={`/loja/${slug}/configuracoes/whatsapp`} className="flex h-11 items-center gap-2 whitespace-nowrap rounded-xl px-3 text-sm hover:bg-white/10" aria-label="WhatsApp">
            <MessageCircle size={18} />
            <span className="hidden md:inline">WhatsApp</span>
          </Link>
          <button type="button" onClick={handleLogout} className="flex h-11 items-center gap-2 rounded-xl px-3 text-sm text-white/90 hover:bg-white/10" aria-label="Sair">
            <LogOut size={18} />
            <span className="hidden md:inline">Sair</span>
          </button>
        </div>
      </header>
      <div className="flex w-full gap-5 px-3 py-4 sm:px-5 sm:py-5">
        {menuVisivel ? (
          <aside className="w-64 shrink-0">
            <div className="sticky top-20">
              <MenuLateral base={base} pathname={pathname} />
            </div>
          </aside>
        ) : null}
        <main className="min-w-0 flex-1" style={{ paddingBottom: "env(safe-area-inset-bottom)" }}>{children}</main>
      </div>
      {gaveta && !desktop ? (
        <div className="fixed inset-0 z-40" role="dialog" aria-modal="true" aria-label="Menu">
          <button type="button" className="absolute inset-0 bg-black/40" aria-label="Fechar menu" onClick={() => setGaveta(false)} />
          <div className="absolute inset-y-0 left-0 w-72 max-w-[85vw] overflow-y-auto bg-[#F3F6F8] p-3 shadow-xl" style={{ paddingTop: "calc(env(safe-area-inset-top) + 0.75rem)" }}>
            <div className="mb-2 flex items-center justify-between">
              <span className="px-2 font-semibold text-[#0F766E]">LWK Saúde</span>
              <button type="button" onClick={() => setGaveta(false)} className="grid h-11 w-11 place-items-center rounded-xl hover:bg-white" aria-label="Fechar menu"><X size={18} /></button>
            </div>
            <MenuLateral base={base} pathname={pathname} aoNavegar={() => setGaveta(false)} />
          </div>
        </div>
      ) : null}
      {ajuda ? <ComoFunciona aoFechar={() => setAjuda(false)} /> : null}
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
    <div className="mb-4 flex flex-col gap-3 sm:mb-5 sm:flex-row sm:flex-wrap sm:items-end sm:justify-between">
      <div>
        <h1 className="text-xl font-semibold text-gray-900 sm:text-2xl">{titulo}</h1>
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
      texto: "É o app da LWK, separado do app do relógio. Ele lê os dados do Health Connect do celular.",
    },
    {
      titulo: "Libere o app do relógio e as permissões",
      texto: "No app do relógio (ex.: Samsung Health › Configurações › Health Connect), ative o envio ao Health Connect. No app LWK Saúde, toque em “Liberar” nas permissões.",
    },
    {
      titulo: "Leia o QR code desta tela",
      texto: "No app LWK Saúde, toque em “Ler QR code” e aponte a câmera para o QR. O QR vale 10 minutos e funciona uma vez.",
    },
    {
      titulo: "Pronto",
      texto: "O celular manda os últimos 7 dias e depois as medições novas sempre que o Android libera a leitura em segundo plano (em geral a cada 15 minutos ou mais).",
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
      className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold text-white"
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
      className={`inline-flex min-h-[44px] items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold text-white disabled:opacity-50 ${className}`}
      style={{ background: COR_SAUDE }}
    />
  );
}
