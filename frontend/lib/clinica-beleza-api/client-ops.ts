import type {
  AgendaRetornoConfigItem,
  LocalAtendimentoItem,
  NomeAgendaItem,
  RetornoProcedimentoRegraItem,
  RetornoVerificacaoResult,
} from "./types-entities";
import { cbDelete, cbGet, cbGetList, cbPatch, cbPost, cbPostFormData, cbPut } from "./client-http";

export const meApi = {
  get: () =>
    cbGet<{
      user_display_name?: string;
      username?: string;
      professional_id?: number | null;
      is_administrador?: boolean;
      perfil?: string | null;
      pode_ver_consulta?: boolean;
      pode_ver_financeiro?: boolean;
      pode_unificar_cadastros?: boolean;
      pode_reverter_unificacao?: boolean;
      pode_alterar_valor_procedimento?: boolean;
    }>("/me/"),
};

export const lojaApi = {
  info: () =>
    cbGet<{
      nome?: string;
      cpf_cnpj?: string;
      endereco?: string;
      telefone?: string;
      email?: string;
      cep?: string;
      telefone_contato?: string;
      email_contato?: string;
      recibo_logo?: string;
      recibo_cor?: string;
      cor_primaria?: string;
      owner_username?: string;
      owner_email?: string;
      owner_telefone?: string;
      tem_fotos_paciente?: boolean;
      tem_memed?: boolean;
      tem_whatsapp_integration?: boolean;
      tem_simulacao_estetica?: boolean;
      tem_agendamento_online?: boolean;
      tem_dominio_customizado?: boolean;
      dominio_app?: string;
      dominio_customizado?: string;
    }>("/loja-info/"),
  updateContato: (data: {
    telefone_contato?: string;
    email_contato?: string;
    recibo_logo?: string;
    recibo_cor?: string;
  }) =>
    cbPatch<{
      telefone?: string;
      email?: string;
      telefone_contato?: string;
      email_contato?: string;
      recibo_logo?: string;
      recibo_cor?: string;
    }>("/loja-info/", data),
};

export type DominioProprioConfig = {
  disponivel: boolean;
  mensagem?: string | null;
  dominio_app: string;
  dominio_publico: string;
  url_login: string;
  url_agendamento: string;
  ip_dns: string;
  ativo_app: boolean;
  ativo_publico: boolean;
};

export type DominioHostStatus = {
  host: string;
  tipo: string;
  dns: { ok: boolean; mensagem?: string; ips?: string[] };
  validacao: { ok: boolean; mensagem?: string };
  ssl: { ok: boolean; mensagem?: string; expira_em?: string | null };
  http: { ok: boolean; mensagem?: string; status?: number | null };
  funcionando: boolean;
  url: string;
  renovacao_ssl?: string;
};

export type DominioProprioVerificacao = {
  ip_dns: string;
  app: DominioHostStatus;
  publico: DominioHostStatus;
};

export const dominioProprioApi = {
  config: () => cbGet<DominioProprioConfig>("/dominio-proprio/"),
  salvar: (data: { dominio_app?: string; dominio_publico?: string }) =>
    cbPatch<DominioProprioConfig>("/dominio-proprio/", data),
  verificar: (data?: { dominio_app?: string; dominio_publico?: string }) =>
    cbPost<DominioProprioVerificacao>("/dominio-proprio/verificar/", data || {}),
};

export const financeiroApi = {
  resumo: (params?: { mes?: number; ano?: number }) => cbGet("/financeiro/resumo/", params),
  payments: {
    list: (params?: {
      patient?: number;
      status?: string;
      page?: number;
      page_size?: number;
      cliente?: string;
      inicio?: string;
      fim?: string;
    }) => cbGetList("/payments/", params),
    parcelas: {
      list: (paymentId: number) => cbGet(`/payments/${paymentId}/parcelas/`),
      add: (paymentId: number, data: { valor: number; payment_method: string; payment_date: string; observacoes?: string; desconto?: number }) =>
        cbPost(`/payments/${paymentId}/parcelas/`, data),
      remove: (paymentId: number, parcelaId: number) =>
        cbDelete(`/payments/${paymentId}/parcelas/${parcelaId}/`),
    },
    // Cobrança manual de inadimplente (pagamento a prazo vencido) por WhatsApp ou e-mail.
    cobrar: (paymentId: number, canal: "whatsapp" | "email") =>
      cbPost<{ success: boolean; message: string }>(`/payments/${paymentId}/cobrar/`, { canal }),
    corrigirForma: (paymentId: number, data: { payment_method: string; parcela_id?: number }) =>
      cbPost(`/payments/${paymentId}/forma/`, data),
  },
  inadimplentes: () =>
    cbGet<{
      linhas: {
        payment_id: number;
        patient_id: number | null;
        paciente_nome: string;
        telefone: string;
        email: string;
        valor_aberto: number;
        vencimento: string | null;
        dias_atraso: number;
        status: string;
      }[];
      totais: { total_inadimplentes: number; valor_total: number };
    }>("/relatorios/inadimplentes/"),
  despesas: {
    list: (params?: { status?: string; categoria?: number; date?: string; page?: number; page_size?: number }) =>
      cbGetList("/despesas/", params),
    create: (data: Record<string, unknown>) => cbPost("/despesas/", data),
    update: (id: number, data: Record<string, unknown>) => cbPut(`/despesas/${id}/`, data),
    delete: (id: number) => cbDelete(`/despesas/${id}/`),
    categorias: () => cbGetList<{ id: number; nome: string }>("/despesas/categorias/"),
  },
};

export const estoqueApi = {
  list: (
    params?: {
      categoria?: string;
      categoria_id?: number;
      search?: string;
      page?: number;
      page_size?: number;
      vende_ao_cliente?: 1 | "1" | "true";
      finalidade?: "todas" | "procedimento" | "interno" | "venda" | "nao_definida" | string;
      tipo_item?: "consumo" | "equipamento";
      estoque_baixo?: "true" | "false";
      validade_proxima?: "true" | "false";
      active?: "true" | "false";
    },
    loja?: { id?: number; slug?: string } | null,
  ) => cbGetList("/estoque/", params, loja),
  get: (id: number, loja?: { id?: number; slug?: string } | null) =>
    cbGet(`/estoque/${id}/`, undefined, loja),
  create: (data: Record<string, unknown>, loja?: { id?: number; slug?: string } | null) =>
    cbPost("/estoque/", data, loja),
  update: (id: number, data: Record<string, unknown>, loja?: { id?: number; slug?: string } | null) =>
    cbPut(`/estoque/${id}/`, data, loja),
  delete: (id: number) => cbDelete(`/estoque/${id}/`),
  vender: (data: {
    paciente?: number | null;
    nome_cliente?: string;
    telefone?: string;
    email?: string;
    chave?: string;
    payment_method: string;
    itens: { produto: number; quantidade: number; preco_unitario: number; desconto?: number }[];
  }) =>
    cbPost<{
      id: number;
      payment_id: number;
      total: string;
      status: string;
      cliente: string;
      telefone: string;
      email: string;
      forma?: string;
      criada_em?: string;
      nfce?: {
        status: string;
        mensagem: string;
        numero?: number | null;
        venda_id?: number;
      } | null;
    }>("/estoque/vendas/", data),
  vendas: (params?: { data?: string }) =>
    cbGetList<{
      id: number;
      payment_id: number;
      total: string;
      status: string;
      cliente: string;
      telefone: string;
      email: string;
      operador: string;
      forma?: string;
      criada_em?: string;
    }>("/estoque/vendas/", params),
  cancelarVenda: (id: number) =>
    cbPost<{ id: number; status: string }>(`/estoque/vendas/${id}/cancelar/`, {}),
  emitirNfce: (id: number) =>
    cbPost<{
      status: string;
      mensagem: string;
      numero?: number | null;
      venda_id?: number;
    }>(`/estoque/vendas/${id}/nfce/`, {}),
  caixa: () =>
    cbGet<{
      aberta: boolean;
      id?: number;
      nome?: string;
      responsavel?: string;
      operador?: string;
      vendas_produtos?: number;
      recebido?: number;
      funcionarios?: { id: number; nome: string }[];
    }>("/estoque/caixa/"),
  abrirCaixa: (data: { nome: string; responsavel_id: number }) =>
    cbPost<{ aberta: boolean; nome?: string; responsavel?: string }>("/estoque/caixa/", data),
  fecharCaixa: () => cbPost<{ aberta: boolean }>("/estoque/caixa/fechar/", {}),
  fechamentos: (params?: { data?: string }) =>
    cbGetList<{
      id: number;
      nome: string;
      operador: string;
      aberta_em: string;
      fechada_em: string;
      vendas_produtos: number;
      recebido: number;
      a_receber: number;
      vendas: {
        id: number;
        payment_id: number;
        total: string;
        status: string;
        cliente: string;
        operador: string;
        criada_em?: string;
      }[];
    }>("/estoque/caixa/fechamentos/", params),
  resumo: (loja?: { id?: number; slug?: string } | null) => cbGet("/estoque/resumo/", undefined, loja),
  movimentar: (
    id: number,
    data: {
      tipo: string;
      quantidade: number;
      motivo?: string;
      destino_saida?: string;
      uso_interno?: boolean;
    },
  ) => cbPost(`/estoque/${id}/movimentar/`, data),
  historicoMovimentacoes: (id: number) => cbGet(`/estoque/${id}/movimentar/`),
  compras: (id: number) => cbGet(`/estoque/${id}/compras/`),
  mover: (data: { produto_ids: number[]; categoria_id: number }) =>
    cbPost<{ moved: number; categoria_id: number; categoria_slug: string }>("/estoque/mover/", data),
  importarXml: (formData: FormData) => cbPostFormData("/estoque/importar-xml/", formData),
  nfePendentes: {
    list: () => cbGet("/estoque/nfe-pendentes/"),
    sincronizar: () => cbPost("/estoque/nfe-pendentes/sincronizar/", {}),
  },
  categorias: {
    list: (loja?: { id?: number; slug?: string } | null) =>
      cbGet<
        {
          id: number;
          nome: string;
          slug: string;
          cor: string;
          ordem: number;
          is_active: boolean;
          produtos_count?: number;
        }[]
      >("/estoque/categorias/", undefined, loja),
    create: (data: { nome: string; cor?: string; ordem?: number }, loja?: { id?: number; slug?: string } | null) =>
      cbPost("/estoque/categorias/", data, loja),
    update: (id: number, data: { nome?: string; cor?: string; ordem?: number; is_active?: boolean }) =>
      cbPut(`/estoque/categorias/${id}/`, data),
    delete: (id: number) => cbDelete(`/estoque/categorias/${id}/`),
  },
  fornecedores: {
    list: (params?: { search?: string; todos?: number }, loja?: { id?: number; slug?: string } | null) =>
      cbGet<FornecedorItem[]>("/estoque/fornecedores/", params, loja),
    create: (data: Record<string, unknown>, loja?: { id?: number; slug?: string } | null) =>
      cbPost<FornecedorItem>("/estoque/fornecedores/", data, loja),
    update: (id: number, data: Record<string, unknown>) =>
      cbPut<FornecedorItem>(`/estoque/fornecedores/${id}/`, data),
    delete: (id: number) => cbDelete(`/estoque/fornecedores/${id}/`),
    produtos: (id: number, search?: string) =>
      cbGet<FornecedorProdutoItem[]>(`/estoque/fornecedores/${id}/produtos/`, search ? { search } : undefined),
    previewCatalogo: (id: number, conteudo: string) =>
      cbPost<{ itens: FornecedorProdutoPreview[]; total: number }>(
        `/estoque/fornecedores/${id}/catalogo/preview/`,
        { conteudo },
      ),
    previewCatalogoArquivo: (id: number, arquivo: File) => {
      const form = new FormData();
      form.append("arquivo", arquivo);
      return cbPostFormData<{ itens: FornecedorProdutoPreview[]; total: number }>(
        `/estoque/fornecedores/${id}/catalogo/preview/`,
        form,
      );
    },
    importarCatalogo: (id: number, itens: FornecedorProdutoPreview[], substituir = true) =>
      cbPost<{ criados: number; atualizados: number; removidos?: number; total: number }>(
        `/estoque/fornecedores/${id}/catalogo/importar/`,
        { itens, substituir },
      ),
    deleteCatalogo: (id: number) =>
      cbDelete<{ removidos: number }>(`/estoque/fornecedores/${id}/catalogo/`),
  },
  pedidos: {
    assinantes: (loja?: { id?: number; slug?: string } | null) =>
      cbGet<{ id: number; nome: string; conselho?: string; cpf?: string }[]>(
        "/estoque/pedidos/assinantes/",
        undefined,
        loja,
      ),
    buscarPacientes: (search: string) =>
      cbGet<{ id: number; nome: string; cpf: string }[]>(
        "/estoque/pedidos/buscar-pacientes/",
        { search },
      ),
    list: (params?: { status?: string }, loja?: { id?: number; slug?: string } | null) =>
      cbGet<PedidoCompraItem[]>("/estoque/pedidos/", params, loja),
    get: (id: number) => cbGet<PedidoCompraItem>(`/estoque/pedidos/${id}/`),
    create: (data: Record<string, unknown>, loja?: { id?: number; slug?: string } | null) =>
      cbPost<PedidoCompraItem>("/estoque/pedidos/", data, loja),
    update: (id: number, data: Record<string, unknown>) =>
      cbPut<PedidoCompraItem>(`/estoque/pedidos/${id}/`, data),
    delete: (id: number) => cbDelete(`/estoque/pedidos/${id}/`),
    assinarClinica: (id: number, profissionalId: number) =>
      cbPost<PedidoCompraItem>(`/estoque/pedidos/${id}/assinar-clinica/`, {
        profissional_id: profissionalId,
      }),
    enviar: (id: number, canal: "email" | "whatsapp") =>
      cbPost<{ pedido: PedidoCompraItem; email?: CanalResult; whatsapp?: CanalResult }>(
        `/estoque/pedidos/${id}/enviar/`,
        { canal },
      ),
  },
};

export type FornecedorItem = {
  id: number;
  cnpj: string;
  razao_social: string;
  nome_fantasia: string;
  inscricao_estadual: string;
  email: string;
  telefone: string;
  cep: string;
  logradouro: string;
  numero: string;
  complemento: string;
  bairro: string;
  municipio: string;
  uf: string;
  is_active: boolean;
  produtos_count?: number;
};

export type FornecedorProdutoItem = {
  id: number;
  codigo: string;
  nome: string;
  unidade: string;
  preco_ref: string;
};

export type FornecedorProdutoPreview = {
  codigo: string;
  nome: string;
  unidade: string;
  preco_ref: string;
};

export type PedidoCompraItem = {
  id: number;
  numero: number;
  status: string;
  status_display: string;
  observacoes: string;
  pdf_url: string;
  valor_total: string;
  created_at: string | null;
  fornecedor: {
    id: number;
    cnpj: string;
    razao_social: string;
    nome_fantasia: string;
    email: string;
    telefone: string;
  };
  itens: {
    id: number;
    catalogo_id: number | null;
    codigo: string;
    nome: string;
    unidade: string;
    quantidade: string;
    preco: string;
    subtotal: string;
  }[];
  pacientes: {
    id: number;
    patient_id: number | null;
    nome: string;
    cpf: string;
  }[];
  assinaturas: {
    clinica: { assinado: boolean; nome: string; conselho?: string; cpf?: string; profissional_id?: number | null; em: string | null };
  };
  pode_enviar_pdf: boolean;
};

type CanalResult = { sucesso?: boolean; erro?: string };

export const nfceApi = {
  config: () =>
    cbGet<{
      habilitada: boolean;
      regime: string;
      id_csc: string;
      csc_informado: boolean;
      inscricao_estadual: string;
      serie: number;
      ambiente_homologacao: boolean;
      ncm_padrao: string;
      codigo_municipio: string;
      aliquota_icms: string;
      certificado_a1: boolean;
      proximo_numero: number;
    }>("/nfce-config/"),
  salvar: (data: {
    habilitada?: boolean;
    regime?: string;
    id_csc?: string;
    csc?: string;
    inscricao_estadual?: string;
    serie?: number;
    ambiente_homologacao?: boolean;
    ncm_padrao?: string;
    codigo_municipio?: string;
    aliquota_icms?: string;
  }) =>
    cbPut<{
      habilitada: boolean;
      regime: string;
      id_csc: string;
      csc_informado: boolean;
      inscricao_estadual: string;
      serie: number;
      ambiente_homologacao: boolean;
      ncm_padrao: string;
      codigo_municipio: string;
      aliquota_icms: string;
      certificado_a1: boolean;
      proximo_numero: number;
    }>("/nfce-config/", data),
};

export const locaisAtendimentoApi = {
  list: () => cbGet<LocalAtendimentoItem[]>("/locais-atendimento/"),
  create: (data: { nome: string; valor_consulta?: number | string; tempo_consulta_minutos?: number }) =>
    cbPost<LocalAtendimentoItem>("/locais-atendimento/", data),
  update: (
    id: number,
    data: { nome?: string; valor_consulta?: number | string; tempo_consulta_minutos?: number; is_padrao?: boolean },
  ) => cbPatch<LocalAtendimentoItem>(`/locais-atendimento/${id}/`, data),
  delete: (id: number) => cbDelete(`/locais-atendimento/${id}/`),
};

export const nomesAgendaApi = {
  list: () => cbGet<NomeAgendaItem[]>("/nomes-agenda/"),
  create: (data: {
    nome: string;
    cobra_taxa?: boolean | null;
    valor_taxa?: number | string | null;
    cobra_taxa_com_procedimento?: boolean | null;
    is_padrao?: boolean;
  }) => cbPost<NomeAgendaItem>("/nomes-agenda/", data),
  update: (id: number, data: {
    nome?: string;
    is_padrao?: boolean;
    cobra_taxa?: boolean | null;
    valor_taxa?: number | string | null;
    cobra_taxa_com_procedimento?: boolean | null;
  }) =>
    cbPatch<NomeAgendaItem>(`/nomes-agenda/${id}/`, data),
  delete: (id: number) => cbDelete(`/nomes-agenda/${id}/`),
};

export const retornoApi = {
  getConfig: () => cbGet<AgendaRetornoConfigItem>("/retorno/config/"),
  updateConfig: (
    data: Partial<Pick<AgendaRetornoConfigItem, "retorno_procedimento_ativo" | "retorno_consulta_ativo" | "dias_retorno_consulta" | "cobrar_taxa_com_procedimento" | "taxa_avaliacao">>,
  ) => cbPatch<AgendaRetornoConfigItem>("/retorno/config/", data),
  listRegras: () => cbGet<RetornoProcedimentoRegraItem[]>("/retorno/procedimentos/"),
  createRegra: (data: { procedure: number; dias_retorno: number }) =>
    cbPost<RetornoProcedimentoRegraItem>("/retorno/procedimentos/", data),
  deleteRegra: (id: number) => cbDelete(`/retorno/procedimentos/${id}/`),
  verificar: (params: {
    patient_id: number;
    procedure_ids?: number[];
    retorno_procedure_id?: number;
    exclude_appointment_id?: number;
    reference_date?: string;
  }) => {
    const qs = new URLSearchParams({ patient_id: String(params.patient_id) });
    if (params.procedure_ids?.length) qs.set("procedure_ids", params.procedure_ids.join(","));
    if (params.retorno_procedure_id) qs.set("retorno_procedure_id", String(params.retorno_procedure_id));
    if (params.exclude_appointment_id) qs.set("exclude_appointment_id", String(params.exclude_appointment_id));
    if (params.reference_date) qs.set("reference_date", params.reference_date);
    return cbGet<RetornoVerificacaoResult>(`/retorno/verificar/?${qs.toString()}`);
  },
};

export type SimulacaoEsteticaConfig = {
  disponivel: boolean;
  mensagem: string;
  provedor: string;
  ativa: boolean;
  chave_configurada: boolean;
};

export const simulacaoEsteticaApi = {
  config: () => cbGet<SimulacaoEsteticaConfig>("/simulacao-estetica/config/"),
  salvar: (data: { api_key?: string; ativa?: boolean; limpar_chave?: boolean }) =>
    cbPatch<SimulacaoEsteticaConfig>("/simulacao-estetica/config/", data),
};
