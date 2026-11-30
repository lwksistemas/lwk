import { NextRequest } from "next/server";
import { isHostLwk } from "@/lib/dominio-customizado";
import { logger } from "@/lib/logger";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const API_BASE = API_URL.endsWith("/api") ? API_URL : `${API_URL}/api`;

interface LojaInfoPublica {
  nome?: string;
  cor_primaria?: string;
}

export async function GET(request: NextRequest) {
  const slug = request.nextUrl.searchParams.get("slug");
  if (!slug?.trim()) {
    return new Response(JSON.stringify({ error: "slug obrigatório" }), {
      status: 400,
      headers: { "Content-Type": "application/json" },
    });
  }

  const slugTrim = slug.trim();
  const host = (
    request.headers.get("x-forwarded-host") ||
    request.headers.get("host") ||
    ""
  )
    .toLowerCase()
    .split(":")[0];
  const noHostProprio = Boolean(host) && !isHostLwk(host);

  let themeColor = "#ec4899";
  try {
    const res = await fetch(
      `${API_BASE}/superadmin/lojas/info_publica/?slug=${encodeURIComponent(slugTrim)}`,
      { next: { revalidate: 300 } },
    );
    if (res.ok) {
      const loja: LojaInfoPublica = await res.json();
      if (loja.cor_primaria?.trim()) themeColor = loja.cor_primaria.trim();
    }
  } catch (e) {
    logger.warn("Manifest agenda: falha ao ler info da loja:", e);
  }

  const startUrl = noHostProprio
    ? "/agendamento-online"
    : `/loja/${slugTrim}/agendamento-online`;
  const scope = noHostProprio ? "/" : `/loja/${slugTrim}/`;

  const manifest = {
    name: "Agenda Online",
    short_name: "Agenda Online",
    description: "Agende seu atendimento de forma prática, rápida e segura.",
    start_url: startUrl,
    display: "standalone",
    background_color: "#ffffff",
    theme_color: themeColor,
    orientation: "portrait-primary",
    scope,
    icons: [
      { src: "/icons/icon.svg", sizes: "any", type: "image/svg+xml", purpose: "any" },
      {
        src: "/icons/icon-192.png",
        sizes: "192x192",
        type: "image/png",
        purpose: "any maskable",
      },
      {
        src: "/icons/icon-512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "any maskable",
      },
    ],
  };

  return new Response(JSON.stringify(manifest), {
    headers: {
      "Content-Type": "application/manifest+json",
      "Cache-Control": "public, max-age=300",
    },
  });
}
