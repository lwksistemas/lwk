"use client";

import { useEffect, useState } from "react";
import { CircleCheck, ExternalLink, Mail, MessageCircle, RotateCw, X } from "lucide-react";
import { AlertaDetalheAPI, mensagemErro, type AlertaDetalhe, type EnvioDetalhe } from "@/lib/lwk-saude-api";

const NAO = "Não registrado";
const CATEGORIA: Record<string, string> = {
  saude: "Saúde e segurança",
  seguranca: "Localização",
  tecnico: "Técnico",
  informativo: "Informativo",
  teste: "Teste",
};
const COR_ESTADO: Record<string, string> = {
  lido: "bg-emerald-100 text-emerald-800",
  entregue: "bg-emerald-50 text-emerald-800",
  enviado: "bg-sky-50 text-sky-800",
  aguardando: "bg-amber-50 text-amber-800",
  enviando: "bg-amber-50 text-amber-800",
  incerto: "bg-amber-100 text-amber-900",
  falhou: "bg-red-50 text-red-800",
  expirado: "bg-red-100 text-red-900",
  cancelado: "bg-gray-100 text-gray-700",
};

function dataHora(iso: string | null | undefined, segundos = true) {
  if (!iso) return NAO;
  return new Date(iso).toLocaleString("pt-BR", {
    day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", ...(segundos ? { second: "2-digit" } : {}),
  });
}

function duracao(s: number | null) {
  if (s === null || s === undefined) return "—";
  if (s < 1) return `${Math.round(s * 1000)} ms`;
  if (s < 60) return `${s.toFixed(1).replace(".", ",")} s`;
  const min = Math.floor(s / 60);
  if (min < 60) return `${min} min ${Math.round(s % 60)} s`;
  const h = Math.floor(min / 60);
  return `${h} h ${min % 60} min`;
}

function rotuloLocal(l: NonNullable<AlertaDetalhe["localizacao"]>) {
  if (l.posicao_antiga) return "Última localização conhecida";
  if (l.posicao_depois) return "Localização obtida depois da ocorrência";
  return "Localização aproximada";
}

/** Mesmo texto do WhatsApp/e-mail: "X depois da ocorrência" / "X antes da ocorrência". */
function diferencaLocal(ocorrencia: string | null | undefined, posicao: string | null | undefined) {
  if (!ocorrencia || !posicao) return "—";
  const s = (new Date(posicao).getTime() - new Date(ocorrencia).getTime()) / 1000;
  if (Math.abs(s) < 1) return "no momento da ocorrência";
  const t = Math.abs(Math.round(s));
  const texto = t < 60 ? `${t} s` : t < 3600 ? `${Math.floor(t / 60)} min${t % 60 ? ` ${t % 60} s` : ""}` : duracao(t);
  return `${texto} ${s > 0 ? "depois" : "antes"} da ocorrência`;
}

function Linha({ rotulo, valor }: { rotulo: string; valor: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5 py-1.5 sm:flex-row sm:gap-3">
      <dt className="text-xs text-gray-500 sm:w-52 sm:shrink-0 sm:text-sm">{rotulo}</dt>
      <dd className="min-w-0 break-words text-sm font-medium text-gray-900">{valor ?? NAO}</dd>
    </div>
  );
}

function Envio({ e }: { e: EnvioDetalhe }) {
  const Icone = e.canal === "whatsapp" ? MessageCircle : Mail;
  const [ver, setVer] = useState(false);
  return (
    <li className="rounded-xl border border-[#E2E8EC] p-3 text-sm">
      {e.sequencia ? (
        <p className="mb-1 text-xs font-semibold text-indigo-800">
          🔁 Reenvio {e.sequencia}
          {e.reenvio_por ? ` · por ${e.reenvio_por}` : ""}
          {e.motivo_reenvio ? ` · motivo: ${e.motivo_reenvio}` : ""}
        </p>
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 font-semibold">
          <Icone size={15} className={e.canal === "whatsapp" ? "text-emerald-700" : "text-sky-700"} />
          {e.canal === "whatsapp" ? "WhatsApp" : "E-mail"} · {e.destino}
        </span>
        <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${COR_ESTADO[e.estado] ?? "bg-gray-100"}`}>{e.estado_nome}</span>
      </div>
      <dl className="mt-2 grid grid-cols-1 gap-x-4 text-xs text-gray-600 sm:grid-cols-2">
        <p>Primeira tentativa: <b>{dataHora(e.primeira_tentativa_em)}</b></p>
        <p>Última tentativa: <b>{dataHora(e.ultima_tentativa_em)}</b></p>
        <p>Tentativas: <b>{e.tentativas}</b></p>
        {e.proxima_tentativa_em ? <p>Próxima tentativa: <b>{dataHora(e.proxima_tentativa_em)}</b></p> : null}
        {e.entregue_em ? <p>Entregue: <b>{dataHora(e.entregue_em)}</b></p> : null}
        {e.lido_em ? <p>Lido: <b>{dataHora(e.lido_em)}</b></p> : null}
        <p className="sm:col-span-2">Id no provedor: <b className="break-all font-mono">{e.provedor_id ?? NAO}</b></p>
      </dl>
      {e.erro ? <p className="mt-2 rounded-lg bg-red-50 px-2 py-1 text-xs text-red-800">{e.erro}</p> : null}
      {e.mensagem ? (
        <>
          <button type="button" onClick={() => setVer((v) => !v)} className="mt-2 text-xs font-semibold text-[#0F766E] underline">
            {ver ? "Ocultar texto enviado" : "Ver texto enviado a este contato"}
          </button>
          {ver ? <pre className="mt-1 whitespace-pre-wrap rounded-lg bg-[#F3F6F8] p-2 text-xs">{e.mensagem}</pre> : null}
        </>
      ) : null}
    </li>
  );
}

function Reenviar({ d, aoReenviar }: { d: AlertaDetalhe; aoReenviar: (novo: AlertaDetalhe) => void }) {
  const [contato, setContato] = useState<number | "">("");
  const [canais, setCanais] = useState<string[]>([]);
  const [motivo, setMotivo] = useState("");
  const [erro, setErro] = useState("");
  const [enviando, setEnviando] = useState(false);
  const opcao = d.pode_reenviar.find((c) => c.contato_id === contato);
  const incerto = d.envios.some((e) => e.estado === "incerto" && e.contato === opcao?.nome && canais.includes(e.canal));

  async function enviar() {
    if (!opcao) return;
    const canalTxt = canais.map((c) => (c === "whatsapp" ? "WhatsApp" : "e-mail")).join(" e ");
    const aviso = incerto ? "\n\nATENÇÃO: o envio anterior ficou incerto e a mensagem pode ter chegado. Reenviar pode duplicar." : "";
    if (!window.confirm(`Reenviar este alerta para ${opcao.nome} por ${canalTxt}?\n\nA mensagem sai marcada como reenvio, com o horário original da ocorrência.${aviso}`)) return;
    setEnviando(true);
    setErro("");
    try {
      aoReenviar(await AlertaDetalheAPI.reenviar(d.id, { contato_id: opcao.contato_id, canais, motivo, aceitar_risco: incerto }));
      setContato("");
      setCanais([]);
      setMotivo("");
    } catch (e) {
      setErro(mensagemErro(e, "Não foi possível reenviar."));
    } finally {
      setEnviando(false);
    }
  }

  if (!d.pode_reenviar.length) return <p className="text-sm text-gray-500">Nenhum contato ativo recebe os alertas desta pessoa.</p>;
  return (
    <div className="space-y-3 rounded-xl border border-[#E2E8EC] p-3">
      <label className="block text-sm">
        <span className="text-gray-700">Contato</span>
        <select
          className="mt-1 min-h-[44px] w-full rounded-xl border border-[#E2E8EC] bg-white px-3 text-sm"
          value={contato}
          onChange={(e) => {
            setContato(e.target.value ? Number(e.target.value) : "");
            setCanais([]);
          }}
        >
          <option value="">Escolha…</option>
          {d.pode_reenviar.map((c) => <option key={c.contato_id} value={c.contato_id}>{c.nome}</option>)}
        </select>
      </label>
      {opcao ? (
        <div className="flex flex-wrap gap-2 text-sm">
          {(["whatsapp", "email"] as const).filter((c) => opcao[c]).map((c) => (
            <label key={c} className="inline-flex min-h-[44px] items-center gap-2 rounded-xl px-3 ring-1 ring-[#E2E8EC]">
              <input type="checkbox" checked={canais.includes(c)} onChange={() => setCanais((l) => (l.includes(c) ? l.filter((x) => x !== c) : [...l, c]))} />
              {c === "whatsapp" ? "WhatsApp" : "E-mail"}
            </label>
          ))}
        </div>
      ) : null}
      <label className="block text-sm">
        <span className="text-gray-700">Motivo do reenvio</span>
        <input className="mt-1 min-h-[44px] w-full rounded-xl border border-[#E2E8EC] px-3 text-sm" value={motivo} onChange={(e) => setMotivo(e.target.value)} maxLength={300} placeholder="Ex.: o familiar não recebeu" />
      </label>
      {incerto ? <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">O envio anterior ficou incerto: a mensagem pode ter chegado. Reenviar pode duplicar.</p> : null}
      {erro ? <p className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-800">{erro}</p> : null}
      <button
        type="button"
        onClick={enviar}
        disabled={!opcao || !canais.length || motivo.trim().length < 3 || enviando}
        className="inline-flex min-h-[44px] items-center gap-2 rounded-xl bg-[#0F766E] px-4 text-sm font-semibold text-white disabled:opacity-50"
      >
        <RotateCw size={15} /> {enviando ? "Reenviando…" : "Reenviar mensagem"}
      </button>
    </div>
  );
}

/** Detalhe do alerta: dados da ocorrência, limites da época, envios e linha do tempo. */
export function DetalheAlerta({ id, aoFechar }: { id: number; aoFechar: () => void }) {
  const [d, setD] = useState<AlertaDetalhe | null>(null);
  const [erro, setErro] = useState("");
  const [verMensagem, setVerMensagem] = useState(false);

  useEffect(() => {
    AlertaDetalheAPI.obter(id).then(setD).catch((e) => setErro(mensagemErro(e, "Não foi possível abrir o alerta.")));
  }, [id]);

  useEffect(() => {
    const esc = (e: KeyboardEvent) => e.key === "Escape" && aoFechar();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [aoFechar]);

  const porContato = d
    ? Object.entries(
        d.envios.reduce<Record<string, EnvioDetalhe[]>>((acc, e) => {
          (acc[e.contato] ||= []).push(e);
          return acc;
        }, {}),
      )
    : [];
  const t = d?.tempos;

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center sm:items-center" role="dialog" aria-modal="true" aria-label="Detalhes do alerta">
      <button type="button" className="absolute inset-0 bg-black/40" aria-label="Fechar" onClick={aoFechar} />
      <div className="relative max-h-[92vh] w-full overflow-y-auto rounded-t-2xl bg-white p-4 shadow-xl sm:max-w-3xl sm:rounded-2xl sm:p-6">
        <div className="mb-3 flex items-start justify-between gap-3">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-gray-400">{d ? CATEGORIA[d.categoria] ?? d.categoria : "Alerta"}</p>
            <h2 className="text-lg font-semibold text-gray-900">
              {d?.teste ? <span className="mr-2 rounded bg-indigo-100 px-1.5 py-0.5 text-xs text-indigo-800">TESTE</span> : null}
              {d?.tipo_nome ?? "Carregando…"}
            </h2>
            {d ? <p className="text-sm text-gray-600">{d.pessoa}</p> : null}
          </div>
          <button type="button" onClick={aoFechar} aria-label="Fechar" className="grid h-11 w-11 shrink-0 place-items-center rounded-xl hover:bg-gray-100"><X size={18} /></button>
        </div>

        {erro ? <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
        {d ? (
          <div className="space-y-5">
            <section>
              <h3 className="mb-1 font-semibold text-[#0F766E]">Ocorrência</h3>
              <dl className="divide-y divide-[#F1F5F9]">
                <Linha rotulo="Valor registrado" valor={d.valor} />
                <Linha rotulo="Dispositivo de origem" valor={d.dispositivo} />
                <Linha
                  rotulo="Limite na data do alerta"
                  valor={d.limites === null ? NAO : d.limites.length ? d.limites.map((l) => `${l.nome}: ${l.valor ?? "não configurado"}`).join(" · ") : "Não se aplica"}
                />
                <Linha rotulo={d.tipo.startsWith("queda") ? "Horário da ocorrência" : "Medição / referência"} valor={dataHora(d.medido_em)} />
                <Linha rotulo="Enviado pelo dispositivo" valor={dataHora(d.enviado_aparelho_em)} />
                <Linha rotulo="Recebido pelo servidor" valor={dataHora(d.recebido_em)} />
                <Linha rotulo="Alerta gerado" valor={dataHora(d.criado_em)} />
                {d.ocorrencia ? (
                  <>
                    <Linha
                      rotulo="Situação da ocorrência"
                      valor={d.ocorrencia.situacao === "ativa" ? "Ativa" : d.ocorrencia.situacao === "resolvida" ? "Resolvida" : "Registrada"}
                    />
                    {d.ocorrencia.encerrada_em ? <Linha rotulo="Encerrada em" valor={dataHora(d.ocorrencia.encerrada_em)} /> : null}
                    {d.ocorrencia.encerrada_por ? (
                      <Linha
                        rotulo="Medição que restabeleceu"
                        valor={`${d.ocorrencia.encerrada_por.valor} às ${dataHora(d.ocorrencia.encerrada_por.momento)} (${d.ocorrencia.encerrada_por.origem})`}
                      />
                    ) : null}
                  </>
                ) : (
                  <Linha rotulo="Situação da ocorrência" valor="Não se aplica" />
                )}
              </dl>
            </section>

            {d.localizacao ? (
              <section className="rounded-xl border border-[#BAE6FD] bg-[#F0F9FF] p-3 text-sm">
                <h3 className="mb-1 font-semibold text-sky-900">{rotuloLocal(d.localizacao)}</h3>
                <p>{d.localizacao.endereco ?? "Endereço não identificado"}</p>
                <dl className="mt-1 text-xs text-gray-600">
                  {d.tipo.startsWith("queda") ? <div>Horário da ocorrência: {dataHora(d.medido_em)}</div> : null}
                  <div>Horário da captura da localização: {dataHora(d.localizacao.posicao_em)}</div>
                  {d.tipo.startsWith("queda") ? <div>Diferença: {diferencaLocal(d.medido_em, d.localizacao.posicao_em)}</div> : null}
                  <div>Precisão: {d.localizacao.precisao_m != null ? `cerca de ${Math.round(d.localizacao.precisao_m)} m` : "não informada pelo dispositivo"}</div>
                  {d.localizacao.aparelho_local ? <div>Dispositivo: {d.localizacao.aparelho_local}</div> : null}
                </dl>
                {d.tipo.startsWith("queda") && (d.localizacao.posicao_depois || d.localizacao.posicao_antiga) ? (
                  <p className="mt-1 text-xs font-semibold text-amber-800">
                    Atenção: a localização foi {d.localizacao.posicao_antiga ? "registrada antes" : "obtida depois"} da ocorrência; a pessoa pode ter se
                    deslocado e este não é necessariamente o local da queda.
                  </p>
                ) : null}
                {d.localizacao.mapa ? (
                  <a href={d.localizacao.mapa} target="_blank" rel="noopener noreferrer" className="mt-1 inline-flex items-center gap-1 text-xs font-semibold text-[#0F766E] underline">
                    Abrir no mapa <ExternalLink size={12} />
                  </a>
                ) : null}
              </section>
            ) : d.tipo === "queda" || d.tipo === "queda_atrasada" || d.tipo === "queda_historica" ? (
              <section className="rounded-xl border border-[#E2E8EC] bg-gray-50 p-3 text-sm text-gray-700">
                <h3 className="mb-1 font-semibold">Localização</h3>
                <p>Não disponível no registro deste alerta. Se o relógio obteve a posição depois, ela aparece no alerta “Localização da possível queda”.</p>
              </section>
            ) : null}

            <section>
              <h3 className="mb-2 font-semibold text-[#0F766E]">Envios por contato</h3>
              {porContato.length ? (
                <div className="space-y-3">
                  {porContato.map(([contato, lista]) => (
                    <div key={contato}>
                      <p className="mb-1 text-sm font-semibold text-gray-800">{contato}</p>
                      <ul className="space-y-2">{lista.map((e) => <Envio key={e.id} e={e} />)}</ul>
                    </div>
                  ))}
                </div>
              ) : d.envios_antigos.length ? (
                <ul className="space-y-1 text-sm">
                  {d.envios_antigos.map((e, i) => (
                    <li key={i}>{e.contato} · {e.canal === "whatsapp" ? "WhatsApp" : "e-mail"}: {e.ok ? "aceito pelo provedor" : `falhou (${e.erro})`}</li>
                  ))}
                  <li className="text-xs text-gray-500">Alerta anterior ao registro detalhado: sem tentativas, ids e horários por envio.</li>
                </ul>
              ) : (
                <p className="text-sm text-gray-500">Nenhum envio (sem contatos ativos ou só registro no histórico).</p>
              )}
              <p className="mt-2 text-xs text-gray-500">
                “Aceito pelo provedor” não é entrega. “Entregue” e “Lido” só aparecem com confirmação do WhatsApp. No e-mail não há confirmação de caixa de entrada.
              </p>
            </section>

            <section>
              <h3 className="mb-2 flex items-center gap-1.5 font-semibold text-[#0F766E]"><CircleCheck size={16} /> Confirmação pelos familiares</h3>
              {d.confirmacoes.length ? (
                <ul className="space-y-2 text-sm">
                  {d.confirmacoes.map((c) => (
                    <li key={c.id} className="rounded-xl border border-[#E2E8EC] p-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <b>{c.contato}</b>
                        {c.revogado_em ? (
                          <span className="text-xs text-gray-500">Link desativado em {dataHora(c.revogado_em, false)}</span>
                        ) : (
                          <button
                            type="button"
                            className="text-xs font-semibold text-red-700 underline"
                            onClick={async () => {
                              if (!window.confirm(`Desativar o link de confirmação de ${c.contato}?`)) return;
                              await AlertaDetalheAPI.revogarConfirmacao(c.id);
                              setD(await AlertaDetalheAPI.obter(d.id));
                            }}
                          >
                            Desativar link
                          </button>
                        )}
                      </div>
                      {c.acoes.length ? (
                        <ul className="mt-1 text-xs text-gray-700">
                          {c.acoes.map((a, i) => <li key={i}>{dataHora(a.em)} — {a.nome}</li>)}
                        </ul>
                      ) : (
                        <p className="mt-1 text-xs text-gray-500">Sem resposta. Link válido até {dataHora(c.expira_em, false)}.</p>
                      )}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-gray-500">Este alerta não tem link de confirmação (só os alertas de saúde e segurança têm).</p>
              )}
              <p className="mt-2 text-xs text-gray-500">
                A confirmação é feita pelo link enviado ao contato. Ela não encerra o alerta e não prova a identidade de quem respondeu (o link pode ser encaminhado).
              </p>
            </section>

            <section>
              <h3 className="mb-2 flex items-center gap-1.5 font-semibold text-[#0F766E]"><RotateCw size={16} /> Reenviar mensagem</h3>
              <Reenviar d={d} aoReenviar={setD} />
            </section>

            <section>
              <h3 className="mb-2 font-semibold text-[#0F766E]">Linha do tempo</h3>
              {d.horario_inconsistente ? (
                <p className="mb-2 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">
                  O horário do dispositivo parece fora de hora em relação ao servidor. Os tempos afetados não foram calculados.
                </p>
              ) : null}
              <ol className="space-y-1 border-l-2 border-[#99F6E4] pl-4 text-sm">
                {d.linha_do_tempo.map((l, i) => (
                  <li key={i} className={l.em ? "" : "text-gray-400"}>
                    <span className="font-mono text-xs">{l.em ? dataHora(l.em) : NAO}</span> — {l.etapa}
                    {l.fora_de_ordem ? <span className="ml-1 text-xs text-amber-700">(horário inconsistente)</span> : null}
                  </li>
                ))}
              </ol>
              {t ? (
                <dl className="mt-3 grid grid-cols-1 gap-x-4 text-xs text-gray-600 sm:grid-cols-2">
                  <p>Ocorrência → servidor: <b>{duracao(t.ocorrencia_ate_servidor)}</b></p>
                  <p>Dispositivo → servidor: <b>{duracao(t.aparelho_ate_servidor)}</b></p>
                  <p>Processamento no servidor: <b>{duracao(t.processamento)}</b></p>
                  <p>Espera na fila: <b>{duracao(t.espera_na_fila)}</b></p>
                  <p>Aceitação pelo provedor: <b>{duracao(t.aceitacao_provedor)}</b></p>
                  <p>Até a entrega: <b>{duracao(t.ate_entrega)}</b></p>
                  <p>Até a leitura: <b>{duracao(t.ate_leitura)}</b></p>
                  <p>Total (ocorrência → entrega): <b>{duracao(t.total_ate_entrega)}</b></p>
                </dl>
              ) : null}
            </section>

            <section>
              <button type="button" onClick={() => setVerMensagem((v) => !v)} className="text-sm font-semibold text-[#0F766E] underline">
                {verMensagem ? "Ocultar mensagem enviada" : "Ver mensagem completa enviada"}
              </button>
              {verMensagem ? <pre className="mt-2 whitespace-pre-wrap rounded-xl bg-[#F3F6F8] p-3 text-xs text-gray-800">{d.mensagem}</pre> : null}
            </section>
          </div>
        ) : null}
      </div>
    </div>
  );
}
