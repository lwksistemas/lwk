"use client";

import { useEffect, useState } from "react";
import { Radar, Save } from "lucide-react";
import { quando } from "@/components/lwk-saude/pessoa/situacao";
import { BotaoPrimario, Cartao } from "@/components/lwk-saude/SaudeShell";
import { mensagemErro, SaudeAPI, type DadosMonitoramento, type LocalizacaoPessoa } from "@/lib/lwk-saude-api";

export function tempo(s: number | null | undefined) {
  if (s == null) return "—";
  if (s < 60) return `${s} s`;
  const min = Math.floor(s / 60);
  if (min < 60) return `${min} min${s % 60 ? ` ${s % 60} s` : ""}`;
  return `${Math.floor(min / 60)} h ${min % 60} min`;
}

const CONFIG_ROTULO = {
  aplicada: { texto: "Aplicada no relógio", cor: "bg-emerald-50 text-emerald-800" },
  aguardando: { texto: "Salva · aguardando o relógio", cor: "bg-amber-50 text-amber-800" },
  sem_relogio: { texto: "Sem relógio conectado", cor: "bg-gray-100 text-gray-600" },
};

/** Frequência, aviso de localização indisponível e acompanhamento reforçado. Salva só com o botão. */
export function MonitoramentoLocalizacao({ pessoaId, dados, aoSalvar }: { pessoaId: number; dados: LocalizacaoPessoa; aoSalvar: (d: LocalizacaoPessoa) => void }) {
  const mon = dados.monitoramento;
  const [form, setForm] = useState<DadosMonitoramento>({});
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState("");
  const [ok, setOk] = useState(false);

  useEffect(() => {
    if (!mon) return;
    setForm({
      modo: mon.modo,
      aviso_sem_localizacao: mon.aviso_sem_localizacao,
      reforco_ligado: mon.reforco_ligado,
      reforco_intervalo_s: mon.reforco_intervalo_s,
      reforco_duracao_min: mon.reforco_duracao_min,
    });
    // Recarrega o formulário só quando a pessoa muda (não a cada atualização de 1 min).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pessoaId, mon?.config.versao]);

  if (!mon) return null;
  const mudou =
    form.modo !== mon.modo ||
    form.aviso_sem_localizacao !== mon.aviso_sem_localizacao ||
    form.reforco_ligado !== mon.reforco_ligado ||
    form.reforco_intervalo_s !== mon.reforco_intervalo_s ||
    form.reforco_duracao_min !== mon.reforco_duracao_min;
  const modoAtual = mon.modos.find((m) => m.chave === form.modo);
  const cfg = CONFIG_ROTULO[mon.config.estado];
  const est = mon.estatisticas_24h;

  async function salvar() {
    setSalvando(true);
    setErro("");
    setOk(false);
    try {
      aoSalvar(await SaudeAPI.salvarMonitoramento(pessoaId, form));
      setOk(true);
    } catch (e) {
      setErro(mensagemErro(e, "Não foi possível salvar as configurações."));
    } finally {
      setSalvando(false);
    }
  }

  const chip = (ativo: boolean) =>
    `min-h-[40px] rounded-full px-3 text-xs font-semibold ${ativo ? "bg-[#CCFBF1] text-[#0F766E] ring-1 ring-[#0F766E]" : "bg-gray-100 text-gray-600"}`;

  return (
    <Cartao className="lg:col-span-2">
      <h2 className="mb-3 flex items-center gap-2 font-semibold"><Radar size={18} className="text-[#0F766E]" /> Configurações de monitoramento</h2>
      <div className="grid grid-cols-1 gap-4 [&>*]:min-w-0 lg:grid-cols-2">
        <div className="space-y-2">
          <p className="text-sm font-medium text-gray-700">Frequência de localização</p>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            {mon.modos.map((m) => (
              <button
                key={m.chave}
                type="button"
                onClick={() => setForm({ ...form, modo: m.chave })}
                aria-pressed={form.modo === m.chave}
                className={`rounded-xl p-3 text-left text-sm ring-1 ${form.modo === m.chave ? "bg-[#F0FDFA] ring-2 ring-[#0F766E]" : "bg-white ring-[#CBD5E1]"}`}
              >
                <span className="block font-semibold">{m.nome}</span>
                <span className="text-xs text-gray-600">a cada {tempo(m.intervalo_s)}</span>
              </button>
            ))}
          </div>
          <dl className="grid grid-cols-1 gap-x-4 gap-y-1 text-xs text-gray-700 sm:grid-cols-2">
            <div>
              <dt className="inline text-gray-500">Configuração: </dt>
              <dd className={`inline rounded-full px-2 py-0.5 font-semibold ${cfg.cor}`}>{cfg.texto}</dd>
            </div>
            <div><dt className="inline text-gray-500">Configurada: </dt><dd className="inline">a cada {tempo(mon.config.intervalo_configurado_s)}</dd></div>
            <div><dt className="inline text-gray-500">Aplicada no relógio: </dt><dd className="inline">{mon.config.intervalo_aplicado_s ? `a cada ${tempo(mon.config.intervalo_aplicado_s)}` : "—"}</dd></div>
            <div><dt className="inline text-gray-500">Última sincronização: </dt><dd className="inline">{quando(mon.config.aplicada_em)}</dd></div>
            <div><dt className="inline text-gray-500">Intervalo real (24 h): </dt><dd className="inline">mediana {tempo(est.intervalo_mediano_s)} · maior {tempo(est.intervalo_maior_s)}</dd></div>
            <div><dt className="inline text-gray-500">Última posição: </dt><dd className="inline">{quando(est.ultima_em)} ({est.posicoes} em 24 h)</dd></div>
          </dl>
          <p className="text-xs text-gray-500">
            Em segundo plano o Android pode entregar a posição menos vezes que o configurado; o intervalo real aparece acima. A configuração só é aplicada
            pelo relógio com o app LWK Saúde atualizado.
          </p>
          <label className="flex items-start gap-2 pt-1 text-sm">
            <input type="checkbox" className="mt-1 h-5 w-5 shrink-0" checked={!!form.aviso_sem_localizacao} onChange={(e) => setForm({ ...form, aviso_sem_localizacao: e.target.checked })} />
            <span>
              Avisar os contatos quando a localização ficar indisponível
              <span className="block text-xs text-gray-500">
                Prazo deste modo: {modoAtual?.aviso_efetivo_min ?? (modoAtual ? modoAtual.aviso_min + Math.round(modoAtual.intervalo_s / 60) : "—")} min sem uma posição nova chegar ao servidor, com o relógio comunicando. Relógio sem comunicação tem aviso próprio.
                A falta de posição nunca é tratada como “dentro da área”.
              </span>
            </span>
          </label>
        </div>
        <div className="space-y-2">
          <label className="flex items-center gap-2 text-sm font-medium text-gray-700">
            <input type="checkbox" className="h-5 w-5" checked={!!form.reforco_ligado} onChange={(e) => setForm({ ...form, reforco_ligado: e.target.checked })} />
            Acompanhamento reforçado após a saída
          </label>
          <p className="text-xs text-gray-500">
            Depois de uma saída confirmada (das áreas marcadas com “acompanhamento reforçado”), o relógio passa a enviar a posição com mais frequência por um tempo.
            Os contatos recebem só o alerta inicial; as posições seguintes aparecem no painel. Consome mais bateria.
          </p>
          <div className={`flex flex-wrap items-center gap-2 ${form.reforco_ligado ? "" : "pointer-events-none opacity-40"}`}>
            <span className="text-xs text-gray-600">Intervalo</span>
            {mon.reforco_intervalos.map((s) => (
              <button key={s} type="button" className={chip(form.reforco_intervalo_s === s)} onClick={() => setForm({ ...form, reforco_intervalo_s: s })}>{tempo(s)}</button>
            ))}
            <span className="ml-2 text-xs text-gray-600">Duração</span>
            {mon.reforco_duracoes.map((m) => (
              <button key={m} type="button" className={chip(form.reforco_duracao_min === m)} onClick={() => setForm({ ...form, reforco_duracao_min: m })}>{m} min</button>
            ))}
          </div>
          <p className="text-xs text-gray-500">A saída da área segura é um alerta prioritário de segurança: WhatsApp e e-mail na hora, logo depois dos alertas de saúde.</p>
        </div>
      </div>
      {erro ? <p className="mt-3 rounded-lg bg-red-50 p-2 text-sm text-red-700">{erro}</p> : null}
      <div className="mt-3 flex flex-wrap items-center justify-end gap-3">
        {ok && !mudou ? <span className="text-sm text-emerald-700">Salvo. O relógio aplica no próximo envio.</span> : null}
        <BotaoPrimario onClick={salvar} disabled={salvando || !mudou}><Save size={16} /> {salvando ? "Salvando…" : "Salvar"}</BotaoPrimario>
      </div>
    </Cartao>
  );
}
