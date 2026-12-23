import type { FormularioCartao } from "@/lib/cartao-financeiro";
import { camposPadraoCartao, type CampoFotoCartao, type LeituraCartao } from "@/lib/cartao-ocr";
import { buscarInstituicao } from "@/lib/instituicoes-financeiras";

export function aplicarLeituraCartao(
  formulario: FormularioCartao,
  leitura: LeituraCartao,
  manuais: Set<string>,
  sobrescrever: boolean,
): { formulario: FormularioCartao; preenchidos: CampoFotoCartao[]; conflitos: CampoFotoCartao[] } {
  const padrao = camposPadraoCartao();
  const proximo = { ...formulario };
  const preenchidos: CampoFotoCartao[] = [];
  const conflitos: CampoFotoCartao[] = [];
  const candidatos: { campo: CampoFotoCartao; valor: string }[] = [
    { campo: "instituicao_codigo", valor: leitura.confiavel.instituicao_codigo ? leitura.instituicao_codigo : "" },
    { campo: "bandeira", valor: leitura.confiavel.bandeira ? leitura.bandeira : "" },
    { campo: "titular", valor: leitura.confiavel.titular ? leitura.titular : "" },
    { campo: "final", valor: leitura.confiavel.final ? leitura.final : "" },
    { campo: "cor", valor: leitura.confiavel.cor ? leitura.cor : "" },
    { campo: "nome", valor: leitura.confiavel.nome ? leitura.nome : "" },
  ];
  for (const item of candidatos) {
    if (!item.valor) continue;
    const atual = String(proximo[item.campo] || "");
    const vazioOuPadrao = !atual || atual === padrao[item.campo];
    if (manuais.has(item.campo) && !vazioOuPadrao && atual !== item.valor && !sobrescrever) {
      conflitos.push(item.campo);
      continue;
    }
    (proximo[item.campo] as string) = item.valor;
    preenchidos.push(item.campo);
  }
  if (proximo.instituicao_codigo && proximo.instituicao_codigo !== "outros") {
    proximo.instituicao = buscarInstituicao(proximo.instituicao_codigo)?.nome || proximo.instituicao;
  }
  return { formulario: proximo, preenchidos, conflitos };
}
