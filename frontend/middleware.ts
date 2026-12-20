import { NextResponse } from 'next/server';
import type { NextRequest } from 'next/server';
import { homePathFromAppCookie } from '@/lib/loja-tipo';
import { fetchDominioCustomizado, isDominioCustomizadoHost } from '@/lib/dominio-customizado';

const LWK_SITE = 'https://lwksistemas.com.br';

/**
 * Middleware de Isolamento de Grupos + domínio customizado.
 *
 * - Host público (agenda): só páginas públicas
 * - Host app: login + ERP da loja
 */
export async function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const host = request.headers.get('host') || '';
  const userType = request.cookies.get('user_type')?.value;
  const lojaSlug = request.cookies.get('loja_slug')?.value;

  if (isDominioCustomizadoHost(host)) {
    return handleDominioCustomizado(request, host, pathname);
  }

  const publicRoutes = ['/', '/forcar-atualizacao'];
  if (publicRoutes.includes(pathname)) {
    return NextResponse.next();
  }

  if (pathname.startsWith('/superadmin')) {
    if (pathname === '/superadmin/login') {
      return NextResponse.next();
    }
    if (userType && userType !== 'superadmin') {
      return NextResponse.redirect(new URL(getRedirectUrl(userType, lojaSlug, request), request.url));
    }
    return NextResponse.next();
  }

  if (pathname.startsWith('/suporte')) {
    if (pathname === '/suporte/login') {
      return NextResponse.next();
    }
    if (userType && userType !== 'suporte') {
      return NextResponse.redirect(new URL(getRedirectUrl(userType, lojaSlug, request), request.url));
    }
    return NextResponse.next();
  }

  if (pathname.startsWith('/loja')) {
    const slugMatch = pathname.match(/^\/loja\/([^\/]+)/);
    const requestedSlug = slugMatch ? slugMatch[1] : null;

    if (pathname.match(/^\/loja\/[^\/]+\/login$/)) {
      return NextResponse.next();
    }

    if (pathname.match(/^\/loja\/[^\/]+\/agendamento-online\/?$/)) {
      return NextResponse.next();
    }

    if (pathname === '/loja/trocar-senha') {
      if (userType === 'loja') {
        return NextResponse.next();
      }
      return NextResponse.redirect(new URL('/', request.url));
    }

    if (userType && userType !== 'loja') {
      return NextResponse.redirect(new URL(getRedirectUrl(userType, lojaSlug, request), request.url));
    }

    if (userType === 'loja' && lojaSlug && requestedSlug && requestedSlug !== lojaSlug) {
      const destino = homePathFromAppCookie(
        lojaSlug,
        request.cookies.get('loja_usa_crm')?.value === '1',
        request.cookies.get('loja_usa_salao')?.value === '1',
        request.cookies.get('loja_usa_saude')?.value === '1',
        request.cookies.get('loja_usa_financeiro')?.value === '1',
      );
      return NextResponse.redirect(new URL(destino, request.url));
    }

    return NextResponse.next();
  }

  return NextResponse.next();
}

function slugsLojaDominio(info: { slug: string; atalho?: string }): string[] {
  const preferido = (info.atalho || info.slug || '').trim();
  const canonico = (info.slug || '').trim();
  return Array.from(new Set([preferido, canonico].filter(Boolean)));
}

function pathEhDaLoja(pathname: string, slugs: string[]): boolean {
  return slugs.some((s) => pathname === `/loja/${s}` || pathname.startsWith(`/loja/${s}/`));
}

async function handleDominioCustomizado(
  request: NextRequest,
  host: string,
  pathname: string,
): Promise<NextResponse> {
  const info = await fetchDominioCustomizado(host, {
    signal: AbortSignal.timeout(4000),
  });
  if (!info?.slug) {
    return NextResponse.redirect(LWK_SITE);
  }

  // Preferir atalho amigável no rewrite (evita loop CNPJ → /loja/atalho no host próprio)
  const slugs = slugsLojaDominio(info);
  const slug = slugs[0];

  if (info.tipo === 'app') {
    return handleDominioApp(request, slug, pathname, slugs);
  }

  return handleDominioPublico(request, slug, pathname, slugs);
}

function handleDominioApp(
  request: NextRequest,
  slug: string,
  pathname: string,
  slugs: string[],
): NextResponse {
  if (pathname === '/' || pathname === '') {
    const dest = request.nextUrl.clone();
    dest.pathname = '/login';
    return NextResponse.redirect(dest);
  }

  if (pathname === '/login' || pathname === '/login/') {
    const url = request.nextUrl.clone();
    url.pathname = `/loja/${slug}/login`;
    const res = NextResponse.rewrite(url);
    res.headers.set('x-lwk-loja-slug', slug);
    return res;
  }

  // Paths já com /loja/{atalho|slug}/...
  if (pathEhDaLoja(pathname, slugs)) {
    return NextResponse.next();
  }

  // Atalhos curtos → /loja/{slug}/...
  if (
    pathname.startsWith('/dashboard') ||
    pathname.startsWith('/clinica-beleza') ||
    pathname.startsWith('/agenda') ||
    pathname.startsWith('/configuracoes') ||
    pathname.startsWith('/financeiro') ||
    pathname.startsWith('/assinatura') ||
    pathname.startsWith('/suporte') ||
    pathname.startsWith('/relatorios') ||
    pathname === '/trocar-senha'
  ) {
    const url = request.nextUrl.clone();
    url.pathname = pathname === '/trocar-senha' ? '/loja/trocar-senha' : `/loja/${slug}${pathname}`;
    return NextResponse.rewrite(url);
  }

  // Páginas públicas token (raro no host app) — deixa passar
  if (
    pathname.startsWith('/confirmar-agendamento') ||
    pathname.startsWith('/assinar-consentimento') ||
    pathname.startsWith('/assinar-recibo') ||
    pathname.startsWith('/enviar-foto') ||
    pathname.startsWith('/agendamento-online')
  ) {
    if (pathname.startsWith('/agendamento-online')) {
      const url = request.nextUrl.clone();
      url.pathname = `/loja/${slug}/agendamento-online`;
      return NextResponse.rewrite(url);
    }
    return NextResponse.next();
  }

  const dest = request.nextUrl.clone();
  dest.pathname = '/login';
  return NextResponse.redirect(dest);
}

function handleDominioPublico(
  request: NextRequest,
  slug: string,
  pathname: string,
  slugs: string[],
): NextResponse {
  if (pathname === '/' || pathname === '') {
    const dest = request.nextUrl.clone();
    dest.pathname = '/agendamento-online';
    return NextResponse.redirect(dest);
  }

  if (pathname === '/agendamento-online' || pathname === '/agendamento-online/') {
    const url = request.nextUrl.clone();
    url.pathname = `/loja/${slug}/agendamento-online`;
    const res = NextResponse.rewrite(url);
    res.headers.set('x-lwk-loja-slug', slug);
    return res;
  }

  if (pathEhDaLoja(pathname, slugs) && pathname.includes('/agendamento-online')) {
    return NextResponse.next();
  }

  if (
    pathname.startsWith('/confirmar-agendamento') ||
    pathname.startsWith('/assinar-consentimento') ||
    pathname.startsWith('/assinar-recibo') ||
    pathname.startsWith('/enviar-foto') ||
    pathname.startsWith('/assinar/')
  ) {
    return NextResponse.next();
  }

  // Login / ERP no host público → app LWK (login oficial fica no dominio_app quando existir)
  return NextResponse.redirect(new URL(`/loja/${slug}/login`, LWK_SITE));
}

function getRedirectUrl(userType: string, lojaSlug?: string, request?: NextRequest): string {
  switch (userType) {
    case 'superadmin':
      return '/superadmin/dashboard';
    case 'suporte':
      return '/suporte/dashboard';
    case 'loja':
      if (!lojaSlug) return '/';
      if (request?.cookies.get('loja_usa_crm')?.value === '1') {
        return `/loja/${lojaSlug}/crm-vendas`;
      }
      if (request?.cookies.get('loja_usa_salao')?.value === '1') {
        return `/loja/${lojaSlug}/salao-cabeleireiro`;
      }
      if (request?.cookies.get('loja_usa_saude')?.value === '1') {
        return `/loja/${lojaSlug}/lwk-saude`;
      }
      if (request?.cookies.get('loja_usa_financeiro')?.value === '1') {
        return `/loja/${lojaSlug}/financeiro`;
      }
      return `/loja/${lojaSlug}/dashboard`;
    default:
      return '/';
  }
}

export const config = {
  matcher: ['/((?!api|_next/static|_next/image|favicon.ico|.*\\..*).*)'],
};
