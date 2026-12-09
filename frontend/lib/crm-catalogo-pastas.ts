export interface PastaCatalogo {
  id: number;
  nome: string;
  cor: string;
  pai: number | null;
  ordem: number;
  total: number;
  direto: number;
}

export function pastasDoNivel(pastas: PastaCatalogo[], paiId: number | null): PastaCatalogo[] {
  return pastas
    .filter((pasta) => (paiId == null ? pasta.pai == null : pasta.pai === paiId))
    .sort((a, b) => a.ordem - b.ordem || a.nome.localeCompare(b.nome, 'pt-BR'));
}

export function pastaTemFilhos(pastas: PastaCatalogo[], id: number): boolean {
  return pastas.some((pasta) => pasta.pai === id);
}

function nomePasta(valor: string) {
  return valor.normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase();
}

/** Pastas que o usuário já abriu não aparecem de novo, em qualquer empresa. */
export function caminhoDentroDaPasta(caminho: string[], pastasAbertas: string | string[]): string[] {
  const abertas = (Array.isArray(pastasAbertas) ? pastasAbertas : [pastasAbertas])
    .map(nomePasta)
    .filter(Boolean);
  if (abertas.length === 0) return caminho;
  return caminho.filter((nome) => !abertas.includes(nomePasta(nome)));
}
