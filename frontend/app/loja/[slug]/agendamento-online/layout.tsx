import type { Metadata } from "next";

type Props = {
  children: React.ReactNode;
  params: Promise<{ slug: string }>;
};

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  const slugSafe = (slug || "").trim();
  return {
    title: "Agenda Online",
    description: "Agende seu atendimento de forma prática, rápida e segura.",
    manifest: slugSafe
      ? `/api/manifest/agenda?slug=${encodeURIComponent(slugSafe)}`
      : undefined,
    appleWebApp: {
      capable: true,
      statusBarStyle: "default",
      title: "Agenda Online",
    },
    applicationName: "Agenda Online",
  };
}

export default function AgendamentoOnlineLayout({ children }: { children: React.ReactNode }) {
  return children;
}
