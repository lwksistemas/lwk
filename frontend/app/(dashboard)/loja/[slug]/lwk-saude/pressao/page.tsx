"use client";

import { useCallback, useEffect, useState } from "react";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { AparelhosPressao } from "@/components/lwk-saude/AparelhosPressao";
import { EscolherPessoa, usePessoas } from "@/components/lwk-saude/EscolherPessoa";
import { GraficoPressao } from "@/components/lwk-saude/Graficos";
import { FiltroPeriodo } from "@/components/lwk-saude/pessoa/FiltroPeriodo";
import { quando } from "@/components/lwk-saude/pessoa/situacao";
import { RegistrarPressao } from "@/components/lwk-saude/RegistrarPressao";
import { BotaoPrimario, Cartao, Titulo } from "@/components/lwk-saude/SaudeShell";
import { TabelaResponsiva, type Coluna } from "@/components/lwk-saude/TabelaResponsiva";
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
  const [editando, setEditando] = useState<MedicaoDetalhe | null>(null);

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

  const colunas: Coluna<MedicaoDetalhe>[] = [
    {
      titulo: "Pressão",
      celular: "titulo",
      render: (m) => (
        <span className={`font-semibold ${m.fora_do_limite ? "text-red-700" : ""}`}>
          {m.valor}
          {m.editado ? <span className="ml-2 rounded bg-gray-100 px-1.5 py-0.5 text-[11px] font-normal text-gray-600">corrigido</span> : null}
        </span>
      ),
    },
    { titulo: "Data e hora", render: (m) => quando(m.em) },
    { titulo: "FC", render: (m) => m.detalhe.replace(/^FC /, "") || "—" },
    { titulo: "Origem", render: (m) => <span className="rounded-full bg-gray-100 px-2 py-0.5 text-xs">{NOME_FONTE[m.fonte] ?? m.origem}{m.fonte === "bluetooth" && m.origem ? ` · ${m.origem}` : ""}</span> },
    { titulo: "Observações", render: (m) => <span className="text-xs text-gray-600">{m.observacao || "—"}</span> },
    {
      titulo: "Ações",
      render: (m) =>
        m.pode_excluir ? (
          <span className="flex justify-end gap-1 md:justify-start">
            <button type="button" onClick={() => setEditando(m)} aria-label="Corrigir" className="grid h-10 w-10 place-items-center rounded-lg border border-[#E2E8EC]"><Pencil size={15} /></button>
            <button type="button" onClick={() => excluir(m)} aria-label="Excluir" className="grid h-10 w-10 place-items-center rounded-lg border border-[#E2E8EC] text-red-700"><Trash2 size={15} /></button>
          </span>
        ) : <span className="text-xs text-gray-400">—</span>,
    },
  ];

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
          <div className="grid grid-cols-1 gap-3 [&>*]:min-w-0 sm:grid-cols-2 lg:grid-cols-3">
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
          <TabelaResponsiva
            colunas={colunas}
            itens={medicoes}
            chave={(m) => m.id}
            vazio="Sem medições no período."
            destaque={(m) => m.fora_do_limite}
          />
        </div>
      ) : escolhida ? <p className="text-sm text-gray-500">Carregando…</p> : null}
      <div className="mt-4"><AparelhosPressao /></div>
      {editando && escolhida ? (
        <RegistrarPressao
          pessoaId={escolhida}
          pessoa={pessoaNome}
          editar={editando}
          aoFechar={() => setEditando(null)}
          aoSalvar={() => {
            setEditando(null);
            carregar();
          }}
        />
      ) : null}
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
