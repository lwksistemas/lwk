import { clinicaBelezaFetch } from "./fetch";
import type { PacienteFotoItem } from "./types-memed";
import { cbDelete, cbGet, cbPatch, cbPost, cbPostFormData } from "./client-http";
import type { Consulta } from "@/components/clinica-beleza/consultas/consultas-types";

export type SimulacaoConsultaItem = {
  id: number;
  modo: "analise" | "pele" | "rosto" | "corpo";
  parametro: string;
  intensidade: number | null;
  quantidade: number | null;
  status: "processando" | "pronta" | "erro";
  foto_url: string;
  resultado_url: string;
  leituras: { tipo: string; nota: number | null; texto?: string }[];
  erro: string;
  ilustrativa: boolean;
  ciencia_visual: boolean;
  created_at: string;
  api_nome?: string;
  endpoint?: string;
  profissional_nome?: string;
  procedimento_nome?: string;
  unidades?: number | null;
  unidades_fonte?: string;
  imagem_na_clinica?: boolean;
};

export const consultasApi = {
  criar: (data: {
    patient: number;
    professional?: number;
    procedure?: number;
    procedures_ids?: number[];
    iniciar?: boolean;
    local_atendimento?: number;
    valor_consulta?: number | string;
    convenio?: number | null;
  }) => cbPost<{ id?: number }>("/consultas/", data),
  get: (id: number) => cbGet<Consulta>(`/consultas/${id}/`),
  reciboPdf: (id: number) => clinicaBelezaFetch(`/consultas/${id}/recibo-pdf/`),
  resumoFinanceiro: (params: Record<string, string | number>) =>
    cbGet<{
      total_pago: number;
      a_receber: number;
      para_iniciar?: number;
      finalizados?: number;
      vendas_produtos?: number;
    }>("/consultas/resumo-financeiro/", params),
  update: (id: number, data: Partial<Consulta> | Record<string, unknown>) =>
    cbPatch<Consulta>(`/consultas/${id}/`, data),
  excluir: (id: number) => cbDelete(`/consultas/${id}/`),
  cancelar: (id: number) => cbPost<Partial<Consulta>>(`/consultas/${id}/cancelar/`, {}),
  aplicarProtocolo: (id: number, protocolId: number) =>
    cbPost<Consulta>(`/consultas/${id}/aplicar-protocolo/`, { protocol_id: protocolId }),
  iniciar: (id: number, body?: { professional?: number }) =>
    cbPost<Partial<Consulta>>(`/consultas/${id}/iniciar/`, body || {}),
  trocarProfissional: (id: number, professionalId: number) =>
    cbPost<Partial<Consulta>>(`/consultas/${id}/trocar-profissional/`, { professional: professionalId }),
  receber: (
    id: number,
    data: {
      payment_method?: string;
      mark_as_paid?: boolean;
      amount?: number | string;
      desconto?: number | string;
      entradas?: Array<{ payment_method: string; valor: number | string }>;
      valor_procedimentos?: number | string;
      origem?: string;
    },
  ) => cbPost(`/consultas/${id}/receber/`, data),
  estornarPagamento: (id: number) =>
    cbPost<{ consulta: Partial<Consulta>; payment: Record<string, unknown>; message?: string }>(
      `/consultas/${id}/estornar-pagamento/`,
      {},
    ),
  emitirNfse: (id: number) =>
    cbPost<{ success?: boolean; queued?: boolean; message?: string; error?: string }>(
      `/consultas/${id}/emitir-nfse/`,
      {},
    ),
  finalizar: (
    id: number,
    data?: {
      payment_method?: string;
      mark_as_paid?: boolean;
      amount?: number | string;
      local_atendimento?: number;
    },
  ) => cbPost<Partial<Consulta>>(`/consultas/${id}/finalizar/`, data ?? {}),
  reabrir: (id: number) =>
    cbPost<Partial<Consulta>>(`/consultas/${id}/reabrir/`, {}),
  revisarTexto: (texto: string, campo: string) =>
    cbPost<{ texto: string }>("/texto/revisar/", { texto, campo }),
  evolucoes: {
    list: (consultaId: number) => cbGet(`/consultas/${consultaId}/evolucoes/`),
    create: (consultaId: number, data: Record<string, unknown>) =>
      cbPost(`/consultas/${consultaId}/evolucoes/`, data),
  },
  produtos: {
    list: (consultaId: number) => cbGet(`/consultas/${consultaId}/produtos/`),
    add: (
      consultaId: number,
      data: {
        produto: number;
        quantidade: number;
        lote?: string;
        validade?: string;
        finalidade?: "uso" | "venda";
        preco_unitario?: number;
        desconto?: number;
      },
    ) => cbPost(`/consultas/${consultaId}/produtos/`, data),
    remove: (consultaId: number, itemId: number) =>
      cbDelete(`/consultas/${consultaId}/produtos/${itemId}/`),
  },
  procedimentos: {
    list: (consultaId: number) =>
      cbGet<
        Array<{
          id: number;
          procedure: number;
          procedure_name: string;
          valor: number | null;
          valor_efetivo: number;
          ordem: number;
        }>
      >(`/consultas/${consultaId}/procedimentos/`),
    add: (consultaId: number, procedureId: number, equipamentoId?: number) =>
      cbPost<{ item: unknown; consulta: Record<string, unknown> }>(
        `/consultas/${consultaId}/procedimentos/`,
        { procedure: procedureId, equipamento: equipamentoId || undefined },
      ),
    remove: async (consultaId: number, appointmentProcedureId: number) => {
      await cbDelete(`/consultas/${consultaId}/procedimentos/${appointmentProcedureId}/`);
      return cbGet<Record<string, unknown>>(`/consultas/${consultaId}/`);
    },
  },
  fotos: {
    list: (consultaId: number) =>
      cbGet<{
        patient_id: number;
        patient_nome: string;
        fotos: PacienteFotoItem[];
        max_fotos?: number;
        fotos_consulta_count?: number;
        fotos_restantes?: number;
        permite_upload_fotos?: boolean;
      }>(`/consultas/${consultaId}/fotos/`),
    salvarArquivo: (consultaId: number, file: File) => {
      const formData = new FormData();
      formData.append('file', file);
      return cbPostFormData<{ message: string; foto: PacienteFotoItem }>(
        `/consultas/${consultaId}/fotos/`,
        formData,
      );
    },
    gerarQr: (consultaId: number) =>
      cbPost<{ url: string; qr_base64: string; expira_em_horas: number }>(
        `/consultas/${consultaId}/fotos/qr/`,
        { frontend_origin: typeof window !== "undefined" ? window.location.origin : "" },
      ),
    excluir: (consultaId: number, fotoId: number) =>
      cbDelete(`/consultas/${consultaId}/fotos/${fotoId}/`),
  },
  resultadosExame: {
    list: (consultaId: number) =>
      cbGet<{
        pode_importar: boolean;
        pedidos_pendentes: Array<{
          tipo: "documento" | "memed";
          id: number;
          consulta_id: number;
          titulo: string;
          quando: string | null;
        }>;
        resultados: Array<{
          id: number;
          patient_id: number;
          consulta_id: number;
          consulta_origem_id: number | null;
          documento_origem_id: number | null;
          prescricao_origem_id: number | null;
          pdf_url: string;
          nome_arquivo: string;
          marcadores: Array<{
            codigo: string;
            nome: string;
            valor: number;
            unidade: string;
            faixa_min: number | null;
            faixa_max: number | null;
            origem_faixa: string;
            status: string;
            sintomas_possiveis?: string[];
            recomendacoes?: string[];
            origem_apoio?: string;
          }>;
          sugestao_texto: string;
          aviso_cadastro: string;
          created_at: string | null;
          comparacao?: {
            tem_anterior: boolean;
            resultado_anterior_id?: number;
            nome_arquivo_anterior?: string;
            data_atual: string | null;
            data_anterior: string | null;
            resumo: {
              total_comuns: number;
              melhoraram: number;
              pioraram: number;
              estaveis: number;
            };
            itens: Array<{
              codigo: string;
              nome: string;
              unidade: string;
              valor_anterior: number;
              valor_atual: number;
              delta: number;
              delta_pct: number | null;
              status_anterior: string;
              status_atual: string;
              evolucao: "melhorou" | "piorou" | "estavel" | string;
            }>;
            texto: string;
          } | null;
        }>;
        perfil: {
          sexo: string;
          idade: number | null;
          faixa_etaria: string;
          aviso: string;
        };
      }>(`/consultas/${consultaId}/resultados-exame/`),
    importar: (
      consultaId: number,
      file: File,
      extras?: {
        documento_origem_id?: number;
        prescricao_origem_id?: number;
        consulta_origem_id?: number;
      },
    ) => {
      const formData = new FormData();
      formData.append("arquivo", file);
      if (extras?.documento_origem_id) {
        formData.append("documento_origem_id", String(extras.documento_origem_id));
      }
      if (extras?.prescricao_origem_id) {
        formData.append("prescricao_origem_id", String(extras.prescricao_origem_id));
      }
      if (extras?.consulta_origem_id) {
        formData.append("consulta_origem_id", String(extras.consulta_origem_id));
      }
      return cbPostFormData<{ message: string; resultado: Record<string, unknown> }>(
        `/consultas/${consultaId}/resultados-exame/`,
        formData,
      );
    },
    excluir: (consultaId: number, resultadoId: number) =>
      cbDelete(`/consultas/${consultaId}/resultados-exame/${resultadoId}/`),
    listPaciente: (patientId: number) =>
      cbGet<{
        pode_importar: boolean;
        resultados: Array<{
          id: number;
          pdf_url: string;
          nome_arquivo: string;
          marcadores: Array<{
            codigo: string;
            nome: string;
            valor: number;
            unidade: string;
            faixa_min: number | null;
            faixa_max: number | null;
            status: string;
          }>;
          sugestao_texto: string;
          aviso_cadastro: string;
          created_at: string | null;
        }>;
        series: Array<{
          codigo: string;
          nome: string;
          unidade: string;
          faixa_min: number | null;
          faixa_max: number | null;
          pontos: Array<{ data: string | null; valor: number; status: string; resultado_id: number | null }>;
        }>;
        perfil?: { aviso?: string };
      }>(`/patients/${patientId}/resultados-exame/`),
    importarPaciente: (patientId: number, file: File) => {
      const formData = new FormData();
      formData.append("arquivo", file);
      return cbPostFormData<{ message: string }>(`/patients/${patientId}/resultados-exame/`, formData);
    },
    corrigirPaciente: (
      patientId: number,
      resultadoId: number,
      marcadores: Array<Record<string, unknown>>,
    ) => cbPatch(`/patients/${patientId}/resultados-exame/${resultadoId}/`, { marcadores }),
    pdfUrl: (consultaId: number, resultadoId: number) =>
      `/consultas/${consultaId}/resultados-exame/${resultadoId}/?pdf=1`,
  },
  simulacao: {
    list: (consultaId: number) =>
      cbGet<{ resultados: SimulacaoConsultaItem[] }>(`/consultas/${consultaId}/simulacao/`),
    criar: (
      consultaId: number,
      data: {
        foto_id: number;
        modo: "analise" | "pele" | "rosto" | "corpo";
        parametro?: string;
        intensidade?: number;
        quantidade?: number | null;
      },
    ) => cbPost<SimulacaoConsultaItem>(`/consultas/${consultaId}/simulacao/`, data),
    ciencia: (consultaId: number, simulacaoId: number) =>
      cbPost<SimulacaoConsultaItem>(`/consultas/${consultaId}/simulacao/${simulacaoId}/ciencia/`, {}),
    excluir: (consultaId: number, simulacaoId: number) =>
      cbDelete(`/consultas/${consultaId}/simulacao/${simulacaoId}/`),
  },
  termoConsentimento: {
    get: (consultaId: number) =>
      cbGet<{
        exige_termo: boolean;
        status_assinatura_termo: string;
        tem_conteudo: boolean;
        termos_procedimentos: Array<{
          id: number;
          documento_id?: number | null;
          procedure_id: number;
          procedure_nome: string;
          termo_nome?: string;
          status: string;
          status_display: string;
          tem_conteudo: boolean;
          interacoes?: Array<{
            id: number;
            tipo: string;
            tipo_display: string;
            texto: string;
            autor_nome: string;
            created_at: string | null;
          }>;
        }>;
      }>(`/consultas/${consultaId}/termo-consentimento/`),
    enviar: (consultaId: number, procedureId?: number, canal: "email" | "whatsapp" = "email") =>
      cbPost<{ message: string; status_assinatura_termo: string; enviados?: string[] }>(
        `/consultas/${consultaId}/termo-consentimento/enviar/`,
        { ...(procedureId ? { procedure_id: procedureId } : {}), canal },
      ),
    esclarecimento: (
      consultaId: number,
      procedureId: number,
      texto: string,
      canal?: "email" | "whatsapp",
    ) =>
      cbPost<{ message: string; status?: string }>(
        `/consultas/${consultaId}/termo-consentimento/esclarecimento/`,
        { procedure_id: procedureId, texto, ...(canal ? { canal } : {}) },
      ),
    reenviar: (consultaId: number, procedureId: number, canal: "email" | "whatsapp" = "email") =>
      cbPost<{ message: string; procedure_nome?: string }>(
        `/consultas/${consultaId}/termo-consentimento/reenviar/`,
        { procedure_id: procedureId, canal },
      ),
    enviarPdfWhatsapp: (consultaId: number, procedureId: number) =>
      cbPost<{ message: string; procedure_nome?: string }>(
        `/consultas/${consultaId}/termo-consentimento/enviar-pdf-whatsapp/`,
        { procedure_id: procedureId },
      ),
    linkProfissional: (consultaId: number, procedureId: number) =>
      cbPost<{ path: string; procedure_nome?: string }>(
        `/consultas/${consultaId}/termo-consentimento/link-profissional/`,
        { procedure_id: procedureId },
      ),
    downloadPdf: async (consultaId: number, procedureId: number) => {
      const res = await clinicaBelezaFetch(
        `/consultas/${consultaId}/termo-consentimento/pdf/?procedure_id=${procedureId}`,
      );
      if (!res.ok) throw new Error("Erro ao baixar PDF do termo.");
      const blob = await res.blob();
      const cd = res.headers.get("content-disposition") || "";
      const star = cd.match(/filename\*=(?:UTF-8''|utf-8'')([^;]+)/i);
      let nome = "";
      if (star?.[1]) {
        try {
          nome = decodeURIComponent(star[1].trim().replace(/^"+|"+$/g, ""));
        } catch {
          nome = star[1].trim().replace(/^"+|"+$/g, "");
        }
      }
      if (!nome) {
        const plain = cd.match(/filename="([^"]+)"/i) || cd.match(/filename=([^;]+)/i);
        nome = plain?.[1]?.trim() || "";
      }
      if (!nome.toLowerCase().endsWith(".pdf")) {
        nome = `Termo_${consultaId}_${procedureId}.pdf`;
      }
      return { blob, filename: nome };
    },
  },
};
