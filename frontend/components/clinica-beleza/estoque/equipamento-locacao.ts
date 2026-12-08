export const MODALIDADES = [
  ["valor_fixo", "Valor fixo"],
  ["por_disparo", "Por disparo"],
  ["disparo_isencao", "Por disparo com isenção do aluguel"],
  ["fixo_disparo", "Valor fixo + valor por disparo"],
  ["por_hora", "Por hora"],
  ["por_utilizacao", "Por atendimento ou utilização"],
] as const;

export const PERIODOS = [
  ["diario", "Diário"],
  ["semanal", "Semanal"],
  ["quinzenal", "Quinzenal"],
  ["mensal", "Mensal"],
  ["por_hora", "Por hora"],
  ["por_utilizacao", "Por utilização"],
  ["personalizado", "Período personalizado"],
] as const;

export function periodosDa(modalidade: string): [string, string][] {
  if (modalidade === "por_hora") return [["por_hora", "Por hora"]];
  if (modalidade === "por_utilizacao") return [["por_utilizacao", "Por utilização"]];
  return PERIODOS.filter(([valor]) => valor !== "por_hora" && valor !== "por_utilizacao").map(([valor, rotulo]) => [valor, rotulo]);
}

export function rotuloUnidade(periodo: string): string {
  const mapa: Record<string, string> = {
    diario: "diária",
    semanal: "semana",
    quinzenal: "quinzena",
    mensal: "mês",
    por_hora: "hora",
    por_utilizacao: "utilização",
    personalizado: "período",
  };
  return mapa[periodo] || "período";
}

export function moedaTexto(valor: string | number): string {
  const numero = Number(String(valor).replace(",", ".")) || 0;
  return numero.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

export function comoFunciona(valorFixo: string, minimo: string, abaixo: string, acima: string, periodo: string): string[] {
  const quantidade = Math.max(Number(minimo || 0) - 1, 0);
  const unidade = rotuloUnidade(periodo);
  return [
    `Até ${quantidade} disparos: cobra a ${unidade} (${moedaTexto(valorFixo)}) mais ${moedaTexto(abaixo)} por disparo.`,
    `A partir de ${Number(minimo || 0)} disparos: isenta a ${unidade} e cobra apenas ${moedaTexto(acima)} por disparo.`,
  ];
}

export function usaDisparo(modalidade: string): boolean {
  return modalidade === "por_disparo" || modalidade === "disparo_isencao" || modalidade === "fixo_disparo";
}

export function usaValorFixo(modalidade: string): boolean {
  return modalidade === "valor_fixo" || modalidade === "disparo_isencao" || modalidade === "fixo_disparo";
}
