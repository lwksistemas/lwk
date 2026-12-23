import { BANDEIRAS_CARTAO } from "@/lib/cartao-financeiro";
import { INSTITUICOES, type InstituicaoFinanceira } from "@/lib/instituicoes-financeiras";

export type CampoFotoCartao = "nome" | "instituicao_codigo" | "bandeira" | "titular" | "final" | "cor";

export type LeituraCartao = {
  instituicao_codigo: string;
  instituicao: string;
  bandeira: string;
  titular: string;
  final: string;
  cor: string;
  nome: string;
  confiavel: Partial<Record<CampoFotoCartao, boolean>>;
};

const ALIASES_INSTITUICAO: { codigo: string; termos: string[] }[] = [
  { codigo: "itau", termos: ["itau", "itaú", "banco itau", "itaucard"] },
  { codigo: "caixa", termos: ["caixa", "caixa economica", "cef"] },
  { codigo: "bb", termos: ["banco do brasil", "ourocard"] },
  { codigo: "santander", termos: ["santander"] },
  { codigo: "bradesco", termos: ["bradesco"] },
  { codigo: "nubank", termos: ["nubank", "nu pagamentos"] },
  { codigo: "inter", termos: ["banco inter", "intermedium"] },
  { codigo: "sicoob", termos: ["sicoob"] },
  { codigo: "sicredi", termos: ["sicredi"] },
  { codigo: "c6", termos: ["c6 bank", "c6bank", "banco c6"] },
  { codigo: "btg", termos: ["btg", "btg pactual"] },
  { codigo: "xp", termos: ["xp investimentos", "banco xp"] },
  { codigo: "mercadopago", termos: ["mercado pago", "mercadopago"] },
  { codigo: "picpay", termos: ["picpay"] },
];

const ALIASES_BANDEIRA: { id: string; termos: string[] }[] = [
  { id: "visa", termos: ["visa"] },
  { id: "mastercard", termos: ["mastercard", "master card", "maestro"] },
  { id: "elo", termos: ["elo"] },
  { id: "amex", termos: ["american express", "amex"] },
  { id: "hipercard", termos: ["hipercard", "hiper card"] },
];

const IGNORAR_TITULAR = [
  "valid", "thru", "validade", "desde", "member", "cartao", "cartão", "credito", "crédito",
  "debito", "platinum", "gold", "infinite", "black", "internacional", "electron",
];

export function normalizarTexto(valor: string): string {
  return valor.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

export function extrairFinalCartao(texto: string): string {
  const bruto = texto || "";
  const mascarado = [...bruto.matchAll(/(?:[•*xX.]{2,}|\*{2,}|x{2,})\s*(\d{4})\b/g)].map((item) => item[1]);
  if (mascarado.length) return mascarado[mascarado.length - 1];
  const finais = [...bruto.matchAll(/(?:final|finais|termina(?:do)? em)\s*(\d{4})\b/gi)].map((item) => item[1]);
  if (finais.length) return finais[finais.length - 1];
  const grupos = [...bruto.matchAll(/\b(\d{4})\b/g)].map((item) => item[1]).filter((item) => !/^(?:19|20)\d{2}$/.test(item));
  const pan = bruto.replace(/\D/g, "");
  if (pan.length >= 13 && pan.length <= 19) return pan.slice(-4);
  const quatroGrupos = bruto.match(/\b\d{4}(?:[ -]\d{4}){3}\b/);
  if (quatroGrupos) return quatroGrupos[0].replace(/\D/g, "").slice(-4);
  if (grupos.length === 1) return grupos[0];
  if (grupos.length > 1) return grupos[grupos.length - 1];
  return "";
}

export function descartarNumeroCompleto(texto: string): string {
  return (texto || "").replace(/\d(?:[ -]?\d){12,18}/g, "••••");
}

function temTermo(consulta: string, termo: string): boolean {
  const alvo = normalizarTexto(termo).trim();
  if (!alvo) return false;
  if (alvo.includes(" ")) return consulta.includes(alvo);
  return new RegExp(`(?:^|[^a-z0-9])${alvo}(?:$|[^a-z0-9])`).test(consulta);
}

function instituicaoPorTexto(texto: string): InstituicaoFinanceira | undefined {
  const consulta = ` ${normalizarTexto(texto)} `;
  if (temTermo(consulta, "bb") || temTermo(consulta, "ourocard")) {
    return INSTITUICOES.find((item) => item.codigo === "bb");
  }
  if (temTermo(consulta, "inter") && !consulta.includes("internacional")) {
    return INSTITUICOES.find((item) => item.codigo === "inter");
  }
  for (const alias of ALIASES_INSTITUICAO) {
    if (alias.termos.some((termo) => temTermo(consulta, termo))) {
      return INSTITUICOES.find((item) => item.codigo === alias.codigo);
    }
  }
  return INSTITUICOES.find((item) => item.codigo !== "outros" && temTermo(consulta, item.nome));
}

function bandeiraPorTexto(texto: string): string {
  const consulta = ` ${normalizarTexto(texto)} `;
  for (const alias of ALIASES_BANDEIRA) {
    if (alias.termos.some((termo) => temTermo(consulta, termo))) return alias.id;
  }
  return "";
}

function limparLinhaTitular(linha: string): string {
  let texto = linha.replace(/[^A-Za-zÀ-ÿ ]/g, " ").replace(/\s+/g, " ").trim();
  for (const alias of ALIASES_INSTITUICAO) {
    for (const termo of alias.termos) {
      texto = texto.replace(new RegExp(`\\b${termo.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "ig"), " ");
    }
  }
  for (const alias of ALIASES_BANDEIRA) {
    for (const termo of alias.termos) {
      texto = texto.replace(new RegExp(`\\b${termo.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "ig"), " ");
    }
  }
  for (const item of INSTITUICOES) {
    texto = texto.replace(new RegExp(`\\b${item.nome.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "ig"), " ");
  }
  return texto.replace(/\s+/g, " ").trim();
}

function titularPorTexto(texto: string): string {
  const linhas = texto.split(/\n+/).map(limparLinhaTitular).filter(Boolean);
  for (const linha of linhas) {
    const palavras = linha.split(" ").filter((item) => item.length > 1);
    if (palavras.length < 2 || palavras.length > 6) continue;
    const chave = normalizarTexto(linha);
    if (IGNORAR_TITULAR.some((item) => chave.includes(item))) continue;
    if (palavras.every((item) => item === item.toUpperCase() || item[0] === item[0].toUpperCase())) {
      return palavras.map((item) => item[0].toUpperCase() + item.slice(1).toLowerCase()).join(" ");
    }
  }
  return "";
}

const NOMES_SUGESTAO: Record<string, string> = {
  caixa: "Caixa",
  bb: "Banco do Brasil",
  btg: "BTG",
  c6: "C6 Bank",
  mercadopago: "Mercado Pago",
};

export function sugerirNomeCartao(instituicao: string, bandeira: string, final: string): string {
  const marca = INSTITUICOES.find((item) => item.codigo === instituicao || item.nome === instituicao);
  const nome = (marca && NOMES_SUGESTAO[marca.codigo]) || marca?.nome || instituicao;
  const rotulo = BANDEIRAS_CARTAO.find((item) => item.id === bandeira)?.rotulo || "";
  if (!nome || !rotulo || !/^\d{4}$/.test(final)) return "";
  return `${nome} ${rotulo} — ${final}`;
}

export function lerTextoCartao(texto: string, corSugerida = ""): LeituraCartao {
  const final = extrairFinalCartao(texto);
  const limpo = descartarNumeroCompleto(texto);
  const instituicao = instituicaoPorTexto(limpo);
  const bandeira = bandeiraPorTexto(limpo);
  const titular = titularPorTexto(limpo);
  const cor = instituicao?.cor || corSugerida;
  const nome = sugerirNomeCartao(instituicao?.codigo || "", bandeira, final);
  return {
    instituicao_codigo: instituicao?.codigo || "",
    instituicao: instituicao?.nome || "",
    bandeira,
    titular,
    final,
    cor,
    nome,
    confiavel: {
      instituicao_codigo: Boolean(instituicao),
      bandeira: Boolean(bandeira),
      titular: Boolean(titular),
      final: /^\d{4}$/.test(final),
      cor: Boolean(cor),
      nome: Boolean(nome),
    },
  };
}

export function camposPadraoCartao(): Record<CampoFotoCartao, string> {
  return {
    nome: "",
    instituicao_codigo: "",
    bandeira: "mastercard",
    titular: "",
    final: "",
    cor: "#0B1F3A",
  };
}
