"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { CalendarClock, Mail, MessageCircle, Pencil, Plus, Send, Trash2, X } from "lucide-react";
import { BotaoPrimario, Cartao } from "@/components/lwk-saude/SaudeShell";
import {
  AlertasAPI,
  mensagemErro,
  RelatorioAutoAPI,
  type DadosEnvioRelatorio,
  type DestinoAlerta,
  type EnvioAlerta,
  type EnvioRelatorio,
} from "@/lib/lwk-saude-api";

/** Mesmas chaves do backend (models.TIPOS_MEDICAO). */
const INDICADORES: { tipo: string; nome: string }[] = [
  { tipo: "frequencia_cardiaca", nome: "Frequência cardíaca" },
  { tipo: "spo2", nome: "Oxigenação (SpO2)" },
  { tipo: "pressao", nome: "Pressão arterial" },
  { tipo: "passos", nome: "Passos" },
  { tipo: "sono", nome: "Sono" },
  { tipo: "respiracao", nome: "Frequência respiratória" },
  { tipo: "fc_repouso", nome: "FC em repouso" },
  { tipo: "hrv", nome: "Variabilidade da FC (HRV)" },
  { tipo: "temp_pele", nome: "Temperatura da pele" },
  { tipo: "temp_corporal", nome: "Temperatura corporal" },
  { tipo: "exercicio", nome: "Exercício" },
  { tipo: "calorias", nome: "Calorias" },
  { tipo: "calorias_ativas", nome: "Calorias ativas" },
  { tipo: "distancia", nome: "Distância" },
  { tipo: "andares", nome: "Andares" },
  { tipo: "elevacao", nome: "Elevação" },
  { tipo: "vo2", nome: "VO₂ máx" },
  { tipo: "peso", nome: "Peso" },
  { tipo: "gordura", nome: "Gordura corporal" },
  { tipo: "metabolismo", nome: "Metabolismo basal" },
  { tipo: "glicemia", nome: "Glicemia" },
  { tipo: "altura", nome: "Altura" },
  { tipo: "quedas", nome: "Possíveis quedas" },
];
const NOME_INDICADOR = Object.fromEntries(INDICADORES.map((i) => [i.tipo, i.nome]));
const DIAS_SEMANA = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"];
const PERIODICIDADES = [
  { valor: "diario", nome: "Diário", texto: "últimas 24 h" },
  { valor: "semanal", nome: "Semanal", texto: "últimos 7 dias" },
  { valor: "mensal", nome: "Mensal", texto: "últimos 30 dias" },
] as const;
const CAMPO = "min-h-[44px] w-full rounded-xl border border-[#E2E8EC] bg-white px-3 text-sm focus:border-[#0F766E] focus:outline-none";

function quandoCurto(iso: string | null) {
  return iso ? new Date(iso).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "—";
}

function Resultado({ envios }: { envios: EnvioAlerta[] }) {
  if (!envios.length) return <span className="text-xs text-gray-500">Nada enviado (contato sem o canal escolhido).</span>;
  return (
    <span className="flex flex-wrap gap-1.5">
      {envios.map((e, i) => (
        <span key={i} title={e.erro} className={`rounded-full px-2 py-0.5 text-xs ${e.ok ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"}`}>
          {e.contato ? `${e.contato} · ` : ""}
          {e.canal === "whatsapp" ? "WhatsApp" : e.canal === "email" ? "E-mail" : ""} {e.ok ? "enviado" : e.erro || "falhou"}
        </span>
      ))}
    </span>
  );
}

function FormEnvio({
  inicial,
  contatos,
  aoSalvar,
  aoCancelar,
}: {
  inicial: EnvioRelatorio | null;
  contatos: DestinoAlerta[];
  aoSalvar: (dados: DadosEnvioRelatorio) => Promise<string | null>;
  aoCancelar: () => void;
}) {
  const [periodicidade, setPeriodicidade] = useState<EnvioRelatorio["periodicidade"]>(inicial?.periodicidade ?? "semanal");
  const [diaSemana, setDiaSemana] = useState(inicial?.dia_semana ?? 0);
  const [diaMes, setDiaMes] = useState(inicial?.dia_mes ?? 1);
  const [hora, setHora] = useState(inicial?.hora ?? "08:00");
  const [escolhidos, setEscolhidos] = useState<number[]>(inicial?.contatos ?? contatos.map((c) => c.contato_id));
  const [porWhatsapp, setPorWhatsapp] = useState(inicial?.por_whatsapp ?? true);
  const [porEmail, setPorEmail] = useState(inicial?.por_email ?? true);
  // Vazio = todos os indicadores.
  const [indicadores, setIndicadores] = useState<string[]>(inicial?.indicadores ?? []);
  const [erro, setErro] = useState("");
  const [salvando, setSalvando] = useState(false);

  function alternar<T>(lista: T[], item: T) {
    return lista.includes(item) ? lista.filter((x) => x !== item) : [...lista, item];
  }

  async function enviar(e: React.FormEvent) {
    e.preventDefault();
    setSalvando(true);
    setErro("");
    const falha = await aoSalvar({
      periodicidade,
      dia_semana: diaSemana,
      dia_mes: diaMes,
      hora,
      contatos: escolhidos,
      por_whatsapp: porWhatsapp,
      por_email: porEmail,
      indicadores,
    });
    if (falha) setErro(falha);
    setSalvando(false);
  }

  return (
    <form onSubmit={enviar} className="space-y-4 rounded-2xl border border-[#99F6E4] bg-[#F0FDFA] p-4">
      <div className="flex items-center justify-between">
        <h3 className="font-semibold text-[#0F766E]">{inicial ? "Editar envio automático" : "Novo envio automático"}</h3>
        <button type="button" onClick={aoCancelar} aria-label="Fechar" className="rounded-lg p-1 hover:bg-white"><X size={18} /></button>
      </div>

      <fieldset>
        <legend className="mb-1 text-sm font-medium text-gray-700">Periodicidade</legend>
        <div className="grid grid-cols-3 gap-2">
          {PERIODICIDADES.map((p) => (
            <button
              key={p.valor}
              type="button"
              onClick={() => setPeriodicidade(p.valor)}
              aria-pressed={periodicidade === p.valor}
              className={`rounded-xl p-3 text-left text-sm ring-1 ${periodicidade === p.valor ? "bg-[#CCFBF1] text-[#0F766E] ring-[#0F766E]" : "bg-white text-gray-600 ring-[#E2E8EC]"}`}
            >
              <b className="block">{p.nome}</b>
              {p.texto}
            </button>
          ))}
        </div>
      </fieldset>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {periodicidade === "semanal" ? (
          <label className="block text-sm">
            <span className="text-gray-700">Dia da semana</span>
            <select className={`${CAMPO} mt-1`} value={diaSemana} onChange={(e) => setDiaSemana(Number(e.target.value))}>
              {DIAS_SEMANA.map((d, i) => <option key={d} value={i}>{d}</option>)}
            </select>
          </label>
        ) : null}
        {periodicidade === "mensal" ? (
          <label className="block text-sm">
            <span className="text-gray-700">Dia do mês</span>
            <select className={`${CAMPO} mt-1`} value={diaMes} onChange={(e) => setDiaMes(Number(e.target.value))}>
              {Array.from({ length: 28 }, (_, i) => i + 1).map((d) => <option key={d} value={d}>Dia {d}</option>)}
            </select>
            <span className="text-xs text-gray-500">Até o dia 28, para valer em todos os meses.</span>
          </label>
        ) : null}
        <label className="block text-sm">
          <span className="text-gray-700">Horário</span>
          <input type="time" className={`${CAMPO} mt-1`} value={hora} onChange={(e) => setHora(e.target.value)} required />
        </label>
      </div>

      <fieldset>
        <legend className="mb-1 text-sm font-medium text-gray-700">Destinatários (contatos de alerta desta pessoa)</legend>
        {contatos.length ? (
          <div className="flex flex-wrap gap-2">
            {contatos.map((c) => (
              <label key={c.contato_id} className="inline-flex min-h-[44px] items-center gap-2 rounded-xl bg-white px-3 text-sm ring-1 ring-[#E2E8EC]">
                <input type="checkbox" checked={escolhidos.includes(c.contato_id)} onChange={() => setEscolhidos((l) => alternar(l, c.contato_id))} />
                {c.nome}
              </label>
            ))}
          </div>
        ) : (
          <p className="text-sm text-amber-700">Esta pessoa ainda não tem contatos de alerta.</p>
        )}
      </fieldset>

      <fieldset>
        <legend className="mb-1 text-sm font-medium text-gray-700">Canais</legend>
        <div className="flex flex-wrap gap-2">
          <label className="inline-flex min-h-[44px] items-center gap-2 rounded-xl bg-white px-3 text-sm ring-1 ring-[#E2E8EC]">
            <input type="checkbox" checked={porWhatsapp} onChange={(e) => setPorWhatsapp(e.target.checked)} />
            <MessageCircle size={15} className="text-emerald-700" /> WhatsApp (PDF)
          </label>
          <label className="inline-flex min-h-[44px] items-center gap-2 rounded-xl bg-white px-3 text-sm ring-1 ring-[#E2E8EC]">
            <input type="checkbox" checked={porEmail} onChange={(e) => setPorEmail(e.target.checked)} />
            <Mail size={15} className="text-sky-700" /> E-mail (PDF anexo)
          </label>
        </div>
        <p className="mt-1 text-xs text-gray-500">O PDF chega como arquivo nos dois canais.</p>
      </fieldset>

      <fieldset>
        <legend className="mb-1 text-sm font-medium text-gray-700">Indicadores no relatório</legend>
        <div className="flex flex-wrap gap-2">
          <label className="inline-flex min-h-[40px] items-center gap-2 rounded-xl bg-white px-3 text-sm font-semibold ring-1 ring-[#E2E8EC]">
            <input type="checkbox" checked={indicadores.length === 0} onChange={() => setIndicadores([])} /> Todos
          </label>
          {INDICADORES.map((i) => (
            <label key={i.tipo} className="inline-flex min-h-[40px] items-center gap-2 rounded-xl bg-white px-3 text-sm ring-1 ring-[#E2E8EC]">
              <input type="checkbox" checked={indicadores.includes(i.tipo)} onChange={() => setIndicadores((l) => alternar(l, i.tipo))} />
              {i.nome}
            </label>
          ))}
        </div>
      </fieldset>

      {erro ? <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
      <div className="flex justify-end gap-2">
        <button type="button" onClick={aoCancelar} className="rounded-xl px-4 py-2.5 text-sm text-gray-600 hover:bg-white">Cancelar</button>
        <BotaoPrimario type="submit" disabled={salvando || !contatos.length}>{salvando ? "Salvando…" : "Salvar"}</BotaoPrimario>
      </div>
    </form>
  );
}

/** Envios automáticos do relatório da pessoa escolhida. */
export function EnvioAutomatico({ pessoaId, contatosHref }: { pessoaId: number | null; contatosHref: string }) {
  const [envios, setEnvios] = useState<EnvioRelatorio[] | null>(null);
  const [contatos, setContatos] = useState<DestinoAlerta[]>([]);
  const [editando, setEditando] = useState<EnvioRelatorio | "novo" | null>(null);
  const [enviando, setEnviando] = useState<number | null>(null);
  const [erro, setErro] = useState("");

  const carregar = useCallback(async () => {
    if (!pessoaId) return;
    try {
      const [lista, destinos] = await Promise.all([RelatorioAutoAPI.listar(pessoaId), AlertasAPI.destinos(pessoaId)]);
      setEnvios(lista);
      setContatos(destinos);
    } catch (e) {
      setErro(mensagemErro(e, "Não foi possível carregar os envios automáticos."));
    }
  }, [pessoaId]);

  useEffect(() => {
    setEnvios(null);
    setEditando(null);
    carregar();
  }, [carregar]);

  const nomeContato = (id: number) => contatos.find((c) => c.contato_id === id)?.nome ?? "contato removido";

  async function salvar(dados: DadosEnvioRelatorio): Promise<string | null> {
    if (!pessoaId) return "Escolha a pessoa.";
    try {
      if (editando === "novo") await RelatorioAutoAPI.criar(pessoaId, dados);
      else if (editando) await RelatorioAutoAPI.salvar(editando.id, dados);
      setEditando(null);
      await carregar();
      return null;
    } catch (e) {
      return mensagemErro(e);
    }
  }

  async function ligar(envio: EnvioRelatorio) {
    try {
      await RelatorioAutoAPI.salvar(envio.id, { ativo: !envio.ativo });
      await carregar();
    } catch (e) {
      setErro(mensagemErro(e));
    }
  }

  async function excluir(envio: EnvioRelatorio) {
    if (!window.confirm(`Excluir o envio "${envio.agenda}"?`)) return;
    try {
      await RelatorioAutoAPI.excluir(envio.id);
      await carregar();
    } catch (e) {
      setErro(mensagemErro(e));
    }
  }

  async function enviarAgora(envio: EnvioRelatorio) {
    setEnviando(envio.id);
    setErro("");
    try {
      await RelatorioAutoAPI.enviarAgora(envio.id);
      await carregar();
    } catch (e) {
      setErro(mensagemErro(e, "Não foi possível enviar o relatório."));
    } finally {
      setEnviando(null);
    }
  }

  return (
    <Cartao className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="flex items-center gap-2 font-semibold"><CalendarClock size={18} /> Envio automático</h2>
          <p className="text-sm text-gray-500">O relatório chega sozinho para os contatos, em PDF, no WhatsApp e no e-mail.</p>
        </div>
        <BotaoPrimario onClick={() => setEditando("novo")} disabled={!pessoaId || editando !== null}>
          <Plus size={16} /> Novo envio
        </BotaoPrimario>
      </div>

      {erro ? <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}

      {editando ? (
        <FormEnvio
          key={editando === "novo" ? "novo" : editando.id}
          inicial={editando === "novo" ? null : editando}
          contatos={contatos}
          aoSalvar={salvar}
          aoCancelar={() => setEditando(null)}
        />
      ) : null}

      {envios !== null && !contatos.length ? (
        <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-800">
          Para enviar o relatório, ligue pelo menos um contato a esta pessoa em <Link href={contatosHref} className="font-semibold underline">Contatos de alerta</Link>.
        </p>
      ) : null}

      {envios === null ? <p className="text-sm text-gray-500">Carregando…</p> : null}
      {envios?.length === 0 && !editando ? <p className="text-sm text-gray-500">Nenhum envio automático para esta pessoa.</p> : null}

      <div className="divide-y divide-[#E2E8EC]">
        {envios?.map((e) => (
          <div key={e.id} className="flex flex-col gap-3 py-4 lg:flex-row lg:items-start">
            <div className="min-w-0 flex-1 space-y-1 text-sm">
              <p className="font-semibold text-gray-900">
                {e.agenda}
                {!e.ativo ? <span className="ml-2 rounded-full bg-gray-100 px-2 py-0.5 text-xs font-normal text-gray-600">pausado</span> : null}
              </p>
              <p className="text-gray-600">
                Para {e.contatos.map(nomeContato).join(", ")} ·{" "}
                {[e.por_whatsapp ? "WhatsApp" : "", e.por_email ? "e-mail" : ""].filter(Boolean).join(" e ")}
              </p>
              <p className="text-xs text-gray-500">
                {e.indicadores.length ? e.indicadores.map((i) => NOME_INDICADOR[i] ?? i).join(", ") : "Todos os indicadores"}
              </p>
              <p className="text-xs text-gray-500">
                Próximo: {e.ativo ? quandoCurto(e.proximo_envio) : "pausado"} · Último: {quandoCurto(e.ultimo_envio)}
              </p>
              {e.ultimo_envio ? <Resultado envios={e.ultimo_resultado} /> : null}
            </div>
            <div className="flex flex-wrap gap-2 lg:justify-end">
              <button type="button" onClick={() => enviarAgora(e)} disabled={enviando !== null} className="inline-flex min-h-[44px] items-center gap-1 rounded-xl border border-[#E2E8EC] px-3 text-sm disabled:opacity-50">
                <Send size={14} /> {enviando === e.id ? "Enviando…" : "Enviar agora"}
              </button>
              <button type="button" onClick={() => ligar(e)} className="inline-flex min-h-[44px] items-center rounded-xl border border-[#E2E8EC] px-3 text-sm">
                {e.ativo ? "Pausar" : "Retomar"}
              </button>
              <button type="button" onClick={() => setEditando(e)} aria-label="Editar" className="grid h-11 w-11 place-items-center rounded-xl border border-[#E2E8EC]"><Pencil size={16} /></button>
              <button type="button" onClick={() => excluir(e)} aria-label="Excluir" className="grid h-11 w-11 place-items-center rounded-xl border border-[#E2E8EC] text-red-700"><Trash2 size={16} /></button>
            </div>
          </div>
        ))}
      </div>
    </Cartao>
  );
}
