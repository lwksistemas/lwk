import type { CartaoFinanceiro } from "@/lib/cartao-financeiro";

export type CartaoComparavel = {
  instituicao_codigo?: string;
  instituicao?: string;
  bandeira?: string;
  final?: string;
  titular?: string;
  responsavel_usuario_id?: string | number | null;
  compartilhado?: boolean;
};

function chaveResponsavel(item: CartaoComparavel): string {
  if (item.compartilhado) return "compartilhada";
  return String(item.responsavel_usuario_id || "eu");
}

export function cartoesSemelhantes(atual: CartaoComparavel, existentes: CartaoFinanceiro[]): CartaoFinanceiro[] {
  const final = String(atual.final || "");
  if (!/^\d{4}$/.test(final)) return [];
  return existentes.filter((item) => {
    if (item.final !== final) return false;
    const mesmaInstituicao = (atual.instituicao_codigo && item.instituicao_codigo)
      ? atual.instituicao_codigo === item.instituicao_codigo
      : (atual.instituicao || "").trim().toLowerCase() === (item.instituicao || "").trim().toLowerCase();
    const mesmaBandeira = !atual.bandeira || !item.bandeira || atual.bandeira === item.bandeira;
    const mesmoTitular = !(atual.titular || "").trim() || !(item.titular || "").trim()
      || atual.titular!.trim().toLowerCase() === item.titular.trim().toLowerCase();
    const mesmoResponsavel = chaveResponsavel(atual) === chaveResponsavel({
      responsavel_usuario_id: item.responsavel_usuario_id,
      compartilhado: item.compartilhado,
    });
    return Boolean(mesmaInstituicao && mesmaBandeira && mesmoTitular && mesmoResponsavel);
  });
}

export function avisoDuplicidade(semelhantes: CartaoFinanceiro[]): string {
  if (!semelhantes.length) return "";
  const nomes = semelhantes.map((item) => `${item.nome} · ${item.final}`).join("; ");
  return `Há cartão semelhante já cadastrado: ${nomes}. Confira instituição, bandeira, final, titular e responsável antes de salvar.`;
}
