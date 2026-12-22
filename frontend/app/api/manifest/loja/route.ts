import { NextRequest } from "next/server";
import { isHostLwk } from "@/lib/dominio-customizado";
import { nomeCurtoLoja } from "@/lib/loja-nome-curto";
import { logger } from "@/lib/logger";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const API_BASE = API_URL.endsWith("/api") ? API_URL : `${API_URL}/api`;

interface LojaInfoPublica {
  nome: string;
  tipo_loja_nome?: string;
  cor_primaria?: string;
  logo?: string;
  login_logo?: string;
}

export async function GET(request: NextRequest) {
  const slug = request.nextUrl.searchParams.get("slug");
  if (!slug?.trim()) {
    return new Response(JSON.stringify({ error: "slug obrigatório" }), {
      status: 400,
      headers: { "Content-Type": "application/json" },
    });
  }

  try {
    const res = await fetch(
      `${API_BASE}/superadmin/lojas/info_publica/?slug=${encodeURIComponent(slug.trim())}`,
      { next: { revalidate: 300 } },
    );
    if (!res.ok) {
      return new Response(JSON.stringify({ error: "Loja não encontrada" }), {
        status: 404,
        headers: { "Content-Type": "application/json" },
      });
    }
    const loja: LojaInfoPublica = await res.json();
    const nomeCurto = nomeCurtoLoja(loja.nome);
    const tipo = (loja.tipo_loja_nome || "").toLowerCase();
    const financeiro = tipo.includes("financeiro") && !tipo.includes("clínica") && !tipo.includes("clinica");
    const nomeConta = (loja.nome || "").trim();
    const nomeApp = financeiro
      ? !nomeConta || nomeConta.toLocaleLowerCase("pt-BR") === "lwk financeiro"
        ? "LWK Financeiro"
        : `LWK Financeiro — ${nomeConta}`
      : nomeCurto;
    const shortName = financeiro
      ? "LWK Financeiro"
      : nomeCurto.length > 12
        ? `${nomeCurto.slice(0, 11)}…`
        : nomeCurto;
    const themeColor = financeiro ? "#0B1F3A" : loja.cor_primaria?.trim() || "#ec4899";
    const slugTrim = slug.trim();

    const host = (
      request.headers.get("x-forwarded-host") ||
      request.headers.get("host") ||
      ""
    )
      .toLowerCase()
      .split(":")[0];
    const noHostProprio = Boolean(host) && !isHostLwk(host);

    const startUrl = noHostProprio
      ? "/login"
      : financeiro
        ? `/loja/${slugTrim}/financeiro`
        : `/loja/${slugTrim}/login`;
    const scope = noHostProprio ? "/" : `/loja/${slugTrim}/`;
    const id = noHostProprio ? "/login" : financeiro ? `/loja/${slugTrim}/financeiro` : `/loja/${slugTrim}/`;
    const iconBase = `/api/pwa-icon?slug=${encodeURIComponent(slugTrim)}`;

    const icones = financeiro
      ? [
          { src: "/icons/financeiro-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
          { src: "/icons/financeiro-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
          { src: "/icons/financeiro-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
        ]
      : [
          { src: `${iconBase}&size=192`, sizes: "192x192", type: "image/png", purpose: "any" },
          { src: `${iconBase}&size=192`, sizes: "192x192", type: "image/png", purpose: "maskable" },
          { src: `${iconBase}&size=512`, sizes: "512x512", type: "image/png", purpose: "any" },
          { src: `${iconBase}&size=512`, sizes: "512x512", type: "image/png", purpose: "maskable" },
        ];
    const manifest = {
      id,
      name: nomeApp,
      short_name: shortName,
      description: financeiro
        ? "LWK Financeiro"
        : `Gestão ${loja.tipo_loja_nome || "da loja"} - ${nomeCurto}`,
      start_url: startUrl,
      display: "standalone",
      background_color: financeiro ? "#071E36" : "#ffffff",
      theme_color: themeColor,
      orientation: financeiro ? "any" : "portrait-primary",
      scope,
      icons: icones,
    };

    return new Response(JSON.stringify(manifest), {
      headers: {
        "Content-Type": "application/manifest+json",
        "Cache-Control": "public, max-age=300",
      },
    });
  } catch (e) {
    logger.warn("Erro ao gerar manifest da loja:", e);
    return new Response(JSON.stringify({ error: "Erro ao gerar manifest" }), {
      status: 500,
      headers: { "Content-Type": "application/json" },
    });
  }
}
