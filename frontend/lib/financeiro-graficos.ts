export type PontoFluxoGrafico = {
  data: string;
  saldo: string;
  itens?: unknown[];
};

export function completarFluxo(
  pontos: PontoFluxoGrafico[],
  inicio: string,
  fim: string,
  saldoAtual: string,
): PontoFluxoGrafico[] {
  if (!inicio || !fim) return pontos;
  const porData = new Map(pontos.map((ponto) => [ponto.data, ponto]));
  const saida: PontoFluxoGrafico[] = [];
  let cursor = inicio;
  let ultimo = pontos[0]?.saldo || saldoAtual || "0";
  while (cursor <= fim) {
    const atual = porData.get(cursor);
    if (atual) ultimo = atual.saldo;
    saida.push(atual || { data: cursor, saldo: ultimo, itens: [] });
    cursor = proximoDia(cursor);
  }
  return saida;
}

export function dominioEvolucao(valores: number[]): [number, number] {
  const minimo = Math.min(0, ...valores, 0);
  const maximo = Math.max(0, ...valores, 0);
  if (minimo === 0 && maximo === 0) return [0, 1];
  const teto = tetoEixo([Math.abs(minimo), maximo, 1]);
  return [minimo < 0 ? -teto : 0, teto];
}

export function tetoEixo(valores: number[]): number {
  const maximo = Math.max(0, ...valores.map((valor) => Math.abs(valor)));
  if (maximo <= 0) return 1;
  const bruto = maximo * 1.05;
  const potencia = 10 ** Math.floor(Math.log10(bruto));
  const passo = bruto / potencia <= 2 ? potencia / 2 : bruto / potencia <= 5 ? potencia : potencia * 2;
  return Math.ceil(bruto / passo) * passo;
}

export function ticksEixo(minimo: number, maximo: number): number[] {
  if (minimo === 0 && maximo <= 1) return [0, 1];
  const inicio = minimo < 0 ? minimo : 0;
  const fim = maximo > 0 ? maximo : 1;
  const passo = Math.max(1, Math.round((fim - inicio) / 4));
  const ticks: number[] = [];
  for (let valor = inicio; valor < fim; valor += passo) ticks.push(valor);
  if (ticks.at(-1) !== fim) ticks.push(fim);
  return ticks;
}

function proximoDia(iso: string): string {
  const [ano, mes, dia] = iso.split("-").map(Number);
  const data = new Date(Date.UTC(ano, mes - 1, dia + 1));
  return data.toISOString().slice(0, 10);
}
