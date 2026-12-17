/** Convênio (plano) */
export interface ConvenioItem {
  id: number;
  nome: string;
  codigo?: string;
  is_active?: boolean;
}

export type ConvenioPrecoModo = 'fixo' | 'percentual';

export interface ConvenioPrecoItem {
  id?: number;
  procedure: number;
  procedure_name?: string;
  preco_particular?: string | number;
  modo?: ConvenioPrecoModo;
  preco: string | number;
  preco_efetivo?: string | number;
}

export interface ConvenioDetailItem extends ConvenioItem {
  precos?: ConvenioPrecoItem[];
  created_at?: string;
  updated_at?: string;
}

export interface ProcedimentoConvenioPrecosMatrix {
  convenios: ConvenioItem[];
  precos: { procedure: number; convenio: number; preco: string }[];
}

export interface ProcedureConvenioPrecoItem {
  convenio: number;
  convenio_codigo?: string;
  convenio_nome?: string;
  modo?: ConvenioPrecoModo;
  preco: string | number | null;
  preco_efetivo?: number | null;
}

export interface ProcedimentoCategoriaItem {
  id: number;
  nome: string;
  slug: string;
  cor: string;
  ordem: number;
  is_active: boolean;
  procedimentos_count?: number;
}

/** Local de atendimento para consultas */
export interface LocalAtendimentoItem {
  id: number;
  nome: string;
  valor_consulta: string | number;
  tempo_consulta_minutos?: number | null;
  is_padrao?: boolean;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

/** Nome de agenda (categoria do calendário) */
export interface NomeAgendaItem {
  id: number;
  nome: string;
  is_padrao?: boolean;
  cobra_taxa?: boolean | null;
  valor_taxa?: string | number | null;
  cobra_taxa_com_procedimento?: boolean | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

/** Configuração de retorno gratuito (isenção da taxa de consulta) */
export interface AgendaRetornoConfigItem {
  id: number;
  retorno_procedimento_ativo: boolean;
  retorno_consulta_ativo: boolean;
  dias_retorno_consulta: number;
  taxa_avaliacao?: string | number | null;
  /** True cobra a taxa do local mesmo com procedimento. Ausente = ligado. */
  cobrar_taxa_com_procedimento?: boolean;
  created_at: string;
  updated_at: string;
  loja_id?: number;
}

export interface RetornoProcedimentoRegraItem {
  id: number;
  procedure: number;
  procedure_name: string;
  dias_retorno: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  loja_id?: number;
}

export interface RetornoVerificacaoResult {
  elegivel: boolean;
  tipo?: 'procedimento' | 'consulta' | null;
  procedure_id?: number | null;
  procedure_nome?: string | null;
  dias_retorno?: number | null;
  dias_restantes?: number | null;
  consulta_origem_id?: number | null;
  mensagem?: string | null;
  config?: AgendaRetornoConfigItem;
  regras_procedimento?: RetornoProcedimentoRegraItem[];
}

/** Template de documento clínico */
export interface DocumentTemplateItem {
  id: number;
  professional: number;
  nome: string;
  tipo: string;
  descricao?: string;
  conteudo: string;
  is_active: boolean;
  em_uso?: boolean;
  created_at: string;
  updated_at: string;
}

export interface DocumentTemplateResumo {
  total: number;
  ativos: number;
  inativos: number;
  receituario: number;
  pedido_exame: number;
  atestado: number;
  documento_personalizado: number;
}

/** Documento clínico gerado durante consulta */
export interface DocumentoClinicoItem {
  id: number;
  consulta: number;
  patient: number;
  professional: number;
  professional_name: string | null;
  template: number | null;
  tipo: string;
  titulo: string;
  conteudo: string;
  created_at: string;
}

/** Dados do prontuário agrupado por seção */
export interface ProntuarioData {
  receituario: ProntuarioDocItem[];
  pedido_exame: ProntuarioDocItem[];
  atestado: ProntuarioDocItem[];
  documento_personalizado: ProntuarioDocItem[];
  evolucao: ProntuarioEvolucaoItem[];
  anamnese: ProntuarioAnamneseItem | null;
  anamneses?: ProntuarioAnamneseItem[];
}

export interface ProntuarioDocItem {
  id: number;
  tipo: string;
  titulo: string;
  conteudo: string;
  professional_name: string | null;
  consulta_id: number | null;
  consulta_numero?: string | null;
  created_at: string | null;
  pdf_url?: string;
  nome_arquivo?: string;
  origem?: string | null;
  source: 'documento_clinico' | 'memed' | 'resultado_exame';
}

export interface ProntuarioEvolucaoItem {
  id: number;
  descricao: string;
  procedimento_realizado: string;
  procedimentos?: string[];
  produtos_utilizados: string;
  orientacoes: string;
  satisfacao?: number | null;
  professional_name: string | null;
  consulta_id: number | null;
  consulta_numero?: string | null;
  created_at: string | null;
}

export interface ProntuarioAnamneseItem {
  id: number;
  queixa_principal: string;
  historico_medico: string;
  medicamentos_uso: string;
  alergias: string;
  condicoes_clinicas?: string;
  tipo_pele: string;
  pressao_arterial?: string;
  peso?: string | null;
  altura?: string | null;
  observacoes: string;
  tipo_ficha?: string | null;
  situacao_preenchimento?: string | null;
  professional_name?: string | null;
  consulta_id?: number | null;
  consulta_numero?: string | null;
  created_at: string | null;
  updated_at: string | null;
  cadastro_origem_codigo?: string | null;
  codigo_cadastro?: string | null;
}

export type TermoConsentimentoTipo = "simples" | "interativo";
export type TermoPdfCabecalho = "logo" | "timbrado";
export type TermoSecaoTipo =
  | "sim_nao"
  | "assinatura"
  | "gravidez"
  | "fotos"
  | "consinto"
  | "profissional";

export interface TermoConsentimentoSecao {
  id: string;
  codigo: string;
  titulo: string;
  texto: string;
  tipo: TermoSecaoTipo;
  ordem?: number;
}

export type TermoMomentoBloqueio = "nenhum" | "realizar_procedimento";

export interface TermoConsentimentoVersaoItem {
  id: number;
  versao: number;
  nome?: string;
  tipo?: TermoConsentimentoTipo;
  introducao?: string;
  conteudo?: string;
  secoes?: TermoConsentimentoSecao[];
  obrigatorio?: boolean;
  exige_assinatura_paciente?: boolean;
  exige_assinatura_profissional?: boolean;
  momento_bloqueio?: TermoMomentoBloqueio;
  created_at?: string;
  created_by_id?: number | null;
  created_by_nome?: string | null;
  descricao_alteracao?: string | null;
  is_atual?: boolean;
}

export interface TermoConsentimentoTemplateItem {
  id: number;
  nome: string;
  tipo: TermoConsentimentoTipo;
  tipo_display?: string;
  introducao: string;
  conteudo: string;
  secoes: TermoConsentimentoSecao[];
  is_active: boolean;
  procedimento_id?: number | null;
  procedimento_ids?: number[];
  procedimentos?: { id: number; nome: string }[];
  procedimentos_count?: number;
  obrigatorio?: boolean;
  exige_assinatura_paciente?: boolean;
  exige_assinatura_profissional?: boolean;
  momento_bloqueio?: TermoMomentoBloqueio;
  versao_atual?: { id: number; versao: number; created_at?: string; created_by_id?: number | null } | null;
  pode_excluir?: boolean;
  documentos_count?: number;
  created_at?: string;
  updated_at?: string;
}

export interface TermoConsentimentoResumo {
  total: number;
  obrigatorios: number;
  informativos: number;
  sem_procedimentos: number;
  arquivados?: number;
}

export interface TermoConsentimentoConfigItem {
  pdf_cabecalho: TermoPdfCabecalho;
  logo_assinatura_tamanho?: number;
  logo_assinatura_intensidade?: number;
}
