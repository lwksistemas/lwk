import type { ReactNode } from "react";
import type { Metadata } from "next";
import { TituloPwaFinanceiro } from "@/components/financeiro/TituloPwaFinanceiro";

type Props = { children: ReactNode; params: Promise<{ slug: string }> };

async function tituloDaConta(slug: string): Promise<string> {
  const base = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
  const api = base.endsWith("/api") ? base : `${base}/api`;
  try {
    const resposta = await fetch(`${api}/superadmin/lojas/info_publica/?slug=${encodeURIComponent(slug)}`, { next: { revalidate: 300 } });
    if (!resposta.ok) return "LWK Financeiro";
    const dados = (await resposta.json()) as { nome?: string };
    const nome = (dados.nome || "").trim();
    if (!nome || nome.toLocaleLowerCase("pt-BR") === "lwk financeiro") return "LWK Financeiro";
    return `LWK Financeiro — ${nome}`;
  } catch {
    return "LWK Financeiro";
  }
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  const slugSafe = (slug || "").trim();
  const titulo = slugSafe ? await tituloDaConta(slugSafe) : "LWK Financeiro";
  return {
    title: titulo,
    applicationName: titulo,
    description: "LWK Financeiro",
    manifest: slugSafe ? `/api/manifest/loja?slug=${encodeURIComponent(slugSafe)}` : undefined,
    appleWebApp: { capable: true, statusBarStyle: "default", title: titulo },
    icons: {
      icon: [{ url: "/icons/financeiro-192.png" }],
      apple: [{ url: "/icons/financeiro-192.png" }],
    },
  };
}

export default function FinanceiroLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <TituloPwaFinanceiro />
      {children}
    </>
  );
}
