import { mascaraReais } from "@/lib/lancamento-financeiro";

export type PerguntaIa = { campo: string; texto: string };
export type SugestaoIa = {
  descricao?: string;
  valor?: string;
  data_competencia?: string;
  data_vencimento?: string;
  data_pagamento?: string;
  forma?: string;
  conta_id?: number | null;
  categoria_id?: number | null;
  subcategoria_id?: number | null;
  identificador_transacao?: string;
  estabelecimento?: string;
  observacoes?: string;
  parcelas?: number | null;
  modalidade?: "unico" | "recorrente" | "parcelado";
  frequencia?: string;
  situacao?: string;
  destino?: "cartao" | "lancamento";
  memoria_chave?: string;
  perguntas?: PerguntaIa[];
  transcricao?: string;
  aviso_ia?: string;
  hash_arquivo?: string;
};
export type CampoFormularioIa = {
  descricao: string;
  valor: string;
  competencia: string;
  vencimento: string;
  efetiva: string;
  situacao: string;
  contaId: string;
  categoriaId: string;
  subcategoriaId: string;
  forma: string;
  observacoes: string;
  modalidade: "unico" | "recorrente" | "parcelado";
  quantidade: string;
  frequencia: string;
};
export type ConflitoIa = { campo: keyof CampoFormularioIa; atual: string; sugerido: string };

function texto(valor: string | number | null | undefined) {
  return String(valor ?? "").trim();
}

export function valorIaParaMascara(valor: string) {
  if (!valor) return "";
  const numero = Number(String(valor).replace(",", "."));
  if (!Number.isFinite(numero)) return mascaraReais(valor);
  return mascaraReais(numero.toFixed(2).replace(".", ","));
}

export function aplicarSugestao(
  atual: CampoFormularioIa,
  sugestao: SugestaoIa,
  tipo: "receita" | "despesa",
  confirmarDivergencia: boolean,
): { proximo: CampoFormularioIa; conflitos: ConflitoIa[] } {
  const sugerido: Partial<CampoFormularioIa> = {};
  if (sugestao.descricao) sugerido.descricao = sugestao.descricao;
  if (sugestao.valor) sugerido.valor = valorIaParaMascara(sugestao.valor);
  if (sugestao.data_competencia) sugerido.competencia = sugestao.data_competencia.slice(0, 7);
  if (sugestao.data_vencimento) sugerido.vencimento = sugestao.data_vencimento;
  if (sugestao.data_pagamento) sugerido.efetiva = sugestao.data_pagamento;
  if (sugestao.situacao) sugerido.situacao = sugestao.situacao;
  if (sugestao.conta_id) sugerido.contaId = String(sugestao.conta_id);
  if (sugestao.categoria_id) sugerido.categoriaId = String(sugestao.categoria_id);
  if (sugestao.subcategoria_id) sugerido.subcategoriaId = String(sugestao.subcategoria_id);
  if (sugestao.forma) sugerido.forma = sugestao.forma;
  if (sugestao.observacoes) sugerido.observacoes = sugestao.observacoes;
  if (sugestao.modalidade) sugerido.modalidade = sugestao.modalidade;
  if (sugestao.parcelas) sugerido.quantidade = String(sugestao.parcelas);
  if (sugestao.frequencia) sugerido.frequencia = sugestao.frequencia;
  if (tipo === "receita" && sugerido.situacao === "pago") sugerido.situacao = "recebido";
  if (tipo === "despesa" && sugerido.situacao === "recebido") sugerido.situacao = "pago";

  const conflitos: ConflitoIa[] = [];
  const proximo = { ...atual };
  (Object.keys(sugerido) as (keyof CampoFormularioIa)[]).forEach((campo) => {
    const novo = texto(sugerido[campo]);
    const velho = texto(atual[campo]);
    if (!novo) return;
    if (velho && velho !== novo && !["a_definir", "previsto", "Único", "unico"].includes(velho)) {
      conflitos.push({ campo, atual: velho, sugerido: novo });
      if (!confirmarDivergencia) return;
    }
    proximo[campo] = novo as never;
  });
  return { proximo, conflitos };
}

export async function arquivoParaAnexo(arquivo: File) {
  const tipo = arquivo.type === "image/jpg" ? "image/jpeg" : arquivo.type;
  const conteudo = await new Promise<string>((resolver, rejeitar) => {
    const leitor = new FileReader();
    leitor.onload = () => resolver(String(leitor.result).split(",")[1] || "");
    leitor.onerror = () => rejeitar(leitor.error);
    leitor.readAsDataURL(arquivo);
  });
  return { nome: arquivo.name, tipo, conteudo, tamanho: arquivo.size };
}
