export interface FinanceiroResumo {
  caixa_diario: number;
  total_mes: number;
  contas_a_receber: number;
  comissao_mes: number;
  despesas_operacionais?: number;
  despesas_pendentes?: number;
  despesas_atendimento?: number;
  despesas: number;
  lucro: number;
  operadores?: string[];
}

export interface FinanceiroPayment {
  id: number;
  origem?: "procedimento_anterior" | "venda_balcao" | "atendimento";
  patient_id?: number | null;
  appointment: number | null;
  amount: string;
  valor_total: string | null;
  valor_total_efetivo: number;
  saldo_devedor: number;
  payment_method: string;
  status: string;
  payment_date: string | null;
  data_vencimento: string | null;
  vencido: boolean;
  dias_atraso: number;
  retorno_gratuito: boolean;
  consulta_id?: number | null;
  comissao_percentual: number;
  comissao_valor: string;
  desconto?: string | number;
  paciente_nome: string;
  paciente_tem_prazo?: boolean;
  profissional_nome: string;
  operador_nome?: string;
  procedimento_nome: string;
  data_atendimento: string;
  created_at: string;
}

export interface FinanceiroProfessional {
  id: number;
  name?: string;
  nome?: string;
}

export type FinanceiroTab = "receitas" | "despesas";
