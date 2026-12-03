import {
  intervaloPeriodoConsultas,
  type ConsultasPeriodo,
} from "../consultas-page/consultas-page-utils";
import type { ItemForm } from "../consultas/tab-panels/orcamento-tab/types";

export type OrcamentosPeriodo = ConsultasPeriodo;
export type OrcamentosVista = "pendentes" | "aceitos" | "recusados" | null;
export type OrcamentosIndicador = OrcamentosVista;

/** Mesmo recorte de período da listagem de Atendimentos. */
export const intervaloPeriodoOrcamentos = intervaloPeriodoConsultas;

export interface OrcamentoLista {
  id: number;
  consulta_id: number | null;
  patient_id: number;
  patient_name: string;
  patient_foto_url?: string | null;
  professional_id: number | null;
  professional_name: string;
  valor_total: string;
  validade_dias: number;
  data_validade: string;
  vencido: boolean;
  status: "RASCUNHO" | "ENVIADO" | "ACEITO" | "RECUSADO" | string;
  observacoes: string;
  created_at: string;
  enviado_email: boolean;
  enviado_whatsapp: boolean;
  decisao_em?: string | null;
  decisao_por?: string;
  decisao_origem?: string;
}

export interface OrcamentosResumo {
  pendentes: number;
  aceitos: number;
  recusados: number;
  total_em_aberto: number;
  total_aceito: number;
}

export type OrcamentoListAction =
  | "visualizar"
  | "pdf"
  | "email"
  | "whatsapp"
  | "aceitar"
  | "recusar"
  | "editar"
  | "excluir"
  | "prontuario";

export const PAGE_SIZE_OPTIONS = [20, 50, 100];

export const VALIDADE_PADRAO_DIAS = 30;
export const VALIDADE_MAX_DIAS = 365;

export function buildOrcamentosResumoParams(opts: {
  professionalId?: number | null;
  dataInicio?: string | null;
  dataFim?: string | null;
  search?: string | null;
}): Record<string, string | number> {
  const params: Record<string, string | number> = {};
  if (opts.search?.trim()) params.search = opts.search.trim();
  if (opts.professionalId) params.professional = opts.professionalId;
  if (opts.dataInicio) params.data_inicio = opts.dataInicio;
  if (opts.dataFim) params.data_fim = opts.dataFim;
  return params;
}

/** Query da lista paginada. Vista null = sem filtro de situação. */
export function buildOrcamentosListQueryParams(opts: {
  professionalId?: number | null;
  vista?: OrcamentosVista;
  dataInicio?: string | null;
  dataFim?: string | null;
  search?: string | null;
}): Record<string, string | number> {
  const params = buildOrcamentosResumoParams(opts);
  params.lista = 1;
  if (opts.vista) params.vista = opts.vista;
  return params;
}

export function emptyMessageOrcamentos(opts: {
  vista: OrcamentosVista;
  search?: string;
  profissionalId?: number | null;
}): string {
  if (opts.search?.trim()) return "Nenhum orçamento encontrado para a pesquisa.";
  if (opts.vista === "pendentes") {
    return "Nenhum orçamento pendente (ainda válidos) no período.";
  }
  if (opts.vista === "aceitos") return "Nenhum orçamento aceito no período.";
  if (opts.vista === "recusados") return "Nenhum orçamento recusado no período.";
  if (opts.profissionalId) return "Nenhum orçamento deste profissional no período.";
  return "Nenhum orçamento no período selecionado.";
}

function isoDataLocal(d: Date): string {
  const mes = String(d.getMonth() + 1).padStart(2, "0");
  const dia = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mes}-${dia}`;
}

/** AAAA-MM-DD → DD/MM/AAAA sem passar por fuso horário. */
export function formatDataValidade(iso?: string | null): string {
  if (!iso) return "—";
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return "—";
  return `${m[3]}/${m[2]}/${m[1]}`;
}

/** Data (AAAA-MM-DD) daqui a N dias a partir de hoje. */
export function dataValidadeDesdeHoje(dias: number, hoje: Date = new Date()): string {
  const d = new Date(hoje.getFullYear(), hoje.getMonth(), hoje.getDate() + dias);
  return isoDataLocal(d);
}

/** Dias corridos de hoje até a data informada, limitado a 1..365 (regra da API). */
export function validadeDiasAteData(dataIso: string, hoje: Date = new Date()): number {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dataIso);
  if (!m) return VALIDADE_PADRAO_DIAS;
  const alvo = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  const base = Date.UTC(hoje.getFullYear(), hoje.getMonth(), hoje.getDate());
  const dias = Math.round((alvo - base) / 86_400_000);
  return Math.min(VALIDADE_MAX_DIAS, Math.max(1, dias));
}

const PREFIXO_CONDICOES = "Condições: ";

/** "Condições: ..." + observações, separados por linha em branco. */
export function montarObservacoesOrcamento(condicoes: string, observacoes: string): string {
  const c = condicoes.trim();
  const o = observacoes.trim();
  if (c && o) return `${PREFIXO_CONDICOES}${c}\n\n${o}`;
  if (c) return `${PREFIXO_CONDICOES}${c}`;
  return o;
}

/** Inverso de `montarObservacoesOrcamento` (usado ao editar). */
export function separarObservacoesOrcamento(texto: string): { condicoes: string; observacoes: string } {
  const t = (texto || "").trim();
  if (!t.startsWith(PREFIXO_CONDICOES)) return { condicoes: "", observacoes: t };
  const resto = t.slice(PREFIXO_CONDICOES.length);
  const idx = resto.indexOf("\n\n");
  if (idx === -1) return { condicoes: resto.trim(), observacoes: "" };
  return {
    condicoes: resto.slice(0, idx).trim(),
    observacoes: resto.slice(idx + 2).trim(),
  };
}

function paraCentavos(valor: string | number): number {
  const n = typeof valor === "number" ? valor : parseFloat(String(valor).replace(",", "."));
  return Number.isFinite(n) ? Math.round(n * 100) : 0;
}

export function subtotalItensCentavos(itens: ItemForm[]): number {
  return itens.reduce((acc, it) => acc + paraCentavos(it.valor) * it.qtd, 0);
}

export type DescontoTipo = "reais" | "percentual";

export function descontoParaCentavos(desconto: string): number {
  return Math.max(0, paraCentavos(desconto || "0"));
}

/** Converte o valor informado (R$ ou %) em centavos de desconto sobre o subtotal. */
export function descontoEmCentavos(
  desconto: string,
  tipo: DescontoTipo,
  subtotalCentavos: number,
): number {
  const subtotal = Math.max(0, subtotalCentavos);
  if (tipo === "percentual") {
    const pct = parseFloat(String(desconto || "0").replace(",", "."));
    if (!Number.isFinite(pct) || pct <= 0) return 0;
    const limitado = Math.min(100, Math.max(0, pct));
    return Math.min(subtotal, Math.round((subtotal * limitado) / 100));
  }
  return Math.min(subtotal, descontoParaCentavos(desconto));
}

/**
 * Aplica o desconto reduzindo proporcionalmente o valor unitário de cada item.
 * Envia valor_original (negociado) + valor_customizado (após rateio) para a API.
 */
export function aplicarDescontoNosItens(
  itens: ItemForm[],
  descontoCentavos: number,
): Array<{
  procedure_id: number;
  valor_original: string;
  valor_customizado: string;
  quantidade: number;
}> {
  const subtotal = subtotalItensCentavos(itens);
  const desconto = Math.min(Math.max(0, descontoCentavos), subtotal);
  const alvoTotal = subtotal - desconto;

  const unidades = itens.map((it) => {
    const cents = paraCentavos(it.valor);
    if (desconto === 0 || subtotal === 0) return cents;
    return Math.max(0, Math.round((cents * alvoTotal) / subtotal));
  });

  if (desconto > 0 && subtotal > 0) {
    const atual = unidades.reduce((acc, u, i) => acc + u * itens[i].qtd, 0);
    const diff = alvoTotal - atual;
    if (diff !== 0) {
      const idx = itens.findIndex((it, i) => it.qtd === 1 && unidades[i] + diff >= 0);
      if (idx >= 0) {
        unidades[idx] += diff;
      } else {
        // Ajuste no item com maior quantidade quando nenhum tem qtd=1.
        let melhor = -1;
        for (let i = 0; i < itens.length; i++) {
          if (unidades[i] * itens[i].qtd + diff < 0) continue;
          if (melhor < 0 || itens[i].qtd >= itens[melhor].qtd) melhor = i;
        }
        if (melhor >= 0) {
          const ajusteUnit = Math.trunc(diff / itens[melhor].qtd);
          unidades[melhor] += ajusteUnit;
          const resto = diff - ajusteUnit * itens[melhor].qtd;
          if (resto !== 0) {
            const idxUnit = itens.findIndex((it, i) => it.qtd === 1 && unidades[i] + resto >= 0);
            if (idxUnit >= 0) unidades[idxUnit] += resto;
          }
        }
      }
    }
  }

  return itens.map((it, i) => ({
    procedure_id: it.procedure_id,
    valor_original: (paraCentavos(it.valor) / 100).toFixed(2),
    valor_customizado: (unidades[i] / 100).toFixed(2),
    quantidade: it.qtd,
  }));
}

/** Preço unitário negociado (antes do desconto global) para tabela/visualização. */
export function valorUnitarioComercial(it: {
  valor_original?: string | number | null;
  valor_customizado: string | number;
}): number {
  const original = paraCentavos(it.valor_original ?? 0);
  if (original > 0) return original / 100;
  return paraCentavos(it.valor_customizado) / 100;
}

export function subtotalLinhaComercial(it: {
  valor_original?: string | number | null;
  valor_customizado: string | number;
  quantidade: number;
}): number {
  return Math.round(valorUnitarioComercial(it) * it.quantidade * 100) / 100;
}

/** Totais de exibição: subtotal negociado, desconto implícito e total gravado. */
export function totaisOrcamentoExibicao(
  itens: Array<{
    valor_original?: string | number | null;
    valor_customizado: string | number;
    quantidade: number;
  }>,
  valorTotal: string | number,
): { subtotal: number; desconto: number; total: number } {
  const total = Math.round(paraCentavos(valorTotal)) / 100;
  const subtotal =
    Math.round(itens.reduce((acc, it) => acc + subtotalLinhaComercial(it) * 100, 0)) / 100;
  if (subtotal > total + 0.009) {
    return {
      subtotal,
      desconto: Math.round((subtotal - total) * 100) / 100,
      total,
    };
  }
  return { subtotal: subtotal || total, desconto: 0, total };
}
