"use client";

import { BatteryCharging, BatteryLow, BatteryMedium, QrCode, RefreshCw, Smartphone, Watch } from "lucide-react";
import { BotaoPrimario } from "@/components/lwk-saude/SaudeShell";
import type { DispositivoSaude } from "@/lib/lwk-saude-api";
import { quando, SITUACAO } from "./situacao";

const HORA = 60 * 60 * 1000;

function idadeMs(iso: string | null | undefined) {
  return iso ? Date.now() - new Date(iso).getTime() : Infinity;
}

function Selo({ texto, tipo }: { texto: string; tipo: keyof typeof SITUACAO }) {
  const s = SITUACAO[tipo];
  return <span className="rounded-full px-2.5 py-1 text-xs font-semibold" style={{ color: s.cor, background: s.fundo }}>{texto}</span>;
}

function Bateria({ nivel, carregando, minimo }: { nivel: number | null; carregando: boolean; minimo: number }) {
  if (nivel === null) return <span className="text-gray-500">—</span>;
  const Icone = carregando ? BatteryCharging : nivel < 30 ? BatteryLow : BatteryMedium;
  const baixa = !carregando && nivel < minimo;
  return (
    <span className={`inline-flex items-center gap-1 ${baixa ? "font-semibold text-red-700" : ""}`}>
      <Icone size={14} /> {nivel}%{carregando ? " (carregando)" : ""}
    </span>
  );
}

function Linha({ rotulo, children }: { rotulo: string; children: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-3 text-sm">
      <span className="text-gray-500">{rotulo}</span>
      <span className="text-right text-gray-800">{children}</span>
    </div>
  );
}

export function situacaoCelular(d: DispositivoSaude, minimo: number) {
  if (!d.ultimo_contato_em) return { texto: "Aguardando sincronização", tipo: "neutro" as const };
  if (idadeMs(d.ultimo_contato_em) > HORA) return { texto: "Sem comunicação", tipo: "erro" as const };
  if (d.bateria_celular !== null && !d.celular_carregando && d.bateria_celular < minimo) return { texto: "Bateria baixa", tipo: "atencao" as const };
  return { texto: "Sincronizando", tipo: "ok" as const };
}

/** O celular falar com o servidor não quer dizer que o relógio esteja medindo: avaliados separadamente. */
export function situacaoRelogio(d: DispositivoSaude | undefined, ultimaDoRelogio: string | null, minimo: number, semMedirHoras: number) {
  const temBateria = d?.bateria_relogio !== null && d?.bateria_relogio !== undefined;
  if (!temBateria && !ultimaDoRelogio) return { texto: "Aguardando conexão / sem dados", tipo: "neutro" as const };
  if (temBateria && d && !d.relogio_carregando && (d.bateria_relogio ?? 100) < minimo) return { texto: "Bateria baixa", tipo: "atencao" as const };
  if (semMedirHoras > 0 && idadeMs(ultimaDoRelogio) > semMedirHoras * HORA) return { texto: "Sem medições recentes", tipo: "atencao" as const };
  if (temBateria && idadeMs(d?.bateria_relogio_em) > HORA) return { texto: "Sem comunicação", tipo: "erro" as const };
  return { texto: "Medindo", tipo: "ok" as const };
}

export function CardCelular({ d, minimo, aoDesconectar, aoParear }: { d: DispositivoSaude; minimo: number; aoDesconectar?: () => void; aoParear?: () => void }) {
  const s = situacaoCelular(d, minimo);
  return (
    <div className="flex h-full flex-col gap-3 rounded-2xl border border-[#E2E8EC] bg-white p-4">
      <div className="flex items-start gap-3">
        <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-[#CCFBF1] text-[#0F766E]"><Smartphone size={22} /></span>
        <div className="min-w-0 flex-1">
          <p className="text-xs text-gray-500">Celular</p>
          <p className="truncate font-semibold">{d.nome}</p>
        </div>
        <Selo texto={s.texto} tipo={s.tipo} />
      </div>
      <div className="space-y-1">
        <Linha rotulo="App LWK Saúde">{d.versao_app ? `v${d.versao_app}` : "—"}</Linha>
        <Linha rotulo="Bateria"><Bateria nivel={d.bateria_celular} carregando={d.celular_carregando} minimo={minimo} /></Linha>
        <Linha rotulo="Última comunicação">{quando(d.ultimo_contato_em)}</Linha>
        <Linha rotulo="Pareado em">{quando(d.pareado_em)}</Linha>
      </div>
      {aoDesconectar || aoParear ? (
        <div className="mt-auto flex flex-wrap gap-2">
          {aoParear ? (
            <button type="button" onClick={aoParear} className="inline-flex items-center gap-1 rounded-lg border border-[#E2E8EC] px-3 py-1.5 text-xs"><RefreshCw size={14} /> Novo pareamento</button>
          ) : null}
          {aoDesconectar ? (
            <button type="button" onClick={aoDesconectar} className="rounded-lg px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50">Desconectar</button>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

export function CardRelogio({ d, ultimaDoRelogio, minimo, semMedirHoras }: { d?: DispositivoSaude; ultimaDoRelogio: string | null; minimo: number; semMedirHoras: number }) {
  const s = situacaoRelogio(d, ultimaDoRelogio, minimo, semMedirHoras);
  return (
    <div className="flex h-full flex-col gap-3 rounded-2xl border border-[#E2E8EC] bg-white p-4">
      <div className="flex items-start gap-3">
        <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-[#EEF2FF] text-[#4F46E5]"><Watch size={22} /></span>
        <div className="min-w-0 flex-1">
          <p className="text-xs text-gray-500">Smartwatch</p>
          <p className="truncate font-semibold">{d?.relogio_nome || "Relógio"}</p>
        </div>
        <Selo texto={s.texto} tipo={s.tipo} />
      </div>
      <div className="space-y-1">
        <Linha rotulo="Bateria"><Bateria nivel={d?.bateria_relogio ?? null} carregando={Boolean(d?.relogio_carregando)} minimo={minimo} /></Linha>
        <Linha rotulo="Última comunicação">{quando(d?.bateria_relogio_em)}</Linha>
        <Linha rotulo="Última medição">{quando(ultimaDoRelogio)}</Linha>
      </div>
      {d?.bateria_relogio === null || !d ? (
        <p className="mt-auto rounded-xl bg-amber-50 p-2 text-xs text-amber-800">
          A bateria do relógio aparece depois de instalar o app LWK Saúde no relógio.
        </p>
      ) : null}
    </div>
  );
}

/** Celular e smartwatch da pessoa, lado a lado. */
export function DispositivosVinculados({
  dispositivos,
  ultimaDoRelogio,
  minimo,
  semMedirHoras,
  aoDesconectar,
  aoParear,
  podeParear,
}: {
  dispositivos: DispositivoSaude[];
  ultimaDoRelogio: string | null;
  minimo: number;
  semMedirHoras: number;
  aoDesconectar: (id: number) => void;
  aoParear: () => void;
  podeParear: boolean;
}) {
  const ativos = dispositivos.filter((d) => d.ativo);
  const principal = ativos[0];
  return (
    <div className="rounded-2xl border border-[#E2E8EC] bg-[#F8FAFB] p-4">
      <h2 className="mb-3 flex items-center gap-2 font-semibold text-[#0F766E]"><Smartphone size={18} /> Dispositivos vinculados</h2>
      <div className="grid gap-3 md:grid-cols-2">
        {principal ? (
          <CardCelular d={principal} minimo={minimo} aoDesconectar={() => aoDesconectar(principal.id)} aoParear={podeParear ? aoParear : undefined} />
        ) : (
          <div className="flex flex-col items-start gap-3 rounded-2xl border border-dashed border-[#CBD5E1] bg-white p-4 text-sm text-gray-600">
            <span className="flex items-center gap-2 font-semibold text-gray-800"><Smartphone size={18} /> Nenhum celular pareado</span>
            As medições chegam pelo app LWK Saúde no celular da pessoa, que lê o Samsung Health.
            <BotaoPrimario onClick={aoParear} disabled={!podeParear}><QrCode size={16} /> Mostrar QR code</BotaoPrimario>
          </div>
        )}
        <CardRelogio d={principal} ultimaDoRelogio={ultimaDoRelogio} minimo={minimo} semMedirHoras={semMedirHoras} />
      </div>
      {ativos.length > 1 ? (
        <p className="mt-2 text-xs text-gray-500">Mais {ativos.length - 1} celular(es) pareado(s) — veja em Dispositivos.</p>
      ) : null}
    </div>
  );
}
