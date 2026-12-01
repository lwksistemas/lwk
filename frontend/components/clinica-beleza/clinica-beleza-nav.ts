import type { LucideIcon } from 'lucide-react';
import {
  LayoutDashboard,
  CalendarDays,
  Users,
  BookOpen,
  ShoppingCart,
  DollarSign,
  ListChecks,
  ClipboardList,
  Package,
  Megaphone,
  Newspaper,
  BarChart3,
  Settings,
  Headphones,
  FileText,
  Receipt,
  ScrollText,
  Wallet,
} from 'lucide-react';
import { isProntuarioPacientePath } from '@/components/clinica-beleza/prontuario/prontuario-paths';

/** Cor principal do app (mockup Beleza & Vitalidade) */
export const CLINICA_BELEZA_PRIMARY = '#8B3D52';
export const CLINICA_BELEZA_PRIMARY_LIGHT = '#F5E6EA';

export interface ClinicaBelezaNavChild {
  label: string;
  /** Segmento após `/loja/[slug]/` (pode incluir query) */
  path: string;
}

export interface ClinicaBelezaNavItem {
  label: string;
  icon: LucideIcon;
  /** Link direto — omitir se tiver `children` */
  path?: string;
  children?: ClinicaBelezaNavChild[];
}

export const CLINICA_BELEZA_NAV_ITEMS: ClinicaBelezaNavItem[] = [
  { label: 'Dashboard', icon: LayoutDashboard, path: 'dashboard' },
  { label: 'Agenda', icon: CalendarDays, path: 'agenda' },
  { label: 'Clientes', icon: Users, path: 'clinica-beleza/pacientes' },
  { label: 'Atendimentos', icon: BookOpen, path: 'clinica-beleza/consultas' },
  { label: 'PDV / Caixa', icon: ShoppingCart, path: 'clinica-beleza/pdv' },
  { label: 'Criar orçamento', icon: DollarSign, path: 'clinica-beleza/orcamentos' },
  { label: 'Procedimentos', icon: ListChecks, path: 'clinica-beleza/procedimentos' },
  { label: 'TCLE Interativo', icon: ScrollText, path: 'clinica-beleza/termos-consentimento' },
  { label: 'Protocolos', icon: ClipboardList, path: 'clinica-beleza/protocolos' },
  { label: 'Templates', icon: FileText, path: 'clinica-beleza/templates' },
  { label: 'Estoque', icon: Package, path: 'clinica-beleza/estoque' },
  { label: 'Financeiro', icon: Wallet, path: 'clinica-beleza/financeiro' },
  { label: 'NFS-e', icon: Receipt, path: 'clinica-beleza/nfse' },
  { label: 'Marketing', icon: Megaphone, path: 'clinica-beleza/campanhas' },
  { label: 'Novidades', icon: Newspaper, path: 'clinica-beleza/novidades' },
  { label: 'Relatórios', icon: BarChart3, path: 'relatorios' },
  { label: 'Configurações', icon: Settings, path: 'clinica-beleza/configuracoes' },
  { label: 'Suporte', icon: Headphones, path: 'suporte' },
];

export const CONSULTAS_NAV_PATH = 'clinica-beleza/consultas';

export function usuarioPodeVerConsulta(me: {
  is_administrador?: boolean;
  perfil?: string | null;
  pode_ver_consulta?: boolean;
}): boolean {
  if (typeof me.pode_ver_consulta === 'boolean') return me.pode_ver_consulta;
  if (me.is_administrador) return true;
  return me.perfil === 'profissional';
}

/** Lista de consultas (financeiro): profissional, administrador e recepção. */
export function usuarioPodeAbrirConsultas(me: {
  is_administrador?: boolean;
  perfil?: string | null;
  pode_ver_consulta?: boolean;
  pode_abrir_consultas?: boolean;
}): boolean {
  if (typeof me.pode_abrir_consultas === 'boolean') return me.pode_abrir_consultas;
  if (usuarioPodeVerConsulta(me)) return true;
  return me.perfil === 'recepcionista' || me.perfil === 'recepcao';
}

export function navItemsClinicaBeleza(podeVerConsulta: boolean): ClinicaBelezaNavItem[] {
  if (podeVerConsulta) return CLINICA_BELEZA_NAV_ITEMS;
  return CLINICA_BELEZA_NAV_ITEMS.filter((item) => item.path !== CONSULTAS_NAV_PATH);
}

export function getClinicaBelezaNavHref(slug: string, path: string): string {
  const [pathname, search] = path.split('?');
  const base = `/loja/${slug}/${pathname}`;
  return search ? `${base}?${search}` : base;
}

function normalizePath(p: string): string {
  return p.replace(/\/$/, '').split('?')[0];
}

/** Rotas de módulo que redirecionam para a primeira tela útil */
const MODULE_REDIRECT_PREFIXES = [
  'clinica-beleza/soroterapia',
  'clinica-beleza/estetica',
] as const;

export function isClinicaBelezaNavActive(pathname: string, slug: string, path: string): boolean {
  const pathOnly = normalizePath(getClinicaBelezaNavHref(slug, path));
  const current = normalizePath(pathname);
  if (path === 'dashboard') return current === pathOnly;
  // Ficha do prontuário fica sob /pacientes/:id/prontuario → só Clientes.
  // Hub legado /prontuario e a lista de consultas → Atendimentos.
  if (path === 'clinica-beleza/consultas') {
    return (
      current === pathOnly ||
      current === `/loja/${slug}/clinica-beleza/prontuario`
    );
  }
  if (path === 'clinica-beleza/pacientes') {
    return (
      current === pathOnly ||
      current.startsWith(`${pathOnly}/`) ||
      isProntuarioPacientePath(current, slug)
    );
  }
  if (MODULE_REDIRECT_PREFIXES.some((prefix) => path.startsWith(prefix))) {
    return current === pathOnly || current.startsWith(`${pathOnly}/`);
  }
  return current === pathOnly || current.startsWith(`${pathOnly}/`);
}

export function isClinicaBelezaNavGroupActive(pathname: string, slug: string, item: ClinicaBelezaNavItem): boolean {
  if (item.path && isClinicaBelezaNavActive(pathname, slug, item.path)) return true;
  return item.children?.some((c) => isClinicaBelezaNavActive(pathname, slug, c.path)) ?? false;
}
