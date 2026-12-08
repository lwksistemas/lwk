"use client";

import { useEffect, useRef, useState } from "react";
import { useParams, usePathname, useRouter } from "next/navigation";
import { useClinicaBelezaDark } from "@/hooks/useClinicaBelezaDark";
import { syncLojaTenantSlug } from "@/lib/auth";
import type { LojaInfo } from "@/types/dashboard";
import {
  getDefaultSidebarCollapsed,
  shouldSkipNavigation,
} from "./clinica-beleza-shell-utils";
import { SIDEBAR_COLLAPSED_STORAGE_KEY } from "./clinica-beleza-shell-types";

export function useClinicaBelezaShell(loja: LojaInfo) {
  const params = useParams();
  const pathname = usePathname() ?? "";
  const router = useRouter();
  const slug = (params?.slug as string) || loja?.slug || "";

  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(getDefaultSidebarCollapsed);
  const [darkMode, setDarkMode] = useClinicaBelezaDark();

  useEffect(() => {
    sessionStorage.setItem(SIDEBAR_COLLAPSED_STORAGE_KEY, String(sidebarCollapsed));
  }, [sidebarCollapsed]);

  useEffect(() => {
    if (slug) syncLojaTenantSlug(slug);
  }, [slug]);

  const menuAntesDaFinalizacao = useRef<boolean | null>(null);
  const menuAntesDaFicha = useRef<boolean | null>(null);
  useEffect(() => {
    const aoMudar = (event: Event) => {
      const aberta = Boolean((event as CustomEvent<boolean>).detail);
      if (aberta) {
        setSidebarCollapsed((atual) => {
          if (menuAntesDaFicha.current === null) menuAntesDaFicha.current = atual;
          return true;
        });
        return;
      }
      if (menuAntesDaFicha.current !== null) {
        setSidebarCollapsed(menuAntesDaFicha.current);
        menuAntesDaFicha.current = null;
      }
    };
    window.addEventListener("lwk-ficha-equipamento", aoMudar);
    return () => window.removeEventListener("lwk-ficha-equipamento", aoMudar);
  }, []);
  useEffect(() => {
    setSidebarOpen(false);
    const finalizando = /\/estoque\/equipamentos\/\d+\/finalizar\/?$/.test(pathname);
    if (finalizando) {
      setSidebarCollapsed((atual) => {
        if (menuAntesDaFinalizacao.current === null) menuAntesDaFinalizacao.current = atual;
        return true;
      });
      return;
    }
    if (menuAntesDaFinalizacao.current !== null) {
      setSidebarCollapsed(menuAntesDaFinalizacao.current);
      menuAntesDaFinalizacao.current = null;
    }
  }, [pathname]);

  useEffect(() => {
    if (!sidebarOpen) {
      document.body.style.overflow = "";
      return;
    }
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prev;
    };
  }, [sidebarOpen]);

  const handleNavigate = (href: string) => {
    setSidebarOpen(false);
    if (shouldSkipNavigation(pathname, href)) return;
    syncLojaTenantSlug(slug);
    router.push(href);
  };

  return {
    slug,
    pathname,
    sidebarOpen,
    setSidebarOpen,
    sidebarCollapsed,
    setSidebarCollapsed,
    darkMode,
    setDarkMode,
    handleNavigate,
  };
}
