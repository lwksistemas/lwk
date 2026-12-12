"use client";

import { useState } from "react";
import { CalendarClock, FileDown, Mail, MessageCircle } from "lucide-react";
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
      <div className="grid grid-cols-1 gap-4 [&>*]:min-w-0 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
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
        <Cartao className="space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 font-semibold"><CalendarClock size={18} /> Envio automático</h2>
            <span className="rounded-full bg-gray-100 px-2.5 py-1 text-xs font-semibold text-gray-600">Em breve</span>
          </div>
          <p className="text-sm text-gray-600">Receba o relatório sem precisar baixar. Você vai poder escolher:</p>
          <ul className="space-y-1.5 text-sm text-gray-700">
            <li>• Pessoas monitoradas e destinatários (contatos de alerta)</li>
            <li>• Periodicidade: diária, semanal ou mensal, com dia e horário</li>
            <li className="flex items-center gap-1">• Canais: <MessageCircle size={14} /> WhatsApp (link seguro) e <Mail size={14} /> e-mail (PDF anexo)</li>
            <li>• Indicadores incluídos no relatório</li>
          </ul>
        </Cartao>
      </div>
    </>
  );
}
