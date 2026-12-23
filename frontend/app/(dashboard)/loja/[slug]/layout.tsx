'use client';

import { useEffect } from 'react';
import { useParams, usePathname } from 'next/navigation';
import RouteGuard from '@/components/RouteGuard';
import { useSessionMonitor } from '@/hooks/useSessionMonitor';
import { useInactivityLogout } from '@/hooks/useInactivityLogout';
import CapturaErrosNavegador from '@/components/suporte/CapturaErrosNavegador';
import { authService, syncLojaTenantSlug } from '@/lib/auth';
import { isTipoFinanceiro, tituloFinanceiro } from '@/lib/loja-tipo';
import { useLojaInadimplenciaGuard } from '@/hooks/useLojaInadimplenciaGuard';
import {
  LojaAssinaturaAvisoBanner,
  LojaAssinaturaAvisoSpacer,
} from '@/components/loja/LojaAssinaturaAvisoBanner';

const PWA_LOJA_SLUG_KEY = 'pwa_loja_slug';

export default function LojaLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const params = useParams();
  const pathname = usePathname();
  const slug = params.slug as string;

  // Monitorar sessão em tempo real
  useSessionMonitor();
  useInactivityLogout();
  const { aviso, avisoVisivel } = useLojaInadimplenciaGuard(slug);

  useEffect(() => {
    const valor = avisoVisivel ? "2.5rem" : "0px";
    document.documentElement.style.setProperty("--lwk-aviso-assinatura", valor);
    return () => {
      document.documentElement.style.removeProperty("--lwk-aviso-assinatura");
    };
  }, [avisoVisivel]);

  // Persistir slug para PWA: ao abrir o app instalado, redirecionar para login da loja
  useEffect(() => {
    if (slug?.trim()) {
      localStorage.setItem(PWA_LOJA_SLUG_KEY, slug.trim());
    }
  }, [slug]);

  // Manter cookie/session alinhados com a URL (evita middleware bloquear cliques no menu)
  useEffect(() => {
    if (!slug?.trim()) return;
    if (authService.getUserType() === 'loja') {
      syncLojaTenantSlug(slug.trim());
    }
  }, [slug]);

  // Atualizar título da página com nome da loja (para PWA mostrar nome correto na barra)
  useEffect(() => {
    if (!slug?.trim()) return;
    const tipoGuardado = sessionStorage.getItem(`loja_tipo_${slug}`) || "";
    const financeiro = isTipoFinanceiro(tipoGuardado)
      || slug === "lwk"
      || slug === "lwkfinanceiro"
      || Boolean(pathname?.includes("/financeiro"))
      || process.env.NEXT_PUBLIC_LWK_FRONTEND_APP === "financeiro";
    if (financeiro) {
      const titulo = tituloFinanceiro(sessionStorage.getItem(`loja_nome_${slug}`) || "");
      document.title = titulo;
      const apple = document.querySelector<HTMLMetaElement>('meta[name="apple-mobile-web-app-title"]');
      if (apple) apple.content = titulo;
    }
    const cached = sessionStorage.getItem(`loja_nome_${slug}`);
    if (cached && !financeiro) {
      document.title = cached;
      return;
    }
    if (cached && financeiro && tipoGuardado) return;
    // Buscar nome da loja
    import('@/lib/api-client').then(({ default: apiClient }) => {
      apiClient.get(`/superadmin/lojas/info_publica/?slug=${encodeURIComponent(slug)}`)
        .then((res) => {
          const data = res.data as { nome?: string; id?: number; slug?: string; tipo_loja_nome?: string };
          const daConta = isTipoFinanceiro(data?.tipo_loja_nome || "");
          if (data?.tipo_loja_nome) sessionStorage.setItem(`loja_tipo_${slug}`, data.tipo_loja_nome);
          if (data?.nome) {
            const titulo = daConta || financeiro ? tituloFinanceiro(data.nome) : data.nome;
            document.title = titulo;
            if (daConta || financeiro) {
              const apple = document.querySelector<HTMLMetaElement>('meta[name="apple-mobile-web-app-title"]');
              if (apple) apple.content = titulo;
            }
            sessionStorage.setItem(`loja_nome_${slug}`, data.nome);
          }
          if (data?.id) {
            sessionStorage.setItem('current_loja_id', String(data.id));
          }
          if (data?.slug) {
            sessionStorage.setItem('loja_slug', data.slug);
          }
        })
        .catch(() => {});
    });
    return () => {
      if (financeiro) return;
      document.title = 'LWK Sistemas - Gestão de Lojas';
    };
  }, [pathname, slug]);

  // Usar manifest da loja nas páginas /loja/[slug] para que "Adicionar à tela de início" no iPhone/Android
  // instale um app que abre direto no login desta loja
  useEffect(() => {
    if (!slug?.trim()) return;
    const manifestUrl = `/api/manifest/loja?slug=${encodeURIComponent(slug.trim())}`;
    let link = document.querySelector<HTMLLinkElement>('link[rel="manifest"]');
    if (!link) {
      link = document.createElement('link');
      link.rel = 'manifest';
      document.head.appendChild(link);
    }
    if (link.getAttribute('href') !== manifestUrl) {
      link.setAttribute('href', manifestUrl);
    }
    return () => {
      if (slug === "lwk" || slug === "lwkfinanceiro" || pathname?.includes("/financeiro") || process.env.NEXT_PUBLIC_LWK_FRONTEND_APP === "financeiro" || sessionStorage.getItem(`loja_tipo_${slug}`)?.toLowerCase().includes("financeiro")) return;
      link = document.querySelector<HTMLLinkElement>('link[rel="manifest"]');
      if (link) link.setAttribute('href', '/manifest.json');
    };
  }, [slug]);
  
  return (
    <RouteGuard allowedUserType="loja" requiredSlug={slug}>
      <CapturaErrosNavegador />
      <LojaAssinaturaAvisoBanner slug={slug} aviso={aviso} visivel={avisoVisivel} />
      <LojaAssinaturaAvisoSpacer visivel={avisoVisivel} />
      {children}
    </RouteGuard>
  );
}
