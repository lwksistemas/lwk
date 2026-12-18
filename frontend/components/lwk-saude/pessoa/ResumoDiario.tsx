"use client";

import { useState } from "react";
import { TabelaResponsiva, type Coluna } from "@/components/lwk-saude/TabelaResponsiva";
import { CalendarDays, ChevronDown } from "lucide-react";
import { AlertasAPI, dataHora, horasMinutos, type AlertaSaude, type ResumoDia } from "@/lib/lwk-saude-api";

function diaCurto(iso: string) {
  const [, mes, dia] = iso.split("-");
  return `${dia}/${mes}`;
}

function semana(iso: string) {
  return new Date(`${iso}T12:00:00`).toLocaleDateString("pt-BR", { weekday: "short" }).replace(".", "");
}

/** Uma linha por dia; ao abrir mostra os alertas daquele dia. */
export function ResumoDiario({ dias, pessoaId }: { dias: ResumoDia[]; pessoaId: number }) {
  const [aberto, setAberto] = useState<string | null>(null);
  const [alertas, setAlertas] = useState<Record<string, AlertaSaude[] | "carregando">>({});

  async function abrir(dia: string) {
    const proximo = aberto === dia ? null : dia;
    setAberto(proximo);
    if (!proximo || alertas[dia]) return;
    setAlertas((a) => ({ ...a, [dia]: "carregando" }));
    try {
      const pagina = await AlertasAPI.alertas({ pessoa: pessoaId, desde: dia, ate: dia, page_size: 100 });
      setAlertas((a) => ({ ...a, [dia]: pagina.results }));
    } catch {
      setAlertas((a) => ({ ...a, [dia]: [] }));
    }
  }

  const linhas = [...dias].reverse();
  const colunas: Coluna<ResumoDia>[] = [
    {
      titulo: "Data",
      celular: "titulo",
      render: (d) => (
        <span className="flex items-center justify-between gap-2">
          <span>{diaCurto(d.dia)} <span className="text-xs font-normal text-gray-500">{semana(d.dia)}</span></span>
          <ChevronDown size={16} className={`text-gray-400 transition ${aberto === d.dia ? "rotate-180" : ""}`} />
        </span>
      ),
    },
    {
      titulo: "FC mín./média/máx.",
      render: (d) => (
        <>
          {d.fc_media === null ? "—" : `${d.fc_min} / ${d.fc_media} / ${d.fc_max}`}
          {d.fc_fora ? <span className="ml-1 text-xs font-semibold text-red-700">({d.fc_fora} fora)</span> : null}
        </>
      ),
    },
    { titulo: "SpO2 mín./média", render: (d) => (d.spo2_media === null ? "—" : `${d.spo2_min}% / ${d.spo2_media}%`) },
    { titulo: "Pressão", render: (d) => (d.pressao ? `${d.pressao} mmHg` : "—") },
    { titulo: "Passos", render: (d) => (d.passos === null ? "—" : d.passos.toLocaleString("pt-BR")) },
    ...(dias.some((d) => d.calorias != null) ? [{ titulo: "Calorias", render: (d: ResumoDia) => (d.calorias == null ? "—" : `${Math.round(d.calorias).toLocaleString("pt-BR")} kcal`) }] : []),
    ...(dias.some((d) => d.distancia != null) ? [{ titulo: "Distância", render: (d: ResumoDia) => (d.distancia == null ? "—" : d.distancia >= 1000 ? `${(d.distancia / 1000).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} km` : `${Math.round(d.distancia)} m`) }] : []),
    { titulo: "Sono", render: (d) => (d.sono_min === null ? "—" : horasMinutos(d.sono_min)) },
    { titulo: "Alertas", render: (d) => (d.alertas ? <span className="rounded-full bg-red-50 px-2 py-0.5 text-xs font-semibold text-red-700">{d.alertas}</span> : "—") },
  ];
  return (
    <div className="min-w-0 space-y-2">
      <h2 className="flex items-center gap-2 font-semibold text-[#0F766E]"><CalendarDays size={18} /> Resumo diário</h2>
      <TabelaResponsiva
        colunas={colunas}
        itens={linhas}
        chave={(d) => d.dia}
        aoClicar={(d) => abrir(d.dia)}
        detalhe={(d) => {
          if (aberto !== d.dia) return null;
          const lista = alertas[d.dia];
          if (lista === "carregando" || lista === undefined) return <span className="text-xs">Carregando…</span>;
          if (lista.length === 0) return <span className="text-xs text-gray-500">Nenhum alerta neste dia.</span>;
          return (
            <ul className="space-y-1 text-xs">
              {lista.map((a) => (
                <li key={a.id}>
                  <b>{dataHora(a.criado_em)}</b> · {a.tipo_nome}{a.valor ? ` · ${a.valor}` : ""}
                  {a.medido_em ? ` (medido ${dataHora(a.medido_em)})` : ""} ·{" "}
                  {a.envios.map((e) => `${e.contato} ${e.canal === "whatsapp" ? "WhatsApp" : "e-mail"} ${e.ok ? "✓" : "✗"}`).join(", ") || "ninguém configurado"}
                </li>
              ))}
            </ul>
          );
        }}
      />
    </div>
  );
}
