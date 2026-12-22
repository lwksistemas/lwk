export type VisaoFinanceira = {
  visao: string;
  responsavel_id?: string;
};

export type OpcaoVisao = {
  id: string;
  rotulo: string;
  responsavel_id?: number;
};

export type EuVisao = {
  padrao: string;
  opcoes: OpcaoVisao[];
  responsaveis: { id: number; nome: string; ativo: boolean }[];
  permissoes: Record<string, boolean>;
};

const CHAVE = "lwk_financeiro_visao";
export const EVENTO_VISAO = "lwk-financeiro-visao";

export function lerVisao(): VisaoFinanceira {
  if (typeof window === "undefined") return { visao: "minha" };
  try {
    const bruto = sessionStorage.getItem(CHAVE);
    if (!bruto) return { visao: "minha" };
    const lido = JSON.parse(bruto) as VisaoFinanceira;
    if (!lido?.visao) return { visao: "minha" };
    return lido;
  } catch {
    return { visao: "minha" };
  }
}

export function gravarVisao(visao: VisaoFinanceira) {
  if (typeof window === "undefined") return;
  sessionStorage.setItem(CHAVE, JSON.stringify(visao));
  window.dispatchEvent(new Event(EVENTO_VISAO));
}

export function limparVisao() {
  if (typeof window === "undefined") return;
  sessionStorage.removeItem(CHAVE);
}

export function paramsVisao(): Record<string, string> {
  const atual = lerVisao();
  if (atual.visao.startsWith("outro:") || atual.visao === "outro") {
    return { visao: "outro", responsavel_id: atual.responsavel_id || atual.visao.split(":")[1] || "" };
  }
  return { visao: atual.visao || "minha" };
}

export function idOpcao(visao: VisaoFinanceira): string {
  if (visao.visao === "outro" && visao.responsavel_id) return `outro:${visao.responsavel_id}`;
  return visao.visao || "minha";
}
