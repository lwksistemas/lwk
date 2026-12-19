"use client";

import { AlertTriangle } from "lucide-react";
import { horasMinutos, type EstadoRelogio, type ResumoDia, type ResumoPessoa } from "@/lib/lwk-saude-api";
import { frescor, PRINCIPAIS, quando, SECUNDARIOS, type Indicador } from "./situacao";

const ACUMULADOS = new Set(["passos", "calorias", "calorias_ativas", "distancia", "andares", "elevacao"]);
/** O app do relógio não lê estes sensores. Vazio não é falha de sincronização. */
const SEM_SENSOR_RELOGIO = new Set(["spo2", "pressao", "respiracao", "sono"]);

function textoAcumulado(tipo: string, valor: number): string {
  if (tipo === "distancia" || tipo === "elevacao") {
    return valor >= 1000
      ? `${(valor / 1000).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} km`
      : `${Math.round(valor).toLocaleString("pt-BR")} m`;
  }
  if (tipo === "andares") return `${valor.toLocaleString("pt-BR", { maximumFractionDigits: 1 })} andares`;
  if (tipo === "calorias" || tipo === "calorias_ativas") return `${Math.round(valor).toLocaleString("pt-BR")} kcal`;
  return `${Math.round(valor).toLocaleString("pt-BR")} passos`;
}

/** Total de hoje para passos, distância e calorias. A última amostra sozinha (ex.: 3 m) não é o dia. */
function totalDeHoje(tipo: string, resumo: ResumoPessoa): number | null {
  if (!ACUMULADOS.has(tipo)) return null;
  const hoje = resumo.por_dia[resumo.por_dia.length - 1];
  if (!hoje || hoje.dia !== new Date().toLocaleDateString("sv-SE")) return null;
  const valor = hoje[tipo as keyof ResumoDia];
  return typeof valor === "number" ? valor : null;
}

export function rotuloPeriodo(resumo: Pick<ResumoPessoa, "dias">) {
  return resumo.dias <= 1 ? "24 h" : `${resumo.dias} dias`;
}

/** Linha do período escolhido (24 h, 7 ou 30 dias): o card não fica igual ao trocar o filtro. */
function noPeriodo(tipo: string, resumo: ResumoPessoa): { texto: string; registros: number } {
  const periodo = rotuloPeriodo(resumo);
  const t = resumo.tipos.find((x) => x.tipo === tipo);
  const registros = t?.registros ?? 0;
  if (!registros) return { texto: `Sem medições em ${periodo}`, registros };
  if (tipo === "passos" || tipo === "calorias" || tipo === "calorias_ativas" || tipo === "distancia" || tipo === "andares" || tipo === "elevacao") {
    const total = resumo.por_dia.reduce((soma, d) => soma + (Number(d[tipo as keyof typeof d]) || 0), 0);
    const texto = tipo === "distancia" || tipo === "elevacao"
      ? (total >= 1000 ? `${(total / 1000).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} km` : `${Math.round(total).toLocaleString("pt-BR")} m`)
      : tipo === "andares"
        ? `${total.toLocaleString("pt-BR", { maximumFractionDigits: 1 })} andares`
        : tipo === "calorias" || tipo === "calorias_ativas"
          ? `${Math.round(total).toLocaleString("pt-BR")} kcal`
          : `${Math.round(total).toLocaleString("pt-BR")} passos`;
    return { texto: `${periodo}: ${texto} no total`, registros };
  }
  if (tipo === "sono") {
    const noites = resumo.por_dia.map((d) => d.sono_min).filter((v): v is number => v != null);
    const media = noites.length ? noites.reduce((a, b) => a + b, 0) / noites.length : null;
    return { texto: `${periodo}: ${noites.length} noite(s)${media != null ? ` · média ${horasMinutos(media)}` : ""}`, registros };
  }
  const partes = [`${registros} ${registros === 1 ? "medição" : "medições"}`];
  if (t?.minimo && t?.maximo) partes.push(t.minimo === t.maximo ? t.minimo : `${t.minimo}–${t.maximo}`);
  if (t?.fora_do_limite) partes.push(`${t.fora_do_limite} fora do limite`);
  return { texto: `${periodo}: ${partes.join(" · ")}`, registros };
}

function Card({
  ind,
  resumo,
  aoAbrir,
  leituraParada,
}: {
  ind: Indicador;
  resumo: ResumoPessoa;
  aoAbrir: (tipo: string) => void;
  /** Fora do pulso ou no carregador: a frequência na tela não é uma leitura atual. */
  leituraParada: "fora_do_pulso" | "carregando" | null;
}) {
  const periodo = noPeriodo(ind.tipo, resumo);
  const foraNoPeriodo = resumo.tipos.find((x) => x.tipo === ind.tipo)?.fora_do_limite ?? 0;
  let ultimo = resumo.ultimos[ind.tipo];
  const doDia = totalDeHoje(ind.tipo, resumo);
  if (doDia != null && ultimo) ultimo = { ...ultimo, valor: `${textoAcumulado(ind.tipo, doDia)} hoje` };
  const estado = frescor(ind.tipo, ultimo?.em);
  const parada = Boolean(ultimo) && ind.tipo === "frequencia_cardiaca" && leituraParada != null;
  const fora = Boolean(ultimo?.fora_do_limite) && estado === "recente" && !parada;
  const Icone = ind.icone;
  const situacao = parada
    ? { texto: leituraParada === "carregando" ? "No carregador" : "Fora do pulso", cor: "#B45309" }
    : !ultimo
      ? { texto: "Sem dados", cor: "#6B7280" }
      : fora
        ? { texto: "Fora do limite", cor: "#B91C1C" }
        : estado === "antiga"
          ? { texto: "Desatualizado", cor: "#B45309" }
          : { texto: "Recente", cor: "#047857" };
  return (
    <button
      type="button"
      onClick={() => aoAbrir(ind.tipo)}
      className={`flex h-full flex-col rounded-2xl border p-4 text-left transition hover:shadow-md ${fora ? "border-red-300" : "border-[#E2E8EC]"}`}
      style={{ background: fora ? "#FEF2F2" : "white" }}
      title={`Abrir histórico de ${ind.nome}`}
    >
      <span className="flex items-center justify-between">
        <span className="grid h-9 w-9 place-items-center rounded-xl" style={{ background: ind.fundo, color: ind.cor }}>
          <Icone size={20} />
        </span>
        <span className="flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium" style={{ color: situacao.cor, background: `${situacao.cor}14` }}>
          {fora ? <AlertTriangle size={12} /> : null}
          {situacao.texto}
        </span>
      </span>
      <span className="mt-3 text-sm font-medium text-gray-600">{ind.curto}</span>
      <span className={`mt-1 text-2xl font-bold ${ultimo ? (estado === "antiga" ? "text-gray-500" : "text-gray-900") : "text-gray-300"}`}>
        {ultimo ? ultimo.valor : "—"}
      </span>
      <span className="pt-1 text-xs text-gray-500">{ultimo ? `${parada ? "Última leitura" : "Última"}: ${quando(ultimo.em)}` : "Sem dados"}</span>
      <span className={`mt-auto pt-2 text-xs font-medium ${periodo.registros ? (foraNoPeriodo ? "text-red-700" : "text-gray-700") : "text-gray-400"}`}>
        {!ultimo && SEM_SENSOR_RELOGIO.has(ind.tipo)
          ? "Não medido pelo app do relógio. Chega pelo celular, via Samsung Health."
          : periodo.texto}
      </span>
    </button>
  );
}

/** Seis indicadores principais sempre visíveis; os demais aparecem quando houver dados. */
export function CardsIndicadores({
  resumo,
  aoAbrir,
  leituraParada = null,
}: {
  resumo: ResumoPessoa;
  aoAbrir: (tipo: string) => void;
  leituraParada?: Extract<EstadoRelogio, "fora_do_pulso" | "carregando"> | null;
}) {
  const extras = SECUNDARIOS.filter((i) => resumo.ultimos[i.tipo]);
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 2xl:grid-cols-6">
        {PRINCIPAIS.map((ind) => (
          <Card key={ind.tipo} ind={ind} resumo={resumo} aoAbrir={aoAbrir} leituraParada={leituraParada} />
        ))}
      </div>
      {extras.length ? (
        <div className="flex flex-wrap gap-2">
          {extras.map((ind) => {
            const u = resumo.ultimos[ind.tipo];
            const doDia = totalDeHoje(ind.tipo, resumo);
            const Icone = ind.icone;
            return (
              <button key={ind.tipo} type="button" onClick={() => aoAbrir(ind.tipo)} className="inline-flex items-center gap-2 rounded-full border border-[#E2E8EC] bg-white px-3 py-1.5 text-sm hover:shadow">
                <Icone size={14} style={{ color: ind.cor }} />
                <span className="text-gray-600">{ind.curto}:</span>
                <b>{doDia != null ? textoAcumulado(ind.tipo, doDia) : u.valor}</b>
                <span className="text-xs text-gray-500">{quando(u.em)}</span>
              </button>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
