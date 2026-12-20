'use client';

import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { useParams } from 'next/navigation';
import apiClient from '@/lib/api-client';
import { useLojaAuth } from '@/hooks/useLojaAuth';
import { clearOrphanStorageForSlug } from '@/lib/storage-cleanup';
import { authService } from '@/lib/auth';
import SidebarCrm from '@/components/crm-vendas/SidebarCrm';
import HeaderCrm from '@/components/crm-vendas/HeaderCrm';
import { CRMConfigProvider } from '@/contexts/CRMConfigContext';
import { ToastProvider } from '@/components/ui/Toast';
import { clearStoreBlockedMark, redirectToAssinatura } from '@/lib/loja-bloqueio-inadimplencia';

interface LojaInfo {
  id: number;
  nome: string;
  slug: string;
  tipo_loja_nome: string;
  cor_primaria: string;
  is_blocked?: boolean;
}

const CACHE_KEY = 'crm_loja_info';
const CACHE_TTL_MS = 2 * 60 * 1000;

function getCachedLojaInfo(slug: string): LojaInfo | null {
  if (typeof window === 'undefined') return null;
  try {
    const raw = sessionStorage.getItem(`${CACHE_KEY}:${slug}`);
    if (!raw) return null;
    const { data, ts } = JSON.parse(raw);
    if (Date.now() - ts > CACHE_TTL_MS) return null;
    return data;
  } catch {
    return null;
  }
}

function setCachedLojaInfo(slug: string, data: LojaInfo) {
  if (typeof window === 'undefined') return;
  try {
    sessionStorage.setItem(`${CACHE_KEY}:${slug}`, JSON.stringify({ data, ts: Date.now() }));
  } catch {
    /* ignore */
  }
}

/** Sidebar + header CRM para páginas compartilhadas fora de `/crm-vendas/*`. */
export function CrmVendasShell({ children }: { children: ReactNode }) {
  const params = useParams();
  const slug = params.slug as string;
  const { loginPath, handleLogout, isLoja, ready } = useLojaAuth(slug);
  const [lojaInfo, setLojaInfo] = useState<LojaInfo | null>(() => getCachedLojaInfo(slug));
  const [userDisplayName, setUserDisplayName] = useState<string | null>(null);
  const [userRole, setUserRole] = useState<'vendedor' | 'administrador'>('administrador');

  const fetchCrmMe = useCallback(async () => {
    try {
      const r = await apiClient.get<{
        vendedor_id: number | null;
        is_vendedor: boolean;
        user_display_name?: string | null;
        user_role?: 'vendedor' | 'administrador';
        acesso_total?: boolean;
        permissoes?: string[];
      }>('/crm-vendas/me/');
      const d = r.data;
      authService.syncCrmMeFlags({
        is_vendedor: d?.is_vendedor,
        vendedor_id: d?.vendedor_id ?? null,
        acesso_total: d?.acesso_total,
        permissoes: d?.permissoes,
      });
      setUserDisplayName(d?.user_display_name ?? null);
      setUserRole(d?.user_role === 'vendedor' ? 'vendedor' : 'administrador');
    } catch {
      /* ignore */
    }
  }, []);

  const fetchLojaInfo = useCallback(async () => {
    try {
      const r = await apiClient.get(`/superadmin/lojas/info_publica/?slug=${slug}`);
      const data = r.data as LojaInfo;
      if (data?.is_blocked) {
        redirectToAssinatura(slug);
        return;
      }
      clearStoreBlockedMark();
      setLojaInfo(data);
      setCachedLojaInfo(slug, data);
      if (typeof window !== 'undefined' && data?.id) {
        sessionStorage.setItem('current_loja_id', String(data.id));
        if (data?.slug) sessionStorage.setItem('loja_slug', data.slug);
        document.cookie = 'loja_usa_crm=1; path=/; max-age=86400; SameSite=Lax';
        document.cookie = 'loja_usa_salao=; path=/; max-age=0';
        document.cookie = 'loja_usa_saude=; path=/; max-age=0';
        document.cookie = 'loja_usa_financeiro=; path=/; max-age=0';
      }
      await fetchCrmMe();
    } catch (err: unknown) {
      const cached = getCachedLojaInfo(slug);
      if (cached && !cached.is_blocked) {
        setLojaInfo(cached);
        await fetchCrmMe();
        return;
      }
      setLojaInfo(null);
      const status = (err as { response?: { status?: number } })?.response?.status;
      if (status === 404) clearOrphanStorageForSlug(slug);
    }
  }, [slug, fetchCrmMe]);

  if (typeof window !== 'undefined' && slug) {
    const prev = sessionStorage.getItem('loja_slug');
    if (prev && prev !== slug) {
      sessionStorage.removeItem('current_loja_id');
    }
    sessionStorage.setItem('loja_slug', slug);
  }

  useEffect(() => {
    if (!ready || !isLoja) return;
    void fetchLojaInfo();
  }, [ready, isLoja, fetchLojaInfo, slug]);

  useEffect(() => {
    if (ready && !isLoja) window.location.href = loginPath;
  }, [ready, isLoja, loginPath]);

  if (!ready || !isLoja) return null;

  return (
    <ToastProvider>
      <CRMConfigProvider>
        <div className="flex min-h-screen bg-[#f3f2f2] dark:bg-[#0d1f3c]">
          <SidebarCrm lojaNome={lojaInfo?.nome} onLogout={handleLogout} />
          <div className="flex-1 flex flex-col min-w-0">
            <HeaderCrm
              title={lojaInfo ? `${lojaInfo.nome}` : 'CRM Vendas'}
              userName={userDisplayName ?? lojaInfo?.nome ?? 'Admin'}
              userRole={userRole}
              slug={slug}
            />
            <main className="p-4 sm:p-6 lg:p-8 flex flex-col flex-1 min-h-0 overflow-y-auto bg-[#f3f2f2] dark:bg-[#0d1f3c] w-full">
              {children}
            </main>
          </div>
        </div>
      </CRMConfigProvider>
    </ToastProvider>
  );
}
