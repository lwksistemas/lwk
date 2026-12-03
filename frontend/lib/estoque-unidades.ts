/** Unidades de medida do estoque clínico — seletor e equivalências. */

export type EstoqueUnidadeOpcao = {
  /** Valor persistido no cadastro (exceto "outra"). */
  value: string;
  label: string;
  /** Abreviação exibida entre parênteses. */
  sigla: string;
};

export const ESTOQUE_UNIDADE_OUTRA = "__outra__";

export const ESTOQUE_UNIDADES_PADRAO: EstoqueUnidadeOpcao[] = [
  { value: "unidade", label: "Unidade", sigla: "UN" },
  { value: "peca", label: "Peça", sigla: "PC" },
  { value: "ml", label: "Mililitro", sigla: "mL" },
  { value: "l", label: "Litro", sigla: "L" },
  { value: "mg", label: "Miligrama", sigla: "mg" },
  { value: "g", label: "Grama", sigla: "g" },
  { value: "kg", label: "Quilograma", sigla: "kg" },
  { value: "ui", label: "Unidade Internacional", sigla: "UI" },
  { value: "ampola", label: "Ampola", sigla: "AMP" },
  { value: "frasco", label: "Frasco", sigla: "FR" },
  { value: "frasco-ampola", label: "Frasco-ampola", sigla: "FA" },
  { value: "caixa", label: "Caixa", sigla: "CX" },
  { value: "pacote", label: "Pacote", sigla: "PCT" },
  { value: "kit", label: "Kit", sigla: "KIT" },
  { value: "comprimido", label: "Comprimido", sigla: "COMP" },
  { value: "capsula", label: "Cápsula", sigla: "CAP" },
  { value: "bisnaga", label: "Bisnaga", sigla: "BIS" },
  { value: "rolo", label: "Rolo", sigla: "RL" },
  { value: "par", label: "Par", sigla: "PAR" },
];

/** Aliases → valor canônico (só para equivalência; não reescreve o banco). */
const ALIASES: Record<string, string> = {
  unidade: "unidade",
  un: "unidade",
  und: "unidade",
  "un.": "unidade",
  u: "unidade",
  peca: "peca",
  peça: "peca",
  pc: "peca",
  pç: "peca",
  ml: "ml",
  mililitro: "ml",
  mililitros: "ml",
  l: "l",
  litro: "l",
  litros: "l",
  mg: "mg",
  miligrama: "mg",
  miligramas: "mg",
  g: "g",
  grama: "g",
  gramas: "g",
  kg: "kg",
  quilograma: "kg",
  quilogramas: "kg",
  ui: "ui",
  ampola: "ampola",
  amp: "ampola",
  ampolas: "ampola",
  frasco: "frasco",
  fr: "frasco",
  frascos: "frasco",
  "frasco-ampola": "frasco-ampola",
  "frasco ampola": "frasco-ampola",
  fa: "frasco-ampola",
  caixa: "caixa",
  cx: "caixa",
  pacote: "pacote",
  pct: "pacote",
  kit: "kit",
  comprimido: "comprimido",
  comp: "comprimido",
  capsula: "capsula",
  cápsula: "capsula",
  cap: "capsula",
  bisnaga: "bisnaga",
  bis: "bisnaga",
  rolo: "rolo",
  rl: "rolo",
  par: "par",
};

export function normalizarUnidadeKey(raw: string | null | undefined): string {
  return (raw || "")
    .trim()
    .toLowerCase()
    .normalize("NFD")
    .replace(/\p{M}/gu, "");
}

/** Família canônica se houver alias; senão string vazia. */
export function familiaUnidade(raw: string | null | undefined): string {
  const key = normalizarUnidadeKey(raw);
  if (!key) return "";
  return ALIASES[key] || "";
}

export function unidadesEquivalentes(a: string, b: string): boolean {
  const fa = familiaUnidade(a);
  const fb = familiaUnidade(b);
  if (fa && fb) return fa === fb;
  return normalizarUnidadeKey(a) === normalizarUnidadeKey(b);
}

export function labelUnidadeOpcao(op: EstoqueUnidadeOpcao): string {
  return `${op.label} (${op.sigla})`;
}

/**
 * Resolve valor salvo → opção do seletor.
 * Se não bater com o catálogo, usa "Outra" + texto customizado.
 */
export function resolverSeletorUnidade(salvo: string | null | undefined): {
  selectValue: string;
  custom: string;
} {
  const raw = (salvo || "").trim();
  if (!raw) {
    return { selectValue: "unidade", custom: "" };
  }
  const familia = familiaUnidade(raw);
  if (familia) {
    const known = ESTOQUE_UNIDADES_PADRAO.find((o) => o.value === familia);
    if (known) return { selectValue: known.value, custom: "" };
  }
  const exact = ESTOQUE_UNIDADES_PADRAO.find(
    (o) => normalizarUnidadeKey(o.value) === normalizarUnidadeKey(raw),
  );
  if (exact) return { selectValue: exact.value, custom: "" };
  return { selectValue: ESTOQUE_UNIDADE_OUTRA, custom: raw };
}

export function valorPersistirUnidade(selectValue: string, custom: string): string {
  if (selectValue === ESTOQUE_UNIDADE_OUTRA) {
    return (custom || "").trim().slice(0, 30) || "unidade";
  }
  return selectValue.slice(0, 30);
}

/** @deprecated Preferir ESTOQUE_UNIDADES_PADRAO — mantido para imports legados. */
export const ESTOQUE_UNIDADES_MEDIDA = ESTOQUE_UNIDADES_PADRAO.map((o) => o.value);
