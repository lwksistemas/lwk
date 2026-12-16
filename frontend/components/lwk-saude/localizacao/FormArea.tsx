"use client";

import dynamic from "next/dynamic";
import { useState } from "react";
import { AlertTriangle, MapPin, Search, Watch } from "lucide-react";
import { quando } from "@/components/lwk-saude/pessoa/situacao";
import { BotaoPrimario } from "@/components/lwk-saude/SaudeShell";
import { consultaCep, formatarCep } from "@/lib/consulta-cep";
import { mensagemErro, SaudeAPI, type AreaSegura, type DadosArea, type EnderecoEncontrado, type PosicaoSaude } from "@/lib/lwk-saude-api";

// Leaflet usa window: carrega só no navegador.
const MapaArea = dynamic(() => import("@/components/lwk-saude/MapaArea"), {
  ssr: false,
  loading: () => <div className="grid h-[320px] place-items-center rounded-xl bg-gray-100 text-sm text-gray-500">Carregando mapa…</div>,
});

const CAMPO = "min-h-[44px] w-full rounded-xl border border-[#CBD5E1] bg-white px-3 text-sm focus:border-[#0F766E] focus:outline-none";
const DIAS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];

export function distancia(m: number) {
  return m < 1000 ? `${Math.round(m)} m` : `${(m / 1000).toFixed(1).replace(".0", "").replace(".", ",")} km`;
}

/** Haversine (m), igual ao servidor. */
export function distanciaM(a: { latitude: number; longitude: number }, b: { latitude: number; longitude: number }) {
  const r = 6371000;
  const rad = (g: number) => (g * Math.PI) / 180;
  const dp = rad(b.latitude - a.latitude);
  const dl = rad(b.longitude - a.longitude);
  const h = Math.sin(dp / 2) ** 2 + Math.cos(rad(a.latitude)) * Math.cos(rad(b.latitude)) * Math.sin(dl / 2) ** 2;
  return 2 * r * Math.asin(Math.sqrt(h));
}

/** "-21.17, -47.81" colado do Google Maps. */
function lerCoordenadas(texto: string): { latitude: number; longitude: number } | null {
  const m = texto.trim().match(/^(-?\d{1,2}(?:\.\d+)?)\s*[,;\s]\s*(-?\d{1,3}(?:\.\d+)?)$/);
  if (!m) return null;
  const latitude = Number(m[1]);
  const longitude = Number(m[2]);
  return Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180 ? { latitude, longitude } : null;
}

export function FormArea({
  pessoaId,
  area,
  raios,
  raioPadrao,
  raioMinimo,
  raioMaximo,
  raioAviso,
  posicaoRelogio,
  posicaoValidaMs,
  aoSalvar,
  aoCancelar,
}: {
  pessoaId: number;
  area: AreaSegura | null;
  raios: number[];
  raioPadrao: number;
  raioMinimo: number;
  raioMaximo: number;
  raioAviso: number;
  posicaoRelogio: PosicaoSaude | null;
  /** Mais velha que isso: "posição desatualizada". */
  posicaoValidaMs: number;
  aoSalvar: () => void;
  aoCancelar: () => void;
}) {
  const [nome, setNome] = useState(area?.nome ?? "");
  const [busca, setBusca] = useState("");
  const [resultados, setResultados] = useState<EnderecoEncontrado[] | null>(null);
  const [escolhido, setEscolhido] = useState<EnderecoEncontrado | null>(
    area ? { endereco: area.endereco, latitude: area.latitude, longitude: area.longitude } : null,
  );
  const [cep, setCep] = useState("");
  const [numero, setNumero] = useState("");
  const [raio, setRaio] = useState(area?.raio_m ?? raioPadrao);
  const [personalizado, setPersonalizado] = useState(area ? !raios.includes(area.raio_m) : false);
  const [vinteQuatro, setVinteQuatro] = useState(!(area?.hora_inicio && area?.hora_fim) && !(area?.dias?.length));
  const [dias, setDias] = useState<number[]>(area?.dias?.length ? area.dias : [0, 1, 2, 3, 4, 5, 6]);
  const [horaInicio, setHoraInicio] = useState(area?.hora_inicio ?? "");
  const [horaFim, setHoraFim] = useState(area?.hora_fim ?? "");
  const [avisarSaida, setAvisarSaida] = useState(area?.avisar_saida ?? true);
  const [avisarRetorno, setAvisarRetorno] = useState(area?.avisar_retorno ?? true);
  const [individual, setIndividual] = useState(area?.saida_individual ?? false);
  const [reforco, setReforco] = useState(area?.reforco ?? false);
  const [erro, setErro] = useState("");
  const [ocupado, setOcupado] = useState(false);

  const relogioAntigo = posicaoRelogio ? Date.now() - new Date(posicaoRelogio.em).getTime() > posicaoValidaMs : false;
  const distRelogio = posicaoRelogio && escolhido ? distanciaM(posicaoRelogio, escolhido) : null;

  async function buscar(e?: React.FormEvent) {
    e?.preventDefault();
    const coord = lerCoordenadas(busca);
    if (coord) {
      setEscolhido({ endereco: `Coordenadas ${coord.latitude}, ${coord.longitude}`, ...coord });
      setResultados(null);
      return;
    }
    setOcupado(true);
    setErro("");
    try {
      const lista = await SaudeAPI.buscarEndereco(busca);
      setResultados(lista);
      if (!lista.length) setErro("Endereço não encontrado. Confira rua, número e cidade, ou cole as coordenadas do Google Maps.");
    } catch (falha) {
      setErro(mensagemErro(falha, "A busca de endereço não respondeu."));
    } finally {
      setOcupado(false);
    }
  }

  async function buscarPorCep() {
    setOcupado(true);
    setErro("");
    try {
      const end = await consultaCep(cep);
      if (!end || !end.logradouro) {
        setErro("CEP não encontrado ou sem rua. Digite o endereço no campo abaixo.");
        return;
      }
      const consulta = [`${end.logradouro}${numero.trim() ? `, ${numero.trim()}` : ""}`, end.bairro, `${end.cidade} - ${end.uf}`].filter(Boolean).join(", ");
      setBusca(consulta);
      let lista = await SaudeAPI.buscarEndereco(consulta);
      if (!lista.length && numero.trim()) lista = await SaudeAPI.buscarEndereco(`${end.logradouro}, ${end.bairro}, ${end.cidade} - ${end.uf}`);
      setResultados(lista);
      if (!lista.length) setErro("Não achei esse endereço no mapa. Confira o número ou cole as coordenadas do Google Maps.");
    } catch (falha) {
      setErro(mensagemErro(falha, "A busca de endereço não respondeu."));
    } finally {
      setOcupado(false);
    }
  }

  function usarRelogio() {
    if (!posicaoRelogio) return;
    if (relogioAntigo && !window.confirm(`A última posição do relógio é de ${quando(posicaoRelogio.em)} e pode não ser o local atual. Usar mesmo assim?`)) return;
    setEscolhido({ endereco: posicaoRelogio.endereco || "Posição do relógio", latitude: posicaoRelogio.latitude, longitude: posicaoRelogio.longitude });
    setResultados(null);
  }

  async function salvar() {
    if (!escolhido) return setErro("Escolha o endereço da área.");
    if (!vinteQuatro && (!horaInicio || !horaFim) && dias.length === 7) return setErro("Informe o horário inicial e final, ou escolha 24 horas.");
    if (!vinteQuatro && !dias.length) return setErro("Escolha pelo menos um dia da semana.");
    setOcupado(true);
    setErro("");
    const dados: DadosArea = {
      nome,
      endereco: escolhido.endereco,
      latitude: escolhido.latitude,
      longitude: escolhido.longitude,
      raio_m: raio,
      dias: vinteQuatro || dias.length === 7 ? [] : dias,
      hora_inicio: vinteQuatro ? "" : horaInicio,
      hora_fim: vinteQuatro ? "" : horaFim,
      avisar_saida: avisarSaida,
      avisar_retorno: avisarRetorno,
      saida_individual: individual,
      reforco,
    };
    try {
      if (area) await SaudeAPI.salvarArea(area.id, dados);
      else await SaudeAPI.criarArea(pessoaId, dados);
      aoSalvar();
    } catch (falha) {
      setErro(mensagemErro(falha, "Não foi possível salvar a área."));
    } finally {
      setOcupado(false);
    }
  }

  const chip = (ativo: boolean) => `min-h-[36px] rounded-full px-3 text-xs font-semibold ${ativo ? "bg-[#0F766E] text-white" : "bg-white text-gray-700 ring-1 ring-[#CBD5E1]"}`;

  return (
    <div className="space-y-3 rounded-2xl border-2 border-[#0F766E] bg-[#F0FDFA] p-4">
      <h3 className="font-semibold text-[#0F766E]">{area ? `Editar área: ${area.nome}` : "Nova área segura"}</h3>
      <div className="grid grid-cols-1 gap-4 [&>*]:min-w-0 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
        <div className="space-y-3">
          <label className="block text-sm">
            <span className="text-gray-700">Nome</span>
            <input className={`${CAMPO} mt-1`} value={nome} onChange={(e) => setNome(e.target.value)} placeholder="Casa, Escola, Casa da avó…" maxLength={60} />
          </label>
          <div className="text-sm">
            <span className="text-gray-700">CEP e número (mais preciso)</span>
            <div className="mt-1 flex gap-2">
              <input className={CAMPO} value={cep} onChange={(e) => setCep(formatarCep(e.target.value))} placeholder="00000-000" inputMode="numeric" maxLength={9} />
              <input className={`${CAMPO} max-w-[100px]`} value={numero} onChange={(e) => setNumero(e.target.value)} placeholder="Número" maxLength={10} />
              <button type="button" onClick={buscarPorCep} disabled={ocupado || cep.replace(/\D/g, "").length !== 8} className="inline-flex min-h-[44px] shrink-0 items-center gap-1 rounded-xl border border-[#0F766E] px-3 font-semibold text-[#0F766E] disabled:opacity-50">
                <Search size={16} /> CEP
              </button>
            </div>
          </div>
          <form onSubmit={buscar} className="text-sm">
            <span className="text-gray-700">Endereço ou coordenadas</span>
            <div className="mt-1 flex gap-2">
              <input className={CAMPO} value={busca} onChange={(e) => setBusca(e.target.value)} placeholder="Rua, número, cidade · ou -21.1700, -47.8100" />
              <button type="submit" disabled={ocupado || busca.trim().length < 5} className="inline-flex min-h-[44px] shrink-0 items-center gap-1 rounded-xl border border-[#0F766E] px-3 font-semibold text-[#0F766E] disabled:opacity-50">
                <Search size={16} /> Buscar
              </button>
            </div>
          </form>
          {posicaoRelogio ? (
            <div className={`rounded-xl p-3 text-xs ${relogioAntigo ? "bg-amber-50 text-amber-900" : "bg-white text-gray-700 ring-1 ring-[#E2E8EC]"}`}>
              <button type="button" onClick={usarRelogio} className="mb-1 inline-flex min-h-[36px] items-center gap-1 rounded-lg bg-white px-3 text-sm font-semibold text-[#0F766E] ring-1 ring-[#0F766E]">
                <Watch size={15} /> Usar a posição do relógio
              </button>
              <p>
                Capturada {quando(posicaoRelogio.em)}
                {posicaoRelogio.precisao_m != null ? ` · precisão ~${Math.round(posicaoRelogio.precisao_m)} m` : " · precisão não informada"}
                {relogioAntigo ? " · posição desatualizada: pode não ser o local atual" : ""}
              </p>
            </div>
          ) : null}
          {resultados?.length ? (
            <div className="space-y-1">
              <p className="text-xs text-gray-600">Escolha o endereço certo:</p>
              {resultados.map((r) => (
                <button key={`${r.latitude},${r.longitude}`} type="button" onClick={() => { setEscolhido(r); setResultados(null); }} className="block w-full rounded-xl bg-white p-3 text-left text-sm ring-1 ring-[#E2E8EC] hover:ring-[#0F766E]">
                  {r.endereco}
                </button>
              ))}
            </div>
          ) : null}
          <div className="text-sm">
            <span className="text-gray-700">Raio (avisar quando se afastar mais de)</span>
            <div className="mt-1 flex flex-wrap gap-1.5">
              {raios.map((r) => (
                <button key={r} type="button" className={chip(!personalizado && raio === r)} onClick={() => { setPersonalizado(false); setRaio(r); }}>{distancia(r)}</button>
              ))}
              <button type="button" className={chip(personalizado)} onClick={() => setPersonalizado(true)}>Personalizado</button>
            </div>
            {personalizado ? (
              <label className="mt-2 flex items-center gap-2">
                <input type="number" min={raioMinimo} max={raioMaximo} className={`${CAMPO} max-w-[140px]`} value={raio} onChange={(e) => setRaio(Number(e.target.value))} />
                <span className="text-xs text-gray-600">metros (de {raioMinimo} m a {raioMaximo / 1000} km)</span>
              </label>
            ) : null}
            {raio < raioAviso ? (
              <p className="mt-2 flex gap-2 rounded-xl bg-amber-50 p-2 text-xs text-amber-900">
                <AlertTriangle size={14} className="mt-0.5 shrink-0" />
                Raio pequeno: a precisão do relógio varia (normalmente cerca de 20 m, às vezes 100 m ou mais em locais fechados). Perto do limite pode haver aviso indevido ou demora para decidir.
              </p>
            ) : null}
          </div>
          <div className="text-sm">
            <span className="text-gray-700">Quando vale</span>
            <div className="mt-1 flex flex-wrap gap-1.5">
              <button type="button" className={chip(vinteQuatro)} onClick={() => setVinteQuatro(true)}>24 horas</button>
              <button type="button" className={chip(!vinteQuatro)} onClick={() => setVinteQuatro(false)}>Dias e horários</button>
            </div>
            {!vinteQuatro ? (
              <div className="mt-2 space-y-2">
                <div className="flex flex-wrap gap-1">
                  {DIAS.map((d, i) => (
                    <button key={d} type="button" className={chip(dias.includes(i))} onClick={() => setDias(dias.includes(i) ? dias.filter((x) => x !== i) : [...dias, i].sort())}>{d}</button>
                  ))}
                </div>
                <div className="flex items-center gap-2">
                  <input type="time" className={`${CAMPO} max-w-[130px]`} value={horaInicio} onChange={(e) => setHoraInicio(e.target.value)} aria-label="Horário inicial" />
                  <span className="text-xs text-gray-600">até</span>
                  <input type="time" className={`${CAMPO} max-w-[130px]`} value={horaFim} onChange={(e) => setHoraFim(e.target.value)} aria-label="Horário final" />
                </div>
                <p className="text-xs text-gray-500">O fim do horário não gera aviso de saída: a área só deixa de valer.</p>
              </div>
            ) : null}
          </div>
          <div className="space-y-1 text-sm">
            <label className="flex items-center gap-2"><input type="checkbox" className="h-5 w-5" checked={avisarSaida} onChange={(e) => setAvisarSaida(e.target.checked)} /> Avisar ao sair</label>
            <label className="flex items-center gap-2"><input type="checkbox" className="h-5 w-5" checked={avisarRetorno} onChange={(e) => setAvisarRetorno(e.target.checked)} /> Avisar ao voltar</label>
            <label className="flex items-start gap-2"><input type="checkbox" className="mt-0.5 h-5 w-5 shrink-0" checked={individual} onChange={(e) => setIndividual(e.target.checked)} /> <span>Avisar a saída desta área mesmo com a pessoa dentro de outra área segura</span></label>
            <label className="flex items-center gap-2"><input type="checkbox" className="h-5 w-5" checked={reforco} onChange={(e) => setReforco(e.target.checked)} /> Acompanhamento reforçado após a saída</label>
          </div>
        </div>
        <div className="space-y-2">
          {escolhido ? (
            <>
              <MapaArea
                latitude={escolhido.latitude}
                longitude={escolhido.longitude}
                raio={raio}
                relogio={posicaoRelogio ? { latitude: posicaoRelogio.latitude, longitude: posicaoRelogio.longitude, precisao_m: posicaoRelogio.precisao_m, em: posicaoRelogio.em, antiga: relogioAntigo } : null}
                aoMover={(lat, lon) => setEscolhido({ endereco: escolhido.endereco, latitude: lat, longitude: lon })}
              />
              <p className="flex flex-wrap items-start gap-2 text-sm">
                <MapPin size={16} className="mt-0.5 shrink-0 text-[#DC2626]" />
                <span className="min-w-0 flex-1">
                  {escolhido.endereco} · raio de {distancia(raio)}
                  <span className="block text-xs text-gray-500">
                    Centro {escolhido.latitude.toFixed(6)}, {escolhido.longitude.toFixed(6)} (arraste o marcador vermelho para ajustar).
                    {distRelogio != null ? ` Relógio (azul) a ${distancia(distRelogio)} do centro${relogioAntigo ? ", posição desatualizada" : ""}.` : ""}
                  </span>
                </span>
              </p>
            </>
          ) : (
            <div className="grid h-[320px] place-items-center rounded-xl bg-white p-4 text-center text-sm text-gray-500 ring-1 ring-[#E2E8EC]">
              Busque o endereço, cole as coordenadas ou use a posição do relógio para ver a área no mapa.
            </div>
          )}
        </div>
      </div>
      {erro ? <p className="rounded-lg bg-red-50 p-2 text-sm text-red-700">{erro}</p> : null}
      <div className="flex justify-end gap-2">
        <button type="button" onClick={aoCancelar} className="min-h-[44px] rounded-xl px-4 text-sm hover:bg-white">Cancelar</button>
        <BotaoPrimario onClick={salvar} disabled={ocupado || !nome.trim() || !escolhido || raio < raioMinimo || raio > raioMaximo}>{ocupado ? "Salvando…" : "Salvar área"}</BotaoPrimario>
      </div>
    </div>
  );
}
