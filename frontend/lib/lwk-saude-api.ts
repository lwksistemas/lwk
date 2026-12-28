import apiClient from "@/lib/api-client";

export type PessoaSaude = {
  id: number;
  nome: string;
  nascimento: string | null;
  observacoes: string;
  fc_maxima: number;
  fc_minima: number;
  spo2_minima: number;
  bateria_minima: number;
  /** Níveis de aviso de bateria (o servidor devolve o padrão 30/20/10/5 quando não configurado). */
  bateria_niveis?: NivelBateria[];
  sem_medicao_horas: number;
  pa_sistolica_max: number | null;
  pa_sistolica_min: number | null;
  pa_diastolica_max: number | null;
  pa_diastolica_min: number | null;
  idade?: number | null;
  ativo: boolean;
  localizacao_ativa?: boolean;
  uso_exclusivo_desde?: string | null;
};

export type NivelBateria = {
  nome: "preventivo" | "baixa" | "critica" | "desligamento";
  pct: number;
  contatos: boolean;
  canais: ("whatsapp" | "email")[];
  /** null = todos os contatos da pessoa. */
  contato_ids: number[] | null;
};

export const NIVEIS_BATERIA_PADRAO: NivelBateria[] = [
  { nome: "preventivo", pct: 30, contatos: false, canais: ["whatsapp", "email"], contato_ids: null },
  { nome: "baixa", pct: 20, contatos: true, canais: ["whatsapp", "email"], contato_ids: null },
  { nome: "critica", pct: 10, contatos: true, canais: ["whatsapp", "email"], contato_ids: null },
  { nome: "desligamento", pct: 5, contatos: true, canais: ["whatsapp", "email"], contato_ids: null },
];

export type BateriaSaude = {
  bateria_celular: number | null;
  celular_carregando: boolean;
  bateria_celular_em: string | null;
  bateria_relogio: number | null;
  relogio_carregando: boolean;
  bateria_relogio_em: string | null;
  relogio_nome: string;
  /** Código técnico do relógio (ex.: "SM-L340") quando o nome comercial é conhecido. */
  relogio_modelo?: string;
  /** A bateria do relógio veio do app LWK no próprio relógio (envio direto). */
  relogio_direto?: boolean;
};

export type ValorPainel = { valor: string; em: string; origem: string };

export type TotaisPainel = { pessoas: number; celulares_comunicando: number; parciais: number; alertas_24h: number };

export type PessoaPainel = PessoaSaude & {
  pareado: boolean;
  ultimo_contato: string | null;
  ultima_fc: ValorPainel | null;
  ultima_spo2: ValorPainel | null;
  ultima_pressao: ValorPainel | null;
  ultimo_sono: ValorPainel | null;
  ultima_medicao: string | null;
  ultima_do_relogio: string | null;
  alertas_24h: number;
  bateria: BateriaSaude | null;
  fora_do_limite_24h: number;
  tem_celular?: boolean;
  relogio_direto?: boolean;
  fora_da_area_desde?: string | null;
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
  calorias?: number | null;
  calorias_ativas?: number | null;
  distancia?: number | null;
  andares?: number | null;
  elevacao?: number | null;
  sono_min: number | null;
  pressao: string | null;
  alertas: number;
};

export type PontoSerie = { em: string; valor: number; min: number; max: number; valor2?: number };

/** Período da consulta: últimos N dias ou intervalo de datas (AAAA-MM-DD, inclusivo). */
export type Periodo = { dias: number } | { desde: string; ate: string };

export function paramsPeriodo(p: Periodo): Record<string, string | number> {
  return "dias" in p ? { dias: p.dias } : { desde: p.desde, ate: p.ate };
}

export type RecorteFc = "hoje" | "ontem" | "24h" | "48h" | "7d" | "15d" | "30d" | "personalizado";
export type PeriodoFc = { recorte: RecorteFc; desde?: string; ate?: string };

export function paramsPeriodoFc(p: PeriodoFc): Record<string, string> {
  if (p.recorte === "personalizado" && p.desde && p.ate) return { recorte: "personalizado", desde: p.desde, ate: p.ate };
  return { recorte: p.recorte };
}

export type UltimoValor = {
  valor: string;
  numero: number;
  numero2: number | null;
  em: string | null;
  recebido_em: string;
  origem: string;
  fora_do_limite: boolean;
};

export type MedicaoDetalhe = {
  id: number;
  em: string;
  inicio: string;
  fim: string;
  valor: string;
  detalhe: string;
  origem: string;
  recebido_em: string;
  importacao: boolean;
  fonte: string;
  observacao: string;
  pode_excluir: boolean;
  valor_numero: number;
  valor2_numero: number | null;
  editado: boolean;
  fora_do_limite: boolean;
};

export type NoiteSono = {
  noite: string;
  dormiu: string;
  acordou: string;
  total_min: number;
  sessoes: { id: number; inicio: string; fim: string; min: number; detalhe: string; origem: string }[];
  parcial: boolean;
  fases: string;
};

export type SonoResumo = { desde: string; ate: string; dias: number; noites: NoiteSono[]; media_min: number | null; noites_com_dados: number };

export type DadosPressao = {
  sistolica: string;
  diastolica: string;
  frequencia_cardiaca: string;
  medido_em: string;
  observacao: string;
};

export const NOME_FONTE: Record<string, string> = {
  health_connect: "Health Connect",
  manual: "Registro manual",
  healthkit: "Apple HealthKit",
  bluetooth: "Aparelho Bluetooth",
  relogio: "Relógio (envio direto)",
  outro: "Outro dispositivo",
};

export type DispositivoSaude = BateriaSaude & {
  id: number;
  /** celular: lê o Health Connect. relogio: app LWK no relógio enviando direto. */
  tipo?: "celular" | "relogio";
  nome: string;
  /** Modelo técnico (ex.: "Samsung SM-S948B"); vazio quando igual ao nome. */
  modelo?: string;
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
  serie_fc: PontoSerie[];
  serie_spo2: PontoSerie[];
  series: Record<string, PontoSerie[]>;
  ultimos: Record<string, UltimoValor>;
  ultima_do_relogio: string | null;
  dispositivos: DispositivoSaude[];
  ultimo_contato: string | null;
  /** Estado atual do monitoramento pelo relógio (backend estado_relogio.py). */
  monitoramento_relogio?: MonitoramentoRelogio | null;
  modo_teste?: ModoTesteSaude;
};

export type EstadoRelogio = "ativo" | "carregando" | "fora_do_pulso" | "sem_comunicacao" | "sem_medicoes" | "desconhecido" | "sem_relogio";

export type MonitoramentoRelogio = {
  estado: EstadoRelogio;
  rotulo: string;
  /** Início da situação atual (null em "ativo": vale a última medição). */
  desde: string | null;
  monitoramento_disponivel: boolean;
  ultima_medicao_em: string | null;
  ultimo_contato_em: string | null;
  rota?: string;
  rota_em?: string | null;
  bateria?: number | null;
  carregando?: boolean;
  bateria_em?: string | null;
  /** false = relato de bateria antigo: não mostrar como atual. */
  bateria_atual?: boolean;
  /** null = o relógio ainda não informou (app antigo). Informação complementar: não muda o estado. */
  economia?: boolean | null;
  economia_desde?: string | null;
  economia_em?: string | null;
  economia_atual?: boolean;
  bateria_baixa_sistema_pct?: number[];
};

export type ModoTesteSaude = {
  ativo: boolean;
  inicio?: string | null;
  ate?: string;
  responsavel?: string;
  contatos_teste?: string[];
  falhas_previstas?: string[];
  retencao_maxima_min?: number;
  retencao_grave_min?: number;
};

export type EstatEtapa = { n: number; mediana_min: number; p90_min: number; max_min: number } | null;

export type Sincronizacao = {
  dias: number;
  etapas: { chave: string; nome: string }[];
  tipos: { tipo: string; nome: string; ao_vivo: number; importadas: number; origens: string[]; etapas: Record<string, EstatEtapa> }[];
  sem_dados: string[];
};

export type Pareamento = { qr: string; expira_em: string; validade_minutos: number };

export type DadosPessoa = Partial<Omit<PessoaSaude, "id">>;

export type AreaSegura = {
  id: number;
  nome: string;
  endereco: string;
  latitude: number;
  longitude: number;
  raio_m: number;
  ativo: boolean;
  avisar_saida?: boolean;
  avisar_retorno?: boolean;
  saida_individual?: boolean;
  /** 0 = segunda ... 6 = domingo; vazio = todos os dias. */
  dias?: number[];
  /** "HH:MM"; vazio nos dois = 24 horas. */
  hora_inicio?: string;
  hora_fim?: string;
  reforco?: boolean;
  /** A área vale agora (ativa e no dia/horário). */
  vigente?: boolean;
};

export type ModoLocalizacao = "economico" | "padrao" | "reforcado";

export type MonitoramentoLocalizacao = {
  modo: ModoLocalizacao;
  modos: { chave: ModoLocalizacao; nome: string; intervalo_s: number; aviso_min: number; aviso_efetivo_min?: number }[];
  aviso_sem_localizacao: boolean;
  reforco_ligado: boolean;
  reforco_intervalo_s: number;
  reforco_duracao_min: number;
  reforco_intervalos: number[];
  reforco_duracoes: number[];
  config: {
    estado: "aplicada" | "aguardando" | "sem_relogio";
    versao: string;
    intervalo_configurado_s: number;
    intervalo_aplicado_s: number | null;
    aplicada_em: string | null;
  };
  estatisticas_24h: { posicoes: number; intervalo_mediano_s: number | null; intervalo_maior_s: number | null; ultima_em: string | null };
};

export type EstadoLocalizacao = {
  estado: "dentro" | "fora" | "desatualizada" | "indisponivel" | "sem_comunicacao" | "desligada" | "sem_area";
  area?: string;
  desde?: string | null;
  motivo?: string;
};

export type ReforcoLocalizacao = {
  ativo: boolean;
  desde: string | null;
  ate: string | null;
  motivo: string;
  bateria: number | null;
  economia: boolean | null;
};

export type PosicaoSaude = {
  latitude: number;
  longitude: number;
  precisao_m: number | null;
  em: string;
  mapa: string;
  /** Endereço aproximado (rua, número, bairro, cidade); vazio se o serviço de mapas não respondeu. */
  endereco: string;
  area_mais_proxima?: { nome: string; distancia_m: number; dentro: boolean };
};

export type LocalizacaoPessoa = {
  ativa: boolean;
  autorizada_em: string | null;
  autorizada_por: string;
  termo: string;
  fora_da_area_desde: string | null;
  ultima: PosicaoSaude | null;
  areas: AreaSegura[];
  raios: number[];
  tem_relogio_direto: boolean;
  /** null = o relógio ainda não informou. */
  relogio_permite: boolean | null;
  relogio_ultimo_envio: string | null;
  dias_guardados: number;
  raio_padrao?: number;
  raio_minimo?: number;
  raio_maximo?: number;
  raio_aviso_precisao?: number;
  estado_localizacao?: EstadoLocalizacao;
  monitoramento?: MonitoramentoLocalizacao;
  reforco?: ReforcoLocalizacao;
};

export type DadosMonitoramento = Partial<
  Pick<MonitoramentoLocalizacao, "modo" | "aviso_sem_localizacao" | "reforco_ligado" | "reforco_intervalo_s" | "reforco_duracao_min">
>;

export type DadosArea = Partial<Omit<AreaSegura, "id">>;

export type EnderecoEncontrado = { endereco: string; latitude: number; longitude: number };

const BASE = "/lwk-saude";

export const SaudeAPI = {
  painel: async () => (await apiClient.get<{ pessoas: PessoaPainel[] }>(`${BASE}/painel/`)).data.pessoas,
  painelCompleto: async () => (await apiClient.get<{ pessoas: PessoaPainel[]; totais: TotaisPainel }>(`${BASE}/painel/`)).data,
  pessoa: async (id: number) => (await apiClient.get<PessoaSaude>(`${BASE}/pessoas/${id}/`)).data,
  criar: async (dados: DadosPessoa) => (await apiClient.post<PessoaSaude>(`${BASE}/pessoas/`, dados)).data,
  salvar: async (id: number, dados: DadosPessoa) =>
    (await apiClient.patch<PessoaSaude>(`${BASE}/pessoas/${id}/`, dados)).data,
  resumo: async (id: number, periodo: Periodo = { dias: 7 }) =>
    (await apiClient.get<ResumoPessoa>(`${BASE}/pessoas/${id}/resumo/`, { params: paramsPeriodo(periodo) })).data,
  medicoes: async (id: number, tipo: string, periodo: Periodo, page = 1) =>
    (
      await apiClient.get<Paginado<MedicaoDetalhe>>(`${BASE}/pessoas/${id}/medicoes/`, {
        params: { tipo, page, page_size: 50, ...paramsPeriodo(periodo) },
      })
    ).data,
  registrarPressao: async (id: number, dados: DadosPressao) =>
    (await apiClient.post<{ id: number }>(`${BASE}/pessoas/${id}/pressao/`, dados)).data,
  editarPressao: async (medicaoId: number, dados: DadosPressao) => {
    await apiClient.patch(`${BASE}/medicoes/${medicaoId}/`, dados);
  },
  auditoria: async (medicaoId: number) =>
    (await apiClient.get<{ auditoria: { acao: string; em: string; usuario: string; antes: Record<string, unknown>; depois: Record<string, unknown> }[] }>(`${BASE}/medicoes/${medicaoId}/`)).data.auditoria,
  sono: async (id: number, periodo: Periodo) =>
    (await apiClient.get<SonoResumo>(`${BASE}/pessoas/${id}/sono/`, { params: paramsPeriodo(periodo) })).data,
  excluirMedicao: async (id: number) => {
    await apiClient.delete(`${BASE}/medicoes/${id}/`);
  },
  dispositivos: async () =>
    (await apiClient.get<(DispositivoSaude & { pessoa_id: number; pessoa: string; bateria_minima: number; sem_medicao_horas: number; ultima_do_relogio: string | null })[]>(`${BASE}/dispositivos/`)).data,
  sincronizacao: async (id: number, dias = 7) =>
    (await apiClient.get<Sincronizacao>(`${BASE}/pessoas/${id}/sincronizacao/`, { params: { dias } })).data,
  parear: async (id: number) => (await apiClient.post<Pareamento>(`${BASE}/pessoas/${id}/pareamento/`)).data,
  encerrarModoTeste: async (id: number) => (await apiClient.post<ModoTesteSaude>(`${BASE}/pessoas/${id}/modo-teste/encerrar/`)).data,
  parearRelogio: async (id: number, codigo: string) =>
    (await apiClient.post<DispositivoSaude>(`${BASE}/pessoas/${id}/relogio/`, { codigo })).data,
  localizacao: async (id: number) => (await apiClient.get<LocalizacaoPessoa>(`${BASE}/pessoas/${id}/localizacao/`)).data,
  autorizarLocalizacao: async (id: number, ativa: boolean, aceite = false) =>
    (await apiClient.patch<LocalizacaoPessoa>(`${BASE}/pessoas/${id}/localizacao/`, { ativa, aceite })).data,
  salvarMonitoramento: async (id: number, monitoramento: DadosMonitoramento) =>
    (await apiClient.patch<LocalizacaoPessoa>(`${BASE}/pessoas/${id}/localizacao/`, { monitoramento })).data,
  encerrarReforco: async (id: number) =>
    (await apiClient.patch<LocalizacaoPessoa>(`${BASE}/pessoas/${id}/localizacao/`, { encerrar_reforco: true })).data,
  criarArea: async (id: number, dados: DadosArea) => (await apiClient.post<AreaSegura>(`${BASE}/pessoas/${id}/areas/`, dados)).data,
  salvarArea: async (areaId: number, dados: DadosArea) => (await apiClient.patch<AreaSegura>(`${BASE}/areas/${areaId}/`, dados)).data,
  excluirArea: async (areaId: number) => {
    await apiClient.delete(`${BASE}/areas/${areaId}/`);
  },
  buscarEndereco: async (q: string) => (await apiClient.get<EnderecoEncontrado[]>(`${BASE}/buscar-endereco/`, { params: { q } })).data,
  revogar: async (dispositivoId: number) => {
    await apiClient.delete(`${BASE}/dispositivos/${dispositivoId}/`);
  },
  baixarPdf: async (id: number, periodo: Periodo = { dias: 7 }) => {
    const resposta = await apiClient.get<Blob>(`${BASE}/pessoas/${id}/relatorio-pdf/`, {
      params: paramsPeriodo(periodo),
      responseType: "blob",
    });
    const url = URL.createObjectURL(resposta.data);
    const link = document.createElement("a");
    link.href = url;
    // Nome vem do servidor: Relatorio_<pessoa>_<período>.pdf
    const disposicao = String(resposta.headers?.["content-disposition"] ?? "");
    link.download = disposicao.match(/filename="?([^";]+)"?/)?.[1] ?? `relatorio_lwk_saude_${id}.pdf`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  },
  frequencia: async (id: number, periodo: PeriodoFc, agrupamento = 5, usoMedico = true) =>
    (await apiClient.get<VisaoFrequencia>(`${BASE}/pessoas/${id}/frequencia-cardiaca/`, { params: { ...paramsPeriodoFc(periodo), agrupamento, uso_medico: usoMedico ? "1" : "0" } })).data,
  frequenciaHistorico: async (id: number, periodo: PeriodoFc, extra: Record<string, string | number> = {}, usoMedico = true) =>
    (await apiClient.get<Paginado<HistoricoFc>>(`${BASE}/pessoas/${id}/frequencia-cardiaca/historico/`, { params: { ...paramsPeriodoFc(periodo), uso_medico: usoMedico ? "1" : "0", ...extra } })).data,
  frequenciaEpisodios: async (id: number, periodo: PeriodoFc, usoMedico = true) =>
    (await apiClient.get<{ criterios: string[]; episodios: EpisodioFc[] }>(`${BASE}/pessoas/${id}/frequencia-cardiaca/episodios/`, { params: { ...paramsPeriodoFc(periodo), uso_medico: usoMedico ? "1" : "0" } })).data,
  frequenciaSintomas: async (id: number, periodo: PeriodoFc) =>
    (await apiClient.get<{ declarados: SintomaFc[]; automaticos: AtividadeAutomaticaFc[] }>(`${BASE}/pessoas/${id}/frequencia-cardiaca/sintomas/`, { params: paramsPeriodoFc(periodo) })).data,
  registrarSintomaFc: async (id: number, dados: DadosSintomaFc) =>
    (await apiClient.post<SintomaFc>(`${BASE}/pessoas/${id}/frequencia-cardiaca/sintomas/`, dados)).data,
  corrigirSintomaFc: async (sintomaId: number, dados: Partial<DadosSintomaFc>) =>
    (await apiClient.patch<SintomaFc>(`${BASE}/sintomas-fc/${sintomaId}/`, dados)).data,
  frequenciaExames: async (id: number) => (await apiClient.get<ExameFc[]>(`${BASE}/pessoas/${id}/frequencia-cardiaca/exames/`)).data,
  anexarExameFc: async (id: number, dados: FormData) =>
    (await apiClient.post<ExameFc>(`${BASE}/pessoas/${id}/frequencia-cardiaca/exames/`, dados)).data,
  frequenciaDiagnostico: async (id: number, periodo: PeriodoFc, tecnico?: { grupo?: string; periodo?: string; desde?: string; ate?: string; pagina?: number }) =>
    (await apiClient.get<DiagnosticoFc>(`${BASE}/pessoas/${id}/frequencia-cardiaca/diagnostico/`, { params: { ...paramsPeriodoFc(periodo), grupo_tecnico: tecnico?.grupo, periodo_tecnico: tecnico?.periodo, desde_tecnico: tecnico?.desde, ate_tecnico: tecnico?.ate, pagina_tecnica: tecnico?.pagina } })).data,
  registrarComparacaoFc: async (id: number, dados: DadosComparacaoFc) =>
    (await apiClient.post<{ id: number }>(`${BASE}/pessoas/${id}/frequencia-cardiaca/diagnostico/`, dados)).data,
  frequenciaRelatorios: async (id: number) =>
    (await apiClient.get<RelatorioFcHistorico[]>(`${BASE}/pessoas/${id}/frequencia-cardiaca/relatorios/`)).data,
  baixarCsvFc: async (id: number, periodo: PeriodoFc, usoMedico = true) => {
    const resposta = await apiClient.get<Blob>(`${BASE}/pessoas/${id}/frequencia-cardiaca/csv/`, { params: { ...paramsPeriodoFc(periodo), uso_medico: usoMedico ? "1" : "0" }, responseType: "blob" });
    baixarBlob(resposta.data, "frequencia_cardiaca.csv");
  },
  baixarPdfFc: async (id: number, periodo: PeriodoFc, tipo: string, exames = false, usoMedico = true) => {
    const resposta = await apiClient.get<Blob>(`${BASE}/pessoas/${id}/frequencia-cardiaca/pdf/`, {
      params: { ...paramsPeriodoFc(periodo), tipo, exames: exames ? "1" : "0", uso_medico: usoMedico ? "1" : "0" },
      responseType: "blob",
    });
    const disposicao = String(resposta.headers?.["content-disposition"] ?? "");
    baixarBlob(resposta.data, disposicao.match(/filename="?([^";]+)"?/)?.[1] ?? `frequencia_cardiaca_${tipo}.pdf`);
  },
  baixarExameFc: async (exameId: number, nome: string) => {
    const resposta = await apiClient.get<Blob>(`${BASE}/exames-cardiacos/${exameId}/arquivo/`, { responseType: "blob" });
    baixarBlob(resposta.data, nome || "exame.pdf");
  },
  visualizarExameFc: async (exameId: number) => {
    const resposta = await apiClient.get<Blob>(`${BASE}/exames-cardiacos/${exameId}/arquivo/`, { params: { inline: "1" }, responseType: "blob" });
    const url = URL.createObjectURL(resposta.data);
    window.open(url, "_blank", "noopener,noreferrer");
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  },
  excluirExameFc: async (exameId: number) => {
    await apiClient.delete(`${BASE}/exames-cardiacos/${exameId}/arquivo/`);
  },
  baixarRelatorioFcGuardado: async (relatorioId: number, versao: number) => {
    const resposta = await apiClient.get<Blob>(`${BASE}/relatorios-fc/${relatorioId}/pdf/`, { responseType: "blob" });
    baixarBlob(resposta.data, `frequencia_cardiaca_v${versao}.pdf`);
  },
  usoRelogioFc: async (id: number) => (await apiClient.get<UsoRelogioFc>(`${BASE}/pessoas/${id}/frequencia-cardiaca/uso/`)).data,
  salvarUsoExclusivoFc: async (id: number, uso_exclusivo_desde: string | null) =>
    (await apiClient.patch<UsoRelogioFc>(`${BASE}/pessoas/${id}/frequencia-cardiaca/uso/`, { uso_exclusivo_desde })).data,
  excluirPeriodoFc: async (id: number, dados: { inicio: string; fim: string; motivo: string; observacoes?: string }) =>
    (await apiClient.post<UsoRelogioFc>(`${BASE}/pessoas/${id}/frequencia-cardiaca/uso/`, dados)).data,
  removerPeriodoExcluidoFc: async (periodoId: number) =>
    (await apiClient.delete<UsoRelogioFc>(`${BASE}/periodos-excluidos-fc/${periodoId}/`)).data,
  declararAtividadeFc: async (id: number, dados: { episodio_chave: string; atividade: string; momento?: string; observacoes?: string }) =>
    (await apiClient.post<{ id: number }>(`${BASE}/pessoas/${id}/frequencia-cardiaca/episodios/`, dados)).data,
};

function baixarBlob(blob: Blob, nome: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = nome;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}

export type VisaoFrequencia = {
  pessoa: PessoaSaude;
  periodo: { recorte: string; tipo: string; rotulo: string; desde_iso: string; ate_iso: string };
  limites: { minima: number; maxima: number };
  ultima: { bpm: number; em: string; recebido_em: string | null; origem: string; fonte: string; aparelho: string; desatualizada: boolean } | null;
  indicadores: {
    minimo: number | null; media: number | null; mediana: number | null; maximo: number | null;
    registros_originais: number; medicoes_validas: number; minutos_com_medicao: number; minutos_periodo: number;
    minutos_sem_medicao?: number; maior_lacuna_min?: number; criterio_lacuna?: string; cobertura_nota?: string; referencia_em?: string;
    acima_limite: number; abaixo_limite: number;
    fora_limite: number; percentual_fora: number; percentual_fora_nota: string;
    cobertura_percentual: number; lacunas_quantidade: number; lacunas_minutos: number;
    episodios: number; episodios_sustentados: number;
    episodios_isolados: number; maior_duracao_s: number;
    fc_sono: { minimo: number; media: number; mediana: number; maximo: number; n: number } | null;
    fc_exercicio: { minimo: number; media: number; mediana: number; maximo: number; n: number } | null;
    fc_repouso: null; atraso_mediano_min: number | null; atraso_maximo_min: number | null;
  };
  faixas: { chave: string; nome: string; quantidade: number; percentual: number }[];
  faixas_nota: string;
  tempo_em_faixa: { disponivel: boolean; motivo: string };
  serie: { em: string; valor: number | null; min: number | null; max: number | null; captura_em?: string | null; capturas?: string[]; recuperada?: boolean; consolidado?: boolean; agrupamento_min?: number }[];
  lacunas: { desde: string; ate: string; minutos: number }[];
  origens: { nome: string; registros: number }[];
  origens_serie?: { nome: string; registros: number }[];
  serie_nota?: string;
  qualidade: string;
  aviso: string;
  aviso_portador: string;
  criterios_episodio: string[];
  uso_relogio?: UsoRelogioFc;
  uso_medico?: boolean;
};

export type UsoRelogioFc = {
  uso_exclusivo_desde: string | null;
  periodos_excluidos: { id: number; inicio: string; fim: string; motivo: string; motivo_nome: string; observacoes: string; usuario?: string; criado_em?: string | null; desfeito_em?: string | null; desfeito_por?: string; ativo?: boolean }[];
  nota: string;
};

export type HistoricoFc = {
  id: number; em: string; bpm: number; bpm_min?: number | null; bpm_max?: number | null; situacao: string; fora_do_limite: boolean;
  origem: string; fonte: string; dispositivo: string; qualidade: string; atividade: string;
  recebido_em: string | null; atraso_min: number | null;
};

export type EpisodioFc = {
  chave: string; lado: string; tipo: string; inicio: string; ultima_alterada: string;
  recuperacao_em: string | null; recuperacao_bpm: number | null;
  minimo: number; media: number; maximo: number; quantidade: number; duracao_s: number;
  situacao: string; situacao_nome?: string; atividade: string; qualidade: string;
  atividade_automatica?: string; atividade_declarada?: string | null; atividade_declarada_chave?: string | null;
  tipo_nome?: string; duracao_texto?: string; sintomas_texto?: string;
  repouso_declarado?: boolean; duracao_nota?: string;
  sintomas: SintomaFc[]; alertas: { id: number; tipo: string; valor: string; em: string }[];
};

export type AtividadeAutomaticaFc = { tipo: string; nome: string; inicio: string | null; fim: string | null };

export type SintomaFc = {
  id: number; momento: string; atividade: string; atividade_nome: string;
  sintomas: string[]; sintomas_nomes: string[]; observacoes: string;
  origem_nome: string; episodio_chave: string;
  duracao_minutos?: number | null; usuario?: string; historico?: { em: string; usuario: string }[];
};

export type DadosSintomaFc = {
  momento: string; atividade: string; sintomas: string[]; observacoes: string;
  duracao_minutos?: number | ""; episodio_chave?: string;
  medicao_id?: number; alerta_id?: number;
};

export type ExameFc = {
  id: number; tipo: string; tipo_nome: string; titulo: string; realizado_em: string | null;
  observacoes: string; nome_arquivo: string; tem_arquivo: boolean; criado_em: string;
};

export type StatsOrigemFc = {
  nome: string; quantidade: number; minutos_com_medicao: number;
  intervalo_medio_s: number | null; intervalo_mediano_s: number | null; intervalo_maximo_s: number | null;
  intervalo_original?: { medio_s: number | null; mediano_s: number | null; maximo_s: number | null };
  intervalo_minutos?: { medio_s: number | null; mediano_s: number | null; maximo_s: number | null };
  minutos_sem_medicao?: number; nota_intervalo?: string;
  atraso_medio_min: number | null; atraso_mediano_min: number | null; atraso_p95_min: number | null; atraso_maximo_min: number | null;
  cobertura_percentual: number; qualidade: string; ultima_medicao: string | null;
  lacunas: { desde: string; ate: string; minutos: number }[];
};

export type DiagnosticoFc = {
  dispositivos: {
    tipo: string; modelo: string; nome: string; versao_app: string; ultimo_contato_em: string | null; ultima_medicao_em: string | null;
    informado_pelo_dispositivo?: {
      fabricante: string | null; modelo: string | null; sistema: string | null; versao_app: string | null; version_code: number | string | null;
      ultima_comunicacao: string | null;
      recursos?: { qualidade_oficial: string | null; permissao_fc: boolean | null; permissao_fundo: boolean | null; localizacao_permitida: boolean | null };
    };
    controle_interno?: { commit: string | null; compilado_em: string | null; instalado_ou_atualizado_em: string | null; ambiente: string | null; distribuicao: string | null; homologacao: string | null };
  }[];
  origens: Record<string, number>;
  por_origem?: { lwk_relogio: StatsOrigemFc; samsung_health: StatsOrigemFc };
  qualidade: string;
  qualidade_nota?: string;
  estado_relogio: { estado: string; rotulo: string; ultimo_contato_em?: string | null; desde?: string | null; bateria?: number | null; bateria_em?: string | null; bateria_atual?: boolean; rota?: string };
  historico_tecnico?: {
    itens: { id: string; grupo: string; titulo: string; efetivo: string | null; identificacao: string | null; recebido: string | null; origem: string }[];
    pagina: number; total_paginas: number; total: number; retencao_dias: number;
  };
  monitoramento?: {
    ultimo_contato_em: string | null; ultima_fc_medida_em: string | null; ultima_fc_bpm?: number | null; minutos_desde_ultima_fc?: number | null; ultima_fc_recebida_em: string | null;
    ultima_medicao_qualquer_em: string | null; ultima_medicao_qualquer_tipo: string | null;
    fila_pendente: number | null; fila_mais_antiga_em?: string | null; fila_atualizada_em?: string | null;
    fila_por_tipo?: Record<string, number> | null;
    fila_linhas?: number | null; fila_confirmadas_no_arquivo?: number | null;
    pulso: { no_pulso: boolean | null; em: string | null; desde: string | null; efetivo_em?: string | null; recebido_em?: string | null; atual?: boolean } | null;
    ultimo_callback_em?: string | null; registro_ok?: boolean | null; queda_disponivel?: boolean | null;
    watchdog?: Record<string, unknown> | null; ultima_tentativa_em?: string | null; ultima_tentativa_resultado?: string | null;
    diagnostico_recebido_em?: string | null; ultima_fc_no_aparelho_bpm?: number | null; situacao_fc?: string | null;
    ultima_fc_no_aparelho_em?: string | null;
    tempo_no_pulso_nota: string; nota_comunicacao: string;
    sincronizacao_limites?: {
      limites_servidor: { fc_minima: number; fc_maxima: number; versao: string; alterado_em: string };
      limites_relogio: { fc_minima: number | null; fc_maxima: number | null; versao: string | null; recebido_em: string | null; aplicado_em: string | null };
      versao: string; ultima_sincronizacao: string | null; situacao: string; situacao_rotulo: string;
      medicoes_pendentes: number | null; ultimo_envio_bem_sucedido: string | null;
      ultimo_429_em: string | null; bloqueios_recentes: number | null; retry_after_s?: number | null;
    };
  };
  ultima_fc: string | null;
  intervalo_medio_s?: number | null;
  intervalo_mediano_s: number | null;
  intervalo_maximo_s: number | null;
  intervalo_original?: { medio_s: number | null; mediano_s: number | null; maximo_s: number | null };
  intervalo_minutos?: { medio_s: number | null; mediano_s: number | null; maximo_s: number | null };
  nota_intervalo?: string;
  cobertura_percentual?: number;
  minutos_sem_medicao?: number;
  lacunas: { desde: string; ate: string; minutos: number }[];
  medicoes_invalidas: number;
  atraso_medio_min?: number | null;
  atraso_mediano_min: number | null;
  atraso_p95_min?: number | null;
  atraso_maximo_min: number | null;
  atraso_relogio_etapas?: {
    sensor_ate_app: { medio_min: number; mediano_min: number; maximo_min: number } | null;
    app_ate_envio: { medio_min: number; mediano_min: number; maximo_min: number } | null;
    envio_ate_servidor: { medio_min: number; mediano_min: number; maximo_min: number } | null;
    total: { medio_min: number; mediano_min: number; maximo_min: number } | null;
    nota: string;
  };
  alertas?: {
    id: number; tipo: string; valor: string; origem: string;
    medido_em: string | null; recebido_em: string | null; gerado_em: string | null;
    enviado_em: string | null; entregue_em: string | null; confirmado_em: string | null;
    atraso_medicao_recebimento_min: number | null; atraso_recebimento_alerta_min: number | null;
    atraso_alerta_envio_min: number | null; atraso_envio_entrega_min: number | null; atraso_entrega_confirmacao_min: number | null;
  }[];
  alertas_nota?: string;
  comparacoes: { id: number; momento: string; bpm_relogio: number | null; bpm_referencia: number; referencia: string; tipo_aparelho?: string; diferenca?: number | null; observacoes: string }[];
  aviso_comparacao: string;
  sensor_sdk: string;
  uso_relogio?: UsoRelogioFc;
};

export type DadosComparacaoFc = { momento: string; bpm_relogio?: number | ""; bpm_referencia: number; referencia: string; tipo_aparelho?: string; observacoes: string };

export type RelatorioFcHistorico = {
  id: number; tipo: string; recorte: string; desde: string; ate: string; versao: number; gerado_em: string; tem_arquivo: boolean;
};

export type ContatoAlerta = {
  id: number;
  nome: string;
  whatsapp: string;
  email: string;
  observacoes: string;
  ativo: boolean;
  pessoas: string[];
  vinculos: { pessoa_id: number; pessoa: string; ordem: number; whatsapp: boolean; email: boolean }[];
};

export type DadosContato = Partial<Pick<ContatoAlerta, "nome" | "whatsapp" | "email" | "observacoes" | "ativo">>;

export type DestinoAlerta = {
  contato_id: number;
  nome: string;
  whatsapp: string;
  email: string;
  ativo: boolean;
  ordem: number;
  por_whatsapp: boolean;
  por_email: boolean;
};

export type EnvioAlerta = { contato: string; canal: "whatsapp" | "email"; ok: boolean; erro: string; estado?: string; estado_nome?: string; tentativas?: number };

export type AlertaSaude = {
  categoria: "saude" | "seguranca" | "tecnico" | "informativo" | "teste";
  situacao: "enviado" | "parcial" | "falhou" | "sem_destino";
  recebido_em: string | null;
  id: number;
  pessoa_id: number;
  pessoa: string;
  tipo: string;
  tipo_nome: string;
  valor: string;
  medido_em: string | null;
  criado_em: string;
  envios: EnvioAlerta[];
  teste?: boolean;
};

export type Paginado<T> = { count: number; page: number; page_size: number; total_pages: number; results: T[] };

export type ConexaoWhatsApp = { connection_status?: string; whatsapp_connection_status?: string; connected_phone?: string };

export const AlertasAPI = {
  contatos: async () => (await apiClient.get<ContatoAlerta[]>(`${BASE}/contatos/`)).data,
  criarContato: async (dados: DadosContato) => (await apiClient.post<ContatoAlerta>(`${BASE}/contatos/`, dados)).data,
  salvarContato: async (id: number, dados: DadosContato) =>
    (await apiClient.patch<ContatoAlerta>(`${BASE}/contatos/${id}/`, dados)).data,
  excluirContato: async (id: number) => {
    await apiClient.delete(`${BASE}/contatos/${id}/`);
  },
  testarContato: async (id: number, canal: "whatsapp" | "email" | "ambos" = "ambos") =>
    (await apiClient.post<{ envios: EnvioAlerta[] }>(`${BASE}/contatos/${id}/teste/`, { canal })).data.envios,
  destinos: async (pessoaId: number) => (await apiClient.get<DestinoAlerta[]>(`${BASE}/pessoas/${pessoaId}/destinos/`)).data,
  salvarDestinos: async (pessoaId: number, destinos: Pick<DestinoAlerta, "contato_id" | "por_whatsapp" | "por_email">[]) =>
    (await apiClient.put<DestinoAlerta[]>(`${BASE}/pessoas/${pessoaId}/destinos/`, { destinos })).data,
  alertas: async (params: Record<string, string | number | undefined> = {}) =>
    (await apiClient.get<Paginado<AlertaSaude>>(`${BASE}/alertas/`, { params: { page_size: 30, ...params } })).data,
  /** Mesma API de WhatsApp da clínica e do CRM. */
  whatsapp: async () => (await apiClient.get<ConexaoWhatsApp>("/whatsapp/config/connection/")).data,
  configMensagem: async () => (await apiClient.get<ConfigMensagemSaude>(`${BASE}/configuracao-mensagem/`)).data,
  salvarConfigMensagem: async (dados: Partial<ConfigMensagemSaude>) =>
    (await apiClient.patch<ConfigMensagemSaude>(`${BASE}/configuracao-mensagem/`, dados)).data,
  mensagemReferencia: async () => (await apiClient.get<MensagemReferenciaSaude>(`${BASE}/mensagem-referencia/`)).data,
  enviarTesteMensagem: async (contatoId: number) =>
    (await apiClient.post<{ envios: EnvioAlerta[] }>(`${BASE}/mensagem-teste/`, { contato_id: contatoId, canal: "whatsapp" })).data.envios,
};

export type ConfigMensagemSaude = {
  mensagens_interativas: boolean;
  banner: boolean;
  somente_teste: boolean;
  banner_url: string;
};

export type MensagemReferenciaSaude = ConfigMensagemSaude & {
  texto: string;
  texto_botao: string;
  botoes: { displayText: string; url: string }[];
};

export function whatsappConectado(c: ConexaoWhatsApp | null): boolean {
  return (c?.connection_status || c?.whatsapp_connection_status) === "connected";
}

export function telefoneBonito(digitos: string): string {
  const d = digitos.startsWith("55") ? digitos.slice(2) : digitos;
  if (d.length === 11) return `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`;
  if (d.length === 10) return `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}`;
  return digitos;
}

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

/** Envio automático do relatório (por pessoa). */
export type EnvioRelatorio = {
  id: number;
  pessoa_id: number;
  ativo: boolean;
  periodicidade: "diario" | "semanal" | "mensal";
  dia_semana: number;
  dia_mes: number;
  hora: string;
  contatos: number[];
  por_whatsapp: boolean;
  por_email: boolean;
  indicadores: string[];
  agenda: string;
  proximo_envio: string | null;
  ultimo_envio: string | null;
  ultimo_resultado: EnvioAlerta[];
};
export type DadosEnvioRelatorio = Partial<
  Pick<EnvioRelatorio, "ativo" | "periodicidade" | "dia_semana" | "dia_mes" | "hora" | "contatos" | "por_whatsapp" | "por_email" | "indicadores">
>;

export const RelatorioAutoAPI = {
  listar: async (pessoaId: number) => (await apiClient.get<EnvioRelatorio[]>(`${BASE}/pessoas/${pessoaId}/envios-relatorio/`)).data,
  criar: async (pessoaId: number, dados: DadosEnvioRelatorio) =>
    (await apiClient.post<EnvioRelatorio>(`${BASE}/pessoas/${pessoaId}/envios-relatorio/`, dados)).data,
  salvar: async (id: number, dados: DadosEnvioRelatorio) => (await apiClient.patch<EnvioRelatorio>(`${BASE}/envios-relatorio/${id}/`, dados)).data,
  excluir: async (id: number) => {
    await apiClient.delete(`${BASE}/envios-relatorio/${id}/`);
  },
  enviarAgora: async (id: number) => (await apiClient.post<EnvioRelatorio>(`${BASE}/envios-relatorio/${id}/enviar-agora/`)).data,
};

/** Detalhe de um alerta (Etapa B): campos nulos = "Não registrado". */
export type EnvioDetalhe = {
  id: number;
  contato: string;
  canal: "whatsapp" | "email";
  destino: string;
  estado: string;
  estado_nome: string;
  tentativas: number;
  primeira_tentativa_em: string | null;
  ultima_tentativa_em: string | null;
  proxima_tentativa_em: string | null;
  provedor_id: string | null;
  erro: string | null;
  sequencia: number;
  reenvio_por: string | null;
  motivo_reenvio: string | null;
  mensagem: string | null;
  criado_em: string | null;
  enviado_em: string | null;
  entregue_em: string | null;
  lido_em: string | null;
};
export type AlertaDetalhe = {
  id: number;
  tipo: string;
  tipo_nome: string;
  categoria: AlertaSaude["categoria"];
  teste: boolean;
  pessoa_id: number;
  pessoa: string;
  valor: string | null;
  dispositivo: string | null;
  limites: { nome: string; valor: string | null }[] | null;
  medido_em: string | null;
  enviado_aparelho_em: string | null;
  recebido_em: string | null;
  criado_em: string;
  ocorrencia: {
    tipo: string;
    aberta_em: string | null;
    referencia_em: string | null;
    encerrada_em: string | null;
    situacao: "ativa" | "resolvida" | "registrada";
    encerrada_por: { valor: string; momento: string | null; recebido_em: string | null; origem: string } | null;
    atraso_s?: number | null;
    localizacao_enviada?: boolean;
  } | null;
  localizacao: {
    mapa?: string;
    endereco?: string;
    posicao_em?: string;
    precisao_m?: number;
    aparelho_local?: string;
    posicao_antiga?: boolean;
    /** Capturada mais de 5 min depois da ocorrência: a pessoa pode ter se deslocado. */
    posicao_depois?: boolean;
  } | null;
  mensagem: string;
  envios: EnvioDetalhe[];
  envios_antigos: EnvioAlerta[];
  linha_do_tempo: { etapa: string; em: string | null; fora_de_ordem?: boolean }[];
  horario_inconsistente: boolean;
  confirmacoes: {
    id: number;
    contato: string;
    criado_em: string;
    expira_em: string;
    revogado_em: string | null;
    acoes: { acao: string; nome: string; em: string }[];
  }[];
  pode_reenviar: { contato_id: number; nome: string; whatsapp: boolean; email: boolean }[];
  tempos: Record<
    "ocorrencia_ate_servidor" | "aparelho_ate_servidor" | "processamento" | "espera_na_fila" | "aceitacao_provedor" | "ate_entrega" | "ate_leitura" | "total_ate_entrega",
    number | null
  >;
};

export const AlertaDetalheAPI = {
  obter: async (id: number) => (await apiClient.get<AlertaDetalhe>(`${BASE}/alertas/${id}/`)).data,
  reenviar: async (id: number, dados: { contato_id: number; canais: string[]; motivo: string; aceitar_risco?: boolean }) =>
    (await apiClient.post<AlertaDetalhe>(`${BASE}/alertas/${id}/reenviar/`, dados)).data,
  revogarConfirmacao: async (id: number) => (await apiClient.post(`${BASE}/confirmacoes/${id}/revogar/`)).data,
};

export type RelatorioHistorico = {
  id: number;
  pessoa: string;
  origem: "automatico" | "manual" | "reenvio";
  tipo: string;
  desde: string;
  ate: string;
  indicadores: string[];
  gerado_em: string;
  usuario: string | null;
  reenvio_de: number | null;
  versao: number;
  versao_de: number | null;
  /** null = registro antigo, sem o PDF original guardado. */
  documento: { sha256: string; tamanho: number | null; gerado_em: string | null } | null;
  itens: {
    contato: string;
    canal: "whatsapp" | "email";
    destino: string;
    estado: string;
    estado_nome: string;
    tentativas: number;
    enviado_em: string | null;
    proxima_tentativa_em: string | null;
    erro: string | null;
  }[];
};

export const RelatorioHistoricoAPI = {
  listar: async (pessoaId: number) => (await apiClient.get<RelatorioHistorico[]>(`${BASE}/pessoas/${pessoaId}/relatorios-enviados/`)).data,
  reenviar: async (id: number) => (await apiClient.post<RelatorioHistorico>(`${BASE}/relatorios-enviados/${id}/reenviar/`)).data,
  novaVersao: async (id: number) => (await apiClient.post<RelatorioHistorico>(`${BASE}/relatorios-enviados/${id}/nova-versao/`)).data,
  /** Abre (ver) ou baixa o PDF gerado de novo com o mesmo período e indicadores. */
  pdf: async (id: number, ver: boolean): Promise<boolean> => {
    const resposta = await apiClient.get<Blob>(`${BASE}/relatorios-enviados/${id}/pdf/`, { params: ver ? { ver: 1 } : {}, responseType: "blob" });
    const original = String(resposta.headers?.["x-documento-original"] ?? "") === "sim";
    const url = URL.createObjectURL(resposta.data);
    if (ver) {
      window.open(url, "_blank", "noopener");
    } else {
      const disposicao = String(resposta.headers?.["content-disposition"] ?? "");
      const a = document.createElement("a");
      a.href = url;
      a.download = disposicao.match(/filename="?([^";]+)"?/)?.[1] ?? `relatorio_${id}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
    }
    setTimeout(() => URL.revokeObjectURL(url), 30000);
    return original;
  },
};
