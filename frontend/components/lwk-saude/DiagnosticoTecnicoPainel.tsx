"use client";

import { useMemo, useState } from "react";
import { BatteryCharging, CircleHelp, HeartPulse, RefreshCw, Watch } from "lucide-react";
import { Cartao, COR_SAUDE } from "@/components/lwk-saude/SaudeShell";
import { quando } from "@/components/lwk-saude/pessoa/situacao";
import type { DiagnosticoFc } from "@/lib/lwk-saude-api";

const GRUPOS = [
  ["todos", "Todos os eventos"],
  ["carga", "Carregamento"],
  ["pulso", "Uso no pulso"],
  ["fc", "Frequência cardíaca"],
  ["comunicacao", "Comunicação"],
  ["bateria", "Bateria"],
  ["sync", "Sincronização dos limites"],
  ["http429", "Bloqueios HTTP 429"],
] as const;

const PERIODOS = [
  ["hoje", "Hoje"],
  ["ontem", "Ontem"],
  ["24", "Últimas 24 horas"],
  ["48", "Últimas 48 horas"],
  ["7", "Últimos 7 dias"],
  ["15", "Últimos 15 dias"],
  ["30", "Últimos 30 dias"],
  ["90", "Últimos 90 dias"],
  ["personalizado", "Personalizado"],
] as const;

export type FiltroTecnico = {
  grupo: string;
  periodo: string;
  desde: string;
  ate: string;
  pagina: number;
};

function decorrido(iso: string | null | undefined) {
  if (!iso) return "horário desconhecido";
  const ms = Date.now() - new Date(iso).getTime();
  if (!Number.isFinite(ms) || ms < 0) return "horário desconhecido";
  const min = Math.floor(ms / 60000);
  if (min < 1) return "há menos de 1 min";
  if (min < 60) return `há ${min} min`;
  const h = Math.floor(min / 60);
  const resto = min % 60;
  return resto ? `há ${h} h ${resto} min` : `há ${h} h`;
}

function minutosDesde(iso: string | null | undefined) {
  if (!iso) return null;
  const ms = Date.now() - new Date(iso).getTime();
  if (!Number.isFinite(ms) || ms < 0) return null;
  return ms / 60000;
}

function estadoComunicacao(contato: string | null | undefined) {
  const min = minutosDesde(contato);
  if (min == null) return { rotulo: "Desconhecido", atualidade: "Sem evidência suficiente" };
  if (min <= 20) return { rotulo: "Comunicação atual", atualidade: "Informação atual" };
  if (min < 60) return { rotulo: "Comunicação atrasada", atualidade: "Contato entre 20 e 60 min" };
  return { rotulo: "Sem comunicação recente", atualidade: "Sem contato há mais de 1 h" };
}

function atualidadeRelato(iso: string | null | undefined, atual?: boolean) {
  if (!iso) return "Horário desconhecido";
  if (atual === false) return `Relato antigo · ${decorrido(iso)}`;
  const min = minutosDesde(iso);
  if (min == null) return "Horário desconhecido";
  if (min <= 20) return `Informação atual · ${decorrido(iso)}`;
  return `Informação desatualizada · ${decorrido(iso)}`;
}

function atualidadeFc(minutos: number | null | undefined) {
  if (minutos == null) return "Sem dado recente";
  if (minutos <= 15) return "Medição recente";
  if (minutos <= 30) return "Medição atrasada";
  if (minutos < 60) return "Medição desatualizada";
  return "Sem dado recente";
}

function informadoBool(valor: boolean | null | undefined, verdadeiro: string, falso: string) {
  if (valor === true) return verdadeiro;
  if (valor === false) return falso;
  return "não informado";
}

function mensagemEstado(dados: DiagnosticoFc) {
  const estado = dados.estado_relogio?.estado;
  const contato = dados.monitoramento?.ultimo_contato_em;
  const minutosFc = dados.monitoramento?.minutos_desde_ultima_fc;
  const pulso = dados.monitoramento?.pulso;
  if (estado === "carregando") return "Monitoramento cardíaco temporariamente indisponível. O relógio está carregando.";
  if (estado === "fora_do_pulso") return "O relógio está fora do pulso. As medições cardíacas poderão estar indisponíveis.";
  if (estado === "sem_comunicacao") return "O dispositivo não apresentou comunicação recente com o servidor.";
  if (estado === "desconhecido" || estado === "sem_relogio") return "Estado do monitoramento ainda sem dados suficientes. Nenhum valor foi presumido.";
  if (pulso?.no_pulso === true && (minutosFc == null || minutosFc > 15)) {
    return "Relógio no pulso. Aguardando uma nova frequência cardíaca válida.";
  }
  if (estado === "ativo" && minutosFc != null && minutosFc <= 15) {
    return "Há frequência cardíaca recente gravada no servidor.";
  }
  if (contato && (minutosFc == null || minutosFc > 15)) {
    return "O dispositivo está se comunicando, mas não apresentou uma frequência cardíaca válida recentemente.";
  }
  return "Estado do monitoramento ainda sem dados suficientes. Nenhum valor foi presumido.";
}

function Campo({ rotulo, valor }: { rotulo: string; valor: string }) {
  return (
    <div className="min-w-0">
      <p className="text-xs text-gray-500">{rotulo}</p>
      <p className="mt-0.5 break-words text-sm">{valor}</p>
    </div>
  );
}

export function DiagnosticoTecnicoPainel({
  dados,
  atualizadoEm,
  filtro,
  aoFiltrar,
}: {
  dados: DiagnosticoFc;
  atualizadoEm: string | null;
  filtro: FiltroTecnico;
  aoFiltrar: (filtro: FiltroTecnico) => void;
}) {
  const [grupo, setGrupo] = useState(filtro.grupo);
  const [periodo, setPeriodo] = useState(filtro.periodo);
  const [desde, setDesde] = useState(filtro.desde);
  const [ate, setAte] = useState(filtro.ate);
  const [ajudaAberta, setAjudaAberta] = useState(false);
  const [extraAberta, setExtraAberta] = useState(false);
  const estado = dados.estado_relogio as DiagnosticoFc["estado_relogio"] & {
    bateria?: number | null; bateria_em?: string | null; bateria_atual?: boolean; desde?: string | null; rota?: string;
  };
  const mon = dados.monitoramento;
  const relogio = dados.dispositivos.find((d) => d.tipo === "relogio");
  const celular = dados.dispositivos.find((d) => d.tipo === "celular");
  const sync = mon?.sincronizacao_limites;
  const bateria = estado.bateria_atual === false ? null : estado.bateria;
  const pulsoAtual = mon?.pulso?.atual !== false && atualidadeRelato(mon?.pulso?.efetivo_em || mon?.pulso?.em, mon?.pulso?.atual).startsWith("Informação atual");
  const pulsoRotulo = !pulsoAtual ? "Desconhecido" : mon?.pulso?.no_pulso === true ? "No pulso" : mon?.pulso?.no_pulso === false ? "Fora do pulso" : "Desconhecido";
  const fcDesatualizada = mon?.minutos_desde_ultima_fc == null || mon.minutos_desde_ultima_fc > 15;
  const comunicacaoCelular = estadoComunicacao(celular?.ultimo_contato_em);
  const watchdog = mon?.watchdog;
  const historico = dados.historico_tecnico;
  const itens = historico?.itens ?? [];
  const pagina = historico?.pagina ?? filtro.pagina;
  const totalPaginas = historico?.total_paginas ?? 1;
  const confirmados = sync?.limites_relogio;
  const confirmacaoEfetiva = Boolean(sync?.ultima_sincronizacao || confirmados?.aplicado_em);
  const proximaTentativa = useMemo(() => {
    if (!sync?.ultimo_429_em || !sync.retry_after_s) return "Não se aplica";
    const quando429 = new Date(sync.ultimo_429_em).getTime() + Number(sync.retry_after_s) * 1000;
    if (!Number.isFinite(quando429) || quando429 <= Date.now()) return "Não se aplica";
    return quando(new Date(quando429).toISOString());
  }, [sync?.ultimo_429_em, sync?.retry_after_s]);
  const bloqueioAtivo = proximaTentativa !== "Não se aplica";
  const comunicacao = estadoComunicacao(mon?.ultimo_contato_em);

  return (
    <div className="space-y-3 overflow-x-hidden">
      {atualizadoEm ? <p className="text-xs text-gray-500">Última atualização da tela: {quando(atualizadoEm)}</p> : null}
      <div className="grid grid-cols-1 gap-3 min-[360px]:grid-cols-2 lg:grid-cols-4">
        <Cartao className="p-4">
          <p className="flex items-center gap-2 text-xs text-gray-500"><BatteryCharging size={16} color={COR_SAUDE} /> Estado do relógio</p>
          <p className="mt-2 text-xl font-semibold">{estado.rotulo || "Desconhecido"}</p>
          <p className="mt-1 text-xs text-gray-500">{bateria == null ? "Bateria não informada" : `Bateria ${bateria}%`}</p>
          {bateria != null ? <div className="mt-2 h-2 overflow-hidden rounded-full bg-gray-100"><div className="h-full bg-[#0F766E]" style={{ width: `${Math.max(0, Math.min(100, bateria))}%` }} /></div> : null}
          <p className="mt-2 text-xs text-gray-500">Bateria atualizada {estado.bateria_em ? quando(estado.bateria_em) : "horário desconhecido"}</p>
          <p className="mt-1 text-xs text-gray-500">{atualidadeRelato(estado.bateria_em, estado.bateria_atual)}</p>
        </Cartao>
        <Cartao className="p-4">
          <p className="flex items-center gap-2 text-xs text-gray-500"><Watch size={16} color={COR_SAUDE} /> Uso no pulso</p>
          <p className="mt-2 text-xl font-semibold">{pulsoRotulo}</p>
          <p className="mt-1 text-xs text-gray-500">{mon?.pulso?.desde ? `Desde ${quando(mon.pulso.desde)}` : "Início do estado não confirmado"}</p>
          <p className="mt-1 text-xs text-gray-500">Estado efetivo {mon?.pulso?.efetivo_em ? quando(mon.pulso.efetivo_em) : "horário desconhecido"}</p>
          <p className="mt-1 text-xs text-gray-500">{atualidadeRelato(mon?.pulso?.efetivo_em || mon?.pulso?.em, mon?.pulso?.atual)}</p>
        </Cartao>
        <Cartao className="p-4">
          <p className="flex items-center gap-2 text-xs text-gray-500"><HeartPulse size={16} color={COR_SAUDE} /> Última FC válida</p>
          <p className="mt-2 text-xl font-semibold">{mon?.ultima_fc_bpm != null ? `${Math.round(mon.ultima_fc_bpm)} bpm` : "Sem medição válida"}</p>
          <p className="mt-1 text-xs text-gray-500">{mon?.ultima_fc_medida_em ? `${quando(mon.ultima_fc_medida_em)} · ${decorrido(mon.ultima_fc_medida_em)}` : "Horário desconhecido"}</p>
          <p className="mt-1 text-xs text-gray-500">{atualidadeFc(mon?.minutos_desde_ultima_fc)}</p>
          {mon?.ultima_fc_bpm != null && fcDesatualizada ? <p className="mt-1 text-xs text-amber-800">Esta medição não representa a frequência atual.</p> : null}
        </Cartao>
        <Cartao className="p-4">
          <p className="flex items-center gap-2 text-xs text-gray-500"><RefreshCw size={16} color={COR_SAUDE} /> Último contato</p>
          <p className="mt-2 text-xl font-semibold">{mon?.ultimo_contato_em ? quando(mon.ultimo_contato_em) : "Desconhecido"}</p>
          <p className="mt-1 text-xs text-gray-500">{decorrido(mon?.ultimo_contato_em)}</p>
          <p className="mt-1 text-xs text-gray-500">{comunicacao.rotulo}</p>
          <p className="mt-1 text-xs text-gray-500">{comunicacao.atualidade}</p>
          <p className="mt-1 text-xs text-gray-500">Origem: {estado.rota || "não informada"}</p>
          <p className="mt-1 text-xs text-gray-500">Pendentes: {mon?.fila_pendente ?? "não informado"}</p>
          <p className="mt-1 text-xs text-gray-500">Fila atualizada {mon?.fila_atualizada_em ? quando(mon.fila_atualizada_em) : "horário desconhecido"}</p>
        </Cartao>
      </div>

      <p className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
        {mensagemEstado(dados)} A comunicação recente e a fila zerada não comprovam monitoramento cardíaco ativo.
      </p>

      <Cartao className="space-y-3">
        <h2 className="font-semibold">Situação atual</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <Campo rotulo="Modelo do relógio" valor={relogio?.modelo || "não informado"} />
          <Campo rotulo="Versão do aplicativo do relógio" valor={relogio?.versao_app || "não informado"} />
          <Campo rotulo="versionCode" valor={String(relogio?.informado_pelo_dispositivo?.version_code ?? "não informado")} />
          <Campo rotulo="Versão do aplicativo do celular" valor={celular?.versao_app || "não informado"} />
          <Campo rotulo="Comunicação do relógio" valor={`${comunicacao.rotulo} · ${mon?.ultimo_contato_em ? quando(mon.ultimo_contato_em) : "horário desconhecido"}`} />
          <Campo rotulo="Comunicação do celular" valor={`${comunicacaoCelular.rotulo} · ${celular?.ultimo_contato_em ? quando(celular.ultimo_contato_em) : "horário desconhecido"}`} />
          <Campo rotulo="Monitoramento passivo" valor={informadoBool(mon?.registro_ok, "registro confirmado", "registro não confirmado")} />
          <Campo rotulo="Último callback conhecido" valor={mon?.ultimo_callback_em ? quando(mon.ultimo_callback_em) : "não informado"} />
          <Campo rotulo="Última FC local informada" valor={mon?.ultima_fc_no_aparelho_em ? `${quando(mon.ultima_fc_no_aparelho_em)}${mon.ultima_fc_no_aparelho_bpm != null ? ` · ${mon.ultima_fc_no_aparelho_bpm} bpm` : ""}` : "não informado"} />
          <Campo rotulo="Última FC gravada no servidor" valor={mon?.ultima_fc_medida_em ? `${quando(mon.ultima_fc_medida_em)}${mon.ultima_fc_bpm != null ? ` · ${Math.round(mon.ultima_fc_bpm)} bpm` : ""}` : "não informado"} />
          <Campo rotulo="Atualidade do diagnóstico" valor={atualidadeRelato(mon?.diagnostico_recebido_em)} />
          <Campo rotulo="Sensor de uso" valor={`${pulsoRotulo}${mon?.pulso?.efetivo_em ? ` · ${quando(mon.pulso.efetivo_em)}` : ""}`} />
          <Campo rotulo="Registros pendentes" valor={mon?.fila_pendente == null ? "não informado" : String(mon.fila_pendente)} />
          <Campo rotulo="Linhas no arquivo da fila" valor={mon?.fila_linhas == null ? "não informado" : String(mon.fila_linhas)} />
          <Campo rotulo="Confirmados ainda no arquivo" valor={mon?.fila_confirmadas_no_arquivo == null ? "não informado" : String(mon.fila_confirmadas_no_arquivo)} />
          <Campo rotulo="Estado da sincronização" valor={sync?.situacao_rotulo || "não informada"} />
          <Campo rotulo="Watchdog" valor={watchdog ? `${informadoBool(typeof watchdog.falha_persistente === "boolean" ? watchdog.falha_persistente : null, "falha persistente", "sem falha persistente")} · tentativas ${watchdog.tentativas_consecutivas ?? "não informado"}` : "não informado"} />
          <Campo rotulo="Última tentativa de recuperação" valor={mon?.ultima_tentativa_em ? `${quando(mon.ultima_tentativa_em)}${mon.ultima_tentativa_resultado ? ` · ${mon.ultima_tentativa_resultado}` : ""}` : "não informado"} />
          <Campo rotulo="Detecção de quedas" valor={informadoBool(mon?.queda_disponivel, "disponível", "indisponível")} />
          <Campo rotulo="Limites cardíacos configurados no servidor" valor={sync ? `${sync.limites_servidor.fc_minima}–${sync.limites_servidor.fc_maxima} bpm` : "não informado"} />
          <Campo rotulo="Limites confirmados pelo relógio" valor={confirmacaoEfetiva && confirmados?.fc_minima != null && confirmados.fc_maxima != null ? `${confirmados.fc_minima}–${confirmados.fc_maxima} bpm` : "sem confirmação do dispositivo"} />
          <Campo rotulo="Versão da configuração" valor={confirmacaoEfetiva ? (confirmados?.versao || "não informada") : "não informada"} />
          <Campo rotulo="Última sincronização confirmada" valor={confirmacaoEfetiva && sync?.ultima_sincronizacao ? quando(sync.ultima_sincronizacao) : "sem confirmação do dispositivo"} />
          <Campo rotulo="Estado da comunicação" valor={comunicacao.rotulo} />
          <Campo rotulo="Atualidade da comunicação" valor={comunicacao.atualidade} />
          <Campo rotulo="Bloqueio HTTP 429" valor={bloqueioAtivo && sync?.ultimo_429_em ? quando(sync.ultimo_429_em) : "nenhum bloqueio ativo"} />
          <Campo rotulo="Horário permitido para a próxima tentativa" valor={proximaTentativa} />
        </div>
        <details open={extraAberta} onToggle={(e) => setExtraAberta((e.target as HTMLDetailsElement).open)}>
          <summary className="cursor-pointer text-sm font-semibold text-[#0F766E]">Informações técnicas adicionais</summary>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <Campo rotulo="Rota do último envio" valor={estado.rota || "não informada"} />
            <Campo rotulo="Situação da sincronização" valor={sync?.situacao_rotulo || "não informada"} />
          </div>
        </details>
      </Cartao>

      <details className="rounded-2xl border border-[#E2E8EC] bg-white p-5" open={ajudaAberta} onToggle={(e) => setAjudaAberta((e.target as HTMLDetailsElement).open)}>
        <summary className="flex cursor-pointer items-center gap-2 font-semibold text-[#0F766E]"><CircleHelp size={16} /> Entenda o diagnóstico</summary>
        <p className="mt-2 text-sm text-gray-600">Carga, pulso, comunicação e FC válida são estados distintos. Um contato novo não substitui a medição. Sem dado recente, o campo aparece como desconhecido. Fila zerada ou comunicação recente não comprovam monitoramento cardíaco ativo.</p>
      </details>

      <Cartao>
        <h2 className="font-semibold">Acompanhamento atual</h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <Campo rotulo="Fim do carregamento" valor={estado.estado === "carregando" ? "Aguardando o relógio" : "Sem carregamento em curso"} />
          <Campo rotulo="Uso no pulso" valor={pulsoRotulo} />
          <Campo rotulo="Nova FC válida" valor={fcDesatualizada ? "Aguardando medição válida recente" : "Medição válida recente gravada no servidor"} />
        </div>
      </Cartao>

      <Cartao className="space-y-3">
        <h2 className="font-semibold">Histórico técnico</h2>
        <div className="flex flex-wrap items-end gap-2">
          <label className="grid gap-1 text-xs text-gray-500">Grupo
            <select value={grupo} onChange={(e) => setGrupo(e.target.value)} className="rounded-lg border px-3 py-2 text-sm text-gray-800">
              {GRUPOS.map(([id, nome]) => <option key={id} value={id}>{nome}</option>)}
            </select>
          </label>
          <label className="grid gap-1 text-xs text-gray-500">Período
            <select value={periodo} onChange={(e) => setPeriodo(e.target.value)} className="rounded-lg border px-3 py-2 text-sm text-gray-800">
              {PERIODOS.map(([id, nome]) => <option key={id} value={id}>{nome}</option>)}
            </select>
          </label>
          {periodo === "personalizado" ? (
            <>
              <label className="grid gap-1 text-xs text-gray-500">Data inicial<input type="date" value={desde} onChange={(e) => setDesde(e.target.value)} className="rounded-lg border px-3 py-2 text-sm" /></label>
              <label className="grid gap-1 text-xs text-gray-500">Data final<input type="date" value={ate} onChange={(e) => setAte(e.target.value)} className="rounded-lg border px-3 py-2 text-sm" /></label>
            </>
          ) : null}
          <button type="button" className="rounded-lg px-3 py-2 text-sm font-semibold text-white" style={{ background: COR_SAUDE }} onClick={() => aoFiltrar({ grupo, periodo, desde, ate, pagina: 1 })}>Aplicar filtros</button>
          <button type="button" className="rounded-lg bg-gray-50 px-3 py-2 text-sm" onClick={() => { setGrupo("todos"); setPeriodo("hoje"); setDesde(""); setAte(""); aoFiltrar({ grupo: "todos", periodo: "hoje", desde: "", ate: "", pagina: 1 }); }}>Limpar filtros</button>
        </div>
        <div className="hidden overflow-x-auto md:block">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="text-xs text-gray-500">
                <th className="p-2">Transição</th>
                <th className="p-2">Horário efetivo</th>
                <th className="p-2">Identificação</th>
                <th className="p-2">Recebido pelo servidor</th>
                <th className="p-2">Origem</th>
              </tr>
            </thead>
            <tbody>
              {itens.map((e) => (
                <tr key={e.id} className="border-t">
                  <td className="p-2">{e.titulo}</td>
                  <td className="p-2">{e.efetivo ? quando(e.efetivo) : "Desconhecido"}</td>
                  <td className="p-2">{e.identificacao ? quando(e.identificacao) : "Desconhecido"}</td>
                  <td className="p-2">{e.recebido ? quando(e.recebido) : "Desconhecido"}</td>
                  <td className="p-2">{e.origem}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="space-y-2 md:hidden">
          {itens.map((e) => (
            <div key={e.id} className="border-b py-2">
              <p className="font-semibold">{e.titulo}</p>
              <p className="text-xs text-gray-500">Efetivo {e.efetivo ? quando(e.efetivo) : "Desconhecido"} · identificado {e.identificacao ? quando(e.identificacao) : "Desconhecido"}</p>
              <p className="text-xs text-gray-500">Recebido {e.recebido ? quando(e.recebido) : "Desconhecido"} · {e.origem}</p>
            </div>
          ))}
        </div>
        {!itens.length ? <p className="text-sm text-gray-500">Nenhuma transição registrada neste filtro.</p> : null}
        <div className="flex items-center justify-between text-sm">
          <button type="button" className="rounded-lg bg-gray-50 px-3 py-2 disabled:opacity-40" disabled={pagina <= 1} onClick={() => aoFiltrar({ ...filtro, pagina: pagina - 1 })}>Anterior</button>
          <span>Página {pagina} de {totalPaginas}</span>
          <button type="button" className="rounded-lg bg-gray-50 px-3 py-2 disabled:opacity-40" disabled={pagina >= totalPaginas} onClick={() => aoFiltrar({ ...filtro, pagina: pagina + 1 })}>Próxima</button>
        </div>
      </Cartao>
    </div>
  );
}
