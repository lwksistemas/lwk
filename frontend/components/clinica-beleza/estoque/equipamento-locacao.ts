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

export function rotuloQuantidade(periodo: string): string {
  const mapa: Record<string, string> = {
    diario: "Quantidade de diárias",
    semanal: "Quantidade de semanas",
    quinzenal: "Quantidade de quinzenas",
    mensal: "Quantidade de meses",
    por_hora: "Quantidade de horas",
    por_utilizacao: "Quantidade de utilizações",
    personalizado: "Quantidade de períodos",
  };
  return mapa[periodo] || "Quantidade de períodos";
}

function numeroMoeda(valor: string | number | null | undefined): number {
  const texto = String(valor ?? "").replace(/R\$/g, "").replace(/\s/g, "");
  const normalizado = texto.includes(",") ? texto.replace(/\./g, "").replace(",", ".") : texto;
  const numero = Number(normalizado);
  return Number.isFinite(numero) ? numero : 0;
}

export function moedaCampo(valor: string | number | null | undefined): string {
  if (valor === null || valor === undefined || valor === "") return "";
  const numero = numeroMoeda(valor);
  if (numero === 0) return "";
  return `R$ ${numero.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function mascaraMoeda(valor: string): string {
  const digitos = valor.replace(/\D/g, "").replace(/^0+/, "");
  if (!digitos) return "";
  const numero = Number(digitos) / 100;
  return `R$ ${numero.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function dataFimContratada(inicio: string, periodo: string, quantidade: number, horarioInicio = ""): string {
  if (!inicio || quantidade < 1) return "";
  const [ano, mes, dia] = inicio.split("-").map(Number);
  if (!ano || !mes || !dia) return "";
  if (periodo === "personalizado" || periodo === "por_utilizacao") return "";
  if (periodo === "por_hora") {
    if (!horarioInicio) return "";
    const [hora, minuto] = horarioInicio.split(":").map(Number);
    const fim = new Date(ano, mes - 1, dia, hora || 0, minuto || 0);
    fim.setHours(fim.getHours() + quantidade);
    if (fim.getHours() === 0 && fim.getMinutes() === 0 && fim.getDate() !== dia) fim.setDate(fim.getDate() - 1);
    return dataIso(fim);
  }
  if (periodo === "mensal") {
    const fim = new Date(ano, mes - 1 + quantidade, dia);
    fim.setDate(fim.getDate() - 1);
    return dataIso(fim);
  }
  const dias = periodo === "semanal" ? quantidade * 7 - 1 : periodo === "quinzenal" ? quantidade * 15 - 1 : quantidade - 1;
  const fim = new Date(ano, mes - 1, dia);
  fim.setDate(fim.getDate() + dias);
  return dataIso(fim);
}

function dataIso(data: Date): string {
  const mes = String(data.getMonth() + 1).padStart(2, "0");
  const dia = String(data.getDate()).padStart(2, "0");
  return `${data.getFullYear()}-${mes}-${dia}`;
}

export function explicacaoModalidade(form: {
  modalidade: string;
  periodo: string;
  quantidade: string;
  valor_fixo: string;
  valor_disparo: string;
  valor_disparo_abaixo: string;
  minimo_disparos: string;
  valor_hora: string;
  valor_utilizacao: string;
}): string[] {
  const unidade = rotuloUnidade(form.periodo || "diario");
  const quantidade = Math.max(Number(form.quantidade || 1), 1);
  const unidades = quantidade === 1 ? unidade : pluralUnidade(unidade);
  if (form.modalidade === "disparo_isencao") return comoFunciona(form.valor_fixo, form.minimo_disparos, form.valor_disparo_abaixo, form.valor_disparo, form.periodo);
  if (form.modalidade === "por_disparo") return [`Cobra somente os disparos realizados, a ${moedaTexto(form.valor_disparo)} cada.`];
  if (form.modalidade === "fixo_disparo") return [`Cobra a ${unidade} (${moedaTexto(form.valor_fixo)}) mais ${moedaTexto(form.valor_disparo)} por disparo, sem isenção.`];
  if (form.modalidade === "valor_fixo") return [`Cobra ${quantidade} ${unidades} de ${moedaTexto(form.valor_fixo)}. A retirada da máquina não altera essa quantidade.`];
  if (form.modalidade === "por_hora") return [`Cobra ${quantidade} ${unidades} de ${moedaTexto(form.valor_hora)} a partir do horário de início.`];
  if (form.modalidade === "por_utilizacao") return [`Cobra ${quantidade} ${unidades} de ${moedaTexto(form.valor_utilizacao)}.`];
  return [];
}

export function moedaTexto(valor: string | number): string {
  return numeroMoeda(valor).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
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

export function unidadeContratada(periodo: string, quantidade: number): string {
  const base = rotuloUnidade(periodo || "diario");
  return quantidade === 1 ? base : pluralUnidade(base);
}

function pluralUnidade(unidade: string): string {
  const mapa: Record<string, string> = {
    diária: "diárias",
    semana: "semanas",
    quinzena: "quinzenas",
    mês: "meses",
    hora: "horas",
    utilização: "utilizações",
    período: "períodos",
  };
  return mapa[unidade] || unidade;
}

export function usaValorFixo(modalidade: string): boolean {
  return modalidade === "valor_fixo" || modalidade === "disparo_isencao" || modalidade === "fixo_disparo";
}
