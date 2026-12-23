"use client";

import { useEffect } from "react";
import { usePathname } from "next/navigation";
import { tituloFinanceiro } from "@/lib/loja-tipo";

function slugDaRota(pathname: string | null): string {
  const partes = (pathname || "").split("/").filter(Boolean);
  return partes[0] === "loja" ? partes[1] || "" : "";
}

export function TituloPwaFinanceiro() {
  const pathname = usePathname();
  useEffect(() => {
    const slug = slugDaRota(pathname);
    if (!slug) return;
    const aplicar = (nome: string) => {
      const titulo = tituloFinanceiro(nome);
      document.title = titulo;
      let apple = document.querySelector<HTMLMetaElement>('meta[name="apple-mobile-web-app-title"]');
      if (!apple) {
        apple = document.createElement("meta");
        apple.name = "apple-mobile-web-app-title";
        document.head.appendChild(apple);
      }
      apple.content = titulo;
      const manifesto = `/api/manifest/loja?slug=${encodeURIComponent(slug)}`;
      let link = document.querySelector<HTMLLinkElement>('link[rel="manifest"]');
      if (!link) {
        link = document.createElement("link");
        link.rel = "manifest";
        document.head.appendChild(link);
      }
      if (link.getAttribute("href") !== manifesto) link.setAttribute("href", manifesto);
    };
    const guardado = sessionStorage.getItem(`loja_nome_${slug}`) || "";
    if (guardado) aplicar(guardado);
    fetch(`/api/manifest/loja?slug=${encodeURIComponent(slug)}`)
      .then((resposta) => (resposta.ok ? resposta.json() : null))
      .then((dados: { name?: string } | null) => {
        if (dados?.name) {
          document.title = dados.name;
          const apple = document.querySelector<HTMLMetaElement>('meta[name="apple-mobile-web-app-title"]');
          if (apple) apple.content = dados.name;
        }
      })
      .catch(() => undefined);
  }, [pathname]);
  return null;
}
