import type { LucideIcon } from "lucide-react";
import {
  Activity,
  Camera,
  ClipboardList,
  FileCheck,
  FileText,
  FlaskConical,
  FolderOpen,
  Pill,
  Receipt,
  Wallet,
} from "lucide-react";

/** Mapeamento de tab para seção da API (resumo, fotos, atendimento e financeiro são só front). */
export type ProntuarioTabId =
  | "resumo"
  | "fotos"
  | "receituario"
  | "pedido_exame"
  | "atestado"
  | "orcamentos"
  | "atendimento"
  | "financeiro"
  | "anamnese"
  | "evolucao";

export type ProntuarioDocTabId = Exclude<
  ProntuarioTabId,
  "resumo" | "fotos" | "orcamentos" | "atendimento" | "financeiro" | "anamnese" | "evolucao"
>;

export interface ProntuarioTabDef {
  id: ProntuarioTabId;
  label: string;
  icon: LucideIcon;
}

export const PRONTUARIO_TABS: ProntuarioTabDef[] = [
  { id: "resumo", label: "Resumo", icon: ClipboardList },
  { id: "fotos", label: "Fotos", icon: Camera },
  { id: "receituario", label: "Receitas", icon: Pill },
  { id: "pedido_exame", label: "Exames", icon: FlaskConical }, // pedidos + análises de resultado
  { id: "atestado", label: "Atestados", icon: FileCheck },
  { id: "orcamentos", label: "Orçamentos", icon: Receipt },
  { id: "atendimento", label: "Atendimento", icon: FolderOpen },
  { id: "financeiro", label: "Financeiro", icon: Wallet },
  { id: "anamnese", label: "Anamnese", icon: FileText },
  { id: "evolucao", label: "Evolução", icon: Activity },
];

export const ANAMNESE_DISPLAY_FIELDS = [
  { key: "queixa_principal", label: "Queixa Principal" },
  { key: "historico_medico", label: "Histórico Médico" },
  { key: "medicamentos_uso", label: "Medicamentos em Uso" },
  { key: "alergias", label: "Alergias" },
  { key: "condicoes_clinicas", label: "Condições clínicas / contraindicações" },
  { key: "tipo_pele", label: "Tipo de Pele" },
  { key: "pressao_arterial", label: "Pressão arterial" },
  { key: "peso", label: "Peso" },
  { key: "altura", label: "Altura" },
  { key: "observacoes", label: "Observações" },
] as const;
