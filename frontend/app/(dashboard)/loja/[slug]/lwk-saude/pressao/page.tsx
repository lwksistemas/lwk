"use client";

import { useCallback, useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { EscolherPessoa, usePessoas } from "@/components/lwk-saude/EscolherPessoa";
import { GraficoPressao } from "@/components/lwk-saude/Graficos";
import { FiltroPeriodo } from "@/components/lwk-saude/pessoa/FiltroPeriodo";
import { quando } from "@/components/lwk-saude/pessoa/situacao";
import { RegistrarPressao } from "@/components/lwk-saude/RegistrarPressao";
import { BotaoPrimario, Cartao, COR_SAUDE, Titulo } from "@/components/lwk-saude/SaudeShell";
import { mensagemErro, NOME_FONTE, SaudeAPI, type MedicaoDetalhe, type Periodo, type ResumoPessoa } from "@/lib/lwk-saude-api";

function limites(r: ResumoPessoa) {
  const p = r.pessoa;
  const partes = [
    p.pa_sistolica_min || p.pa_sistolica_max ? `sistólica ${p.pa_sistolica_min ?? "—"}–${p.pa_sistolica_max ?? "—"}` : "",
    p.pa_diastolica_min || p.pa_diastolica_max ? `diastólica ${p.pa_diastolica_min ?? "—"}–${p.pa_diastolica_max ?? "—"}` : "",
  ].filter(Boolean);
  return partes.length ? `Limites: ${partes.join(" · ")} mmHg` : "Sem limites de pressão configurados (sem alerta). Defina em Pessoas monitoradas › Editar.";
}

export default function PressaoSaudePage() {
  const { pessoas, escolhida, escolher } = usePessoas();
  const [periodo, setPeriodo] = useState<Periodo>({ dias: 30 });
  const [resumo, setResumo] = useState<ResumoPessoa | null>(null);
  const [medicoes, setMedicoes] = useState<MedicaoDetalhe[] | null>(null);
  const [total, setTotal] = useState(0);
  const [erro, setErro] = useState("");
  const [registrando, setRegistrando] = useState(false);

  const carregar = useCallback(() => {
    if (!escolhida) return;
    Promise.all([SaudeAPI.resumo(escolhida, periodo), SaudeAPI.medicoes(escolhida, "pressao", periodo)])
      .then(([r, m]) => {
        setResumo(r);
        setMedicoes(m.results);
        setTotal(m.count);
        setErro("");
      })
      .catch((e) => setErro(mensagemErro(e)));
  }, [escolhida, periodo]);

  useEffect(() => {
    setResumo(null);
    setMedicoes(null);
    carregar();
  }, [carregar]);

  async function excluir(m: MedicaoDetalhe) {
    if (!window.confirm(`Excluir a pressão ${m.valor} de ${quando(m.em)}?`)) return;
    try {
      await SaudeAPI.excluirMedicao(m.id);
      carregar();
    } catch (e) {
      setErro(mensagemErro(e));
    }
  }

  const pessoaNome = pessoas?.find((p) => p.id === escolhida)?.nome ?? "";

  return (
    <>
      <Titulo
        titulo="Pressão arterial"
        subtitulo="Medições do aparelho de pressão (registro manual) e do Health Connect."
        acao={
          <div className="flex flex-wrap items-center gap-2">
            {pessoas ? <EscolherPessoa pessoas={pessoas} escolhida={escolhida} aoEscolher={escolher} /> : null}
            <BotaoPrimario onClick={() => setRegistrando(true)} disabled={!escolhida}>
              <Plus size={16} /> Registrar pressão arterial
            </BotaoPrimario>
          </div>
        }
      />
      <div className="mb-4"><FiltroPeriodo valor={periodo} aoMudar={setPeriodo} /></div>
      {erro ? <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
      {pessoas?.length === 0 ? <Cartao><p className="text-sm text-gray-500">Cadastre uma pessoa monitorada primeiro.</p></Cartao> : null}
      {resumo ? (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <Cartao>
              <p className="text-sm text-gray-500">Última medição</p>
              <p className={`mt-1 text-2xl font-bold ${resumo.ultimos.pressao?.fora_do_limite ? "text-red-700" : ""}`}>{resumo.ultimos.pressao?.valor ?? "Sem dados"}</p>
              <p className="text-xs text-gray-500">{quando(resumo.ultimos.pressao?.em)}</p>
            </Cartao>
            <Cartao><p className="text-sm text-gray-500">Medições no período</p><p className="mt-1 text-2xl font-bold">{total}</p></Cartao>
            <Cartao><p className="text-sm text-gray-500">Alertas</p><p className="mt-1 text-sm">{limites(resumo)}</p></Cartao>
          </div>
          {resumo.series.pressao?.length ? (
            <GraficoPressao serie={resumo.series.pressao} desde={resumo.desde} ate={resumo.ate} dias={resumo.dias} />
          ) : (
            <Cartao>
              <p className="text-sm text-gray-600">
                Nenhuma pressão no período. Meça com o aparelho de braço e toque em <b>Registrar pressão arterial</b>.
              </p>
            </Cartao>
          )}
          <div className="overflow-x-auto rounded-2xl border border-[#E2E8EC] bg-white">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-white" style={{ background: COR_SAUDE }}>
                <tr>
                  <th className="px-4 py-2">Data e hora</th>
                  <th className="px-4 py-2">Pressão</th>
                  <th className="px-4 py-2">FC</th>
                  <th className="px-4 py-2">Origem</th>
                  <th className="px-4 py-2">Observações</th>
                  <th className="px-2 py-2" />
                </tr>
              </thead>
              <tbody>
                {medicoes === null ? <tr><td colSpan={6} className="px-4 py-3 text-gray-500">Carregando…</td></tr> : null}
                {medicoes?.length === 0 ? <tr><td colSpan={6} className="px-4 py-3 text-gray-500">Sem medições no período.</td></tr> : null}
                {medicoes?.map((m) => (
                  <tr key={m.id} className={`border-t border-[#E2E8EC] ${m.fora_do_limite ? "bg-red-50" : ""}`}>
                    <td className="whitespace-nowrap px-4 py-2">{quando(m.em)}</td>
                    <td className={`whitespace-nowrap px-4 py-2 font-semibold ${m.fora_do_limite ? "text-red-700" : ""}`}>{m.valor}</td>
                    <td className="px-4 py-2">{m.detalhe.replace(/^FC /, "") || "—"}</td>
                    <td className="px-4 py-2 text-xs"><span className="rounded-full bg-gray-100 px-2 py-0.5">{NOME_FONTE[m.fonte] ?? m.origem}</span></td>
                    <td className="px-4 py-2 text-xs text-gray-600">{m.observacao || "—"}</td>
                    <td className="px-2 py-2">
                      {m.pode_excluir ? (
                        <button type="button" onClick={() => excluir(m)} aria-label="Excluir" className="rounded p-1 text-red-700 hover:bg-red-50"><Trash2 size={14} /></button>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-gray-500">
            A integração automática com aparelhos de pressão Bluetooth entra numa próxima etapa; a origem de cada medição já fica registrada.
          </p>
        </div>
      ) : escolhida ? <p className="text-sm text-gray-500">Carregando…</p> : null}
      {registrando && escolhida ? (
        <RegistrarPressao
          pessoaId={escolhida}
          pessoa={pessoaNome}
          aoFechar={() => setRegistrando(false)}
          aoSalvar={() => {
            setRegistrando(false);
            carregar();
          }}
        />
      ) : null}
    </>
  );
}
