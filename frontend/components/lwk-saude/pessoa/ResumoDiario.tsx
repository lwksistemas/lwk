"use client";

import { Fragment, useState } from "react";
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
      const pagina = await AlertasAPI.alertas({ pessoa: pessoaId });
      setAlertas((a) => ({ ...a, [dia]: pagina.results.filter((x) => new Date(x.criado_em).toLocaleDateString("sv-SE") === dia) }));
    } catch {
      setAlertas((a) => ({ ...a, [dia]: [] }));
    }
  }

  const linhas = [...dias].reverse();
  return (
    <div className="overflow-hidden rounded-2xl border border-[#E2E8EC] bg-white">
      <div className="flex items-center gap-2 bg-[#0F766E] px-4 py-2.5 font-semibold text-white">
        <CalendarDays size={18} /> Resumo diário
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-[#F3F6F8] text-left text-xs text-gray-600">
            <tr>
              <th className="px-4 py-2">Data</th>
              <th className="px-4 py-2">FC mín. / média / máx. (bpm)</th>
              <th className="px-4 py-2">SpO2 mín. / média</th>
              <th className="px-4 py-2">Pressão</th>
              <th className="px-4 py-2">Passos</th>
              <th className="px-4 py-2">Sono</th>
              <th className="px-4 py-2">Alertas</th>
              <th className="px-2 py-2" />
            </tr>
          </thead>
          <tbody>
            {linhas.map((d) => {
              const lista = alertas[d.dia];
              return (
                <Fragment key={d.dia}>
                  <tr className="cursor-pointer border-t border-[#E2E8EC] hover:bg-gray-50" onClick={() => abrir(d.dia)}>
                    <td className="whitespace-nowrap px-4 py-2 font-medium">{diaCurto(d.dia)} <span className="text-xs font-normal text-gray-500">{semana(d.dia)}</span></td>
                    <td className="px-4 py-2">
                      {d.fc_media === null ? "—" : `${d.fc_min} / ${d.fc_media} / ${d.fc_max}`}
                      {d.fc_fora ? <span className="ml-1 text-xs font-semibold text-red-700">({d.fc_fora} fora)</span> : null}
                    </td>
                    <td className="px-4 py-2">{d.spo2_media === null ? "—" : `${d.spo2_min}% / ${d.spo2_media}%`}</td>
                    <td className="px-4 py-2">{d.pressao ? `${d.pressao} mmHg` : "—"}</td>
                    <td className="px-4 py-2">{d.passos === null ? "—" : d.passos.toLocaleString("pt-BR")}</td>
                    <td className="px-4 py-2">{d.sono_min === null ? "—" : horasMinutos(d.sono_min)}</td>
                    <td className="px-4 py-2">{d.alertas ? <span className="rounded-full bg-red-50 px-2 py-0.5 text-xs font-semibold text-red-700">{d.alertas}</span> : "—"}</td>
                    <td className="px-2 py-2 text-gray-400"><ChevronDown size={16} className={`transition ${aberto === d.dia ? "rotate-180" : ""}`} /></td>
                  </tr>
                  {aberto === d.dia ? (
                    <tr className="bg-[#F8FAFB]">
                      <td colSpan={8} className="px-4 py-3 text-xs">
                        {lista === "carregando" || lista === undefined ? (
                          "Carregando…"
                        ) : lista.length === 0 ? (
                          <span className="text-gray-500">Nenhum alerta neste dia.</span>
                        ) : (
                          <ul className="space-y-1">
                            {lista.map((a) => (
                              <li key={a.id}>
                                <b>{dataHora(a.criado_em)}</b> · {a.tipo_nome}{a.valor ? ` · ${a.valor}` : ""} ·{" "}
                                {a.envios.map((e) => `${e.contato} ${e.canal === "whatsapp" ? "WhatsApp" : "e-mail"} ${e.ok ? "✓" : "✗"}`).join(", ") || "ninguém configurado"}
                              </li>
                            ))}
                          </ul>
                        )}
                      </td>
                    </tr>
                  ) : null}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
