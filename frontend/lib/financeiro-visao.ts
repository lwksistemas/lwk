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
  usuario_id?: number;
  opcoes: OpcaoVisao[];
  responsaveis: { id: number; nome: string; ativo: boolean }[];
  permissoes: Record<string, boolean>;
};

export type PessoaResponsavel = { id: number; nome: string; ativo: boolean };

export type OpcaoCadastroResponsavel = {
  valor: string;
  rotulo: string;
  nome: string;
  compartilhado: boolean;
  eu: boolean;
};

const CHAVE = "lwk_financeiro_visao";
export const EVENTO_VISAO = "lwk-financeiro-visao";

export function lerVisao(): VisaoFinanceira {
  if (typeof window === "undefined") return { visao: "minha" };
  try {
    const bruto = sessionStorage.getItem(CHAVE);
    if (!bruto) return { visao: "minha" };
    const lido = JSON.parse(bruto) as VisaoFinanceira;
    if (!lido?.visao || lido.visao === "compartilhada") return { visao: "minha" };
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

export type ItemResponsavel = {
  compartilhada?: boolean;
  compartilhado?: boolean;
  responsavel?: string;
  responsavel_usuario_id?: number | null;
};

export function combinaFiltroResponsavel(filtro: string, item: ItemResponsavel): boolean {
  if (!filtro) return true;
  const compartilhado = Boolean(item.compartilhada || item.compartilhado || item.responsavel === "Compartilhada");
  if (filtro === "compartilhada") return compartilhado;
  return !compartilhado && String(item.responsavel_usuario_id || "") === filtro;
}

export function iniciaisResponsavel(nome: string): string {
  const partes = nome.trim().split(/\s+/).filter(Boolean);
  if (partes.length === 0) return "?";
  if (partes.length === 1) return partes[0].slice(0, 2).toLocaleUpperCase("pt-BR");
  return `${partes[0][0]}${partes[partes.length - 1][0]}`.toLocaleUpperCase("pt-BR");
}

export function sugerirTitular(titular: string, titularManual: boolean, compartilhado: boolean, nome: string): string {
  if (compartilhado || titularManual || titular.trim()) return titular;
  return nome.trim();
}

export function opcoesCadastroResponsavel({
  usuarioId,
  nomeUsuario,
  pessoas,
  permissoes,
  atualId,
  atualCompartilhado,
}: {
  usuarioId: number;
  nomeUsuario: string;
  pessoas: PessoaResponsavel[];
  permissoes: Record<string, boolean>;
  atualId?: string;
  atualCompartilhado?: boolean;
}): OpcaoCadastroResponsavel[] {
  const podeOutros = Boolean(permissoes.editar_outros || permissoes.gerenciar_adequacao);
  const podeCompartilhada = Boolean(permissoes.ver_compartilhados || permissoes.editar_outros || permissoes.gerenciar_adequacao);
  const eu = pessoas.find((pessoa) => pessoa.id === usuarioId);
  const nomeEu = (eu?.nome || nomeUsuario || "Eu").trim();
  const opcoes: OpcaoCadastroResponsavel[] = [{
    valor: String(usuarioId),
    rotulo: `${nomeEu} (Eu)`,
    nome: nomeEu,
    compartilhado: false,
    eu: true,
  }];
  for (const pessoa of pessoas) {
    if (pessoa.id === usuarioId) continue;
    const atual = String(pessoa.id) === String(atualId || "");
    if (!pessoa.ativo && !atual) continue;
    if (!podeOutros && !atual) continue;
    opcoes.push({
      valor: String(pessoa.id),
      rotulo: `${pessoa.nome}${pessoa.ativo ? "" : " (inativo)"}`,
      nome: pessoa.nome,
      compartilhado: false,
      eu: false,
    });
  }
  if (podeCompartilhada || atualCompartilhado) {
    opcoes.push({
      valor: "compartilhada",
      rotulo: "Compartilhada — Família",
      nome: "",
      compartilhado: true,
      eu: false,
    });
  }
  return opcoes;
}

export function opcoesFiltroResponsavel(itens: ItemResponsavel[]): { valor: string; rotulo: string }[] {
  const opcoes = [{ valor: "", rotulo: "Todos" }];
  const vistos = new Set<string>();
  for (const item of itens) {
    if (item.compartilhada || item.compartilhado || item.responsavel === "Compartilhada") {
      if (!vistos.has("compartilhada")) {
        vistos.add("compartilhada");
        opcoes.push({ valor: "compartilhada", rotulo: "Compartilhada — Família" });
      }
      continue;
    }
    const id = item.responsavel_usuario_id ? String(item.responsavel_usuario_id) : "";
    if (!id || vistos.has(id)) continue;
    vistos.add(id);
    opcoes.push({ valor: id, rotulo: item.responsavel || id });
  }
  return opcoes;
}
