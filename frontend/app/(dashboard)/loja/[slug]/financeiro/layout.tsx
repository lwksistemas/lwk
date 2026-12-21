import type { ReactNode } from "react";
import type { Metadata } from "next";

type Props = { children: ReactNode; params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  const slugSafe = (slug || "").trim();
  return {
    title: "LWK Financeiro",
    applicationName: "LWK Financeiro",
    description: "LWK Financeiro",
    manifest: slugSafe ? `/api/manifest/loja?slug=${encodeURIComponent(slugSafe)}` : undefined,
    appleWebApp: { capable: true, statusBarStyle: "default", title: "LWK Financeiro" },
    icons: {
      icon: [{ url: "/icons/financeiro-192.png" }],
      apple: [{ url: "/icons/financeiro-192.png" }],
    },
  };
}

export default function FinanceiroLayout({ children }: { children: ReactNode }) {
  return children;
}
