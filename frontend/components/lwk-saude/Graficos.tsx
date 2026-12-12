"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Cartao, COR_SAUDE } from "@/components/lwk-saude/SaudeShell";
import { horasMinutos, type PontoSerie, type ResumoDia } from "@/lib/lwk-saude-api";

function rotuloTempo(ms: number, dias: number) {
  const d = new Date(ms);
  if (dias <= 1) return d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  return d.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" }) + (dias <= 7 ? ` ${String(d.getHours()).padStart(2, "0")}h` : "");
}

function diaCurto(iso: string) {
  const [, mes, dia] = iso.split("-");
  return `${dia}/${mes}`;
}

type PropsLinha = {
  titulo: string;
  unidade: string;
  serie: PontoSerie[];
  desde: string;
  ate: string;
  dias: number;
  maximo?: number;
  minimo?: number;
  cor?: string;
  vazio: string;
};

/** Medições no tempo, com a faixa permitida em verde e os limites tracejados. */
export function GraficoLinha({ titulo, unidade, serie, desde, ate, dias, maximo, minimo, cor = COR_SAUDE, vazio }: PropsLinha) {
  const dados = serie.map((p) => ({ t: new Date(p.em).getTime(), valor: p.valor, min: p.min, max: p.max }));
  const valores = dados.flatMap((d) => [d.min, d.max]);
  const limites = [maximo, minimo].filter((v): v is number => v !== undefined);
  const baixo = Math.floor(Math.min(...valores, ...limites) - 5);
  const teto = Math.ceil(Math.max(...valores, ...limites) + 5);
  // Porcentagem (SpO2) não passa de 100%.
  const alto = unidade === "%" ? Math.min(teto, 100) : teto;
  const poucos = dados.length < 30;
  return (
    <Cartao>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-semibold">{titulo}</h2>
        <p className="text-xs text-gray-500">
          {dados.length} {dados.length === 1 ? "medição" : "medições"} no período
          {limites.length ? " · faixa verde = dentro do limite" : ""}
        </p>
      </div>
      <div className="mt-3 h-72">
        {dados.length === 0 ? (
          <p className="grid h-full place-items-center text-center text-sm text-gray-500">{vazio}</p>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={dados} margin={{ top: 8, right: 16, bottom: 0, left: -12 }}>
              <CartesianGrid stroke="#E2E8EC" strokeDasharray="3 3" />
              <XAxis
                dataKey="t"
                type="number"
                scale="time"
                domain={[new Date(desde).getTime(), new Date(ate).getTime()]}
                tickFormatter={(v) => rotuloTempo(v, dias)}
                tick={{ fontSize: 11 }}
                minTickGap={40}
              />
              <YAxis domain={[baixo, alto]} tick={{ fontSize: 11 }} unit={unidade === "%" ? "%" : ""} />
              {minimo !== undefined && maximo !== undefined ? (
                <ReferenceArea y1={minimo} y2={maximo} fill="#14B8A6" fillOpacity={0.08} />
              ) : null}
              {maximo !== undefined ? <ReferenceLine y={maximo} stroke="#B91C1C" strokeDasharray="4 4" label={{ value: `máx ${maximo}`, position: "insideTopRight", fontSize: 11, fill: "#B91C1C" }} /> : null}
              {minimo !== undefined ? <ReferenceLine y={minimo} stroke="#2563EB" strokeDasharray="4 4" label={{ value: `mín ${minimo}`, position: "insideBottomRight", fontSize: 11, fill: "#2563EB" }} /> : null}
              <Tooltip
                labelFormatter={(v) => new Date(Number(v)).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}
                formatter={(v) => [`${v} ${unidade}`, titulo]}
              />
              <Line type="monotone" dataKey="valor" stroke={cor} strokeWidth={2} dot={poucos ? { r: 4 } : false} activeDot={{ r: 5 }} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>
    </Cartao>
  );
}

function dadosDias(dias: ResumoDia[]) {
  // Dia sem dado fica sem barra (null), e não com zero.
  return dias.map((d) => ({ dia: diaCurto(d.dia), passos: d.passos, sono: d.sono_min ? Math.round((d.sono_min / 60) * 10) / 10 : null }));
}

export function GraficoPassos({ dias }: { dias: ResumoDia[] }) {
  const tem = dias.some((d) => d.passos);
  return (
    <Cartao className="h-full">
      <h2 className="font-semibold">Passos por dia</h2>
      <div className="mt-3 h-56">
        {tem ? (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={dadosDias(dias)} margin={{ top: 8, right: 8, bottom: 0, left: -8 }}>
              <CartesianGrid stroke="#E2E8EC" strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="dia" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip formatter={(v) => [`${Number(v).toLocaleString("pt-BR")} passos`, "Passos"]} />
              <Bar dataKey="passos" fill="#16A34A" radius={[6, 6, 0, 0]} maxBarSize={48} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <p className="grid h-full place-items-center text-sm text-gray-500">Sem passos no período.</p>
        )}
      </div>
    </Cartao>
  );
}

export function GraficoSono({ dias }: { dias: ResumoDia[] }) {
  const tem = dias.some((d) => d.sono_min);
  return (
    <Cartao className="h-full">
      <h2 className="font-semibold">Sono por noite</h2>
      <div className="mt-3 h-56">
        {tem ? (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={dadosDias(dias)} margin={{ top: 8, right: 8, bottom: 0, left: -8 }}>
              <CartesianGrid stroke="#E2E8EC" strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="dia" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `${v} h`} />
              <ReferenceLine y={7} stroke="#6B7280" strokeDasharray="4 4" label={{ value: "7 h", position: "insideTopRight", fontSize: 11, fill: "#6B7280" }} />
              <Tooltip formatter={(v) => [horasMinutos(Number(v) * 60), "Sono"]} />
              <Bar dataKey="sono" fill="#6366F1" radius={[6, 6, 0, 0]} maxBarSize={48} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <p className="grid h-full place-items-center text-sm text-gray-500">Sem sono no período.</p>
        )}
      </div>
    </Cartao>
  );
}

/** Sistólica e diastólica no tempo. */
export function GraficoPressao({ serie, desde, ate, dias }: { serie: PontoSerie[]; desde: string; ate: string; dias: number }) {
  const dados = serie.map((p) => ({ t: new Date(p.em).getTime(), sistolica: p.valor, diastolica: p.valor2 ?? null }));
  return (
    <Cartao className="h-full">
      <div className="flex items-baseline justify-between">
        <h2 className="font-semibold">Pressão arterial</h2>
        <p className="text-xs text-gray-500">{dados.length} medições</p>
      </div>
      <div className="mt-3 h-64">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={dados} margin={{ top: 8, right: 16, bottom: 0, left: -12 }}>
            <CartesianGrid stroke="#E2E8EC" strokeDasharray="3 3" />
            <XAxis dataKey="t" type="number" scale="time" domain={[new Date(desde).getTime(), new Date(ate).getTime()]} tickFormatter={(v) => rotuloTempo(v, dias)} tick={{ fontSize: 11 }} minTickGap={40} />
            <YAxis tick={{ fontSize: 11 }} domain={["dataMin - 10", "dataMax + 10"]} />
            <Tooltip labelFormatter={(v) => new Date(Number(v)).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })} formatter={(v, n) => [`${v} mmHg`, n === "sistolica" ? "Sistólica" : "Diastólica"]} />
            <Legend verticalAlign="top" height={28} formatter={(v) => (v === "sistolica" ? "Sistólica (máxima)" : "Diastólica (mínima)")} wrapperStyle={{ fontSize: 12 }} />
            <Line type="monotone" dataKey="sistolica" name="sistolica" stroke="#DC2626" strokeWidth={2} dot={{ r: 4 }} isAnimationActive={false} />
            <Line type="monotone" dataKey="diastolica" name="diastolica" stroke="#2563EB" strokeWidth={2} dot={{ r: 4 }} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </Cartao>
  );
}

/** Passos e sono por dia, em barras. */
export function GraficoDias({ dias }: { dias: ResumoDia[] }) {
  return (
    <div className="grid grid-cols-1 gap-4 [&>*]:min-w-0 lg:grid-cols-2">
      <GraficoPassos dias={dias} />
      <GraficoSono dias={dias} />
    </div>
  );
}
