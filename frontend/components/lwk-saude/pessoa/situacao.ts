import {
  Activity,
  Droplet,
  Dumbbell,
  Footprints,
  Gauge,
  Heart,
  HeartPulse,
  Moon,
  Thermometer,
  Wind,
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
];

export const TODOS = [...PRINCIPAIS, ...SECUNDARIOS];

/** Até quanto tempo uma medição conta como recente, por tipo (o sono é uma vez por noite). */
const RECENTE_MIN: Record<string, number> = { sono: 24 * 60, passos: 6 * 60, exercicio: 7 * 24 * 60 };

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
