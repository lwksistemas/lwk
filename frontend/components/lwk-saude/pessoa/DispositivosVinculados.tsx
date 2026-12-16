"use client";

import { BatteryCharging, BatteryLow, BatteryMedium, QrCode, RefreshCw, Smartphone, Watch } from "lucide-react";
import { BotaoPrimario } from "@/components/lwk-saude/SaudeShell";
import type { DispositivoSaude, EstadoRelogio, MonitoramentoRelogio } from "@/lib/lwk-saude-api";
import { quando, situacaoCelularDispositivo, situacaoRelogioDispositivo, SITUACAO } from "./situacao";

/** Estado do servidor (estado_relogio.py) → cor do selo. Só o estado ATUAL aparece no card. */
const TIPO_ESTADO: Record<EstadoRelogio, keyof typeof SITUACAO> = {
  ativo: "ok",
  carregando: "neutro",
  fora_do_pulso: "atencao",
  sem_comunicacao: "erro",
  sem_medicoes: "atencao",
  desconhecido: "neutro",
  sem_relogio: "neutro",
};

const DETALHE_ESTADO: Record<EstadoRelogio, string> = {
  ativo: "O relógio está comunicando e enviando medições. Isso não garante que todos os sensores funcionam nem indica a condição de saúde da pessoa.",
  carregando: "No carregador o relógio não mede: monitoramento indisponível até voltar ao pulso.",
  fora_do_pulso: "O sensor de uso do relógio informou que ele não está no pulso: monitoramento indisponível.",
  sem_comunicacao: "O relógio não fala com o servidor. Carregamento ou fora do pulso informados antes não valem mais.",
  sem_medicoes: "O relógio comunica, mas não envia medições recentes.",
  desconhecido: "Ainda não há dados suficientes para saber a situação. Não considere como normal.",
  sem_relogio: "Nenhum relógio com o app LWK Saúde conectado.",
};

/** "há 2 h 10 min" a partir do início da situação. */
function decorrido(iso: string | null | undefined) {
  if (!iso) return "";
  const min = Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 60_000));
  if (min < 1) return "agora";
  if (min < 60) return `há ${min} min`;
  const h = Math.floor(min / 60);
  return h < 24 ? `há ${h} h ${min % 60} min` : `há ${Math.floor(h / 24)} d ${h % 24} h`;
}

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
  monitoramento,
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
  /** Estado calculado no servidor (relógio direto). Sem ele, vale o cálculo antigo pelo celular. */
  monitoramento?: MonitoramentoRelogio | null;
}) {
  const fonte = direto ?? d;
  const antigo = situacaoRelogioDispositivo(fonte, ultimaDoRelogio, semMedirHoras, direto);
  const m = direto && monitoramento && monitoramento.estado !== "sem_relogio" ? monitoramento : null;
  const s = m
    ? {
        texto: m.rotulo,
        tipo: TIPO_ESTADO[m.estado],
        detalhe: `${m.desde ? `Desde ${quando(m.desde)} (${decorrido(m.desde)}). ` : ""}${DETALHE_ESTADO[m.estado]}`,
      }
    : antigo;
  // Bateria só como atual se o relato for recente; senão mostra de quando é.
  const bateriaAntiga = m ? Boolean(m.bateria_em) && m.bateria_atual === false : false;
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
        <Linha rotulo="Bateria">
          {bateriaAntiga ? (
            <span className="text-gray-500">{m?.bateria ?? "—"}% em {quando(m?.bateria_em)} (relato antigo)</span>
          ) : (
            <Bateria nivel={fonte?.bateria_relogio ?? null} carregando={Boolean(fonte?.relogio_carregando)} minimo={minimo} />
          )}
        </Linha>
        {direto ? (
          <Linha rotulo="Última comunicação">{quando(m?.ultimo_contato_em ?? direto.ultimo_contato_em)}</Linha>
        ) : (
          <Linha rotulo="Comunicação direta">{fonte?.bateria_relogio_em ? quando(fonte.bateria_relogio_em) : "não confirmada"}</Linha>
        )}
        <Linha rotulo="Última medição do relógio">{quando(m?.ultima_medicao_em ?? ultimaDoRelogio)}</Linha>
        {m ? <Linha rotulo="Última rota de comunicação">{m.rota ? `${m.rota}${m.rota_em ? ` · ${quando(m.rota_em)}` : ""}` : "não informada"}</Linha> : null}
        {m && m.economia != null ? (
          <Linha rotulo="Economia de energia">
            {m.economia ? (
              <span className="font-semibold text-amber-700">
                Ligada{m.economia_desde ? ` desde ${quando(m.economia_desde)}` : ""}
                {m.economia_atual === false ? ` (informado ${quando(m.economia_em)})` : ""}
              </span>
            ) : (
              <span>Desligada{m.economia_atual === false ? ` (informado ${quando(m.economia_em)})` : ""}</span>
            )}
          </Linha>
        ) : null}
      </div>
      {m?.economia ? (
        <p className="rounded-xl bg-amber-50 p-2 text-xs text-amber-800">
          Com a economia de energia ligada, o relógio pode bloquear o Wi-Fi (comprovado no Galaxy Watch SM-L340): sem o celular por perto, os alertas podem só sair
          quando a economia for desligada.
        </p>
      ) : null}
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
  monitoramento,
}: {
  monitoramento?: MonitoramentoRelogio | null;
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
          monitoramento={monitoramento}
        />
      </div>
      {celulares.length > 1 ? (
        <p className="mt-2 text-xs text-gray-500">Mais {celulares.length - 1} celular(es) pareado(s) — veja em Dispositivos.</p>
      ) : null}
    </div>
  );
}
