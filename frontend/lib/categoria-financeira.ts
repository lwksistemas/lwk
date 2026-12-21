export type TipoCategoria = "receita" | "despesa";

export type Subcategoria = {
  id: number;
  nome: string;
  tipo: TipoCategoria;
  tipo_rotulo: string;
  cor: string;
  icone: string;
  descricao: string;
  ativa: boolean;
  pai_id: number;
  pode_excluir: boolean;
  motivo_bloqueio: string;
};

export type CategoriaFinanceira = {
  id: number;
  nome: string;
  tipo: TipoCategoria;
  tipo_rotulo: string;
  cor: string;
  icone: string;
  descricao: string;
  ativa: boolean;
  pai_id: number | null;
  pode_excluir: boolean;
  pode_mudar_tipo: boolean;
  motivo_bloqueio: string;
  subcategorias: Subcategoria[];
};

export type ResumoCategorias = {
  total: number;
  receitas: number;
  despesas: number;
  inativas: number;
  categorias: CategoriaFinanceira[];
};

export type SugestaoSub = { chave: string; nome: string; existente: boolean };
export type SugestaoCategoria = {
  chave: string;
  nome: string;
  tipo: TipoCategoria;
  cor: string;
  icone: string;
  existente: boolean;
  categoria_id: number | null;
  subcategorias: SugestaoSub[];
};

export const CORES_CATEGORIA = [
  ["#0B1F3A", "Marinho"],
  ["#16A34A", "Verde"],
  ["#0E7490", "Azul"],
  ["#7C3AED", "Roxo"],
  ["#BE123C", "Vermelho"],
  ["#EA580C", "Laranja"],
  ["#0F766E", "Verde-água"],
  ["#1D4ED8", "Azul-royal"],
  ["#64748B", "Cinza"],
] as const;

export const ICONES_CATEGORIA = [
  ["casa", "Casa"],
  ["compras", "Compras"],
  ["mercado", "Mercado"],
  ["restaurante", "Refeição"],
  ["carro", "Transporte"],
  ["saude", "Saúde"],
  ["farmacia", "Farmácia"],
  ["educacao", "Educação"],
  ["contas", "Contas"],
  ["energia", "Energia"],
  ["agua", "Água"],
  ["internet", "Internet"],
  ["trabalho", "Trabalho"],
  ["grafico", "Rendimento"],
  ["renda", "Renda extra"],
  ["doc", "Documento"],
  ["filhos", "Filhos"],
  ["pessoal", "Pessoa"],
  ["lazer", "Lazer"],
  ["viagem", "Viagem"],
  ["assinatura", "Assinatura"],
  ["pet", "Animal"],
  ["presente", "Presente"],
  ["doacao", "Doação"],
  ["financeiro", "Financeiro"],
  ["banco", "Banco"],
  ["imposto", "Imposto"],
  ["seguro", "Proteção"],
  ["folha", "Equipe"],
  ["fornecedor", "Fornecedor"],
] as const;

export function fraseCategorias(perfil: string): string {
  if (perfil === "pessoal") return "Organize as receitas e despesas do seu dia a dia.";
  if (perfil === "empresarial") return "Organize as receitas e despesas da sua empresa.";
  return "Organize as receitas e despesas da sua família.";
}

export function nomeCategoria(valor: string): string {
  return valor.trim().replace(/\s+/g, " ");
}

export function indicadoresDe(categorias: CategoriaFinanceira[]) {
  return {
    total: categorias.length,
    receitas: categorias.filter((item) => item.tipo === "receita" && item.ativa).length,
    despesas: categorias.filter((item) => item.tipo === "despesa" && item.ativa).length,
    inativas: categorias.filter((item) => !item.ativa).length,
  };
}

export function idsExpandidosPelaBusca(categorias: CategoriaFinanceira[], termo: string): number[] {
  const busca = nomeCategoria(termo).toLocaleLowerCase("pt-BR");
  if (!busca) return [];
  return categorias
    .filter((item) => item.subcategorias.some((sub) => sub.nome.toLocaleLowerCase("pt-BR").includes(busca)))
    .map((item) => item.id);
}

export function contagemSelecao(itens: SugestaoCategoria[], selecao: Record<string, string[]>) {
  const resumo = resumoImportacao(itens, selecao);
  return { categorias: resumo.categoriasNovas.length, subcategorias: resumo.subcategoriasNovas.length };
}

export function filtrarCategorias(
  categorias: CategoriaFinanceira[],
  termo: string,
  tipo: string,
  situacao: string,
): CategoriaFinanceira[] {
  const busca = nomeCategoria(termo).toLocaleLowerCase("pt-BR");
  return categorias.filter((item) => {
    if (tipo && item.tipo !== tipo) return false;
    if (situacao === "ativas" && !item.ativa) return false;
    if (situacao === "inativas" && item.ativa) return false;
    if (!busca) return true;
    const textos = [item.nome, item.descricao, ...item.subcategorias.map((sub) => sub.nome)];
    return textos.some((texto) => texto.toLocaleLowerCase("pt-BR").includes(busca));
  });
}

export function selecaoInicial(itens: SugestaoCategoria[]): Record<string, string[]> {
  const selecao: Record<string, string[]> = {};
  for (const item of itens) {
    const novas = item.subcategorias.filter((sub) => !sub.existente).map((sub) => sub.chave);
    if (!item.existente) selecao[item.chave] = item.subcategorias.map((sub) => sub.chave);
    else if (novas.length) selecao[item.chave] = novas;
  }
  return selecao;
}

export function resumoImportacao(itens: SugestaoCategoria[], selecao: Record<string, string[]>) {
  const categoriasNovas: string[] = [];
  const subcategoriasNovas: { categoria: string; nome: string }[] = [];
  const preservadas: string[] = [];
  for (const item of itens) {
    if (!(item.chave in selecao)) continue;
    const escolhidas = new Set(selecao[item.chave] || []);
    if (item.existente) preservadas.push(item.nome);
    else categoriasNovas.push(item.nome);
    for (const sub of item.subcategorias) {
      if (!escolhidas.has(sub.chave)) continue;
      if (sub.existente) preservadas.push(`${item.nome} · ${sub.nome}`);
      else subcategoriasNovas.push({ categoria: item.nome, nome: sub.nome });
    }
  }
  return {
    categoriasNovas,
    subcategoriasNovas,
    preservadas,
    total: categoriasNovas.length + subcategoriasNovas.length,
  };
}

export function disponibilidadeImportacao(itens: SugestaoCategoria[]) {
  let categorias = 0;
  let subcategorias = 0;
  for (const item of itens) {
    if (!item.existente) categorias += 1;
    subcategorias += item.subcategorias.filter((sub) => !sub.existente).length;
  }
  return { categorias, subcategorias, completa: itens.length > 0 && categorias === 0 && subcategorias === 0 };
}

export function payloadImportacao(selecao: Record<string, string[]>) {
  return Object.entries(selecao).map(([chave, subcategorias]) => ({ chave, subcategorias }));
}
