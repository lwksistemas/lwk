import type { Metadata } from "next";
import { LojaPwaIcons } from "@/components/pwa/LojaPwaIcons";
import { nomeCurtoLoja } from "@/lib/loja-nome-curto";

type Props = {
  children: React.ReactNode;
  params: Promise<{ slug: string }>;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const API_BASE = API_URL.endsWith("/api") ? API_URL : `${API_URL}/api`;

async function fetchNomeLoja(slug: string): Promise<{ nome: string; cor?: string }> {
  try {
    const res = await fetch(
      `${API_BASE}/superadmin/lojas/info_publica/?slug=${encodeURIComponent(slug)}`,
      { next: { revalidate: 300 } },
    );
    if (!res.ok) return { nome: "" };
    const data = (await res.json()) as { nome?: string; cor_primaria?: string };
    return { nome: data.nome || "", cor: data.cor_primaria };
  } catch {
    return { nome: "" };
  }
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  const slugSafe = (slug || "").trim();
  const info = slugSafe ? await fetchNomeLoja(slugSafe) : { nome: "" };
  const curto = nomeCurtoLoja(info.nome);
  const appName = `${curto} — Agenda Online`;
  const icon = slugSafe
    ? `/api/pwa-icon?slug=${encodeURIComponent(slugSafe)}&size=192`
    : "/icons/icon.svg";

  return {
    title: appName,
    description: "Agende seu atendimento de forma prática, rápida e segura.",
    applicationName: appName,
    manifest: slugSafe
      ? `/api/manifest/agenda?slug=${encodeURIComponent(slugSafe)}`
      : undefined,
    appleWebApp: {
      capable: true,
      statusBarStyle: "default",
      title: appName,
    },
    icons: {
      icon: [{ url: icon }],
      apple: [{ url: icon }],
    },
    ...(info.cor ? { other: { "theme-color": info.cor } } : {}),
  };
}

export default async function AgendamentoOnlineLayout({ children, params }: Props) {
  const { slug } = await params;
  return (
    <>
      <LojaPwaIcons slug={slug} />
      {children}
    </>
  );
}
