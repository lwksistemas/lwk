"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { FileDown, Pencil, QrCode, UserRound } from "lucide-react";
import { GraficoLinha, GraficoPassos, GraficoPressao, GraficoSono } from "@/components/lwk-saude/Graficos";
import { CardsIndicadores } from "@/components/lwk-saude/pessoa/CardsIndicadores";
import { ContatosPessoa } from "@/components/lwk-saude/pessoa/ContatosPessoa";
import { DispositivosVinculados, situacaoCelular } from "@/components/lwk-saude/pessoa/DispositivosVinculados";
import { FiltroPeriodo } from "@/components/lwk-saude/pessoa/FiltroPeriodo";
import { HistoricoIndicador } from "@/components/lwk-saude/pessoa/HistoricoIndicador";
import { ModalPareamento } from "@/components/lwk-saude/pessoa/ModalPareamento";
import { ResumoDiario } from "@/components/lwk-saude/pessoa/ResumoDiario";
import { quando, SITUACAO } from "@/components/lwk-saude/pessoa/situacao";
import { BotaoPrimario } from "@/components/lwk-saude/SaudeShell";
import { SincronizacaoPessoa } from "@/components/lwk-saude/SincronizacaoPessoa";
import { mensagemErro, SaudeAPI, type Pareamento, type Periodo, type ResumoPessoa } from "@/lib/lwk-saude-api";

function iniciais(nome: string) {
  return nome.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]?.toUpperCase()).join("");
}

export default function PessoaSaudePage() {
  const { slug, id } = useParams<{ slug: string; id: string }>();
  const base = `/loja/${slug}/lwk-saude`;
  const pessoaId = Number(id);
  const [periodo, setPeriodo] = useState<Periodo>({ dias: 7 });
  const [resumo, setResumo] = useState<ResumoPessoa | null>(null);
  const [erro, setErro] = useState("");
  const [pareamento, setPareamento] = useState<Pareamento | null>(null);
  const [modal, setModal] = useState(false);
  const [baixando, setBaixando] = useState(false);
  const [historico, setHistorico] = useState<string | null>(null);

  const carregar = useCallback(() => {
    SaudeAPI.resumo(pessoaId, periodo)
      .then((dados) => {
        setResumo(dados);
        setErro("");
      })
      .catch((e) => setErro(mensagemErro(e, "Não foi possível carregar a pessoa.")));
  }, [pessoaId, periodo]);

  useEffect(() => {
    carregar();
    const timer = window.setInterval(carregar, 60_000);
    return () => window.clearInterval(timer);
  }, [carregar]);

  const gerarQr = useCallback(async () => {
    setPareamento(null);
    setModal(true);
    try {
      setPareamento(await SaudeAPI.parear(pessoaId));
    } catch (e) {
      setModal(false);
      setErro(mensagemErro(e));
    }
  }, [pessoaId]);

  // Vindo do cadastro (?parear=1): já abre o QR e limpa a URL.
  useEffect(() => {
    const url = new URL(window.location.href);
    if (url.searchParams.get("parear") !== "1") return;
    url.searchParams.delete("parear");
    window.history.replaceState(null, "", url.pathname + url.search);
    gerarQr();
  }, [gerarQr]);

  async function baixarPdf() {
    setBaixando(true);
    try {
      await SaudeAPI.baixarPdf(pessoaId, periodo);
    } catch (e) {
      setErro(mensagemErro(e, "Não foi possível gerar o PDF."));
    } finally {
      setBaixando(false);
    }
  }

  async function revogar(dispositivoId: number) {
    if (!window.confirm("Desconectar este celular? Ele para de enviar dados até ser pareado de novo.")) return;
    try {
      await SaudeAPI.revogar(dispositivoId);
      carregar();
    } catch (e) {
      setErro(mensagemErro(e));
    }
  }

  if (!resumo) return <p className="text-sm text-gray-500">{erro || "Carregando…"}</p>;

  const { pessoa } = resumo;
  const celular = resumo.dispositivos.find((d) => d.ativo);
  const monitoramento = !pessoa.ativo
    ? { texto: "Monitoramento desativado", tipo: "neutro" as const }
    : celular
      ? situacaoCelular(celular, pessoa.bateria_minima)
      : { texto: "Celular não pareado", tipo: "atencao" as const };
  const sel = SITUACAO[monitoramento.tipo];
  const serieFc = resumo.series.frequencia_cardiaca ?? [];
  const serieSpo2 = resumo.series.spo2 ?? [];
  const seriePressao = resumo.series.pressao ?? [];
  const outrasSeries = (["respiracao", "hrv", "fc_repouso", "temp_pele", "temp_corporal"] as const).filter((t) => resumo.series[t]?.length);
  const nomes: Record<string, [string, string]> = {
    respiracao: ["Frequência respiratória", "rpm"],
    hrv: ["Variabilidade da FC (HRV)", "ms"],
    fc_repouso: ["FC em repouso", "bpm"],
    temp_pele: ["Temperatura da pele", "°C"],
    temp_corporal: ["Temperatura corporal", "°C"],
  };

  return (
    <div className="space-y-4">
      {/* Cabeçalho da pessoa */}
      <div className="rounded-2xl border border-[#E2E8EC] bg-white p-4">
        <div className="flex flex-wrap items-start gap-4">
          <span className="grid h-16 w-16 shrink-0 place-items-center rounded-full bg-[#CCFBF1] text-xl font-bold text-[#0F766E]" aria-hidden>
            {iniciais(pessoa.nome) || <UserRound size={28} />}
          </span>
          <div className="min-w-0 flex-1">
            <h1 className="text-2xl font-semibold text-gray-900">{pessoa.nome}</h1>
            <p className="text-sm text-gray-600">
              {pessoa.idade != null ? `${pessoa.idade} anos · ` : ""}
              Limites: FC {pessoa.fc_minima}–{pessoa.fc_maxima} bpm · SpO2 ≥ {pessoa.spo2_minima}% · Bateria &lt; {pessoa.bateria_minima}%
            </p>
            <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-gray-600">
              <span className="rounded-full px-2.5 py-1 font-semibold" style={{ color: sel.cor, background: sel.fundo }}>{monitoramento.texto}</span>
              <span>Última sincronização: {quando(resumo.ultimo_contato)}</span>
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link href={`${base}/pessoas/${pessoa.id}/editar`} className="inline-flex items-center gap-2 rounded-xl border border-[#E2E8EC] bg-white px-4 py-2.5 text-sm">
              <Pencil size={16} /> Editar
            </Link>
            <button type="button" onClick={gerarQr} disabled={!pessoa.ativo} className="inline-flex items-center gap-2 rounded-xl border border-[#E2E8EC] bg-white px-4 py-2.5 text-sm disabled:opacity-50">
              <QrCode size={16} /> Parear celular
            </button>
            <BotaoPrimario onClick={baixarPdf} disabled={baixando}>
              <FileDown size={16} /> {baixando ? "Gerando PDF…" : "Baixar PDF"}
            </BotaoPrimario>
          </div>
        </div>
        <div className="mt-4">
          <FiltroPeriodo valor={periodo} aoMudar={setPeriodo} />
        </div>
      </div>

      {erro ? <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}

      <CardsIndicadores resumo={resumo} aoAbrir={setHistorico} />

      <DispositivosVinculados
        dispositivos={resumo.dispositivos}
        ultimaDoRelogio={resumo.ultima_do_relogio}
        minimo={pessoa.bateria_minima}
        semMedirHoras={pessoa.sem_medicao_horas}
        aoDesconectar={revogar}
        aoParear={gerarQr}
        podeParear={pessoa.ativo}
      />

      <div className="grid gap-4 xl:grid-cols-2">
        <GraficoLinha
          titulo="Frequência cardíaca"
          unidade="bpm"
          serie={serieFc}
          desde={resumo.desde}
          ate={resumo.ate}
          dias={resumo.dias}
          maximo={pessoa.fc_maxima}
          minimo={pessoa.fc_minima}
          cor="#DC2626"
          vazio="Sem frequência cardíaca no período. No Galaxy Wearable, ligue a medição contínua."
        />
        <GraficoSono dias={resumo.por_dia} />
        {serieSpo2.length ? (
          <GraficoLinha titulo="Oxigenação (SpO2)" unidade="%" serie={serieSpo2} desde={resumo.desde} ate={resumo.ate} dias={resumo.dias} minimo={pessoa.spo2_minima} cor="#0284C7" vazio="" />
        ) : null}
        {seriePressao.length ? <GraficoPressao serie={seriePressao} desde={resumo.desde} ate={resumo.ate} dias={resumo.dias} /> : null}
        <GraficoPassos dias={resumo.por_dia} />
        {outrasSeries.map((t) => (
          <GraficoLinha key={t} titulo={nomes[t][0]} unidade={nomes[t][1]} serie={resumo.series[t]} desde={resumo.desde} ate={resumo.ate} dias={resumo.dias} vazio="" />
        ))}
      </div>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <ContatosPessoa pessoaId={pessoa.id} />
        <ResumoDiario dias={resumo.por_dia} pessoaId={pessoa.id} />
      </div>

      <SincronizacaoPessoa pessoaId={pessoa.id} dias={"dias" in periodo ? periodo.dias : 30} />

      {modal ? <ModalPareamento pessoa={pessoa.nome} dados={pareamento} aoFechar={() => { setModal(false); carregar(); }} aoGerar={gerarQr} /> : null}
      {historico ? <HistoricoIndicador tipo={historico} pessoa={pessoa} resumo={resumo} periodo={periodo} aoFechar={() => setHistorico(null)} /> : null}
    </div>
  );
}
