"use client";

import Link from "next/link";
import { ExternalLink, MapPin, Siren } from "lucide-react";
import { quando } from "@/components/lwk-saude/pessoa/situacao";
import type { AlertaSaude, EstadoLocalizacao, LocalizacaoPessoa } from "@/lib/lwk-saude-api";

const ESTADO: Record<EstadoLocalizacao["estado"], { texto: (e: EstadoLocalizacao) => string; classe: string }> = {
  dentro: { texto: (e) => `Dentro: ${e.area || "área segura"}`, classe: "bg-emerald-50 text-emerald-800" },
  fora: { texto: (e) => `Fora da área segura${e.desde ? ` desde ${quando(e.desde)}` : ""}`, classe: "bg-red-50 text-red-700" },
  desatualizada: { texto: (e) => `Localização desatualizada${e.desde ? ` (de ${quando(e.desde)})` : ""}`, classe: "bg-amber-50 text-amber-800" },
  indisponivel: { texto: (e) => (e.motivo === "permissao" ? "Localização indisponível: permissão desligada no relógio" : "Localização indisponível"), classe: "bg-amber-50 text-amber-800" },
  sem_comunicacao: { texto: (e) => `Relógio sem comunicação${e.desde ? ` desde ${quando(e.desde)}` : ""}`, classe: "bg-red-50 text-red-700" },
  desligada: { texto: () => "Localização desligada", classe: "bg-gray-100 text-gray-600" },
  sem_area: { texto: () => "Posição recebida · sem área decidida", classe: "bg-gray-100 text-gray-600" },
};

/** O resumo diário também não conta estes como alarme. */
const NAO_MOSTRAR = new Set(["teste", "comunicacao_ok", "medicao_ok", "bateria_ok", "queda_local"]);

function alertasDoDia(alertas: AlertaSaude[]) {
  return alertas
    .filter((a) => !a.teste && !NAO_MOSTRAR.has(a.tipo))
    .sort((a, b) => new Date(b.criado_em).getTime() - new Date(a.criado_em).getTime());
}

/** Área segura e alertas de hoje, no topo do resumo. A página de localização continua com o mapa e as áreas. */
export function FaixaAoVivo({
  localizacao,
  localErro,
  alertas,
  alertasErro,
  hrefLocalizacao,
  hrefAlertas,
}: {
  localizacao: LocalizacaoPessoa | null;
  localErro: boolean;
  alertas: AlertaSaude[] | null;
  alertasErro: boolean;
  hrefLocalizacao: string;
  hrefAlertas: string;
}) {
  const estado = localizacao?.estado_localizacao;
  const sel = estado ? ESTADO[estado.estado] : null;
  const ultima = localizacao?.ultima;
  const doDia = alertas ? alertasDoDia(alertas) : null;
  const amostra = doDia?.slice(0, 5) ?? [];

  return (
    <div className="grid grid-cols-1 gap-3 [&>*]:min-w-0 lg:grid-cols-2">
      <div className="flex flex-col gap-2 rounded-2xl border border-[#E2E8EC] bg-white p-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <p className="flex items-center gap-2 font-semibold text-[#0F766E]"><MapPin size={18} /> Área segura</p>
          {sel && estado ? <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${sel.classe}`}>{sel.texto(estado)}</span> : null}
        </div>
        {localizacao && ultima ? (
          <p className="text-sm text-gray-700">
            Última posição: {quando(ultima.em)}
            {ultima.precisao_m != null ? ` · precisão ~${Math.round(ultima.precisao_m)} m` : ""}
            {ultima.endereco ? ` · ${ultima.endereco}` : ""}
          </p>
        ) : localizacao ? (
          <p className="text-sm text-gray-500">Nenhuma posição recebida.</p>
        ) : (
          <p className="text-sm text-gray-500">{localErro ? "Não foi possível carregar a localização." : "Carregando localização…"}</p>
        )}
        {localErro && localizacao ? <p className="text-xs text-amber-800">Não foi possível atualizar a localização agora.</p> : null}
        <div className="mt-auto flex flex-wrap gap-3 text-sm">
          {ultima?.mapa ? (
            <a href={ultima.mapa} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-medium text-[#0F766E]">
              Ver no mapa <ExternalLink size={14} />
            </a>
          ) : null}
          <Link href={hrefLocalizacao} className="font-medium text-[#0F766E]">Abrir localização</Link>
        </div>
      </div>

      <div className="flex flex-col gap-2 rounded-2xl border border-[#E2E8EC] bg-white p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="flex items-center gap-2 font-semibold text-[#0F766E]"><Siren size={18} /> Alertas de hoje</p>
          {doDia ? <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${doDia.length ? "bg-red-50 text-red-700" : "bg-gray-100 text-gray-600"}`}>{doDia.length}</span> : null}
        </div>
        {doDia == null ? (
          <p className="text-sm text-gray-500">{alertasErro ? "Não foi possível carregar os alertas." : "Carregando alertas…"}</p>
        ) : amostra.length === 0 ? (
          <p className="text-sm text-gray-500">Nenhum alerta hoje.</p>
        ) : (
          <ul className="space-y-1 text-sm text-gray-800">
            {amostra.map((a) => (
              <li key={a.id}>
                <b>{quando(a.criado_em)}</b> · {a.tipo_nome}{a.valor ? ` · ${a.valor}` : ""}
              </li>
            ))}
            {doDia.length > amostra.length ? <li className="text-xs text-gray-500">e mais {doDia.length - amostra.length}</li> : null}
          </ul>
        )}
        <Link href={hrefAlertas} className="mt-auto text-sm font-medium text-[#0F766E]">Ver alertas</Link>
      </div>
    </div>
  );
}
