"use client";

import { useState } from "react";
import { FileDown } from "lucide-react";
import { EscolherPessoa, usePessoas } from "@/components/lwk-saude/EscolherPessoa";
import { FiltroPeriodo, rotuloPeriodo } from "@/components/lwk-saude/pessoa/FiltroPeriodo";
import { BotaoPrimario, Cartao, Titulo } from "@/components/lwk-saude/SaudeShell";
import { mensagemErro, SaudeAPI, type Periodo } from "@/lib/lwk-saude-api";

const ATALHOS: { nome: string; periodo: Periodo; texto: string }[] = [
  { nome: "Diário", periodo: { dias: 1 }, texto: "Últimas 24 horas" },
  { nome: "Semanal", periodo: { dias: 7 }, texto: "Últimos 7 dias" },
  { nome: "Mensal", periodo: { dias: 30 }, texto: "Últimos 30 dias" },
];

export default function RelatoriosSaudePage() {
  const { pessoas, escolhida, escolher } = usePessoas();
  const [periodo, setPeriodo] = useState<Periodo>({ dias: 7 });
  const [baixando, setBaixando] = useState("");
  const [erro, setErro] = useState("");

  async function baixar(p: Periodo, rotulo: string) {
    if (!escolhida) return;
    setBaixando(rotulo);
    setErro("");
    try {
      await SaudeAPI.baixarPdf(escolhida, p);
    } catch (e) {
      setErro(mensagemErro(e, "Não foi possível gerar o PDF."));
    } finally {
      setBaixando("");
    }
  }

  return (
    <>
      <Titulo
        titulo="Relatórios"
        subtitulo="PDF da pessoa monitorada no período escolhido. O envio automático por WhatsApp e e-mail entra na Etapa 5."
        acao={pessoas ? <EscolherPessoa pessoas={pessoas} escolhida={escolhida} aoEscolher={escolher} /> : null}
      />
      {erro ? <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
      {pessoas?.length === 0 ? <Cartao><p className="text-sm text-gray-500">Cadastre uma pessoa monitorada primeiro.</p></Cartao> : null}
      <div className="grid gap-3 sm:grid-cols-3">
        {ATALHOS.map((a) => (
          <Cartao key={a.nome}>
            <p className="font-semibold">Relatório {a.nome.toLowerCase()}</p>
            <p className="text-sm text-gray-500">{a.texto}</p>
            <BotaoPrimario className="mt-3" disabled={!escolhida || Boolean(baixando)} onClick={() => baixar(a.periodo, a.nome)}>
              <FileDown size={16} /> {baixando === a.nome ? "Gerando…" : "Baixar PDF"}
            </BotaoPrimario>
          </Cartao>
        ))}
      </div>
      <Cartao className="mt-4">
        <p className="font-semibold">Período personalizado</p>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <FiltroPeriodo valor={periodo} aoMudar={setPeriodo} />
          <BotaoPrimario disabled={!escolhida || Boolean(baixando)} onClick={() => baixar(periodo, "personalizado")}>
            <FileDown size={16} /> {baixando === "personalizado" ? "Gerando…" : `Baixar PDF (${rotuloPeriodo(periodo)})`}
          </BotaoPrimario>
        </div>
      </Cartao>
    </>
  );
}
