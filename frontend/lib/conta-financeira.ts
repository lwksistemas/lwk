export type TipoConta = "corrente" | "poupanca" | "digital" | "carteira" | "investimento" | "outros";
export type IconeConta = "banco" | "carteira" | "poupanca" | "investimento";

export const TIPOS_CONTA: { id: TipoConta; rotulo: string }[] = [
  { id: "corrente", rotulo: "Conta corrente" },
  { id: "poupanca", rotulo: "Conta poupança" },
  { id: "digital", rotulo: "Conta digital" },
  { id: "carteira", rotulo: "Carteira em dinheiro" },
  { id: "investimento", rotulo: "Conta de investimentos" },
  { id: "outros", rotulo: "Outros" },
];

export const CORES_CONTA = ["#0B1F3A", "#16A34A", "#0E7490", "#7C3AED"] as const;

export const ICONES_CONTA: { id: IconeConta; rotulo: string }[] = [
  { id: "banco", rotulo: "Banco" },
  { id: "carteira", rotulo: "Carteira" },
  { id: "poupanca", rotulo: "Poupança" },
  { id: "investimento", rotulo: "Investimento" },
];

export interface AuditoriaContaItem {
  acao: string;
  quando: string;
  usuario: string;
  antes: Record<string, string | boolean>;
  depois: Record<string, string | boolean>;
}

export interface ContaFinanceira {
  id: number;
  nome: string;
  tipo: TipoConta | string;
  tipo_rotulo: string;
  instituicao: string;
  instituicao_codigo: string;
  titular: string;
  agencia: string;
  numero: string;
  saldo_inicial: string;
  data_saldo: string;
  cor: string;
  icone: IconeConta | string;
  considerar_disponivel: boolean;
  observacoes: string;
  ativa: boolean;
  responsavel_usuario_id?: number | null;
  compartilhada?: boolean;
  responsavel?: string;
  saldo_atual: string;
  movimentos: number;
  pode_excluir: boolean;
  motivo_bloqueio?: string;
  exige_substituta?: boolean;
  lancamentos_planejados?: number;
  series?: number;
  contas_substitutas?: { id: number; nome: string }[];
  no_disponivel: boolean;
  auditoria?: AuditoriaContaItem[];
}

export interface ResumoContas {
  saldo_disponivel: string;
  contas_ativas: number;
  saldo_investimentos: string;
  patrimonio: string;
  contas: ContaFinanceira[];
}

export interface FormularioConta {
  nome: string;
  tipo: TipoConta;
  instituicao_codigo: string;
  instituicao: string;
  titular: string;
  agencia: string;
  numero: string;
  saldo_inicial: string;
  data_saldo: string;
  cor: string;
  icone: IconeConta;
  considerar_disponivel: boolean;
  observacoes: string;
  ativa: boolean;
  responsavel_usuario_id: string;
  compartilhada: boolean;
}

export interface ExtratoConta {
  saldo_inicial: string;
  data_saldo: string;
  saldo_atual: string;
  inicio?: string;
  fim?: string;
  saldo_periodo_inicial?: string;
  saldo_periodo_final?: string;
  total_entradas?: string;
  total_saidas?: string;
  mensagem: string;
  itens: {
    id: number;
    numero?: number;
    chave: string;
    baixa_id?: number | null;
    parcial?: boolean;
    data: string;
    descricao: string;
    tipo: string;
    natureza: "pagamento" | "recebimento" | "transferencia" | "estorno" | string;
    status: string;
    sentido: "entrada" | "saida";
    valor: string;
    saldo: string;
    entra_no_saldo: boolean;
  }[];
}

export function hojeLocal(): string {
  const agora = new Date();
  const mes = String(agora.getMonth() + 1).padStart(2, "0");
  const dia = String(agora.getDate()).padStart(2, "0");
  return `${agora.getFullYear()}-${mes}-${dia}`;
}

export function formularioVazio(hoje = hojeLocal()): FormularioConta {
  return {
    nome: "",
    tipo: "corrente",
    instituicao_codigo: "",
    instituicao: "",
    titular: "",
    agencia: "",
    numero: "",
    saldo_inicial: "0,00",
    data_saldo: hoje,
    cor: "#0B1F3A",
    icone: "banco",
    considerar_disponivel: true,
    observacoes: "",
    ativa: true,
    responsavel_usuario_id: "",
    compartilhada: false,
  };
}

export function valorParaCampo(valor: string): string {
  const numero = Number(valor);
  if (!Number.isFinite(numero)) return "0,00";
  return numero.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export function contaParaFormulario(conta: ContaFinanceira): FormularioConta {
  const tipo = (TIPOS_CONTA.some((item) => item.id === conta.tipo) ? conta.tipo : "outros") as TipoConta;
  const icone = (ICONES_CONTA.some((item) => item.id === conta.icone) ? conta.icone : "banco") as IconeConta;
  return {
    nome: conta.nome,
    tipo,
    instituicao_codigo: conta.instituicao_codigo || (conta.instituicao ? "outros" : ""),
    instituicao: conta.instituicao,
    titular: conta.titular,
    agencia: conta.agencia,
    numero: conta.numero,
    saldo_inicial: valorParaCampo(conta.saldo_inicial),
    data_saldo: conta.data_saldo || hojeLocal(),
    cor: CORES_CONTA.includes(conta.cor as (typeof CORES_CONTA)[number]) ? conta.cor : "#0B1F3A",
    icone,
    considerar_disponivel: tipo === "investimento" ? false : conta.considerar_disponivel,
    observacoes: conta.observacoes,
    ativa: conta.ativa,
    responsavel_usuario_id: conta.responsavel_usuario_id ? String(conta.responsavel_usuario_id) : "",
    compartilhada: Boolean(conta.compartilhada),
  };
}

export interface FiltroContas {
  instituicao: string;
  tipo: string;
  titular: string;
  responsavel: string;
  situacao: "todas" | "ativas" | "inativas";
}

export function filtroContasVazio(): FiltroContas {
  return { instituicao: "", tipo: "", titular: "", responsavel: "", situacao: "todas" };
}

export function aoMudarTipo(formulario: FormularioConta, tipo: TipoConta): FormularioConta {
  const icone: IconeConta = tipo === "investimento" ? "investimento" : tipo === "carteira" ? "carteira" : tipo === "poupanca" ? "poupanca" : "banco";
  const carteira = tipo === "carteira";
  return {
    ...formulario,
    tipo,
    icone,
    considerar_disponivel: tipo === "investimento" ? false : formulario.tipo === "investimento" ? true : formulario.considerar_disponivel,
    instituicao_codigo: carteira ? "" : formulario.instituicao_codigo,
    instituicao: carteira ? "" : formulario.instituicao,
    agencia: carteira ? "" : formulario.agencia,
    numero: carteira ? "" : formulario.numero,
  };
}

export function resumoVazio(): ResumoContas {
  return {
    saldo_disponivel: "0.00",
    contas_ativas: 0,
    saldo_investimentos: "0.00",
    patrimonio: "0.00",
    contas: [],
  };
}

function semAcento(valor: string): string {
  return valor.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
}

export function filtrarContas(contas: ContaFinanceira[], termo: string, filtro: FiltroContas = filtroContasVazio()): ContaFinanceira[] {
  const consulta = semAcento(termo);
  return contas.filter((conta) => {
    if (filtro.instituicao && (conta.instituicao_codigo || conta.instituicao) !== filtro.instituicao) return false;
    if (filtro.tipo && conta.tipo !== filtro.tipo) return false;
    if (filtro.titular && conta.titular !== filtro.titular) return false;
    if (filtro.responsavel === "compartilhada" && !conta.compartilhada) return false;
    if (filtro.responsavel && filtro.responsavel !== "compartilhada" && (conta.compartilhada || String(conta.responsavel_usuario_id || "") !== filtro.responsavel)) return false;
    if (filtro.situacao === "ativas" && !conta.ativa) return false;
    if (filtro.situacao === "inativas" && conta.ativa) return false;
    if (!consulta) return true;
    const texto = semAcento([conta.nome, conta.instituicao, conta.titular, conta.tipo_rotulo, conta.agencia, conta.numero].join(" "));
    return texto.includes(consulta);
  });
}

export function rotuloAuditoria(acao: string): string {
  const nomes: Record<string, string> = {
    criada: "Conta cadastrada",
    saldo_inicial: "Saldo inicial ajustado",
    editada: "Cadastro alterado",
    inativada: "Conta inativada",
    reativada: "Conta reativada",
    excluida: "Conta excluída",
  };
  return nomes[acao] || "Alteração registrada";
}
