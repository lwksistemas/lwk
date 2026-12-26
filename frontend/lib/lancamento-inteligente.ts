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

export const LIMITE_COMPROVANTE = 5_000_000;
export const LADO_MAXIMO_COMPROVANTE = 1920;
const TIPOS_COMPROVANTE = ["application/pdf", "image/jpeg", "image/png"];

export function tipoComprovante(arquivo: { type?: string; name?: string }) {
  const tipo = arquivo.type === "image/jpg" ? "image/jpeg" : String(arquivo.type || "");
  if (TIPOS_COMPROVANTE.includes(tipo)) return tipo;
  const nome = String(arquivo.name || "").toLowerCase();
  if (nome.endsWith(".pdf")) return "application/pdf";
  if (nome.endsWith(".png")) return "image/png";
  if (nome.endsWith(".jpg") || nome.endsWith(".jpeg")) return "image/jpeg";
  if (tipo.startsWith("image/") || /\.(heic|heif|webp)$/.test(nome)) return tipo || "image/*";
  return tipo;
}

export function comprovanteAceito(arquivo: { type?: string; name?: string; size: number }) {
  if (arquivo.size > LIMITE_COMPROVANTE) return false;
  const tipo = tipoComprovante(arquivo);
  return TIPOS_COMPROVANTE.includes(tipo) || tipo.startsWith("image/");
}

export function ladoReduzido(largura: number, altura: number, ladoMaximo = LADO_MAXIMO_COMPROVANTE) {
  const maior = Math.max(largura, altura);
  if (maior <= ladoMaximo) return { largura, altura, reduzido: false };
  const escala = ladoMaximo / maior;
  return {
    largura: Math.max(1, Math.round(largura * escala)),
    altura: Math.max(1, Math.round(altura * escala)),
    reduzido: true,
  };
}

export function mensagemFalhaLeitura(falha: unknown, reserva: string) {
  const resposta = (falha as { response?: { status?: number; data?: unknown } }).response;
  const dados = resposta?.data;
  if (dados && typeof dados === "object" && "detail" in dados && typeof (dados as { detail?: unknown }).detail === "string") {
    const detalhe = (dados as { detail: string }).detail.trim();
    if (detalhe) return detalhe;
  }
  const texto = typeof dados === "string" ? dados : "";
  if (resposta?.status === 413 || /DATA_UPLOAD_MAX_MEMORY_SIZE|Request body exceeded/i.test(texto)) {
    return "O comprovante ficou grande demais para o envio. O arquivo ficou anexado e você pode preencher manualmente.";
  }
  return reserva;
}

export async function prepararComprovante(arquivo: File) {
  const tipo = tipoComprovante(arquivo);
  if (tipo === "application/pdf") return arquivo;
  if (!tipo.startsWith("image/") && tipo !== "image/*") return arquivo;
  if (typeof createImageBitmap !== "function" || typeof document === "undefined") return arquivo;
  try {
    const bitmap = await createImageBitmap(arquivo);
    const medida = ladoReduzido(bitmap.width, bitmap.height);
    const canvas = document.createElement("canvas");
    canvas.width = medida.largura;
    canvas.height = medida.altura;
    const contexto = canvas.getContext("2d");
    if (!contexto) {
      bitmap.close();
      return arquivo;
    }
    contexto.fillStyle = "#ffffff";
    contexto.fillRect(0, 0, medida.largura, medida.altura);
    contexto.drawImage(bitmap, 0, 0, medida.largura, medida.altura);
    bitmap.close();
    const blob = await new Promise<Blob | null>((resolver) => canvas.toBlob(resolver, "image/jpeg", 0.82));
    if (!blob || blob.size === 0) return arquivo;
    if (!medida.reduzido && tipo === "image/jpeg" && blob.size >= arquivo.size) return arquivo;
    const nome = (arquivo.name.replace(/\.[^.]+$/, "") || "comprovante") + ".jpg";
    return new File([blob], nome, { type: "image/jpeg", lastModified: arquivo.lastModified });
  } catch {
    return arquivo;
  }
}

export async function arquivoParaAnexo(arquivo: File) {
  const preparado = await prepararComprovante(arquivo);
  const tipo = tipoComprovante(preparado);
  const conteudo = await new Promise<string>((resolver, rejeitar) => {
    const leitor = new FileReader();
    leitor.onload = () => resolver(String(leitor.result).split(",")[1] || "");
    leitor.onerror = () => rejeitar(leitor.error);
    leitor.readAsDataURL(preparado);
  });
  return { nome: preparado.name, tipo, conteudo, tamanho: preparado.size };
}
