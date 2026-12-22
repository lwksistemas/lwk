import { dinheiro } from "@/lib/financeiro-tipos";

export type TipoCartao = "principal" | "adicional" | "virtual";
export type ModoLimite = "individual" | "compartilhado";

export const TIPOS_CARTAO: { id: TipoCartao; rotulo: string }[] = [
  { id: "principal", rotulo: "Principal" },
  { id: "adicional", rotulo: "Adicional" },
  { id: "virtual", rotulo: "Virtual" },
];

export const BANDEIRAS_CARTAO: { id: string; rotulo: string }[] = [
  { id: "visa", rotulo: "Visa" },
  { id: "mastercard", rotulo: "Mastercard" },
  { id: "elo", rotulo: "Elo" },
  { id: "amex", rotulo: "American Express" },
  { id: "hipercard", rotulo: "Hipercard" },
  { id: "outras", rotulo: "Outras" },
];

export const CORES_CARTAO = [
  "#EC7000", "#820AD1", "#0B1F3A", "#16A34A", "#0E7490", "#7C3AED",
  "#CC092F", "#EC0000", "#0070AF", "#003882", "#111111", "#BE123C",
] as const;

export const DIAS_MES = Array.from({ length: 31 }, (_, indice) => String(indice + 1));

export const ROTULO_HISTORICO: Record<string, string> = {
  criado: "Cartão cadastrado",
  alterado: "Cartão alterado",
  limite: "Limite alterado",
  inativado: "Cartão inativado",
  reativado: "Cartão reativado",
  excluido: "Cartão excluído",
};

export type CartaoFinanceiro = {
  id: number;
  nome: string;
  instituicao: string;
  instituicao_codigo: string;
  bandeira: string;
  bandeira_rotulo: string;
  titular: string;
  titular_usuario_id: number | null;
  responsavel_usuario_id?: number | null;
  compartilhado?: boolean;
  responsavel?: string;
  final: string;
  tipo: TipoCartao | string;
  tipo_rotulo: string;
  principal_id: number | null;
  principal_nome?: string;
  principal_final?: string;
  limite_modo: ModoLimite | string;
  limite_modo_rotulo?: string;
  limite_rotulo?: string;
  tem_vinculados?: boolean;
  vinculo_incompativel?: boolean;
  limite?: string;
  limite_cadastrado?: string;
  sublimite?: string;
  sublimite_utilizado?: string;
  sublimite_disponivel?: string;
  limite_compartilhado?: string;
  limite_utilizado?: string;
  limite_utilizado_grupo?: string;
  limite_disponivel?: string;
  limite_disponivel_grupo?: string;
  limite_composicao?: {
    fatura_atual: string;
    parcelas_futuras: string;
    faturas_anteriores: string;
    saldo_inicial: string;
    base: string;
  };
  utilizacao?: string;
  faturamento_proprio?: boolean;
  dia_fechamento: number;
  dia_vencimento: number;
  conta_pagamento_id: number | null;
  conta_pagamento: string;
  cor: string;
  observacoes: string;
  ativo: boolean;
  situacao: string;
  fatura_atual: string;
  fatura_rotulo?: string;
  fatura_situacao: string;
  fatura_competencia: string;
  fatura_id?: number;
  fechamento: string;
  vencimento: string;
  melhor_dia: string;
  movimentos: number;
  pode_excluir: boolean;
  versao: string;
  historico?: { id: number; acao: string; quando: string; usuario: string }[];
};

export type ResumoCartoes = {
  indicadores: {
    limite_total?: string;
    limite_utilizado?: string;
    limite_disponivel?: string;
    faturas_mes: string;
    faturas_aberto: string;
    faturas_vencidas: string;
    mes_faturas?: string;
    base_faturas_mes?: string;
  };
  cartoes: CartaoFinanceiro[];
  contas: { id: number; nome: string; instituicao: string; instituicao_codigo: string }[];
  principais: {
    id: number;
    nome: string;
    final: string;
    instituicao?: string;
    instituicao_codigo?: string;
    bandeira?: string;
    dia_fechamento?: number;
    dia_vencimento?: number;
    limite?: string;
  }[];
  titulares: { id: number; nome: string }[];
  bandeiras: { id: string; rotulo: string }[];
};

export type FormularioCartao = {
  nome: string;
  instituicao: string;
  instituicao_codigo: string;
  bandeira: string;
  titular: string;
  titular_usuario_id: string;
  responsavel_usuario_id: string;
  compartilhado: boolean;
  final: string;
  tipo: TipoCartao;
  principal_id: string;
  limite_modo: ModoLimite;
  limite: string;
  sublimite: string;
  dia_fechamento: string;
  dia_vencimento: string;
  conta_pagamento_id: string;
  cor: string;
  observacoes: string;
  ativo: boolean;
  versao: string;
};

export function formularioCartaoVazio(): FormularioCartao {
  return {
    nome: "",
    instituicao: "",
    instituicao_codigo: "",
    bandeira: "mastercard",
    titular: "",
    titular_usuario_id: "",
    responsavel_usuario_id: "",
    compartilhado: false,
    final: "",
    tipo: "principal",
    principal_id: "",
    limite_modo: "individual",
    limite: "",
    sublimite: "",
    dia_fechamento: "25",
    dia_vencimento: "5",
    conta_pagamento_id: "",
    cor: "#0B1F3A",
    observacoes: "",
    ativo: true,
    versao: "",
  };
}

export function cartaoParaFormulario(cartao: CartaoFinanceiro): FormularioCartao {
  return {
    nome: cartao.nome,
    instituicao: cartao.instituicao,
    instituicao_codigo: cartao.instituicao_codigo,
    bandeira: cartao.bandeira,
    titular: cartao.titular,
    titular_usuario_id: cartao.titular_usuario_id ? String(cartao.titular_usuario_id) : "",
    responsavel_usuario_id: cartao.responsavel_usuario_id ? String(cartao.responsavel_usuario_id) : "",
    compartilhado: Boolean(cartao.compartilhado),
    final: cartao.final,
    tipo: (cartao.tipo as TipoCartao) || "principal",
    principal_id: cartao.principal_id ? String(cartao.principal_id) : "",
    limite_modo: (cartao.limite_modo as ModoLimite) || "individual",
    limite: dinheiro(cartao.limite_cadastrado || cartao.limite || "0"),
    sublimite: cartao.sublimite ? dinheiro(cartao.sublimite) : "",
    dia_fechamento: String(cartao.dia_fechamento),
    dia_vencimento: String(cartao.dia_vencimento),
    conta_pagamento_id: cartao.conta_pagamento_id ? String(cartao.conta_pagamento_id) : "",
    cor: cartao.cor,
    observacoes: cartao.observacoes,
    ativo: cartao.ativo,
    versao: cartao.versao,
  };
}

export function dataBr(iso: string): string {
  const [ano, mes, dia] = (iso || "").slice(0, 10).split("-");
  if (!dia) return "—";
  return `${dia}/${mes}/${ano}`;
}
