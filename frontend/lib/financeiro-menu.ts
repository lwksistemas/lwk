import type { LucideIcon } from "lucide-react";
import {
  ArrowDownLeft,
  ArrowLeftRight,
  ArrowUpRight,
  BarChart3,
  CreditCard,
  FolderTree,
  Landmark,
  LayoutDashboard,
  PieChart,
  Settings,
  Wallet,
  WalletCards,
} from "lucide-react";

export interface ItemMenuFinanceiro {
  id: string;
  rotulo: string;
  href: string;
  icone: LucideIcon;
  curto?: string;
  filhos?: { id: string; rotulo: string; href: string }[];
}

export function menuFinanceiro(slug: string): ItemMenuFinanceiro[] {
  const base = `/loja/${slug}/financeiro`;
  return [
    { id: "dashboard", rotulo: "Dashboard", href: base, icone: LayoutDashboard, curto: "Dashboard" },
    { id: "pagar", rotulo: "Contas a pagar", href: `${base}/pagar`, icone: ArrowUpRight, curto: "Pagar" },
    { id: "receber", rotulo: "Contas a receber", href: `${base}/receber`, icone: ArrowDownLeft, curto: "Receber" },
    { id: "transferencias", rotulo: "Transferências", href: `${base}/transferencias`, icone: ArrowLeftRight, curto: "Transferir" },
    { id: "contas", rotulo: "Contas bancárias", href: `${base}/contas`, icone: Landmark },
    { id: "cartoes", rotulo: "Cartões de crédito", href: `${base}/cartoes`, icone: CreditCard },
    { id: "faturas", rotulo: "Faturas", href: `${base}/faturas`, icone: WalletCards },
    { id: "fluxo", rotulo: "Fluxo de caixa", href: `${base}/fluxo`, icone: Wallet },
    { id: "orcamento", rotulo: "Orçamento", href: `${base}/orcamento`, icone: PieChart },
    {
      id: "relatorios",
      rotulo: "Relatórios",
      href: `${base}/relatorios`,
      icone: BarChart3,
      curto: "Relatórios",
      filhos: [
        { id: "lancamentos", rotulo: "Extrato financeiro", href: `${base}/lancamentos` },
      ],
    },
    {
      id: "cadastros",
      rotulo: "Cadastros",
      href: `${base}/cadastros`,
      icone: FolderTree,
      filhos: [
        { id: "categorias", rotulo: "Categorias de receitas e despesas", href: `${base}/cadastros/categorias` },
        { id: "centros", rotulo: "Centros de custos", href: `${base}/cadastros/centros` },
        { id: "clientes", rotulo: "Clientes", href: `${base}/cadastros/clientes` },
        { id: "fornecedores", rotulo: "Fornecedores", href: `${base}/cadastros/fornecedores` },
        { id: "formas", rotulo: "Formas de pagamento", href: `${base}/cadastros/formas` },
        { id: "recorrencias", rotulo: "Lançamentos recorrentes", href: `${base}/cadastros/recorrencias` },
      ],
    },
    {
      id: "configuracoes",
      rotulo: "Configurações",
      href: `${base}/configuracoes`,
      icone: Settings,
      filhos: [
        { id: "usuarios", rotulo: "Usuários e permissões", href: `${base}/configuracoes` },
        { id: "adequacao", rotulo: "Adequação de responsável", href: `${base}/adequacao` },
      ],
    },
  ];
}

export const MENU_INFERIOR = ["dashboard", "pagar", "receber", "transferencias", "relatorios"];

export function secaoDoMenu(secao: string): string {
  if (["lancamentos", "extrato", "relatorios"].includes(secao)) return "relatorios";
  if (secao === "contas-a-pagar") return "pagar";
  if (secao === "contas-a-receber") return "receber";
  return secao;
}

export function tituloSecao(id: string): string {
  const nomes: Record<string, string> = {
    lancamentos: "Extrato financeiro",
    extrato: "Extrato financeiro",
    pagar: "Contas a pagar",
    "contas-a-pagar": "Contas a pagar",
    receber: "Contas a receber",
    "contas-a-receber": "Contas a receber",
    transferencias: "Transferências",
    contas: "Contas bancárias",
    cartoes: "Cartões de crédito",
    faturas: "Faturas",
    fluxo: "Fluxo de caixa",
    orcamento: "Orçamento",
    relatorios: "Extrato financeiro",
    cadastros: "Cadastros",
    categorias: "Categorias de receitas e despesas",
    centros: "Centros de custos",
    clientes: "Clientes",
    fornecedores: "Fornecedores",
    formas: "Formas de pagamento",
    recorrencias: "Lançamentos recorrentes",
    configuracoes: "Configurações",
    adequacao: "Adequação de responsável",
  };
  return nomes[id] || "LWK Financeiro";
}

export const ICONE_CONTA = WalletCards;
