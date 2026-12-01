"use client";

import { useEffect } from "react";

/**
 * Garante favicon / apple-touch-icon da loja no DOM (sobrescreve o ícone LWK do layout raiz).
 * Necessário para o botão "Abrir no app" e atalhos usarem a logo da clínica.
 */
export function LojaPwaIcons({ slug }: { slug: string }) {
  useEffect(() => {
    const s = (slug || "").trim();
    if (!s || typeof document === "undefined") return;
    const href = `/api/pwa-icon?slug=${encodeURIComponent(s)}&size=192`;

    const ensure = (rel: string) => {
      let link = document.querySelector<HTMLLinkElement>(`link[rel="${rel}"]`);
      if (!link) {
        link = document.createElement("link");
        link.rel = rel;
        document.head.appendChild(link);
      }
      if (link.getAttribute("href") !== href) {
        link.setAttribute("href", href);
      }
    };

    ensure("icon");
    ensure("apple-touch-icon");
    ensure("shortcut icon");
  }, [slug]);

  return null;
}
