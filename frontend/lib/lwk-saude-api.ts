import apiClient from "@/lib/api-client";

export type PessoaSaude = {
  id: number;
  nome: string;
  nascimento: string | null;
  observacoes: string;
  fc_maxima: number;
  fc_minima: number;
  spo2_minima: number;
  ativo: boolean;
};

export type PessoaPainel = PessoaSaude & {
  pareado: boolean;
  ultimo_contato: string | null;
  ultima_fc: { valor: string; em: string } | null;
  ultima_spo2: { valor: string; em: string } | null;
  fora_do_limite_24h: number;
};

export type ResumoTipo = {
  tipo: string;
  nome: string;
  unidade: string;
  registros: number;
  primeira?: string;
  ultima?: string;
  ultimo_valor?: string;
  minimo?: string | null;
  maximo?: string | null;
  intervalo_mediano_min?: number | null;
  atraso_hc_mediano_min?: number | null;
  atraso_servidor_mediano_min?: number | null;
  atraso_servidor_maximo_min?: number | null;
  fora_do_limite?: number;
  origens?: { nome: string; registros: number }[];
};

export type ResumoDia = {
  dia: string;
  fc_min: number | null;
  fc_media: number | null;
  fc_max: number | null;
  fc_fora: number;
  spo2_min: number | null;
  spo2_media: number | null;
  passos: number | null;
  sono_min: number | null;
};

export type DispositivoSaude = {
  id: number;
  nome: string;
  versao_app: string;
  pareado_em: string;
  ultimo_contato_em: string | null;
  ultima_medicao_em: string | null;
  ativo: boolean;
};

export type ResumoPessoa = {
  pessoa: PessoaSaude;
  desde: string;
  ate: string;
  dias: number;
  tipos: ResumoTipo[];
  com_dados: number;
  por_dia: ResumoDia[];
  dispositivos: DispositivoSaude[];
  ultimo_contato: string | null;
};

export type Pareamento = { qr: string; expira_em: string; validade_minutos: number };

export type DadosPessoa = Partial<Omit<PessoaSaude, "id">>;

const BASE = "/lwk-saude";

export const SaudeAPI = {
  painel: async () => (await apiClient.get<{ pessoas: PessoaPainel[] }>(`${BASE}/painel/`)).data.pessoas,
  pessoa: async (id: number) => (await apiClient.get<PessoaSaude>(`${BASE}/pessoas/${id}/`)).data,
  criar: async (dados: DadosPessoa) => (await apiClient.post<PessoaSaude>(`${BASE}/pessoas/`, dados)).data,
  salvar: async (id: number, dados: DadosPessoa) =>
    (await apiClient.patch<PessoaSaude>(`${BASE}/pessoas/${id}/`, dados)).data,
  resumo: async (id: number, dias = 7) =>
    (await apiClient.get<ResumoPessoa>(`${BASE}/pessoas/${id}/resumo/`, { params: { dias } })).data,
  parear: async (id: number) => (await apiClient.post<Pareamento>(`${BASE}/pessoas/${id}/pareamento/`)).data,
  revogar: async (dispositivoId: number) => {
    await apiClient.delete(`${BASE}/dispositivos/${dispositivoId}/`);
  },
  baixarPdf: async (id: number, dias = 7) => {
    const resposta = await apiClient.get<Blob>(`${BASE}/pessoas/${id}/relatorio-pdf/`, {
      params: { dias },
      responseType: "blob",
    });
    const url = URL.createObjectURL(resposta.data);
    const link = document.createElement("a");
    link.href = url;
    link.download = `relatorio_lwk_saude_${id}.pdf`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  },
};

export function mensagemErro(erro: unknown, padrao = "Não foi possível concluir. Tente novamente."): string {
  const dados = (erro as { response?: { data?: { error?: string } } })?.response?.data;
  return dados?.error || padrao;
}

/** "agora", "há 5 min", "há 3 h", "há 2 dias". */
export function relativo(iso: string | null | undefined): string {
  if (!iso) return "—";
  const minutos = Math.floor((Date.now() - new Date(iso).getTime()) / 60000);
  if (minutos < 1) return "agora";
  if (minutos < 60) return `há ${minutos} min`;
  if (minutos < 48 * 60) return `há ${Math.floor(minutos / 60)} h`;
  return `há ${Math.floor(minutos / 1440)} dias`;
}

export function dataHora(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}

export function duracao(minutos: number | null | undefined): string {
  if (minutos == null) return "—";
  if (minutos < 1) return `${Math.round(minutos * 60)} s`;
  if (minutos < 120) return `${Math.round(minutos)} min`;
  if (minutos < 48 * 60) return `${(minutos / 60).toFixed(1).replace(".", ",")} h`;
  return `${Math.round(minutos / 1440)} dias`;
}

export function horasMinutos(minutos: number | null | undefined): string {
  if (minutos == null) return "—";
  const h = Math.floor(minutos / 60);
  const m = Math.round(minutos % 60);
  if (h === 0) return `${m} min`;
  return m === 0 ? `${h} h` : `${h} h ${m} min`;
}
