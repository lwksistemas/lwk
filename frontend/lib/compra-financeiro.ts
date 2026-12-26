export type TipoCompra = "avista" | "parcelada" | "recorrente";

export type CartaoCompraOpcao = {
  id: number;
  nome: string;
  final: string;
  instituicao: string;
  instituicao_codigo: string;
  limite?: string;
  sublimite?: string;
  limite_utilizado?: string;
  limite_disponivel?: string;
  ativo?: boolean;
  responsavel_usuario_id?: number | null;
  compartilhado?: boolean;
};

export type CategoriaCompra = {
  id: number;
  nome: string;
  tipo: string;
  cor: string;
  icone: string;
  subcategorias: { id: number; nome: string; icone: string }[];
};

export type ParcelaPrevia = {
  numero: number;
  total: number;
  rotulo: string;
  competencia: string;
  fatura: string;
  vencimento: string;
  valor: string;
};

export type LimitesCompra = {
  limite_total: string;
  limite_utilizado: string;
  limite_disponivel: string;
  limite_apos: string;
  sublimite?: boolean;
};

export type CompraCartao = {
  id: number;
  cartao_id: number;
  principal_id?: number | null;
  cartao: string;
  cartao_final: string;
  instituicao: string;
  instituicao_codigo: string;
  descricao: string;
  estabelecimento: string;
  data_compra: string;
  competencia: string;
  valor_total: string;
  categoria_id: number | null;
  subcategoria_id: number | null;
  categoria: string;
  subcategoria: string;
  tipo: TipoCompra | string;
  tipo_rotulo: string;
  parcelas_qtd: number;
  observacoes: string;
  origem: string;
  origem_rotulo: string;
  identificacao_externa: string;
  conciliacao: string;
  realizada: boolean;
  primeira_fatura: string;
  parcelas: ParcelaPrevia[];
  limites?: LimitesCompra;
  comprovantes?: { id: number; nome: string; tipo: string; tamanho: number }[];
  historico?: { id: number; acao: string; quando: string; usuario_id: number | null }[];
};

export type FormularioCompra = {
  cartao_id: string;
  descricao: string;
  estabelecimento: string;
  data_compra: string;
  competencia: string;
  valor: string;
  categoria_id: string;
  subcategoria_id: string;
  tipo: TipoCompra;
  parcelas: string;
  primeira_fatura: string;
  observacoes: string;
  comprovantes: { nome: string; tipo: string; conteudo: string; tamanho: number; hash_arquivo?: string }[];
  chave: string;
  identificador: string;
  responsavel_usuario_id: string;
  compartilhado: boolean;
  confirmar_duplicidade?: boolean;
};

export const TIPOS_COMPRA: { id: TipoCompra; rotulo: string }[] = [
  { id: "avista", rotulo: "À vista" },
  { id: "parcelada", rotulo: "Parcelada" },
  { id: "recorrente", rotulo: "Recorrente" },
];

export function formularioCompraVazio(cartaoId = ""): FormularioCompra {
  const hoje = new Date();
  const iso = `${hoje.getFullYear()}-${String(hoje.getMonth() + 1).padStart(2, "0")}-${String(hoje.getDate()).padStart(2, "0")}`;
  return {
    cartao_id: cartaoId,
    descricao: "",
    estabelecimento: "",
    data_compra: iso,
    competencia: iso.slice(0, 7),
    valor: "",
    categoria_id: "",
    subcategoria_id: "",
    tipo: "avista",
    parcelas: "2",
    primeira_fatura: "",
    observacoes: "",
    comprovantes: [],
    chave: typeof crypto !== "undefined" && crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}`,
    identificador: "",
    responsavel_usuario_id: "",
    compartilhado: false,
    confirmar_duplicidade: false,
  };
}

export function competenciaBr(iso: string): string {
  const [ano, mes] = (iso || "").slice(0, 7).split("-");
  return mes && ano ? `${mes}/${ano}` : "—";
}
