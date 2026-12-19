import type { EstadoRelogio } from "@/lib/lwk-saude-api";
import {
  Activity,
  ArrowUp,
  Droplet,
  Dumbbell,
  Flame,
  Footprints,
  Gauge,
  Heart,
  HeartPulse,
  Moon,
  Mountain,
  Route,
  Ruler,
  Scale,
  TestTube,
  Thermometer,
  Wind,
  Zap,
  type LucideIcon,
} from "lucide-react";

/** Configuração visual de cada indicador (mesmas chaves do backend). */
export type Indicador = { tipo: string; nome: string; curto: string; icone: LucideIcon; cor: string; fundo: string };

export const PRINCIPAIS: Indicador[] = [
  { tipo: "frequencia_cardiaca", nome: "Frequência cardíaca", curto: "Freq. cardíaca", icone: Heart, cor: "#DC2626", fundo: "#FEF2F2" },
  { tipo: "spo2", nome: "Oxigenação (SpO2)", curto: "Oxigenação (SpO2)", icone: Droplet, cor: "#0284C7", fundo: "#F0F9FF" },
  { tipo: "pressao", nome: "Pressão arterial", curto: "Pressão arterial", icone: Gauge, cor: "#059669", fundo: "#ECFDF5" },
  { tipo: "respiracao", nome: "Frequência respiratória", curto: "Respiração", icone: Wind, cor: "#0891B2", fundo: "#ECFEFF" },
  { tipo: "sono", nome: "Sono", curto: "Sono", icone: Moon, cor: "#6366F1", fundo: "#EEF2FF" },
  { tipo: "passos", nome: "Passos", curto: "Passos", icone: Footprints, cor: "#16A34A", fundo: "#F0FDF4" },
];

export const SECUNDARIOS: Indicador[] = [
  { tipo: "fc_repouso", nome: "FC em repouso", curto: "FC em repouso", icone: HeartPulse, cor: "#DC2626", fundo: "#FEF2F2" },
  { tipo: "hrv", nome: "Variabilidade da FC (HRV)", curto: "HRV", icone: Activity, cor: "#9333EA", fundo: "#FAF5FF" },
  { tipo: "temp_pele", nome: "Temperatura da pele", curto: "Temp. da pele", icone: Thermometer, cor: "#EA580C", fundo: "#FFF7ED" },
  { tipo: "temp_corporal", nome: "Temperatura corporal", curto: "Temp. corporal", icone: Thermometer, cor: "#EA580C", fundo: "#FFF7ED" },
  { tipo: "exercicio", nome: "Exercício", curto: "Exercício", icone: Dumbbell, cor: "#CA8A04", fundo: "#FEFCE8" },
  { tipo: "calorias", nome: "Calorias", curto: "Calorias", icone: Flame, cor: "#B45309", fundo: "#FFFBEB" },
  { tipo: "calorias_ativas", nome: "Calorias ativas", curto: "Calorias ativas", icone: Zap, cor: "#C2410C", fundo: "#FFF7ED" },
  { tipo: "distancia", nome: "Distância", curto: "Distância", icone: Route, cor: "#155E75", fundo: "#ECFEFF" },
  { tipo: "andares", nome: "Andares", curto: "Andares", icone: ArrowUp, cor: "#7C3AED", fundo: "#F5F3FF" },
  { tipo: "elevacao", nome: "Elevação", curto: "Elevação", icone: Mountain, cor: "#0F766E", fundo: "#F0FDFA" },
  { tipo: "vo2", nome: "VO₂ máx", curto: "VO₂ máx", icone: Activity, cor: "#0369A1", fundo: "#F0F9FF" },
  { tipo: "peso", nome: "Peso", curto: "Peso", icone: Scale, cor: "#0F766E", fundo: "#F0FDFA" },
  { tipo: "gordura", nome: "Gordura corporal", curto: "Gordura", icone: Scale, cor: "#B45309", fundo: "#FFFBEB" },
  { tipo: "metabolismo", nome: "Metabolismo basal", curto: "Metabolismo", icone: Flame, cor: "#7C3AED", fundo: "#F5F3FF" },
  { tipo: "glicemia", nome: "Glicemia", curto: "Glicemia", icone: TestTube, cor: "#BE123C", fundo: "#FFF1F2" },
  { tipo: "altura", nome: "Altura", curto: "Altura", icone: Ruler, cor: "#155E75", fundo: "#ECFEFF" },
];

export const TODOS = [...PRINCIPAIS, ...SECUNDARIOS];

/** Até quanto tempo uma medição conta como recente, por tipo (o sono é uma vez por noite). */
const RECENTE_MIN: Record<string, number> = {
  sono: 24 * 60,
  passos: 6 * 60,
  calorias: 6 * 60,
  calorias_ativas: 6 * 60,
  distancia: 6 * 60,
  andares: 6 * 60,
  elevacao: 6 * 60,
  exercicio: 7 * 24 * 60,
  peso: 14 * 24 * 60,
  gordura: 14 * 24 * 60,
  metabolismo: 14 * 24 * 60,
  altura: 30 * 24 * 60,
  vo2: 7 * 24 * 60,
  glicemia: 24 * 60,
};

export type Frescor = "recente" | "antiga" | "sem_dados";

export function frescor(tipo: string, em: string | null | undefined): Frescor {
  if (!em) return "sem_dados";
  const minutos = (Date.now() - new Date(em).getTime()) / 60000;
  return minutos <= (RECENTE_MIN[tipo] ?? 2 * 60) ? "recente" : "antiga";
}

/** "hoje 14:05", "ontem 22:10" ou "10/12 08:00". */
export function quando(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  const hoje = new Date();
  const ontem = new Date();
  ontem.setDate(hoje.getDate() - 1);
  const hora = d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  if (d.toDateString() === hoje.toDateString()) return `hoje ${hora}`;
  if (d.toDateString() === ontem.toDateString()) return `ontem ${hora}`;
  return `${d.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" })} ${hora}`;
}

export type Situacao = { texto: string; cor: string; fundo: string };

export const SITUACAO = {
  ok: { cor: "#047857", fundo: "#D1FAE5" },
  atencao: { cor: "#B45309", fundo: "#FEF3C7" },
  erro: { cor: "#B91C1C", fundo: "#FEE2E2" },
  neutro: { cor: "#4B5563", fundo: "#F3F4F6" },
};

const HORA_MS = 60 * 60 * 1000;

function idadeMs(iso: string | null | undefined) {
  return iso ? Date.now() - new Date(iso).getTime() : Infinity;
}

export type EstadoSituacao = { texto: string; detalhe: string; tipo: keyof typeof SITUACAO };

/**
 * Situação geral da pessoa. Celular comunicando não quer dizer que o relógio esteja medindo:
 * "Em dia" só quando os dois estão recentes.
 */
/** O card do relógio já sabe disso. O selo do topo usa o mesmo estado, senão “Em dia” convive com “fora do pulso”. */
const PELO_RELOGIO: Record<Exclude<EstadoRelogio, "ativo" | "sem_relogio">, EstadoSituacao> = {
  fora_do_pulso: {
    texto: "Fora do pulso",
    detalhe: "O relógio não está no pulso. A frequência mostrada é a última leitura, não o momento atual.",
    tipo: "atencao",
  },
  carregando: {
    texto: "Relógio carregando",
    detalhe: "No carregador o relógio não mede.",
    tipo: "atencao",
  },
  sem_comunicacao: {
    texto: "Relógio sem comunicação",
    detalhe: "O relógio não fala com o servidor.",
    tipo: "erro",
  },
  sem_medicoes: {
    texto: "Sem medições",
    detalhe: "O relógio comunica, mas não envia medições recentes.",
    tipo: "atencao",
  },
  desconhecido: {
    texto: "Estado desconhecido",
    detalhe: "Ainda não há dados suficientes para saber a situação do relógio.",
    tipo: "atencao",
  },
};

export function situacaoMonitoramento(p: {
  ativo: boolean;
  pareado: boolean;
  ultimo_contato: string | null;
  ultima_do_relogio: string | null;
  sem_medicao_horas: number;
  tem_celular?: boolean;
  relogio_direto?: boolean;
  /** Estado calculado no servidor. Sem ele, vale só comunicação e idade da última medição. */
  estado_relogio?: EstadoRelogio | null;
}): EstadoSituacao {
  if (!p.ativo) return { texto: "Desativado", detalhe: "Monitoramento desligado no cadastro.", tipo: "neutro" };
  if (!p.pareado) return { texto: "Sem aparelho pareado", detalhe: "Pareie o celular (QR code) ou o relógio (código).", tipo: "atencao" };
  // Quem fala com o servidor: celular, relógio direto ou os dois.
  const quem = p.relogio_direto && p.tem_celular === false ? "O relógio" : p.relogio_direto ? "O celular e o relógio" : "O celular";
  if (idadeMs(p.ultimo_contato) > HORA_MS) return { texto: "Sem comunicação", detalhe: `${quem} não fala com o servidor há mais de 1 hora.`, tipo: "erro" };
  if (p.estado_relogio && p.estado_relogio !== "ativo" && p.estado_relogio !== "sem_relogio") return PELO_RELOGIO[p.estado_relogio];
  const limite = (p.sem_medicao_horas || 2) * HORA_MS;
  if (!p.ultima_do_relogio) return { texto: "Parcial", detalhe: "Comunicando, sem medições do relógio.", tipo: "atencao" };
  if (idadeMs(p.ultima_do_relogio) > limite) return { texto: "Desatualizado", detalhe: "Comunicando, relógio sem medições recentes.", tipo: "atencao" };
  const via = p.relogio_direto ? "Relógio enviando direto pelo Wi-Fi" : "Celular comunicando";
  return { texto: "Em dia", detalhe: `${via} e medições recentes do relógio.`, tipo: "ok" };
}

export function situacaoCelularDispositivo(d: { ultimo_contato_em: string | null }): EstadoSituacao {
  if (!d.ultimo_contato_em) return { texto: "Aguardando comunicação", detalhe: "Ainda não falou com o servidor.", tipo: "neutro" };
  if (idadeMs(d.ultimo_contato_em) > HORA_MS) return { texto: "Sem comunicação", detalhe: "Mais de 1 hora sem falar com o servidor.", tipo: "erro" };
  return { texto: "Comunicando", detalhe: "Falou com o servidor na última hora.", tipo: "ok" };
}

/** Relógio: separa comunicação direta (app LWK no relógio) de medições que chegam pelo Health Connect. */
export function situacaoRelogioDispositivo(
  d: { bateria_relogio: number | null; bateria_relogio_em: string | null } | undefined,
  ultimaDoRelogio: string | null,
  semMedirHoras: number,
  direto?: { ultimo_contato_em: string | null },
): EstadoSituacao {
  if (direto) {
    if (idadeMs(direto.ultimo_contato_em) <= HORA_MS) return { texto: "Envio direto", detalhe: "O relógio envia pelo Wi-Fi/4G, sem passar pelo celular.", tipo: "ok" };
    return { texto: "Sem comunicação", detalhe: "O relógio não envia há mais de 1 hora (bateria, Wi-Fi ou fora do pulso).", tipo: "erro" };
  }
  const direta = Boolean(d?.bateria_relogio_em) && idadeMs(d?.bateria_relogio_em) <= HORA_MS;
  const limite = (semMedirHoras || 2) * HORA_MS;
  if (direta) return { texto: "Comunicação direta", detalhe: "O app LWK Saúde do relógio falou na última hora.", tipo: "ok" };
  if (ultimaDoRelogio && idadeMs(ultimaDoRelogio) <= limite) return { texto: "Medições via Health Connect", detalhe: "Sem comunicação direta; as medições chegam pelo app do fabricante.", tipo: "ok" };
  if (ultimaDoRelogio) return { texto: "Dados desatualizados", detalhe: "A última medição do relógio é antiga.", tipo: "atencao" };
  return { texto: "Sem comunicação confirmada", detalhe: "Nenhuma medição do relógio e sem comunicação direta.", tipo: "neutro" };
}
