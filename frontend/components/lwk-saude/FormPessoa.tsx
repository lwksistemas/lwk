"use client";

import { useEffect, useState } from "react";
import { NiveisBateria } from "@/components/lwk-saude/NiveisBateria";
import { BotaoPrimario, Cartao } from "@/components/lwk-saude/SaudeShell";
import { AlertasAPI, NIVEIS_BATERIA_PADRAO, type DadosPessoa, type DestinoAlerta, type NivelBateria, type PessoaSaude } from "@/lib/lwk-saude-api";

type Props = {
  inicial?: PessoaSaude;
  salvando: boolean;
  erro: string;
  aoSalvar: (dados: DadosPessoa) => void;
  aoCancelar: () => void;
};

function Campo({ rotulo, dica, children }: { rotulo: string; dica?: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="text-sm font-medium text-gray-700">{rotulo}</span>
      <div className="mt-1">{children}</div>
      {dica ? <span className="mt-1 block text-xs text-gray-500">{dica}</span> : null}
    </label>
  );
}

const ENTRADA = "w-full rounded-xl border border-[#E2E8EC] px-3 py-2 text-sm outline-none focus:border-[#0F766E]";

export function FormPessoa({ inicial, salvando, erro, aoSalvar, aoCancelar }: Props) {
  const [nome, setNome] = useState(inicial?.nome ?? "");
  const [nascimento, setNascimento] = useState(inicial?.nascimento ?? "");
  const [observacoes, setObservacoes] = useState(inicial?.observacoes ?? "");
  const [fcMaxima, setFcMaxima] = useState(String(inicial?.fc_maxima ?? 120));
  const [fcMinima, setFcMinima] = useState(String(inicial?.fc_minima ?? 45));
  const [spo2Minima, setSpo2Minima] = useState(String(inicial?.spo2_minima ?? 92));
  const [niveis, setNiveis] = useState<NivelBateria[]>(inicial?.bateria_niveis?.length ? inicial.bateria_niveis : NIVEIS_BATERIA_PADRAO);
  const [contatos, setContatos] = useState<DestinoAlerta[]>([]);
  useEffect(() => {
    if (!inicial?.id) return;
    AlertasAPI.destinos(inicial.id).then(setContatos).catch(() => setContatos([]));
  }, [inicial?.id]);
  const [semMedicaoHoras, setSemMedicaoHoras] = useState(String(inicial?.sem_medicao_horas ?? 2));
  const [paSisMax, setPaSisMax] = useState(inicial?.pa_sistolica_max?.toString() ?? "");
  const [paSisMin, setPaSisMin] = useState(inicial?.pa_sistolica_min?.toString() ?? "");
  const [paDiaMax, setPaDiaMax] = useState(inicial?.pa_diastolica_max?.toString() ?? "");
  const [paDiaMin, setPaDiaMin] = useState(inicial?.pa_diastolica_min?.toString() ?? "");
  const [ativo, setAtivo] = useState(inicial?.ativo ?? true);

  function enviar(evento: React.FormEvent) {
    evento.preventDefault();
    aoSalvar({
      nome,
      nascimento: nascimento || null,
      observacoes,
      fc_maxima: Number(fcMaxima),
      fc_minima: Number(fcMinima),
      spo2_minima: Number(spo2Minima),
      bateria_niveis: niveis,
      sem_medicao_horas: Number(semMedicaoHoras),
      pa_sistolica_max: paSisMax ? Number(paSisMax) : null,
      pa_sistolica_min: paSisMin ? Number(paSisMin) : null,
      pa_diastolica_max: paDiaMax ? Number(paDiaMax) : null,
      pa_diastolica_min: paDiaMin ? Number(paDiaMin) : null,
      ...(inicial ? { ativo } : {}),
    });
  }

  return (
    <form onSubmit={enviar} className="grid grid-cols-1 gap-4 [&>*]:min-w-0 lg:grid-cols-2">
      <Cartao className="h-full space-y-4">
        <h2 className="font-semibold">Dados da pessoa</h2>
        <Campo rotulo="Nome">
          <input className={ENTRADA} value={nome} onChange={(e) => setNome(e.target.value)} maxLength={120} required />
        </Campo>
        <Campo rotulo="Data de nascimento" dica="Opcional.">
          <input type="date" className={ENTRADA} value={nascimento} onChange={(e) => setNascimento(e.target.value)} />
        </Campo>
        <Campo rotulo="Observações" dica="Ex.: medicamentos de uso contínuo, contato do médico.">
          <textarea className={`${ENTRADA} min-h-24`} value={observacoes} onChange={(e) => setObservacoes(e.target.value)} maxLength={2000} />
        </Campo>
      </Cartao>
      <Cartao className="h-full space-y-4">
        <div>
          <h2 className="font-semibold">Limites de alerta</h2>
          <p className="text-sm text-gray-500">
            Medições fora destes limites aparecem em vermelho no painel e no PDF. Os avisos por WhatsApp e e-mail entram na próxima etapa.
          </p>
        </div>
        <div className="grid grid-cols-1 gap-4 [&>*]:min-w-0 sm:grid-cols-3">
          <Campo rotulo="FC máxima (bpm)" dica="Entre 60 e 220.">
            <input type="number" min={60} max={220} className={ENTRADA} value={fcMaxima} onChange={(e) => setFcMaxima(e.target.value)} required />
          </Campo>
          <Campo rotulo="FC mínima (bpm)" dica="Entre 25 e 100.">
            <input type="number" min={25} max={100} className={ENTRADA} value={fcMinima} onChange={(e) => setFcMinima(e.target.value)} required />
          </Campo>
          <Campo rotulo="SpO2 mínima (%)" dica="Entre 70 e 99.">
            <input type="number" min={70} max={99} className={ENTRADA} value={spo2Minima} onChange={(e) => setSpo2Minima(e.target.value)} required />
          </Campo>
        </div>
        <div className="grid grid-cols-1 gap-4 [&>*]:min-w-0 sm:grid-cols-2">
          <Campo rotulo="Relógio sem medir (horas)" dica="Sem frequência cardíaca por este tempo avisa (descarregado ou fora do pulso). 0 desliga.">
            <input type="number" min={0} max={24} className={ENTRADA} value={semMedicaoHoras} onChange={(e) => setSemMedicaoHoras(e.target.value)} required />
          </Campo>
        </div>
        <NiveisBateria valor={niveis} aoMudar={setNiveis} contatos={contatos} />
        <div>
          <p className="text-sm font-medium text-gray-700">Pressão arterial (mmHg)</p>
          <p className="text-xs text-gray-500">Opcional. Deixe vazio para não avisar. Defina os valores com o médico responsável.</p>
          <div className="mt-2 grid grid-cols-1 gap-3 [&>*]:min-w-0 sm:grid-cols-4">
            <Campo rotulo="Sistólica máx."><input type="number" min={80} max={250} className={ENTRADA} value={paSisMax} onChange={(e) => setPaSisMax(e.target.value)} /></Campo>
            <Campo rotulo="Sistólica mín."><input type="number" min={60} max={200} className={ENTRADA} value={paSisMin} onChange={(e) => setPaSisMin(e.target.value)} /></Campo>
            <Campo rotulo="Diastólica máx."><input type="number" min={40} max={150} className={ENTRADA} value={paDiaMax} onChange={(e) => setPaDiaMax(e.target.value)} /></Campo>
            <Campo rotulo="Diastólica mín."><input type="number" min={30} max={120} className={ENTRADA} value={paDiaMin} onChange={(e) => setPaDiaMin(e.target.value)} /></Campo>
          </div>
        </div>
        {inicial ? (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={ativo} onChange={(e) => setAtivo(e.target.checked)} />
            Pessoa ativa (desativada, o celular dela para de ser aceito)
          </label>
        ) : null}
      </Cartao>
      {erro ? <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700 lg:col-span-2">{erro}</p> : null}
      <div className="flex justify-end gap-2 lg:col-span-2">
        <button type="button" onClick={aoCancelar} className="rounded-xl px-4 py-2.5 text-sm text-gray-600 hover:bg-gray-100">
          Cancelar
        </button>
        <BotaoPrimario type="submit" disabled={salvando}>
          {salvando ? "Salvando…" : "Salvar"}
        </BotaoPrimario>
      </div>
    </form>
  );
}
