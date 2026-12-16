"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ExternalLink, MapPin, Pencil, Plus, ShieldCheck, Siren, Trash2 } from "lucide-react";
import { EscolherPessoa, usePessoas } from "@/components/lwk-saude/EscolherPessoa";
import { distancia, FormArea } from "@/components/lwk-saude/localizacao/FormArea";
import { MonitoramentoLocalizacao } from "@/components/lwk-saude/localizacao/MonitoramentoLocalizacao";
import { quando } from "@/components/lwk-saude/pessoa/situacao";
import { BotaoPrimario, Cartao, Titulo } from "@/components/lwk-saude/SaudeShell";
import { mensagemErro, SaudeAPI, type AreaSegura, type EstadoLocalizacao, type LocalizacaoPessoa } from "@/lib/lwk-saude-api";

const DIAS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];

const ESTADO: Record<EstadoLocalizacao["estado"], { texto: (e: EstadoLocalizacao) => string; cor: string }> = {
  dentro: { texto: (e) => `Dentro: ${e.area || "área segura"}`, cor: "bg-emerald-50 text-emerald-800" },
  fora: { texto: (e) => `Fora da área segura${e.desde ? ` desde ${quando(e.desde)}` : ""}`, cor: "bg-red-50 text-red-700" },
  desatualizada: { texto: (e) => `Localização desatualizada${e.desde ? ` (de ${quando(e.desde)})` : ""}`, cor: "bg-amber-50 text-amber-800" },
  indisponivel: { texto: (e) => (e.motivo === "permissao" ? "Localização indisponível: permissão desligada no relógio" : "Localização indisponível"), cor: "bg-amber-50 text-amber-800" },
  sem_comunicacao: { texto: (e) => `Relógio sem comunicação${e.desde ? ` desde ${quando(e.desde)}` : ""}`, cor: "bg-red-50 text-red-700" },
  desligada: { texto: () => "Localização desligada", cor: "bg-gray-100 text-gray-600" },
  sem_area: { texto: () => "Posição recebida · sem área decidida", cor: "bg-gray-100 text-gray-600" },
};

function horarioArea(a: AreaSegura) {
  const dias = a.dias?.length ? (a.dias.length === 5 && a.dias.join() === "0,1,2,3,4" ? "Seg a sex" : a.dias.map((d) => DIAS[d]).join(", ")) : "";
  const horas = a.hora_inicio && a.hora_fim ? `${a.hora_inicio}–${a.hora_fim}` : "";
  return [dias, horas].filter(Boolean).join(" · ") || "24 horas";
}

function avisosArea(a: AreaSegura) {
  const partes = [a.avisar_saida !== false ? (a.saida_individual ? "Sair (desta área)" : "Sair") : "", a.avisar_retorno !== false ? "Voltar" : "", a.reforco ? "Reforço" : ""];
  return partes.filter(Boolean).join(" · ") || "Sem aviso";
}

export default function LocalizacaoSaudePage() {
  const { slug } = useParams<{ slug: string }>();
  const { pessoas, escolhida, escolher } = usePessoas();
  const [dados, setDados] = useState<LocalizacaoPessoa | null>(null);
  const [erro, setErro] = useState("");
  const [aceite, setAceite] = useState(false);
  const [editando, setEditando] = useState<AreaSegura | "nova" | null>(null);

  // Vindo da página da pessoa (?pessoa=ID).
  useEffect(() => {
    const id = Number(new URL(window.location.href).searchParams.get("pessoa") || 0);
    if (id) escolher(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const carregar = useCallback(() => {
    if (!escolhida) return;
    SaudeAPI.localizacao(escolhida)
      .then((d) => {
        setDados(d);
        setErro("");
      })
      .catch((e) => setErro(mensagemErro(e, "Não foi possível carregar a localização.")));
  }, [escolhida]);

  // Troca de pessoa: limpa a tela e carrega uma vez.
  useEffect(() => {
    setDados(null);
    setEditando(null);
    setAceite(false);
    carregar();
  }, [carregar]);

  // Atualização periódica, separada: antes o mesmo efeito limpava os dados e dependia de reforco.ativo,
  // que alternava entre undefined e false a cada carga (a página ficava em "Carregando…" sem parar).
  const reforcoAtivo = !!dados?.reforco?.ativo;
  useEffect(() => {
    // Com acompanhamento reforçado atualiza mais rápido (as posições chegam no painel, não por WhatsApp).
    const timer = window.setInterval(carregar, reforcoAtivo ? 15_000 : 60_000);
    return () => window.clearInterval(timer);
  }, [carregar, reforcoAtivo]);

  async function ligar(ativa: boolean) {
    if (!escolhida) return;
    if (!ativa && !window.confirm("Desligar a localização? O histórico de posições desta pessoa será apagado e os avisos de área param.")) return;
    try {
      setDados(await SaudeAPI.autorizarLocalizacao(escolhida, ativa, aceite));
    } catch (e) {
      setErro(mensagemErro(e));
    }
  }

  async function alternarArea(area: AreaSegura) {
    try {
      await SaudeAPI.salvarArea(area.id, { ativo: !area.ativo });
      carregar();
    } catch (e) {
      setErro(mensagemErro(e));
    }
  }

  async function excluirArea(area: AreaSegura) {
    if (!window.confirm(`Excluir a área ${area.nome}? Excluir não gera aviso de saída.`)) return;
    try {
      await SaudeAPI.excluirArea(area.id);
      carregar();
    } catch (e) {
      setErro(mensagemErro(e));
    }
  }

  async function encerrarReforco() {
    if (!escolhida || !window.confirm("Encerrar agora o acompanhamento reforçado? O relógio volta à frequência normal.")) return;
    try {
      setDados(await SaudeAPI.encerrarReforco(escolhida));
    } catch (e) {
      setErro(mensagemErro(e));
    }
  }

  const pessoa = pessoas?.find((p) => p.id === escolhida);
  const ultima = dados?.ultima;
  const intervalo = dados?.monitoramento?.config.intervalo_configurado_s ?? 900;
  // Mesma regra do servidor: desatualizada depois de 2× a frequência (mínimo 10 min).
  const validaMs = Math.max(10 * 60, 2 * intervalo) * 1000;
  const posicaoAntiga = ultima ? Date.now() - new Date(ultima.em).getTime() > validaMs : false;
  const estado = dados?.estado_localizacao;
  const reforco = dados?.reforco;

  return (
    <>
      <Titulo
        titulo="Localização"
        subtitulo="Área segura: avisa por WhatsApp e e-mail quando a pessoa se afasta do endereço combinado. A posição vem do app LWK Saúde no relógio."
        acao={pessoas ? <EscolherPessoa pessoas={pessoas} escolhida={escolhida} aoEscolher={escolher} /> : null}
      />
      {erro ? <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
      {pessoas?.length === 0 ? <Cartao><p className="text-sm text-gray-500">Cadastre uma pessoa primeiro.</p></Cartao> : null}
      {escolhida && !dados && !erro ? <p className="text-sm text-gray-500">Carregando…</p> : null}

      {dados && pessoa ? (
        <div className="grid grid-cols-1 gap-4 [&>*]:min-w-0 lg:grid-cols-2">
          {reforco?.ativo ? (
            <div role="status" className="flex flex-wrap items-start justify-between gap-3 rounded-2xl border-2 border-red-300 bg-red-50 p-4 text-sm text-red-900 lg:col-span-2">
              <div className="min-w-0 flex-1 space-y-1">
                <p className="flex items-center gap-2 font-semibold"><Siren size={18} /> Acompanhamento reforçado ativo</p>
                <p>Motivo: {reforco.motivo || "saída da área segura"} · início {quando(reforco.desde)} · encerramento previsto {quando(reforco.ate)}</p>
                <p>
                  Última posição: {ultima ? `${quando(ultima.em)}${ultima.precisao_m != null ? ` · precisão ~${Math.round(ultima.precisao_m)} m` : ""}` : "ainda não recebida"}
                  {" · "}Bateria do relógio: {reforco.bateria != null ? `${reforco.bateria}%` : "—"}
                  {reforco.economia ? " · economia de energia ligada (pode impedir o envio)" : ""}
                  {" · "}Comunicação: {estado?.estado === "sem_comunicacao" ? "sem comunicação" : `último envio ${quando(dados.relogio_ultimo_envio)}`}
                </p>
              </div>
              <button type="button" onClick={encerrarReforco} className="inline-flex min-h-[44px] items-center rounded-xl border border-red-400 bg-white px-4 font-semibold text-red-800">
                Encerrar agora
              </button>
            </div>
          ) : null}

          {/* Autorização */}
          <Cartao>
            <h2 className="mb-2 flex items-center gap-2 font-semibold"><ShieldCheck size={18} className="text-[#0F766E]" /> Autorização de localização</h2>
            {dados.ativa ? (
              <>
                <p className="text-sm text-gray-700">
                  Localização <b className="text-emerald-700">ligada</b> desde {quando(dados.autorizada_em)}
                  {dados.autorizada_por ? ` por ${dados.autorizada_por}` : ""}.
                </p>
                <p className="mt-1 text-xs text-gray-500">As posições ficam guardadas por {dados.dias_guardados} dias e só os contatos de alerta recebem o link do mapa.</p>
                <button type="button" onClick={() => ligar(false)} className="mt-3 min-h-[40px] rounded-lg px-3 text-sm font-medium text-red-700 hover:bg-red-50">
                  Desligar e apagar o histórico
                </button>
              </>
            ) : (
              <>
                <p className="text-sm text-gray-700">A localização de {pessoa.nome} está <b>desligada</b>. O relógio não envia nenhuma posição.</p>
                <label className="mt-3 flex items-start gap-2 text-sm text-gray-700">
                  <input type="checkbox" checked={aceite} onChange={(e) => setAceite(e.target.checked)} className="mt-1 h-5 w-5 shrink-0" />
                  <span>{dados.termo}</span>
                </label>
                <BotaoPrimario className="mt-3" onClick={() => ligar(true)} disabled={!aceite}>
                  <MapPin size={16} /> Ligar localização
                </BotaoPrimario>
              </>
            )}
            {!dados.tem_relogio_direto ? (
              <p className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-800">
                A posição vem do app LWK Saúde instalado no relógio.{" "}
                <Link href={`/loja/${slug}/lwk-saude/pessoas/${pessoa.id}`} className="font-semibold underline">Pareie o relógio</Link> na página da pessoa.
              </p>
            ) : dados.ativa && dados.relogio_permite === false ? (
              <p className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-800">
                <b>Falta liberar no relógio.</b> Toque no aviso do LWK Saúde no relógio (ou abra o app) e escolha <b>Permitir</b> e depois <b>Permitir o tempo todo</b>.
              </p>
            ) : dados.ativa && dados.relogio_permite === null ? (
              <p className="mt-3 rounded-xl bg-sky-50 p-3 text-sm text-sky-900">Aguardando o relógio confirmar a permissão (último envio {quando(dados.relogio_ultimo_envio)}).</p>
            ) : null}
          </Cartao>

          {/* Última posição */}
          <Cartao>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h2 className="flex items-center gap-2 font-semibold"><MapPin size={18} className="text-[#0F766E]" /> Última posição</h2>
              {estado ? <span className={`rounded-full px-3 py-1 text-xs font-semibold ${ESTADO[estado.estado].cor}`}>{ESTADO[estado.estado].texto(estado)}</span> : null}
            </div>
            {!dados.ativa ? (
              <p className="text-sm text-gray-500">Ligue a localização para ver a posição.</p>
            ) : !ultima ? (
              <p className="text-sm text-gray-500">Nenhuma posição recebida ainda.</p>
            ) : (
              <div className="space-y-2 text-sm">
                <p className="text-base font-semibold text-gray-900">{ultima.endereco || `${ultima.latitude.toFixed(5)}, ${ultima.longitude.toFixed(5)}`}</p>
                <p className={posicaoAntiga ? "text-amber-700" : "text-gray-800"}>
                  Capturada {quando(ultima.em)}
                  {posicaoAntiga ? " · posição desatualizada, pode não ser a atual" : ""}
                  {ultima.precisao_m != null ? ` · precisão ~${distancia(ultima.precisao_m)}` : " · precisão não informada"}
                </p>
                {ultima.area_mais_proxima ? (
                  <p className="text-xs text-gray-600">
                    Área mais próxima: {ultima.area_mais_proxima.nome} · {distancia(ultima.area_mais_proxima.distancia_m)} do centro
                  </p>
                ) : null}
                <a href={ultima.mapa} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-[44px] items-center gap-2 rounded-xl border border-[#0F766E] px-4 font-semibold text-[#0F766E]">
                  Abrir no mapa <ExternalLink size={14} />
                </a>
              </div>
            )}
          </Cartao>

          {dados.ativa ? <MonitoramentoLocalizacao pessoaId={pessoa.id} dados={dados} aoSalvar={setDados} /> : null}

          {/* Áreas */}
          <Cartao className="lg:col-span-2">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-semibold">Áreas seguras</h2>
              {editando === null ? <BotaoPrimario onClick={() => setEditando("nova")}><Plus size={16} /> Nova área</BotaoPrimario> : null}
            </div>
            <p className="mb-3 text-xs text-gray-500">
              Saiu de todas as áreas que valem no momento: os contatos recebem o aviso com o mapa. Áreas marcadas “desta área” avisam a saída mesmo com a pessoa
              em outra. O fim do horário, a pausa, a edição ou a exclusão de uma área não geram aviso de saída.
            </p>
            {editando !== null ? (
              <div className="mb-3">
                <FormArea
                  pessoaId={pessoa.id}
                  area={editando === "nova" ? null : editando}
                  raios={dados.raios}
                  raioPadrao={dados.raio_padrao ?? 100}
                  raioMinimo={dados.raio_minimo ?? 50}
                  raioMaximo={dados.raio_maximo ?? 20000}
                  raioAviso={dados.raio_aviso_precisao ?? 150}
                  posicaoRelogio={ultima ?? null}
                  posicaoValidaMs={validaMs}
                  aoSalvar={() => { setEditando(null); carregar(); }}
                  aoCancelar={() => setEditando(null)}
                />
              </div>
            ) : null}
            {dados.areas.length === 0 && editando === null ? <p className="text-sm text-gray-500">Nenhuma área cadastrada.</p> : null}
            {dados.areas.length ? (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[720px] text-sm">
                  <thead>
                    <tr className="text-left text-xs text-gray-500">
                      <th className="py-2 pr-3">Nome</th><th className="pr-3">Endereço</th><th className="pr-3">Raio</th><th className="pr-3">Dias e horários</th>
                      <th className="pr-3">Avisos</th><th className="pr-3">Situação</th><th />
                    </tr>
                  </thead>
                  <tbody>
                    {dados.areas.map((a) => (
                      <tr key={a.id} className="border-t border-[#F1F5F9] align-top">
                        <td className="py-2 pr-3 font-semibold">{a.nome}</td>
                        <td className="max-w-[260px] truncate pr-3 text-gray-600">{a.endereco || `${a.latitude.toFixed(5)}, ${a.longitude.toFixed(5)}`}</td>
                        <td className="pr-3">{distancia(a.raio_m)}</td>
                        <td className="pr-3">{horarioArea(a)}</td>
                        <td className="pr-3">{avisosArea(a)}</td>
                        <td className="pr-3">
                          <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${!a.ativo ? "bg-amber-50 text-amber-800" : a.vigente === false ? "bg-gray-100 text-gray-600" : "bg-emerald-50 text-emerald-800"}`}>
                            {!a.ativo ? "Pausada" : a.vigente === false ? "Fora do horário" : "Ativa"}
                          </span>
                        </td>
                        <td className="whitespace-nowrap text-right">
                          <button type="button" onClick={() => alternarArea(a)} className="min-h-[36px] rounded-lg px-2 text-xs ring-1 ring-[#E2E8EC]">{a.ativo ? "Pausar" : "Retomar"}</button>{" "}
                          <button type="button" onClick={() => setEditando(a)} className="inline-flex min-h-[36px] items-center gap-1 rounded-lg px-2 text-xs ring-1 ring-[#E2E8EC]"><Pencil size={13} /> Editar</button>{" "}
                          <button type="button" onClick={() => excluirArea(a)} className="inline-flex min-h-[36px] items-center gap-1 rounded-lg px-2 text-xs text-red-700 hover:bg-red-50"><Trash2 size={13} /> Excluir</button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </Cartao>
        </div>
      ) : null}
    </>
  );
}
