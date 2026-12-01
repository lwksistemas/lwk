import { NextRequest, NextResponse } from "next/server";
import { logger } from "@/lib/logger";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const API_BASE = API_URL.endsWith("/api") ? API_URL : `${API_URL}/api`;

/**
 * Proxy do logo da loja para ícone PWA/favicon (mesma origem).
 * Fallback: /icons/icon.svg.
 */
export async function GET(request: NextRequest) {
  const slug = request.nextUrl.searchParams.get("slug")?.trim() || "";
  const fallback = "/icons/icon.svg";

  if (!slug) {
    return NextResponse.redirect(new URL(fallback, request.url));
  }

  try {
    const res = await fetch(
      `${API_BASE}/superadmin/lojas/info_publica/?slug=${encodeURIComponent(slug)}`,
      { next: { revalidate: 300 } },
    );
    if (!res.ok) {
      return NextResponse.redirect(new URL(fallback, request.url));
    }
    const loja = (await res.json()) as { logo?: string; login_logo?: string };
    const logoUrl = (loja.logo || loja.login_logo || "").trim();
    if (!logoUrl || !/^https?:\/\//i.test(logoUrl)) {
      return NextResponse.redirect(new URL(fallback, request.url));
    }

    const img = await fetch(logoUrl, { next: { revalidate: 3600 } });
    if (!img.ok || !img.body) {
      return NextResponse.redirect(new URL(fallback, request.url));
    }
    const contentType = img.headers.get("content-type") || "image/png";
    return new NextResponse(img.body, {
      headers: {
        "Content-Type": contentType,
        "Cache-Control": "public, max-age=3600",
      },
    });
  } catch (e) {
    logger.warn("pwa-icon: falha ao obter logo", e);
    return NextResponse.redirect(new URL(fallback, request.url));
  }
}
