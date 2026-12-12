"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { FileDown, Pencil, QrCode, RefreshCw, Smartphone, X } from "lucide-react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { DestinosPessoa } from "@/components/lwk-saude/DestinosPessoa";
import { BotaoPrimario, Cartao, ComoParear, COR_SAUDE, Titulo } from "@/components/lwk-saude/SaudeShell";
import {
  dataHora,
  duracao,
  horasMinutos,
  mensagemErro,
  relativo,
  SaudeAPI,
  type Pareamento,
  type ResumoPessoa,
} from "@/lib/lwk-saude-api";

const PERIODOS = [
  { dias: 1, nome: "24 h" },
  { dias: 7, nome: "7 dias" },
  { dias: 30, nome: "30 dias" },
];

function diaCurto(iso: string) {
  const [, mes, dia] = iso.split("-");
  return `${dia}/${mes}`;
}

function ModalPareamento({ pessoa, dados, aoFechar, aoGerar }: { pessoa: string; dados: Pareamento | null; aoFechar: () => void; aoGerar: () => void }) {
  const [restante, setRestante] = useState(0);
  useEffect(() => {
    if (!dados) return;
    const atualizar = () => setRestante(Math.max(0, Math.round((new Date(dados.expira_em).getTime() - Date.now()) / 1000)));
    atualizar();
    const timer = window.setInterval(atualizar, 1000);
    return () => window.clearInterval(timer);
  }, [dados]);
  const vencido = dados !== null && restante === 0;
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/40 p-4" role="dialog" aria-modal="true">
      <div className="w-full max-w-4xl rounded-2xl bg-white p-6 shadow-xl">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">Parear o celular de {pessoa}</h2>
          <button type="button" onClick={aoFechar} aria-label="Fechar" className="rounded-lg p-1 hover:bg-gray-100">
            <X size={18} />
          </button>
        </div>
        <div className="mt-4 grid items-start gap-6 md:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
        <div className="text-center">
        <div className="mx-auto grid aspect-square w-full max-w-72 place-items-center rounded-xl border border-[#E2E8EC]">
          {dados && !vencido ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={dados.qr} alt="QR code de pareamento" className="h-full w-full p-2" />
          ) : (
            <p className="px-4 text-sm text-gray-500">{dados ? "Este QR venceu." : "Gerando…"}</p>
          )}
        </div>
        {dados && !vencido ? (
          <p className="mt-3 text-sm text-gray-600">
            Vale por {Math.floor(restante / 60)}:{String(restante % 60).padStart(2, "0")} e funciona uma vez só.
          </p>
        ) : null}
        {vencido ? (
          <BotaoPrimario className="mt-3" onClick={aoGerar}>
            <RefreshCw size={16} /> Gerar outro QR
          </BotaoPrimario>
        ) : null}
        </div>
        <ComoParear compacto />
        </div>
      </div>
    </div>
  );
}

export default function PessoaSaudePage() {
  const { slug, id } = useParams<{ slug: string; id: string }>();
  const base = `/loja/${slug}/lwk-saude`;
  const pessoaId = Number(id);
  const [dias, setDias] = useState(7);
  const [resumo, setResumo] = useState<ResumoPessoa | null>(null);
  const [erro, setErro] = useState("");
  const [pareamento, setPareamento] = useState<Pareamento | null>(null);
  const [modal, setModal] = useState(false);
  const [baixando, setBaixando] = useState(false);

  const carregar = useCallback(() => {
    SaudeAPI.resumo(pessoaId, dias)
      .then((dados) => {
        setResumo(dados);
        setErro("");
      })
      .catch((e) => setErro(mensagemErro(e, "Não foi possível carregar a pessoa.")));
  }, [pessoaId, dias]);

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

  function fecharModal() {
    setModal(false);
    carregar();
  }

  async function baixarPdf() {
    setBaixando(true);
    try {
      await SaudeAPI.baixarPdf(pessoaId, dias);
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

  if (!resumo) {
    return <p className="text-sm text-gray-500">{erro || "Carregando…"}</p>;
  }

  const { pessoa } = resumo;
  const comDados = resumo.tipos.filter((t) => t.registros > 0);
  const semDados = resumo.tipos.filter((t) => t.registros === 0);
  const ativos = resumo.dispositivos.filter((d) => d.ativo);
  const grafico = resumo.por_dia.map((d) => ({ dia: diaCurto(d.dia), minima: d.fc_min, media: d.fc_media, maxima: d.fc_max }));

  return (
    <>
      <Titulo
        titulo={pessoa.nome}
        subtitulo={`Limites: FC ${pessoa.fc_minima}–${pessoa.fc_maxima} bpm · SpO2 a partir de ${pessoa.spo2_minima}%${pessoa.ativo ? "" : " · desativada"}`}
        acao={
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
        }
      />
      {erro ? <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}

      <div className="mb-4 flex gap-1 rounded-xl bg-white p-1 text-sm shadow-sm ring-1 ring-[#E2E8EC]" style={{ width: "fit-content" }}>
        {PERIODOS.map((p) => (
          <button
            key={p.dias}
            type="button"
            onClick={() => setDias(p.dias)}
            className={`rounded-lg px-3 py-1.5 ${dias === p.dias ? "font-semibold text-white" : "text-gray-600 hover:bg-gray-100"}`}
            style={dias === p.dias ? { background: COR_SAUDE } : undefined}
          >
            {p.nome}
          </button>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-3 2xl:grid-cols-4">
        <Cartao className="lg:col-span-2 2xl:col-span-3">
          <h2 className="font-semibold">Frequência cardíaca por dia</h2>
          <p className="text-xs text-gray-500">Mínima, média e máxima (bpm).</p>
          <div className="mt-3 h-72">
            {resumo.por_dia.some((d) => d.fc_media !== null) ? (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={grafico} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
                  <CartesianGrid stroke="#E2E8EC" strokeDasharray="3 3" />
                  <XAxis dataKey="dia" tick={{ fontSize: 12 }} />
                  <YAxis tick={{ fontSize: 12 }} domain={["dataMin - 10", "dataMax + 10"]} />
                  <Tooltip />
                  <Line type="monotone" dataKey="maxima" name="Máxima" stroke="#B91C1C" strokeWidth={2} dot={false} connectNulls />
                  <Line type="monotone" dataKey="media" name="Média" stroke={COR_SAUDE} strokeWidth={2.5} dot connectNulls />
                  <Line type="monotone" dataKey="minima" name="Mínima" stroke="#2563EB" strokeWidth={2} dot={false} connectNulls />
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <p className="grid h-full place-items-center text-sm text-gray-500">Sem frequência cardíaca no período.</p>
            )}
          </div>
        </Cartao>

        <Cartao>
          <h2 className="flex items-center gap-2 font-semibold"><Smartphone size={18} /> Celular</h2>
          {ativos.length === 0 ? (
            <div className="mt-3 text-sm text-gray-600">
              <p>Nenhum celular pareado. As medições chegam pelo app LWK Saúde instalado no celular da pessoa, que lê o Samsung Health.</p>
              <BotaoPrimario className="mt-3" onClick={gerarQr} disabled={!pessoa.ativo}>
                <QrCode size={16} /> Mostrar QR code
              </BotaoPrimario>
            </div>
          ) : (
            <ul className="mt-3 space-y-3 text-sm">
              {ativos.map((d) => (
                <li key={d.id} className="rounded-xl bg-[#F3F6F8] p-3">
                  <p className="font-medium">{d.nome}</p>
                  <p className="text-xs text-gray-500">App {d.versao_app || "?"} · pareado em {dataHora(d.pareado_em)}</p>
                  <p className="mt-1 text-xs text-gray-600">Último envio {relativo(d.ultimo_contato_em)}</p>
                  <p className="text-xs text-gray-600">Medição mais recente {relativo(d.ultima_medicao_em)}</p>
                  <button type="button" onClick={() => revogar(d.id)} className="mt-2 text-xs font-medium text-red-700 hover:underline">
                    Desconectar
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Cartao>
      </div>

      <div className="mt-4">
        <DestinosPessoa pessoaId={pessoa.id} />
      </div>

      <h2 className="mb-3 mt-6 font-semibold">Medições recebidas ({comDados.length} de {resumo.tipos.length})</h2>
      {comDados.length === 0 ? (
        <Cartao><p className="text-sm text-gray-500">Nenhuma medição no período.</p></Cartao>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-6">
          {comDados.map((t) => (
            <Cartao key={t.tipo}>
              <p className="text-sm text-gray-500">{t.nome}</p>
              <p className="mt-1 text-2xl font-bold">{t.ultimo_valor}</p>
              <p className="text-xs text-gray-500">{relativo(t.ultima)} · {t.registros} {t.registros === 1 ? "registro" : "registros"}</p>
              {t.minimo && t.maximo ? <p className="mt-2 text-xs text-gray-600">Mín. {t.minimo} · máx. {t.maximo}</p> : null}
              <p className="text-xs text-gray-600">
                A cada {duracao(t.intervalo_mediano_min)} · chega em {duracao(t.atraso_servidor_mediano_min)}
              </p>
              {t.fora_do_limite ? <p className="mt-1 text-xs font-semibold text-red-700">{t.fora_do_limite} fora do limite</p> : null}
            </Cartao>
          ))}
        </div>
      )}
      {semDados.length ? (
        <p className="mt-3 text-xs text-gray-500">Sem dados no período: {semDados.map((t) => t.nome).join(", ")}.</p>
      ) : null}

      <h2 className="mb-3 mt-6 font-semibold">Resumo por dia</h2>
      <Cartao className="overflow-x-auto p-0">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-white" style={{ background: COR_SAUDE }}>
            <tr>
              <th className="px-4 py-2">Dia</th>
              <th className="px-4 py-2">FC mín. / média / máx.</th>
              <th className="px-4 py-2">SpO2 mín. / média</th>
              <th className="px-4 py-2">Passos</th>
              <th className="px-4 py-2">Sono</th>
            </tr>
          </thead>
          <tbody>
            {[...resumo.por_dia].reverse().map((d) => (
              <tr key={d.dia} className="border-t border-[#E2E8EC]">
                <td className="px-4 py-2 font-medium">{diaCurto(d.dia)}</td>
                <td className="px-4 py-2">
                  {d.fc_media === null ? "—" : `${d.fc_min} / ${d.fc_media} / ${d.fc_max}`}
                  {d.fc_fora ? <span className="ml-1 font-semibold text-red-700">({d.fc_fora})</span> : null}
                </td>
                <td className="px-4 py-2">{d.spo2_media === null ? "—" : `${d.spo2_min}% / ${d.spo2_media}%`}</td>
                <td className="px-4 py-2">{d.passos === null ? "—" : d.passos.toLocaleString("pt-BR")}</td>
                <td className="px-4 py-2">{horasMinutos(d.sono_min)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Cartao>

      {modal ? <ModalPareamento pessoa={pessoa.nome} dados={pareamento} aoFechar={fecharModal} aoGerar={gerarQr} /> : null}
    </>
  );
}
