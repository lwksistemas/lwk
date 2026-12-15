"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import { FileDown } from "lucide-react";
import { EnvioAutomatico } from "@/components/lwk-saude/EnvioAutomatico";
import { HistoricoRelatorios } from "@/components/lwk-saude/HistoricoRelatorios";
import { EscolherPessoa, usePessoas } from "@/components/lwk-saude/EscolherPessoa";
import { FiltroPeriodo, rotuloPeriodo } from "@/components/lwk-saude/pessoa/FiltroPeriodo";
import { BotaoPrimario, Cartao, Titulo } from "@/components/lwk-saude/SaudeShell";
import { mensagemErro, SaudeAPI, type Periodo } from "@/lib/lwk-saude-api";

const TIPOS: { nome: string; texto: string; periodo: Periodo }[] = [
  { nome: "Diário", texto: "Últimas 24 horas", periodo: { dias: 1 } },
  { nome: "Semanal", texto: "Últimos 7 dias", periodo: { dias: 7 } },
  { nome: "Mensal", texto: "Últimos 30 dias", periodo: { dias: 30 } },
];

export default function RelatoriosSaudePage() {
  const { slug } = useParams<{ slug: string }>();
  const { pessoas, escolhida, escolher } = usePessoas();
  const [periodo, setPeriodo] = useState<Periodo>({ dias: 7 });
  const [baixando, setBaixando] = useState(false);
  const [erro, setErro] = useState("");

  async function baixar() {
    if (!escolhida) return;
    setBaixando(true);
    setErro("");
    try {
      await SaudeAPI.baixarPdf(escolhida, periodo);
    } catch (e) {
      setErro(mensagemErro(e, "Não foi possível gerar o PDF."));
    } finally {
      setBaixando(false);
    }
  }

  return (
    <>
      <Titulo
        titulo="Relatórios"
        subtitulo="Relatório em PDF da pessoa monitorada, com indicadores, gráficos e resumo diário."
        acao={pessoas ? <EscolherPessoa pessoas={pessoas} escolhida={escolhida} aoEscolher={escolher} /> : null}
      />
      {erro ? <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
      {pessoas?.length === 0 ? <Cartao className="mb-4"><p className="text-sm text-gray-500">Cadastre uma pessoa monitorada primeiro.</p></Cartao> : null}
      <div className="grid grid-cols-1 gap-4 [&>*]:min-w-0">
        <Cartao className="space-y-4">
          <div>
            <h2 className="font-semibold">Gerar relatório</h2>
            <p className="text-sm text-gray-500">Escolha o período: diário (24 h), semanal (7 dias), mensal (30 dias) ou personalizado (até 92 dias).</p>
          </div>
          <FiltroPeriodo valor={periodo} aoMudar={setPeriodo} />
          <div className="grid grid-cols-1 gap-2 [&>*]:min-w-0 sm:grid-cols-3">
            {TIPOS.map((t) => {
              const ativo = "dias" in periodo && periodo.dias === (t.periodo as { dias: number }).dias;
              return (
                <div key={t.nome} className={`rounded-xl p-3 text-sm ${ativo ? "bg-[#CCFBF1] text-[#0F766E]" : "bg-[#F3F6F8] text-gray-600"}`}>
                  <b className="block">{t.nome}</b>
                  {t.texto}
                </div>
              );
            })}
          </div>
          <BotaoPrimario onClick={baixar} disabled={!escolhida || baixando} className="w-full sm:w-auto">
            <FileDown size={16} /> {baixando ? "Gerando PDF…" : `Baixar PDF · ${rotuloPeriodo(periodo)}`}
          </BotaoPrimario>
        </Cartao>
        <EnvioAutomatico pessoaId={escolhida} contatosHref={`/loja/${slug}/lwk-saude/contatos`} />
        <HistoricoRelatorios pessoaId={escolhida} />
      </div>
    </>
  );
}
