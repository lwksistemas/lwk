import type { Metadata } from 'next';
import { LojaPwaIcons } from '@/components/pwa/LojaPwaIcons';
import { getLoginBackgroundHintFromSlug } from '@/lib/login-default-backgrounds';
import { nomeCurtoLoja } from '@/lib/loja-nome-curto';
import { isTipoFinanceiro, tituloFinanceiro } from '@/lib/loja-tipo';

type Props = {
  children: React.ReactNode;
  params: Promise<{ slug: string }>;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
const API_BASE = API_URL.endsWith('/api') ? API_URL : `${API_URL}/api`;

async function fetchNomeLoja(slug: string): Promise<{ nome: string; cor?: string; tipo: string }> {
  try {
    const res = await fetch(
      `${API_BASE}/superadmin/lojas/info_publica/?slug=${encodeURIComponent(slug)}`,
      { next: { revalidate: 300 } },
    );
    if (!res.ok) return { nome: '', tipo: '' };
    const data = (await res.json()) as { nome?: string; cor_primaria?: string; tipo_loja_nome?: string };
    return { nome: data.nome || '', cor: data.cor_primaria, tipo: data.tipo_loja_nome || '' };
  } catch {
    return { nome: '', tipo: '' };
  }
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  const slugSafe = (slug || '').trim();
  const info = slugSafe ? await fetchNomeLoja(slugSafe) : { nome: '', tipo: '' };
  const financeiro = isTipoFinanceiro(info.tipo) || slugSafe === "lwk" || slugSafe === "lwkfinanceiro";
  const curto = financeiro ? tituloFinanceiro(info.nome) : nomeCurtoLoja(info.nome);
  const icon = financeiro
    ? "/icons/financeiro-192.png"
    : slugSafe
      ? `/api/pwa-icon?slug=${encodeURIComponent(slugSafe)}&size=192`
      : "/icons/icon.svg";
  return {
    title: curto,
    applicationName: curto,
    manifest: slugSafe ? `/api/manifest/loja?slug=${encodeURIComponent(slugSafe)}` : undefined,
    appleWebApp: {
      capable: true,
      statusBarStyle: 'default',
      title: curto,
    },
    icons: {
      icon: [{ url: icon }],
      apple: [{ url: icon }],
    },
    ...(info.cor ? { other: { 'theme-color': info.cor } } : {}),
  };
}

export default async function LojaSlugAuthLayout({ children, params }: Props) {
  const { slug } = await params;
  const bgHint = getLoginBackgroundHintFromSlug(slug);

  return (
    <>
      <LojaPwaIcons slug={slug} />
      <link rel="preload" as="image" href={bgHint} fetchPriority="high" />
      {children}
    </>
  );
}
