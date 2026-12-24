"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { FileDown, MapPin, Pencil, QrCode, Watch } from "lucide-react";
import { Avatar } from "@/components/lwk-saude/Comuns";
import { GraficoLinha, GraficoPassos, GraficoPressao, GraficoSono } from "@/components/lwk-saude/Graficos";
import { CardsIndicadores } from "@/components/lwk-saude/pessoa/CardsIndicadores";
import { ContatosPessoa } from "@/components/lwk-saude/pessoa/ContatosPessoa";
import { DispositivosVinculados, separarDispositivos } from "@/components/lwk-saude/pessoa/DispositivosVinculados";
import { FaixaAoVivo } from "@/components/lwk-saude/pessoa/FaixaAoVivo";
import { FiltroPeriodo } from "@/components/lwk-saude/pessoa/FiltroPeriodo";
import { HistoricoIndicador } from "@/components/lwk-saude/pessoa/HistoricoIndicador";
import { ModalPareamento } from "@/components/lwk-saude/pessoa/ModalPareamento";
import { ModalRelogio } from "@/components/lwk-saude/pessoa/ModalRelogio";
import { ModoTesteFaixa } from "@/components/lwk-saude/pessoa/ModoTesteFaixa";
import { ResumoDiario } from "@/components/lwk-saude/pessoa/ResumoDiario";
import { quando, situacaoMonitoramento, SITUACAO } from "@/components/lwk-saude/pessoa/situacao";
import { BotaoPrimario } from "@/components/lwk-saude/SaudeShell";
import { SincronizacaoPessoa } from "@/components/lwk-saude/SincronizacaoPessoa";
import { AlertasAPI, mensagemErro, SaudeAPI, type AlertaSaude, type LocalizacaoPessoa, type Pareamento, type Periodo, type ResumoPessoa } from "@/lib/lwk-saude-api";

export default function PessoaSaudePage() {
  const { slug, id } = useParams<{ slug: string; id: string }>();
  const router = useRouter();
  const base = `/loja/${slug}/lwk-saude`;
  const pessoaId = Number(id);
  // Padrão: últimas 24 h (o que importa no acompanhamento do dia).
  const [periodo, setPeriodo] = useState<Periodo>({ dias: 1 });
  const [resumo, setResumo] = useState<ResumoPessoa | null>(null);
  const [erro, setErro] = useState("");
  const [pareamento, setPareamento] = useState<Pareamento | null>(null);
  const [modal, setModal] = useState(false);
  const [modalRelogio, setModalRelogio] = useState(false);
  const [baixando, setBaixando] = useState(false);
  const [historico, setHistorico] = useState<string | null>(null);
  const [localizacao, setLocalizacao] = useState<LocalizacaoPessoa | null>(null);
  const [localErro, setLocalErro] = useState(false);
  const [alertasHoje, setAlertasHoje] = useState<AlertaSaude[] | null>(null);
  const [alertasErro, setAlertasErro] = useState(false);
  const [atualizadoEm, setAtualizadoEm] = useState<Date | null>(null);
  const seq = useRef(0);

  const carregar = useCallback(() => {
    const id = ++seq.current;
    const hoje = new Date().toLocaleDateString("sv-SE");
    SaudeAPI.resumo(pessoaId, periodo)
      .then((dados) => {
        if (id !== seq.current) return;
        setResumo(dados);
        setErro("");
        setAtualizadoEm(new Date());
      })
      .catch((e) => {
        if (id === seq.current) setErro(mensagemErro(e, "Não foi possível carregar a pessoa."));
      });
    SaudeAPI.localizacao(pessoaId)
      .then((dados) => {
        if (id !== seq.current) return;
        setLocalizacao(dados);
        setLocalErro(false);
      })
      .catch(() => {
        if (id === seq.current) setLocalErro(true);
      });
    AlertasAPI.alertas({ pessoa: pessoaId, desde: hoje, ate: hoje, page_size: 100 })
      .then((pagina) => {
        if (id !== seq.current) return;
        setAlertasHoje(pagina.results);
        setAlertasErro(false);
      })
      .catch(() => {
        if (id === seq.current) setAlertasErro(true);
      });
  }, [pessoaId, periodo]);

  useEffect(() => {
    const tick = () => {
      if (document.visibilityState === "visible") carregar();
    };
    tick();
    const timer = window.setInterval(tick, 15_000);
    document.addEventListener("visibilitychange", tick);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", tick);
    };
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
    const aparelho = resumo?.dispositivos.find((d) => d.id === dispositivoId)?.tipo === "relogio" ? "este relógio" : "este celular";
    if (!window.confirm(`Desconectar ${aparelho}? Ele para de enviar dados até ser pareado de novo.`)) return;
    try {
      await SaudeAPI.revogar(dispositivoId);
      carregar();
    } catch (e) {
      setErro(mensagemErro(e));
    }
  }

  if (!resumo) return <p className="text-sm text-gray-500">{erro || "Carregando…"}</p>;

  const { pessoa } = resumo;
  const { celulares, relogio } = separarDispositivos(resumo.dispositivos);
  const monitoramento = situacaoMonitoramento({
    ativo: pessoa.ativo,
    pareado: celulares.length > 0 || Boolean(relogio),
    tem_celular: celulares.length > 0,
    relogio_direto: Boolean(relogio),
    ultimo_contato: resumo.ultimo_contato,
    ultima_do_relogio: resumo.ultima_do_relogio,
    sem_medicao_horas: pessoa.sem_medicao_horas,
    estado_relogio: resumo.monitoramento_relogio?.estado,
  });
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
          <Avatar nome={pessoa.nome} tamanho={64} />
          <div className="min-w-0 flex-1">
            <h1 className="text-xl font-semibold text-gray-900 sm:text-2xl">{pessoa.nome}</h1>
            <p className="text-sm text-gray-600">
              {pessoa.idade != null ? `${pessoa.idade} anos · ` : ""}
              Limites: FC {pessoa.fc_minima}–{pessoa.fc_maxima} bpm · SpO2 ≥ {pessoa.spo2_minima}% · Avisos de bateria:{" "}
              {(pessoa.bateria_niveis ?? []).filter((n) => n.contatos).map((n) => `${n.pct}%`).join(", ") || "desligados"}
            </p>
            <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-gray-600">
              <span className="rounded-full px-2.5 py-1 font-semibold" style={{ color: sel.cor, background: sel.fundo }}>{monitoramento.texto}</span>
              <span className="text-gray-500">{monitoramento.detalhe}</span>
              <span>Última sincronização: {quando(resumo.ultimo_contato)}</span>
              {atualizadoEm ? <span>Atualizado às {atualizadoEm.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit", second: "2-digit" })}</span> : null}
            </p>
          </div>
          <div className="grid w-full grid-cols-2 gap-2 sm:flex sm:w-auto sm:flex-wrap">
            <Link href={`${base}/pessoas/${pessoa.id}/editar`} className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-xl border border-[#E2E8EC] bg-white px-3 text-sm">
              <Pencil size={16} /> Editar
            </Link>
            <button type="button" onClick={gerarQr} disabled={!pessoa.ativo} className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-xl border border-[#E2E8EC] bg-white px-3 text-sm disabled:opacity-50">
              <QrCode size={16} /> <span className="hidden sm:inline">Parear</span> celular
            </button>
            <button type="button" onClick={() => setModalRelogio(true)} disabled={!pessoa.ativo} className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-xl border border-[#E2E8EC] bg-white px-3 text-sm disabled:opacity-50">
              <Watch size={16} /> <span className="hidden sm:inline">Parear</span> relógio
            </button>
            <Link href={`${base}/localizacao?pessoa=${pessoa.id}`} className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-xl border border-[#E2E8EC] bg-white px-3 text-sm">
              <MapPin size={16} /> Localização
            </Link>
            <BotaoPrimario onClick={baixarPdf} disabled={baixando}>
              <FileDown size={16} /> {baixando ? "Gerando…" : "PDF"}
            </BotaoPrimario>
          </div>
        </div>
        <div className="mt-4">
          <FiltroPeriodo valor={periodo} aoMudar={setPeriodo} />
        </div>
      </div>

      {erro ? <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}

      <FaixaAoVivo
        localizacao={localizacao}
        localErro={localErro}
        alertas={alertasHoje}
        alertasErro={alertasErro}
        hrefLocalizacao={`${base}/localizacao?pessoa=${pessoa.id}`}
        hrefAlertas={`${base}/alertas`}
      />

      <ModoTesteFaixa
        modo={resumo.modo_teste}
        aoEncerrar={async () => {
          try {
            await SaudeAPI.encerrarModoTeste(pessoaId);
            carregar();
          } catch (e) {
            setErro(mensagemErro(e, "Não foi possível encerrar o modo de teste."));
          }
        }}
      />

      <CardsIndicadores
        resumo={resumo}
        aoAbrir={(tipo) => {
          if (tipo === "frequencia_cardiaca") {
            router.push(`${base}/frequencia-cardiaca`);
            return;
          }
          setHistorico(tipo);
        }}
        leituraParada={
          resumo.monitoramento_relogio?.estado === "fora_do_pulso" || resumo.monitoramento_relogio?.estado === "carregando"
            ? resumo.monitoramento_relogio.estado
            : null
        }
      />

      <DispositivosVinculados
        monitoramento={resumo.monitoramento_relogio}
        dispositivos={resumo.dispositivos}
        ultimaDoRelogio={resumo.ultima_do_relogio}
        minimo={pessoa.bateria_minima}
        semMedirHoras={pessoa.sem_medicao_horas}
        aoDesconectar={revogar}
        aoParear={gerarQr}
        aoParearRelogio={() => setModalRelogio(true)}
        podeParear={pessoa.ativo}
      />

      <div className="grid grid-cols-1 gap-4 [&>*]:min-w-0 xl:grid-cols-2">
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
          total={resumo.tipos.find((t) => t.tipo === "frequencia_cardiaca")?.registros}
          vazio="Sem frequência cardíaca no período. No Galaxy Wearable, ligue a medição contínua."
        />
        <GraficoSono dias={resumo.por_dia} />
        {serieSpo2.length ? (
          <GraficoLinha titulo="Oxigenação (SpO2)" unidade="%" total={resumo.tipos.find((t) => t.tipo === "spo2")?.registros} serie={serieSpo2} desde={resumo.desde} ate={resumo.ate} dias={resumo.dias} minimo={pessoa.spo2_minima} cor="#0284C7" vazio="" />
        ) : null}
        {seriePressao.length ? <GraficoPressao serie={seriePressao} desde={resumo.desde} ate={resumo.ate} dias={resumo.dias} /> : null}
        <GraficoPassos dias={resumo.por_dia} />
        {outrasSeries.map((t) => (
          <GraficoLinha key={t} titulo={nomes[t][0]} unidade={nomes[t][1]} serie={resumo.series[t]} desde={resumo.desde} ate={resumo.ate} dias={resumo.dias} vazio="" />
        ))}
      </div>

      <div className="grid grid-cols-1 gap-4 [&>*]:min-w-0 2xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <ContatosPessoa pessoaId={pessoa.id} />
        <ResumoDiario dias={resumo.por_dia} pessoaId={pessoa.id} />
      </div>

      <SincronizacaoPessoa pessoaId={pessoa.id} dias={"dias" in periodo ? periodo.dias : 30} />

      {modal ? <ModalPareamento pessoa={pessoa.nome} dados={pareamento} aoFechar={() => { setModal(false); carregar(); }} aoGerar={gerarQr} /> : null}
      {modalRelogio ? (
        <ModalRelogio pessoaId={pessoa.id} pessoa={pessoa.nome} aoFechar={() => setModalRelogio(false)} aoPareado={() => { setModalRelogio(false); carregar(); }} />
      ) : null}
      {historico ? <HistoricoIndicador tipo={historico} pessoa={pessoa} resumo={resumo} periodo={periodo} aoFechar={() => setHistorico(null)} /> : null}
    </div>
  );
}
