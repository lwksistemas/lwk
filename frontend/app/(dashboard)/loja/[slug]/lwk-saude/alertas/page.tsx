"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { CircleCheck, HeartPulse, MapPin, Wrench } from "lucide-react";
import { DetalheAlerta } from "@/components/lwk-saude/DetalheAlerta";
import { usePessoas } from "@/components/lwk-saude/EscolherPessoa";
import { FiltroPeriodo } from "@/components/lwk-saude/pessoa/FiltroPeriodo";
import { quando } from "@/components/lwk-saude/pessoa/situacao";
import { AvisoWhatsApp, Titulo } from "@/components/lwk-saude/SaudeShell";
import { TabelaResponsiva, type Coluna } from "@/components/lwk-saude/TabelaResponsiva";
import { AlertasAPI, mensagemErro, paramsPeriodo, type AlertaSaude, type Paginado, type Periodo } from "@/lib/lwk-saude-api";

const TIPOS = {
  saude: [
    ["fc_alta", "Frequência cardíaca alta"],
    ["fc_baixa", "Frequência cardíaca baixa"],
    ["spo2_baixa", "Oxigenação abaixo do limite"],
    ["pa_alta", "Pressão arterial alta"],
    ["pa_baixa", "Pressão arterial baixa"],
    ["queda", "Possível queda"],
    ["queda_atrasada", "Possível queda recebida com atraso"],
    ["queda_local", "Localização da possível queda"],
    ["queda_historica", "Possível queda antiga (só registro)"],
  ],
  seguranca: [
    ["fora_area", "Saída da área segura"],
    ["parou_fora", "Parada fora da área segura"],
    ["trajeto_fora", "Localização no trajeto"],
    ["voltou_area", "Retorno à área segura"],
  ],
  tecnico: [
    ["celular_sem_sinal", "Celular sem comunicação"],
    ["relogio_sem_sinal", "Relógio sem comunicação"],
    ["sem_comunicacao", "Monitoramento sem comunicação"],
    ["sem_medicao", "Relógio sem medições"],
    ["bateria_celular", "Bateria baixa do celular"],
    ["bateria_relogio", "Bateria baixa do relógio"],
    ["sem_sinal", "Sem comunicação (antigo)"],
  ],
  informativo: [
    ["comunicacao_ok", "Comunicação restabelecida"],
    ["medicao_ok", "Medições restabelecidas"],
    ["bateria_ok", "Bateria restabelecida"],
  ],
} as const;

const SITUACOES: Record<AlertaSaude["situacao"], { nome: string; classe: string }> = {
  enviado: { nome: "Enviado", classe: "bg-emerald-50 text-emerald-800" },
  parcial: { nome: "Parcial", classe: "bg-amber-50 text-amber-800" },
  falhou: { nome: "Falhou", classe: "bg-red-50 text-red-800" },
  sem_destino: { nome: "Sem destinatário", classe: "bg-gray-100 text-gray-600" },
};

function atrasoMin(de: string | null, ate: string | null) {
  if (!de || !ate) return null;
  return Math.round((new Date(ate).getTime() - new Date(de).getTime()) / 60000);
}

const SELECT = "min-h-[44px] rounded-xl border border-[#E2E8EC] bg-white px-3 text-sm";

export default function AlertasSaudePage() {
  const { slug } = useParams<{ slug: string }>();
  const { pessoas, escolhida, escolher } = usePessoas();
  const [todas, setTodas] = useState(true);
  const [categoria, setCategoria] = useState<keyof typeof TIPOS>("saude");
  const [periodo, setPeriodo] = useState<Periodo>({ dias: 7 });
  const [tipo, setTipo] = useState("");
  const [canal, setCanal] = useState("");
  const [situacao, setSituacao] = useState("");
  const [pagina, setPagina] = useState(1);
  const [dados, setDados] = useState<Paginado<AlertaSaude> | null>(null);
  const [erro, setErro] = useState("");
  const [aberto, setAberto] = useState<number | null>(null);

  const filtros = useMemo(
    () => ({
      categoria,
      ...paramsPeriodo(periodo),
      pessoa: todas ? undefined : escolhida ?? undefined,
      tipo: tipo || undefined,
      canal: canal || undefined,
      situacao: situacao || undefined,
      page: pagina,
    }),
    [categoria, periodo, todas, escolhida, tipo, canal, situacao, pagina],
  );

  useEffect(() => {
    let ativo = true;
    const carregar = () =>
      AlertasAPI.alertas(filtros)
        .then((d) => ativo && setDados(d))
        .catch((e) => ativo && setErro(mensagemErro(e, "Não foi possível carregar os alertas.")));
    setDados(null);
    carregar();
    const timer = window.setInterval(carregar, 60_000);
    return () => {
      ativo = false;
      window.clearInterval(timer);
    };
  }, [filtros]);

  function mudar<T>(set: (v: T) => void) {
    return (v: T) => {
      setPagina(1);
      set(v);
    };
  }

  const colunas: Coluna<AlertaSaude>[] = [
    {
      titulo: "Alerta",
      celular: "titulo",
      render: (a) => (
        <span className="flex flex-col">
          <span className="font-semibold">
            {a.teste ? <span className="mr-1 rounded bg-indigo-100 px-1.5 py-0.5 text-[10px] text-indigo-800">TESTE</span> : null}
            {a.tipo_nome}
          </span>
          <Link href={`/loja/${slug}/lwk-saude/pessoas/${a.pessoa_id}`} className="text-xs text-[#0F766E] hover:underline">{a.pessoa}</Link>
        </span>
      ),
    },
    { titulo: "Valor", render: (a) => a.valor || "—" },
    {
      titulo: categoria === "saude" ? "Medido em" : categoria === "seguranca" ? "Posição de" : "Referência",
      render: (a) => {
        const atraso = atrasoMin(a.medido_em, a.recebido_em);
        return (
          <span className="flex flex-col">
            <span>{quando(a.medido_em)}</span>
            {atraso !== null && atraso >= 15 ? <span className="text-xs text-amber-700">chegou {atraso} min depois</span> : null}
          </span>
        );
      },
    },
    { titulo: "Alerta gerado", render: (a) => quando(a.criado_em) },
    {
      titulo: "Envios",
      render: (a) => (
        <span className="flex flex-col items-end gap-1 md:items-start">
          <span className={`w-fit rounded-full px-2 py-0.5 text-xs font-semibold ${SITUACOES[a.situacao].classe}`}>{SITUACOES[a.situacao].nome}</span>
          {a.envios.map((e, i) => (
            <span key={i} className="text-xs text-gray-600" title={e.erro}>
              {e.contato} · {e.canal === "whatsapp" ? "WhatsApp" : "e-mail"}: {e.estado_nome ?? (e.ok ? "aceito" : `falhou ${e.erro}`)}
            </span>
          ))}
        </span>
      ),
    },
  ];

  return (
    <>
      <Titulo titulo="Alertas" subtitulo="O sistema confere cada medição assim que ela chega (e a cada minuto os avisos por tempo). Medições antigas que chegam atrasadas não geram alerta." />
      <AvisoWhatsApp />
      <div className="mb-3 flex gap-1 overflow-x-auto rounded-xl bg-white p-1 ring-1 ring-[#E2E8EC] sm:w-fit">
        {([["saude", "Saúde", HeartPulse], ["seguranca", "Localização", MapPin], ["tecnico", "Técnicos", Wrench], ["informativo", "Informativos", CircleCheck]] as const).map(([chave, nome, Icone]) => (
          <button
            key={chave}
            type="button"
            onClick={() => {
              mudar(setCategoria)(chave);
              setTipo("");
            }}
            className={`inline-flex min-h-[44px] flex-1 items-center justify-center gap-2 rounded-lg px-4 text-sm ${categoria === chave ? "bg-[#0F766E] font-semibold text-white" : "text-gray-600 hover:bg-gray-100"}`}
          >
            <Icone size={16} /> {nome}
          </button>
        ))}
      </div>
      <div className="mb-4 flex flex-col gap-2 lg:flex-row lg:flex-wrap lg:items-center">
        <FiltroPeriodo valor={periodo} aoMudar={mudar(setPeriodo)} />
        <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
          {pessoas && pessoas.length > 1 ? (
            <select value={todas ? "" : String(escolhida ?? "")} onChange={(e) => { setPagina(1); if (e.target.value) { escolher(Number(e.target.value)); setTodas(false); } else setTodas(true); }} className={SELECT} aria-label="Pessoa">
              <option value="">Todas as pessoas</option>
              {pessoas.map((p) => <option key={p.id} value={p.id}>{p.nome}</option>)}
            </select>
          ) : null}
          <select value={tipo} onChange={(e) => mudar(setTipo)(e.target.value)} className={SELECT} aria-label="Tipo">
            <option value="">Todos os tipos</option>
            {TIPOS[categoria].map(([v, n]) => <option key={v} value={v}>{n}</option>)}
          </select>
          <select value={canal} onChange={(e) => mudar(setCanal)(e.target.value)} className={SELECT} aria-label="Canal">
            <option value="">Todos os canais</option>
            <option value="whatsapp">WhatsApp</option>
            <option value="email">E-mail</option>
          </select>
          <select value={situacao} onChange={(e) => mudar(setSituacao)(e.target.value)} className={SELECT} aria-label="Situação">
            <option value="">Todas as situações</option>
            <option value="enviado">Enviado</option>
            <option value="parcial">Parcial</option>
            <option value="falhou">Falhou</option>
            <option value="sem_destino">Sem destinatário</option>
          </select>
        </div>
      </div>
      {erro ? <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
      <TabelaResponsiva
        colunas={colunas}
        itens={dados?.results ?? null}
        chave={(a) => a.id}
        vazio="Nenhum alerta com esses filtros."
        aoClicar={(a) => setAberto(a.id)}
      />
      <p className="mt-2 text-xs text-gray-500">
        Toque no alerta para ver os detalhes e a linha do tempo. “Aceito” é a aceitação pelo provedor; “Entregue” e “Lido” só aparecem com confirmação do WhatsApp.
      </p>
      {aberto !== null ? <DetalheAlerta id={aberto} aoFechar={() => setAberto(null)} /> : null}
      {dados && dados.total_pages > 1 ? (
        <div className="mt-3 flex items-center justify-end gap-2 text-sm">
          <button type="button" disabled={pagina <= 1} onClick={() => setPagina((p) => p - 1)} className="min-h-[44px] rounded-xl border border-[#E2E8EC] bg-white px-3 disabled:opacity-40">Anterior</button>
          <span>Página {dados.page} de {dados.total_pages}</span>
          <button type="button" disabled={pagina >= dados.total_pages} onClick={() => setPagina((p) => p + 1)} className="min-h-[44px] rounded-xl border border-[#E2E8EC] bg-white px-3 disabled:opacity-40">Próxima</button>
        </div>
      ) : null}
    </>
  );
}
