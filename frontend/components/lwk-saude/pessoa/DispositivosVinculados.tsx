"use client";

import { BatteryCharging, BatteryLow, BatteryMedium, QrCode, RefreshCw, Smartphone, Watch } from "lucide-react";
import { BotaoPrimario } from "@/components/lwk-saude/SaudeShell";
import type { DispositivoSaude } from "@/lib/lwk-saude-api";
import { quando, situacaoCelularDispositivo, situacaoRelogioDispositivo, SITUACAO } from "./situacao";

const HORA = 60 * 60 * 1000;

function idadeMs(iso: string | null | undefined) {
  return iso ? Date.now() - new Date(iso).getTime() : Infinity;
}

function Selo({ texto, tipo }: { texto: string; tipo: keyof typeof SITUACAO }) {
  const s = SITUACAO[tipo];
  return <span className="shrink-0 whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold" style={{ color: s.cor, background: s.fundo }}>{texto}</span>;
}

function Bateria({ nivel, carregando, minimo }: { nivel: number | null; carregando: boolean; minimo: number }) {
  if (nivel === null) return <span className="text-gray-500">Indisponível</span>;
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

export function situacaoCelular(d: DispositivoSaude) {
  return situacaoCelularDispositivo(d);
}

export function CardCelular({ d, minimo, aoDesconectar, aoParear }: { d: DispositivoSaude; minimo: number; aoDesconectar?: () => void; aoParear?: () => void }) {
  const s = situacaoCelularDispositivo(d);
  return (
    <div className="flex h-full flex-col gap-3 rounded-2xl border border-[#E2E8EC] bg-white p-4">
      <div className="flex flex-wrap items-start gap-3">
        <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-[#CCFBF1] text-[#0F766E]"><Smartphone size={22} /></span>
        <div className="min-w-[8rem] flex-1">
          <p className="text-xs text-gray-500">Celular</p>
          <p className="truncate font-semibold">{d.nome}</p>
          {d.modelo ? <p className="truncate text-xs text-gray-500">{d.modelo}</p> : null}
        </div>
        <Selo texto={s.texto} tipo={s.tipo} />
      </div>
      <p className="text-xs text-gray-500">{s.detalhe}</p>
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

export function CardRelogio({
  d,
  direto,
  ultimaDoRelogio,
  minimo,
  semMedirHoras,
  aoParearRelogio,
  aoDesconectar,
}: {
  /** Aparelho de onde vem a bateria do relógio: o relógio direto ou o celular (que repassa). */
  d?: DispositivoSaude;
  /** Relógio com o app LWK enviando direto pelo Wi-Fi/4G. */
  direto?: DispositivoSaude;
  ultimaDoRelogio: string | null;
  minimo: number;
  semMedirHoras: number;
  aoParearRelogio?: () => void;
  aoDesconectar?: () => void;
}) {
  const fonte = direto ?? d;
  const s = situacaoRelogioDispositivo(fonte, ultimaDoRelogio, semMedirHoras, direto);
  return (
    <div className="flex h-full flex-col gap-3 rounded-2xl border border-[#E2E8EC] bg-white p-4">
      <div className="flex flex-wrap items-start gap-3">
        <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-[#EEF2FF] text-[#4F46E5]"><Watch size={22} /></span>
        <div className="min-w-[8rem] flex-1">
          <p className="text-xs text-gray-500">{direto ? "Smartwatch · envio direto" : "Smartwatch"}</p>
          <p className="truncate font-semibold">{fonte?.relogio_nome || "Relógio"}</p>
          {fonte?.relogio_modelo ? <p className="truncate text-xs text-gray-500">{fonte.relogio_modelo}</p> : null}
        </div>
        <Selo texto={s.texto} tipo={s.tipo} />
      </div>
      <p className="text-xs text-gray-500">{s.detalhe}</p>
      <div className="space-y-1">
        {direto ? <Linha rotulo="App LWK Saúde">{direto.versao_app ? `v${direto.versao_app}` : "—"}</Linha> : null}
        <Linha rotulo="Bateria"><Bateria nivel={fonte?.bateria_relogio ?? null} carregando={Boolean(fonte?.relogio_carregando)} minimo={minimo} /></Linha>
        {direto ? (
          <Linha rotulo="Último envio">{quando(direto.ultimo_contato_em)}</Linha>
        ) : (
          <Linha rotulo="Comunicação direta">{fonte?.bateria_relogio_em ? quando(fonte.bateria_relogio_em) : "não confirmada"}</Linha>
        )}
        <Linha rotulo="Última medição do relógio">{quando(ultimaDoRelogio)}</Linha>
      </div>
      {!direto && (fonte?.bateria_relogio === null || !fonte) ? (
        <p className="rounded-xl bg-amber-50 p-2 text-xs text-amber-800">
          A bateria e a comunicação direta do relógio aparecem com o app LWK Saúde instalado no relógio. As medições que chegam pelo app do fabricante continuam valendo.
        </p>
      ) : null}
      {aoParearRelogio || (direto && aoDesconectar) ? (
        <div className="mt-auto flex flex-wrap gap-2">
          {aoParearRelogio ? (
            <button type="button" onClick={aoParearRelogio} className="inline-flex min-h-[36px] items-center gap-1 rounded-lg border border-[#E2E8EC] px-3 py-1.5 text-xs">
              <Watch size={14} /> {direto ? "Trocar relógio" : "Parear relógio"}
            </button>
          ) : null}
          {direto && aoDesconectar ? (
            <button type="button" onClick={aoDesconectar} className="rounded-lg px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50">Desconectar relógio</button>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

/** Separa celulares e relógio direto de uma pessoa. */
export function separarDispositivos(dispositivos: DispositivoSaude[]) {
  const ativos = dispositivos.filter((d) => d.ativo);
  const celulares = ativos.filter((d) => d.tipo !== "relogio");
  const relogio = ativos.find((d) => d.tipo === "relogio");
  return { celulares, relogio };
}

/** Celular e smartwatch da pessoa, lado a lado. */
export function DispositivosVinculados({
  dispositivos,
  ultimaDoRelogio,
  minimo,
  semMedirHoras,
  aoDesconectar,
  aoParear,
  aoParearRelogio,
  podeParear,
}: {
  dispositivos: DispositivoSaude[];
  ultimaDoRelogio: string | null;
  minimo: number;
  semMedirHoras: number;
  aoDesconectar: (id: number) => void;
  aoParear: () => void;
  aoParearRelogio?: () => void;
  podeParear: boolean;
}) {
  const { celulares, relogio } = separarDispositivos(dispositivos);
  const principal = celulares[0];
  return (
    <div className="rounded-2xl border border-[#E2E8EC] bg-[#F8FAFB] p-4">
      <h2 className="mb-3 flex items-center gap-2 font-semibold text-[#0F766E]"><Smartphone size={18} /> Dispositivos vinculados</h2>
      <div className="grid grid-cols-1 gap-3 [&>*]:min-w-0 lg:grid-cols-2">
        {principal ? (
          <CardCelular d={principal} minimo={minimo} aoDesconectar={() => aoDesconectar(principal.id)} aoParear={podeParear ? aoParear : undefined} />
        ) : (
          <div className="flex flex-col items-start gap-3 rounded-2xl border border-dashed border-[#CBD5E1] bg-white p-4 text-sm text-gray-600">
            <span className="flex items-center gap-2 font-semibold text-gray-800"><Smartphone size={18} /> Nenhum celular pareado</span>
            {relogio
              ? "O relógio já envia sozinho. O celular é opcional: traz sono, oxigenação e pressão do app do fabricante."
              : "As medições chegam pelo app LWK Saúde no celular da pessoa, que lê o Samsung Health, ou direto pelo app no relógio."}
            <BotaoPrimario onClick={aoParear} disabled={!podeParear}><QrCode size={16} /> Mostrar QR code</BotaoPrimario>
          </div>
        )}
        <CardRelogio
          d={principal}
          direto={relogio}
          ultimaDoRelogio={ultimaDoRelogio}
          minimo={minimo}
          semMedirHoras={semMedirHoras}
          aoParearRelogio={podeParear ? aoParearRelogio : undefined}
          aoDesconectar={relogio ? () => aoDesconectar(relogio.id) : undefined}
        />
      </div>
      {celulares.length > 1 ? (
        <p className="mt-2 text-xs text-gray-500">Mais {celulares.length - 1} celular(es) pareado(s) — veja em Dispositivos.</p>
      ) : null}
    </div>
  );
}
