import type {
  ConvenioDetailItem,
  ConvenioItem,
  ConvenioPrecoItem,
  DocumentTemplateItem,
  DocumentoClinicoItem,
  ProcedureConvenioPrecoItem,
  ProcedimentoCategoriaItem,
  ProcedimentoConvenioPrecosMatrix,
  TermoConsentimentoConfigItem,
  TermoConsentimentoResumo,
  TermoConsentimentoTemplateItem,
  TermoConsentimentoVersaoItem,
} from "./types-entities";
import type { Anamnese } from "@/components/clinica-beleza/consultas/consultas-types";
import type { ClinicaPatient, HorarioTrabalhoRow } from "@/lib/clinica-beleza-entities";
import type { ProfissionalApiRow } from "@/components/clinica-beleza/profissional-form/profissional-form-utils";
import { cbDelete, cbGet, cbGetList, cbPost, cbPut } from "./client-http";

export const anamneseApi = {
  get: (patientId: number) => cbGet<Anamnese>(`/patients/${patientId}/anamnese/`),
  save: (patientId: number, data: Partial<Anamnese>) =>
    cbPut<Anamnese>(`/patients/${patientId}/anamnese/`, data),
};

export interface PrazoPagamentoPolitica {
  id?: number;
  prazo_pagamento_modo: "" | "DIAS_APOS" | "DIA_FIXO" | "SEMANAL";
  prazo_pagamento_dias: number | null;
  prazo_pagamento_dia_mes: number | null;
  prazo_opcao_id?: number | null;
  prazo_opcao_nome?: string;
  tem_prazo_pagamento?: boolean;
}

export interface PrazoPagamentoOpcao {
  id: number;
  nome: string;
  modo: "DIAS_APOS" | "DIA_FIXO" | "SEMANAL";
  dias: number | null;
  dia_mes: number | null;
  regra: string;
}

export interface ProcedimentoAnteriorRecebimento {
  id: number;
  valor: string | number;
  data: string;
  payment_method: string;
  payment_method_label: string;
}

export interface ProcedimentoAnteriorItem {
  id: number;
  data_procedimento: string;
  nome: string;
  valor: string | number;
  valor_pago: string | number;
  data_pagamento: string | null;
  data_vencimento: string | null;
  saldo: string | number;
  quitado: boolean;
  recebimentos: ProcedimentoAnteriorRecebimento[];
}

export type PacientePrevencao = {
  cpf: {
    paciente_id: number;
    codigo: string;
    nome: string;
    situacao: string;
    principal_id: number;
    principal_codigo: string;
    principal_nome: string;
  } | null;
  semelhantes: Array<{
    paciente_id: number;
    codigo: string;
    nome: string;
    situacao: string;
    motivos: string[];
  }>;
};

export type PacientesResumo = {
  total: number;
  novos_mes: number;
  aniversariantes_mes: number;
  incompletos: number;
};

export const patientsApi = {
  list: (params?: {
    active?: boolean;
    page?: number;
    page_size?: number;
    all?: boolean | number | string;
    situacao?: string;
    search?: string;
    convenio?: string | number;
    aniversariantes?: number | string | boolean;
    incompletos?: number | string | boolean;
    novos_mes?: number | string | boolean;
  }) => cbGetList<ClinicaPatient>("/patients/", params),
  resumo: () => cbGet<PacientesResumo>("/patients/resumo/"),
  prevencao: (params: {
    nome?: string;
    telefone?: string;
    email?: string;
    nascimento?: string;
    cpf?: string;
    exclude?: number;
  }) => cbGet<PacientePrevencao>("/patients/prevencao/", params),
  cadastroConfig: {
    get: () => cbGet<{ exigir_cpf_novos_clientes: boolean }>("/cadastro-config/"),
    save: (exigir_cpf_novos_clientes: boolean) =>
      cbPut<{ exigir_cpf_novos_clientes: boolean }>("/cadastro-config/", { exigir_cpf_novos_clientes }),
  },
  get: (id: number) => cbGet<ClinicaPatient>(`/patients/${id}/`),
  delete: (id: number) => cbDelete(`/patients/${id}/`),
  reativar: (id: number) => cbPost<ClinicaPatient & { message?: string }>(`/patients/${id}/reativar/`, {}),
  prazoPagamento: {
    get: (id: number) => cbGet<PrazoPagamentoPolitica>(`/patients/${id}/prazo-pagamento/`),
    save: (id: number, data: Partial<PrazoPagamentoPolitica> & { prazo_opcao_id?: number | null }) =>
      cbPut<PrazoPagamentoPolitica>(`/patients/${id}/prazo-pagamento/`, data),
    opcoes: () => cbGet<PrazoPagamentoOpcao[]>("/prazos-pagamento/"),
    criarOpcao: (data: { nome: string; modo: "DIAS_APOS" | "DIA_FIXO" | "SEMANAL"; dias?: number | null; dia_mes?: number | null }) =>
      cbPost<PrazoPagamentoOpcao>("/prazos-pagamento/", data),
    excluirOpcao: (id: number) => cbDelete(`/prazos-pagamento/${id}/`),
  },
  procedimentosAnteriores: {
    list: (patientId: number) =>
      cbGet<ProcedimentoAnteriorItem[]>(`/patients/${patientId}/procedimentos-anteriores/`),
    criar: (
      patientId: number,
      data: {
        data_procedimento: string;
        nome: string;
        valor: string;
        valor_pago: string;
        data_pagamento?: string;
      },
    ) => cbPost<ProcedimentoAnteriorItem>(`/patients/${patientId}/procedimentos-anteriores/`, data),
    excluir: (patientId: number, id: number) =>
      cbDelete(`/patients/${patientId}/procedimentos-anteriores/${id}/`),
    receber: (
      patientId: number,
      id: number,
      data: { valor: string; data: string; payment_method: string },
    ) => cbPost<ProcedimentoAnteriorItem>(`/patients/${patientId}/procedimentos-anteriores/${id}/receber/`, data),
  },
  financeiroResumo: (id: number) =>
    cbGet<PacienteFinanceiroResumo>(`/patients/${id}/financeiro-resumo/`),
  unificacao: {
    prever: (origemId: number, principalId: number) =>
      cbPost<UnificacaoPrevia>("/patients/unificacao/prever/", { origem_id: origemId, principal_id: principalId }),
    confirmar: (dados: {
      origem_id: number;
      principal_id: number;
      motivo: string;
      confirmado: boolean;
      escolhas: Record<string, "origem" | "principal">;
      revisao: { origem: string; principal: string };
    }) => cbPost<{ id: number; principal_id: number; mensagem: string }>("/patients/unificacao/confirmar/", dados),
    historico: () => cbGet<UnificacaoHistoricoItem[]>("/patients/unificacao/historico/"),
    reverter: (id: number, motivo: string) =>
      cbPost<{ id: number; mensagem: string }>(`/patients/unificacao/${id}/reverter/`, { motivo }),
    permissoes: () => cbGet<PermissaoUnificacaoItem[]>("/patients/unificacao/permissoes/"),
    salvarPermissao: (dados: { user_id: number; pode_unificar: boolean; pode_reverter: boolean }) =>
      cbPut<PermissaoUnificacaoItem>("/patients/unificacao/permissoes/", dados),
  },
};

export type UnificacaoCampo = {
  campo: string;
  rotulo: string;
  origem: string;
  principal: string;
  diferente: boolean;
  sugestao: "origem" | "principal";
  preserva_ambos?: boolean;
};

export type UnificacaoQuantidade = { chave: string; rotulo: string; quantidade: number };

export type UnificacaoRegistro = {
  chave: string;
  rotulo: string;
  origem: number;
  principal: number;
  apos: number;
};

export type UnificacaoPrevia = {
  origem: { id: number; codigo: string; nome: string; criado_em: string; campos: Record<string, string> };
  principal: { id: number; codigo: string; nome: string; criado_em: string; campos: Record<string, string> };
  campos: UnificacaoCampo[];
  bloqueio_cpf: boolean;
  avisos?: string[];
  revisao: { origem: string; principal: string };
  execucao_habilitada: boolean;
  mensagem_execucao?: string;
  quantidades_origem: { itens: UnificacaoQuantidade[] };
  quantidades_principal: { itens: UnificacaoQuantidade[] };
  registros?: UnificacaoRegistro[];
  financeiro_origem: { valor_pagamentos: string; saldo_procedimentos_anteriores: string };
  financeiro_principal: { valor_pagamentos: string; saldo_procedimentos_anteriores: string };
  financeiro_resultado: { valor_pagamentos: string; saldo_procedimentos_anteriores: string };
  mensagem: string;
};

export type UnificacaoHistoricoItem = {
  id: number;
  origem_codigo: string;
  principal_codigo: string;
  motivo: string;
  usuario_nome: string;
  situacao: string;
  criado_em: string;
  quantidades: unknown;
  financeiro_antes: unknown;
  financeiro_depois: unknown;
};

export type PermissaoUnificacaoItem = {
  user_id: number;
  nome: string;
  username: string;
  perfil: string;
  pode_unificar: boolean;
  pode_reverter: boolean;
  unificar_fixo: boolean;
  pode_receber_reversao: boolean;
};

export type PacienteFinanceiroContrato = {
  id: number;
  nome: string;
  personalizado: boolean;
  forma_cobranca: string;
  sessoes: number;
  sessoes_agenda: number;
  valor_total: string;
  valor_recebido: string;
  saldo: string;
  data_inicio: string | null;
};

export type PacienteFinanceiroResumo = {
  total_recebido: number;
  em_aberto: number;
  vencido: number;
  procedimentos_anteriores_aberto: number;
  inadimplente: boolean;
  inadimplencia_mensagem: string | null;
  contratos: PacienteFinanceiroContrato[];
};

type ProfessionalRow = ProfissionalApiRow & { id: number; tempo_consulta_minutos?: number | null };

export const professionalsApi = {
  list: (params?: {
    active?: boolean;
    with_schedule?: boolean;
    page?: number;
    page_size?: number;
    all?: boolean | number | string;
  }) => cbGetList<ProfessionalRow>("/professionals/", params),
  get: (id: number) => cbGet<ProfessionalRow>(`/professionals/${id}/`),
  create: (data: Record<string, unknown>) => cbPost<ProfessionalRow>("/professionals/", data),
  update: (id: number, data: Record<string, unknown>) => cbPut<ProfessionalRow>(`/professionals/${id}/`, data),
  delete: (id: number) => cbDelete(`/professionals/${id}/`),
  comissoes: {
    list: (id: number) => cbGet(`/professionals/${id}/comissoes/`),
    save: (id: number, payload: Record<string, unknown>[]) => cbPost(`/professionals/${id}/comissoes/`, payload),
  },
  horarios: {
    get: (id: number) => cbGet<HorarioTrabalhoRow[]>(`/professionals/${id}/horarios-trabalho/`),
    save: (id: number, data: HorarioTrabalhoRow[] | Record<string, unknown>[]) =>
      cbPut<HorarioTrabalhoRow[]>(`/professionals/${id}/horarios-trabalho/`, data),
  },
  adminStatus: () =>
    cbGet<{ is_enabled: boolean; professional_id: number | null }>("/professionals/admin-status/"),
  toggleAdmin: (enable: boolean) => cbPost("/professionals/toggle-admin/", { enable }),
};

export const templatesApi = {
  list: async (params?: {
    tipo?: string;
    q?: string;
    situacao?: string;
    resumo?: number | string;
    page?: number;
    page_size?: number;
    professional?: number;
  }) => {
    const data = await cbGet<
      | DocumentTemplateItem[]
      | {
          results: DocumentTemplateItem[];
          count: number;
          page?: number;
          page_size?: number;
          total_pages?: number;
          resumo?: { total: number; ativos: number; inativos: number };
        }
    >("/templates/", params);
    if (Array.isArray(data)) return { results: data, count: data.length };
    return {
      results: data?.results ?? [],
      count: data?.count ?? 0,
      page: data?.page,
      page_size: data?.page_size,
      total_pages: data?.total_pages,
      resumo: data?.resumo,
    };
  },
  get: (id: number) => cbGet<DocumentTemplateItem>(`/templates/${id}/`),
  create: (data: {
    nome: string;
    tipo: string;
    conteudo: string;
    descricao?: string;
    is_active?: boolean;
  }) => cbPost<DocumentTemplateItem>("/templates/", data),
  update: (
    id: number,
    data: Partial<{
      nome: string;
      tipo: string;
      conteudo: string;
      descricao: string;
      is_active: boolean;
    }>,
  ) => cbPut<DocumentTemplateItem>(`/templates/${id}/`, data),
  delete: (id: number, opts?: { permanente?: boolean }) =>
    cbDelete(opts?.permanente ? `/templates/${id}/?permanente=1` : `/templates/${id}/`),
  duplicar: (id: number) => cbPost<DocumentTemplateItem>(`/templates/${id}/duplicar/`, {}),
  preview: (data: { conteudo?: string; template_id?: number; consulta_id?: number; patient_id?: number }) =>
    cbPost<{ conteudo: string; ficticio: boolean; residuais: string[] }>("/templates/preview/", data),
};

export const documentosApi = {
  list: (consultaId: number) => cbGet<DocumentoClinicoItem[]>(`/consultas/${consultaId}/documentos/`),
  listPorPaciente: (patientId: number) =>
    cbGet<{ por_consulta: Record<string, DocumentoClinicoItem[]>; truncated?: boolean }>(
      `/patients/${patientId}/documentos/`,
    ),
  create: (
    consultaId: number,
    data: { tipo: string; conteudo?: string; template_id?: number; titulo?: string },
  ) => cbPost<DocumentoClinicoItem>(`/consultas/${consultaId}/documentos/`, data),
  createPaciente: (
    patientId: number,
    data: { tipo: string; conteudo?: string; template_id?: number; titulo?: string },
  ) => cbPost<DocumentoClinicoItem>(`/patients/${patientId}/documentos/`, data),
  delete: (consultaId: number, docId: number) =>
    cbDelete(`/consultas/${consultaId}/documentos/${docId}/`),
};

export const campanhasApi = {
  enviar: (id: number, body?: { patient_ids?: number[] }) =>
    cbPost(`/campanhas/${id}/enviar/`, body ?? {}),
};

export const proceduresApi = {
  list: (params?: {
    categoria?: string;
    active?: boolean;
    page?: number;
    page_size?: number;
    all?: boolean | number | string;
  }) => cbGetList("/procedures/", params),
  convenioPrecosMatrix: () => cbGet<ProcedimentoConvenioPrecosMatrix>("/procedures/convenio-precos-matrix/"),
  precosConvenio: (id: number) => cbGet<ProcedureConvenioPrecoItem[]>(`/procedures/${id}/precos-convenio/`),
  savePrecosConvenio: (id: number, precos: { convenio: number; preco: number | string | null }[]) =>
    cbPut<ConvenioPrecoItem[]>(`/procedures/${id}/precos-convenio/`, { precos }),
  categorias: {
    list: (loja?: { id?: number; slug?: string } | null) =>
      cbGet<ProcedimentoCategoriaItem[]>("/procedures/categorias/", undefined, loja),
    create: (data: { nome: string; cor?: string; ordem?: number }, loja?: { id?: number; slug?: string } | null) =>
      cbPost<ProcedimentoCategoriaItem>("/procedures/categorias/", data, loja),
    update: (id: number, data: { nome?: string; cor?: string; ordem?: number; is_active?: boolean }) =>
      cbPut<ProcedimentoCategoriaItem>(`/procedures/categorias/${id}/`, data),
    delete: (id: number) => cbDelete(`/procedures/categorias/${id}/`),
  },
};

export const termosConsentimentoApi = {
  list: (params?: {
    tipo?: string;
    active?: boolean | string;
    q?: string;
    obrigatorio?: boolean | string;
    vinculo?: string;
    page?: number;
    page_size?: number;
    all?: boolean | number | string;
  }) => cbGetList<TermoConsentimentoTemplateItem>("/termos-consentimento/", params),
  resumo: () => cbGet<TermoConsentimentoResumo>("/termos-consentimento/resumo/"),
  get: (id: number) => cbGet<TermoConsentimentoTemplateItem>(`/termos-consentimento/${id}/`),
  create: (data: Partial<TermoConsentimentoTemplateItem>) =>
    cbPost<TermoConsentimentoTemplateItem>("/termos-consentimento/", data),
  update: (id: number, data: Partial<TermoConsentimentoTemplateItem>) =>
    cbPut<TermoConsentimentoTemplateItem>(`/termos-consentimento/${id}/`, data),
  delete: (id: number) => cbDelete(`/termos-consentimento/${id}/`),
  arquivar: (id: number, data: { confirmar_revisao_vinculos?: boolean; desvincular?: boolean }) =>
    cbPost<TermoConsentimentoTemplateItem>(`/termos-consentimento/${id}/arquivar/`, data),
  reativar: (id: number) =>
    cbPost<TermoConsentimentoTemplateItem>(`/termos-consentimento/${id}/reativar/`, {}),
  duplicar: (id: number) =>
    cbPost<TermoConsentimentoTemplateItem>(`/termos-consentimento/${id}/duplicar/`, {}),
  getConfig: () => cbGet<TermoConsentimentoConfigItem>("/termos-consentimento/config/"),
  saveConfig: (data: Partial<TermoConsentimentoConfigItem>) =>
    cbPut<TermoConsentimentoConfigItem>("/termos-consentimento/config/", data),
  listVersoes: (id: number) =>
    cbGet<{ versao_atual: number | null; results: TermoConsentimentoVersaoItem[] }>(
      `/termos-consentimento/${id}/versoes/`,
    ),
  getVersao: (id: number, versao: number) =>
    cbGet<TermoConsentimentoVersaoItem>(`/termos-consentimento/${id}/versoes/${versao}/`),
  downloadVersaoPdf: async (id: number, versao: number) => {
    const { clinicaBelezaFetch } = await import("./fetch");
    const res = await clinicaBelezaFetch(`/termos-consentimento/${id}/versoes/${versao}/pdf/`);
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw body;
    }
    const blob = await res.blob();
    const cd = res.headers.get("content-disposition") || "";
    const star = cd.match(/filename\*=(?:UTF-8''|utf-8'')([^;]+)/i);
    let filename = "";
    if (star?.[1]) {
      try {
        filename = decodeURIComponent(star[1].trim().replace(/^"+|"+$/g, ""));
      } catch {
        filename = star[1].trim().replace(/^"+|"+$/g, "");
      }
    }
    if (!filename) {
      const plain = cd.match(/filename="([^"]+)"/i) || cd.match(/filename=([^;]+)/i);
      filename = plain?.[1]?.trim() || `Modelo_termo_v${versao}.pdf`;
    }
    return { blob, filename };
  },
  previewPdf: async (data: {
    nome?: string;
    tipo?: string;
    introducao?: string;
    conteudo?: string;
    secoes?: unknown[];
    procedimento_nomes?: string[];
  }) => {
    const { clinicaBelezaFetch } = await import("./fetch");
    const res = await clinicaBelezaFetch("/termos-consentimento/preview-pdf/", {
      method: "POST",
      body: JSON.stringify(data),
    });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw body;
    }
    return res.blob();
  },
};

export const conveniosApi = {
  list: (params?: {
    todos?: boolean;
    page?: number;
    page_size?: number;
    all?: boolean | number | string;
  }) => cbGetList<ConvenioItem>("/convenios/", params),
  create: (data: { nome: string; codigo?: string }) => cbPost<ConvenioDetailItem>("/convenios/", data),
  update: (id: number, data: { nome: string }) => cbPut<ConvenioDetailItem>(`/convenios/${id}/`, data),
  delete: (id: number) => cbDelete(`/convenios/${id}/`),
  precos: (id: number) => cbGet<ConvenioPrecoItem[]>(`/convenios/${id}/precos/`),
};
