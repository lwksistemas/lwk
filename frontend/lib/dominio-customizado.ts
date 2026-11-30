/**
 * Domínio próprio da clínica (ex.: agenda.clinicaharmonis.com.br).
 * Páginas públicas sem /loja/{slug} no path.
 */

import { getPrimaryApiBaseUrl, getPrimaryApiBaseUrlFromHost } from "@/lib/api-base";

export type DominioCustomizadoInfo = {
  slug: string;
  atalho: string;
  dominio: string;
  nome: string;
};

const LWK_HOSTS = new Set([
  "lwksistemas.com.br",
  "www.lwksistemas.com.br",
  "beta.lwksistemas.com.br",
  "staging.lwksistemas.com.br",
  "localhost",
  "127.0.0.1",
]);

export function isHostLwk(host: string): boolean {
  const h = host.toLowerCase().split(":")[0];
  if (LWK_HOSTS.has(h)) return true;
  return h.endsWith(".lwksistemas.com.br");
}

export function isDominioCustomizadoHost(host: string): boolean {
  const h = (host || "").toLowerCase().split(":")[0];
  return Boolean(h) && !isHostLwk(h);
}

function apiBaseForHost(host?: string): string {
  if (host) return getPrimaryApiBaseUrlFromHost(host);
  return getPrimaryApiBaseUrl();
}

export async function fetchDominioCustomizado(
  host: string,
  init?: RequestInit,
): Promise<DominioCustomizadoInfo | null> {
  const h = (host || "").toLowerCase().split(":")[0];
  if (!h || isHostLwk(h)) return null;
  const base = apiBaseForHost(h);
  const url = `${base}/core/dominio-customizado/?host=${encodeURIComponent(h)}`;
  try {
    const res = await fetch(url, {
      ...init,
      headers: {
        Accept: "application/json",
        ...(init?.headers || {}),
      },
      cache: "no-store",
    });
    if (!res.ok) return null;
    const data = (await res.json()) as DominioCustomizadoInfo;
    if (!data?.slug) return null;
    return data;
  } catch {
    return null;
  }
}

/** Path canônico do agendamento no host atual (domínio próprio ou /loja/...). */
export function pathAgendamentoOnline(slug: string, opts?: { confirmacaoToken?: string }): string {
  const qs = opts?.confirmacaoToken
    ? `?c=${encodeURIComponent(opts.confirmacaoToken)}`
    : "";
  if (typeof window !== "undefined" && isDominioCustomizadoHost(window.location.hostname)) {
    return `/agendamento-online${qs}`;
  }
  return `/loja/${slug}/agendamento-online${qs}`;
}

export function urlComprovanteAgendamento(slug: string, token: string): string {
  if (typeof window === "undefined") {
    return `/loja/${slug}/agendamento-online?c=${encodeURIComponent(token)}`;
  }
  return `${window.location.origin}${pathAgendamentoOnline(slug, { confirmacaoToken: token })}`;
}
