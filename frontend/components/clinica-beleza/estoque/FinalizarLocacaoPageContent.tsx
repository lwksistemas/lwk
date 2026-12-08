"use client";

import { useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { FileCheck } from "lucide-react";
import { ClinicaBelezaPageContent, ClinicaBelezaPanel } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { clinicaBelezaFetch } from "@/lib/clinica-beleza-api";
import { ESTOQUE_INPUT_CLASS } from "@/components/clinica-beleza/estoque/estoque-types";
import { FotoEquipamento } from "./EquipamentoFichaForm";
import { moedaTexto, rotuloUnidade, unidadeContratada, usaDisparo } from "./equipamento-locacao";

interface Locacao {
  id: number;
  modalidade: string;
  periodo: string;
  valor_fixo: string;
  minimo_disparos: number;
  valor_disparo: string;
  valor_disparo_abaixo: string;
  fornecedor_nome: string;
  data_inicio: string | null;
  data_fim: string | null;
  previsao_devolucao: string | null;
  situacao: string;
  situacao_rotulo?: string;
  quantidade: number;
  quantidade_sugerida: number;
  valor_hora: string;
  valor_utilizacao: string;
  fornecedor_email: string;
  fornecedor_telefone: string;
  horario_encerramento?: string;
}

interface Equipamento {
  id: number;
  nome: string;
  numero_serie: string;
  foto: string;
  marca: string;
  modelo: string;
}

interface Calculo {
  valor_total: string;
  valor_periodo: string;
  valor_disparos: string;
  valor_unitario: string;
  isenta: boolean;
  quantidade: number;
  disparos: number | null;
}

interface Fechamento {
  id: number;
  numero_comprovante: string;
  valor_total: string;
  total_disparos: number | null;
  quantidade: number;
  foto_visor?: string;
  observacoes?: string;
  diaria_isenta?: boolean;
  leitura_inicial?: number | null;
  leitura_final?: number | null;
  responsavel_nome?: string;
  confirmado_em?: string | null;
  motivo_antecipacao?: string;
}

const MODALIDADE: Record<string, string> = {
  valor_fixo: "Valor fixo",
  por_disparo: "Por disparo",
  disparo_isencao: "Por disparo com isenção do aluguel",
  fixo_disparo: "Valor fixo + valor por disparo",
  por_hora: "Por hora",
  por_utilizacao: "Por atendimento ou utilização",
};

const SECTION = "text-lg font-bold text-[var(--cb-primary,#8B3D52)] mb-3";
const BOTAO = "px-4 py-2 text-sm rounded-lg border disabled:opacity-40";

export function FinalizarLocacaoPageContent() {
  const params = useParams();
  const router = useRouter();
  const slug = params.slug as string;
  const equipamentoId = Number(params.id);
  const [equipamento, setEquipamento] = useState<Equipamento | null>(null);
  const [locacao, setLocacao] = useState<Locacao | null>(null);
  const [quantidade, setQuantidade] = useState(1);
  const [modoDisparo, setModoDisparo] = useState<"total" | "leitura">("total");
  const [leituraInicial, setLeituraInicial] = useState("");
  const [leituraFinal, setLeituraFinal] = useState("");
  const [disparos, setDisparos] = useState("");
  const [dias, setDias] = useState<string[]>([]);
  const [foto, setFoto] = useState<File | null>(null);
  const [fotoUrl, setFotoUrl] = useState("");
  const [ampliar, setAmpliar] = useState(false);
  const [observacoes, setObservacoes] = useState("");
  const [motivoAntecipacao, setMotivoAntecipacao] = useState("");
  const [calculo, setCalculo] = useState<Calculo | null>(null);
  const [fechamento, setFechamento] = useState<Fechamento | null>(null);
  const [confirma, setConfirma] = useState(false);
  const [erro, setErro] = useState("");
  const [salvando, setSalvando] = useState(false);
  const [envio, setEnvio] = useState<"" | "email" | "whatsapp">("");
  const [destinatario, setDestinatario] = useState("");

  useEffect(() => {
    void clinicaBelezaFetch(`/estoque/equipamentos/${equipamentoId}/finalizar/`)
      .then((res) => res.json().then((data) => ({ ok: res.ok, data })))
      .then(({ ok, data }) => {
        if (!ok) {
          setErro(data.error || "Não há locação em andamento.");
          return;
        }
        setEquipamento(data.equipamento);
        setLocacao(data.locacao);
        const sugerida = data.locacao.quantidade || data.locacao.quantidade_sugerida || 1;
        setQuantidade(sugerida);
        setDias(Array.from({ length: sugerida }, () => ""));
        if (data.fechamento) aplicarFechamento(data.fechamento);
      });
  }, [equipamentoId]);

  const separarDias = Boolean(locacao && locacao.modalidade === "disparo_isencao" && locacao.periodo === "diario" && quantidade > 1);
  const disparo = Boolean(locacao && usaDisparo(locacao.modalidade));
  const leituraInvalida = modoDisparo === "leitura" && leituraInicial !== "" && leituraFinal !== "" && Number(leituraFinal) < Number(leituraInicial);
  const disparosPelaLeitura = modoDisparo === "leitura" && leituraInicial !== "" && leituraFinal !== "" && !leituraInvalida
    ? String(Number(leituraFinal) - Number(leituraInicial))
    : "";
  const disparosInformados = !disparo
    || (separarDias ? dias.every((valor) => valor !== "") : modoDisparo === "total" ? disparos !== "" : disparosPelaLeitura !== "");
  const futura = locacao?.situacao_rotulo === "Locação futura";

  const corpo = useMemo(() => {
    const base: Record<string, unknown> = { quantidade, observacoes, preview: true };
    if (!disparosInformados) return null;
    if (separarDias) base.dias = dias.map((valor) => ({ disparos: Number(valor) }));
    else if (disparo) {
      const total = modoDisparo === "leitura" ? disparosPelaLeitura : disparos;
      base.total_disparos = Number(total);
      if (modoDisparo === "leitura") {
        base.leitura_inicial = Number(leituraInicial);
        base.leitura_final = Number(leituraFinal);
      }
    }
    return base;
  }, [dias, disparo, disparos, disparosInformados, disparosPelaLeitura, leituraFinal, leituraInicial, modoDisparo, observacoes, quantidade, separarDias]);

  useEffect(() => {
    if (!locacao || fechamento || !corpo) {
      if (!fechamento) setCalculo(null);
      return;
    }
    const timer = setTimeout(() => {
      void clinicaBelezaFetch(`/estoque/equipamentos/${equipamentoId}/finalizar/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(corpo),
      }).then(async (res) => {
        const data = await res.json();
        if (res.ok) setCalculo(data);
        else setCalculo(null);
      });
    }, 250);
    return () => clearTimeout(timer);
  }, [corpo, equipamentoId, fechamento, locacao]);

  const aplicarFechamento = (data: Fechamento) => {
    setFechamento(data);
    setLocacao((atual) => atual ? { ...atual, situacao: "finalizada", situacao_rotulo: "Locação finalizada" } : atual);
    setCalculo((atual) => atual || {
      valor_total: data.valor_total,
      valor_periodo: "0",
      valor_disparos: "0",
      valor_unitario: "0",
      isenta: Boolean(data.diaria_isenta),
      quantidade: data.quantidade,
      disparos: data.total_disparos,
    });
    if (data.observacoes) setObservacoes(data.observacoes);
    if (data.foto_visor) setFotoUrl(data.foto_visor);
    if (data.leitura_inicial != null && data.leitura_final != null) {
      setModoDisparo("leitura");
      setLeituraInicial(String(data.leitura_inicial));
      setLeituraFinal(String(data.leitura_final));
    } else if (data.total_disparos != null) {
      setDisparos(String(data.total_disparos));
    }
  };

  const confirmar = async () => {
    if (!locacao || !disparosInformados) return;
    if (futura && motivoAntecipacao.trim().length < 3) {
      setErro("Informe a justificativa para finalizar antes do período contratado.");
      return;
    }
    setSalvando(true);
    setErro("");
    const dados = new FormData();
    dados.append("quantidade", String(quantidade));
    dados.append("observacoes", observacoes);
    if (futura) dados.append("motivo_antecipacao", motivoAntecipacao.trim());
    if (separarDias) dados.append("dias", JSON.stringify(dias.map((valor) => ({ disparos: Number(valor) }))));
    else if (usaDisparo(locacao.modalidade)) {
      const total = modoDisparo === "leitura" ? disparosPelaLeitura : disparos;
      dados.append("total_disparos", total);
      if (modoDisparo === "leitura") {
        dados.append("leitura_inicial", leituraInicial);
        dados.append("leitura_final", leituraFinal);
      }
    }
    if (foto) dados.append("foto_visor", foto);
    try {
      const res = await clinicaBelezaFetch(`/estoque/equipamentos/${equipamentoId}/finalizar/`, { method: "POST", body: dados });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setErro(data.error || "Não foi possível finalizar a locação.");
        return;
      }
      setFoto(null);
      setConfirma(false);
      aplicarFechamento(data);
      if (data.aviso_foto) setErro(data.aviso_foto);
    } catch {
      setErro("Não foi possível finalizar a locação.");
    } finally {
      setSalvando(false);
    }
  };

  const atualizarVisor = async (arquivo?: File, remover = false) => {
    if (!fechamento) {
      if (remover) {
        setFoto(null);
        setFotoUrl("");
        return;
      }
      if (!arquivo) return;
      setFoto(arquivo);
      setFotoUrl(URL.createObjectURL(arquivo));
      return;
    }
    const dados = new FormData();
    if (remover) dados.append("remover_foto_visor", "1");
    if (arquivo) dados.append("foto_visor", arquivo);
    const res = await clinicaBelezaFetch(`/estoque/equipamentos/${equipamentoId}/finalizar/`, { method: "POST", body: dados });
    const data = await res.json();
    if (!res.ok) {
      setErro(data.error || "Não foi possível atualizar a foto do visor.");
      return;
    }
    setFoto(null);
    setFotoUrl(data.foto_visor || "");
    setFechamento((atual) => atual ? { ...atual, foto_visor: data.foto_visor || "" } : atual);
  };

  const abrirPdf = async (baixar: boolean) => {
    if (!fechamento) return;
    const res = await clinicaBelezaFetch(`/estoque/equipamentos/fechamentos/${fechamento.id}/pdf/${baixar ? "?baixar=1" : ""}`);
    if (!res.ok) return;
    const url = URL.createObjectURL(await res.blob());
    if (baixar) {
      const link = document.createElement("a");
      link.href = url;
      link.download = `comprovante-${fechamento.numero_comprovante || fechamento.id}.pdf`;
      link.click();
    } else {
      const janela = window.open(url);
      janela?.addEventListener("load", () => janela.print());
    }
  };

  const prepararEnvio = async (canal: "email" | "whatsapp") => {
    if (!fechamento) return;
    const res = await clinicaBelezaFetch(`/estoque/equipamentos/fechamentos/${fechamento.id}/enviar/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ preparar: true }),
    });
    const data = await res.json();
    setEnvio(canal);
    setDestinatario(canal === "email" ? data.email || "" : data.telefone || "");
  };

  const enviar = async () => {
    if (!fechamento || !envio) return;
    setErro("");
    const res = await clinicaBelezaFetch(`/estoque/equipamentos/fechamentos/${fechamento.id}/enviar/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ canal: envio, destinatario }),
    });
    const data = await res.json();
    if (!res.ok) {
      setErro(data.error || "Não foi possível enviar.");
      return;
    }
    setEnvio("");
  };

  const voltar = () => router.push(`/loja/${slug}/clinica-beleza/estoque/equipamentos`);

  if (!equipamento || !locacao) {
    return <p className="p-6 text-sm text-gray-600">{erro || "Carregando a locação..."}</p>;
  }

  const unidade = rotuloUnidade(locacao.periodo);
  const quantidadeTexto = `${quantidade} ${unidadeContratada(locacao.periodo, quantidade)}`;
  const totalDisparos = separarDias
    ? dias.reduce((soma, valor) => soma + (valor === "" ? 0 : Number(valor)), 0)
    : Number(modoDisparo === "leitura" ? disparosPelaLeitura || "0" : disparos || "0");
  const total = fechamento?.valor_total || (disparosInformados ? calculo?.valor_total : "");
  const isenta = Boolean(fechamento?.diaria_isenta ?? calculo?.isenta);
  const bloqueado = Boolean(fechamento);
  const precisaJustificativa = futura && !bloqueado && motivoAntecipacao.trim().length < 3;

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title="Finalizar locação"
        subtitle="Confira o período contratado e conclua a locação do equipamento."
        icon={FileCheck}
        onBack={voltar}
      />
      <ClinicaBelezaPageContent className="!flex !h-full !max-h-full !min-h-0 flex-1 flex-col !p-0">
        <div className="flex-1 min-h-0 overflow-y-auto p-4 md:p-6 space-y-4">
          {erro ? <p className="text-sm text-red-600">{erro}</p> : null}
          <ClinicaBelezaPanel className="p-4 sm:p-5 !bg-white dark:!bg-neutral-900">
            <div className="flex items-center gap-4">
              <div className="h-16 w-16 shrink-0 rounded-xl border border-gray-200 dark:border-neutral-700 overflow-hidden bg-gray-50 dark:bg-neutral-800">
                <FotoEquipamento src={equipamento.foto} tamanho="ficha" />
              </div>
              <div className="min-w-0 flex flex-wrap items-baseline gap-x-5 gap-y-1 text-sm">
                <p className="w-full font-semibold text-gray-900 dark:text-gray-100">{equipamento.nome}</p>
                <span>Série: {equipamento.numero_serie || "—"}</span>
                <span>Locadora: {locacao.fornecedor_nome || "—"}</span>
                <span>Período: {formatar(locacao.data_inicio)}{locacao.data_fim && locacao.data_fim !== locacao.data_inicio ? ` a ${formatar(locacao.data_fim)}` : ""}</span>
                <span>Quantidade: {quantidadeTexto}</span>
                {locacao.horario_encerramento ? <span>Encerramento às {locacao.horario_encerramento.slice(0, 5)}</span> : null}
                {locacao.previsao_devolucao ? <span>Retirada prevista em {formatar(locacao.previsao_devolucao)}</span> : null}
                <span className="font-medium text-[var(--cb-primary,#8B3D52)]">{fechamento ? "Locação finalizada" : (locacao.situacao_rotulo || "Locação em andamento")}</span>
              </div>
            </div>
          </ClinicaBelezaPanel>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-start">
            <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
              <p className={SECTION}>{disparo ? "Disparos realizados" : "Período da locação"}</p>
              <Campo rotulo="Modalidade da locação" valor={MODALIDADE[locacao.modalidade] || locacao.modalidade} />
              <Campo rotulo="Período de cobrança" valor={unidade} />
              <Campo rotulo={`Valor da ${unidade}`} valor={moedaTexto(locacao.modalidade === "por_hora" ? locacao.valor_hora : locacao.modalidade === "por_utilizacao" ? locacao.valor_utilizacao : locacao.valor_fixo)} />
              <Campo rotulo="Quantidade contratada" valor={quantidadeTexto} />
              {disparo && !separarDias && !bloqueado ? (
                <div className="flex flex-wrap gap-4 text-sm">
                  <label className="inline-flex items-center gap-2"><input type="radio" checked={modoDisparo === "total"} onChange={() => setModoDisparo("total")} />Informar total de disparos</label>
                  <label className="inline-flex items-center gap-2"><input type="radio" checked={modoDisparo === "leitura"} onChange={() => setModoDisparo("leitura")} />Calcular pela leitura do contador</label>
                </div>
              ) : null}
              {disparo && separarDias ? (
                <div className="space-y-2">
                  {dias.map((valor, indice) => (
                    <label key={indice} className="block text-sm">Diária {indice + 1}
                      <input className={ESTOQUE_INPUT_CLASS} inputMode="numeric" value={valor} disabled={bloqueado} onChange={(e) => setDias(dias.map((item, posicao) => posicao === indice ? e.target.value.replace(/\D/g, "") : item))} />
                    </label>
                  ))}
                </div>
              ) : null}
              {disparo && !separarDias && modoDisparo === "total" ? (
                <label className="block text-sm font-medium">Total de disparos realizados
                  <input className={ESTOQUE_INPUT_CLASS} inputMode="numeric" value={disparos} disabled={bloqueado} placeholder="Informe a quantidade, inclusive zero" onChange={(e) => setDisparos(e.target.value.replace(/\D/g, ""))} />
                </label>
              ) : null}
              {disparo && !separarDias && modoDisparo === "leitura" ? (
                <div className="space-y-2">
                  <div className="grid grid-cols-2 gap-3">
                    <label className="block text-sm">Leitura inicial
                      <input className={ESTOQUE_INPUT_CLASS} inputMode="numeric" value={leituraInicial} disabled={bloqueado} onChange={(e) => setLeituraInicial(e.target.value.replace(/\D/g, ""))} />
                    </label>
                    <label className="block text-sm">Leitura final
                      <input className={ESTOQUE_INPUT_CLASS} inputMode="numeric" value={leituraFinal} disabled={bloqueado} onChange={(e) => setLeituraFinal(e.target.value.replace(/\D/g, ""))} />
                    </label>
                  </div>
                  <Campo rotulo="Total de disparos" valor={disparosPelaLeitura || "—"} />
                  {leituraInvalida ? <p className="text-sm text-red-600">A leitura final não pode ser menor que a inicial.</p> : null}
                </div>
              ) : null}
              {disparo ? (
                <div className="space-y-2">
                  <p className="text-sm">Foto do visor do equipamento (opcional)</p>
                  {fotoUrl ? (
                    <button type="button" className="block" onClick={() => setAmpliar(true)}>
                      <img src={fotoUrl} alt="Visor do equipamento" className="h-24 rounded object-contain bg-gray-50" />
                    </button>
                  ) : null}
                  <div className="flex flex-wrap gap-3 text-sm">
                    <label className="text-[var(--cb-primary,#8B3D52)] cursor-pointer">
                      {fotoUrl ? "Substituir" : "Anexar"}
                      <input type="file" accept="image/*" className="hidden" onChange={(e) => {
                        const arquivo = e.target.files?.[0];
                        e.target.value = "";
                        if (arquivo) void atualizarVisor(arquivo);
                      }} />
                    </label>
                    {fotoUrl ? <button type="button" className="text-[var(--cb-primary,#8B3D52)]" onClick={() => setAmpliar(true)}>Ampliar</button> : null}
                    {fotoUrl ? <button type="button" className="text-gray-500" onClick={() => void atualizarVisor(undefined, true)}>Remover</button> : null}
                  </div>
                </div>
              ) : null}
            </ClinicaBelezaPanel>
            <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-2 !bg-white dark:!bg-neutral-900">
              <p className={SECTION}>Cálculo da locação</p>
              <Linha rotulo={`Valor da ${unidade}`} valor={moedaTexto(locacao.valor_fixo)} />
              {locacao.modalidade === "disparo_isencao" ? <Linha rotulo="Mínimo para isenção" valor={`${locacao.minimo_disparos} disparos`} /> : null}
              {disparo && calculo && disparosInformados ? <Linha rotulo="Valor por disparo" valor={moedaTexto(calculo.valor_unitario)} /> : null}
              {locacao.modalidade === "disparo_isencao" && calculo && disparosInformados ? <Linha rotulo={`${unidade} a pagar`} valor={calculo.isenta ? "Isenta" : moedaTexto(calculo.valor_periodo)} /> : null}
              {disparo && calculo && disparosInformados ? <Linha rotulo="Custo dos disparos" valor={moedaTexto(calculo.valor_disparos)} /> : null}
              {!disparo ? <Linha rotulo="Quantidade contratada" valor={quantidadeTexto} /> : null}
              <div className={`mt-3 rounded-xl px-4 py-4 ${total ? "bg-[var(--cb-primary,#8B3D52)] text-white" : "bg-gray-100 dark:bg-neutral-800 text-gray-700 dark:text-gray-200"}`}>
                <p className="text-sm">Valor total a pagar à locadora</p>
                <p className="text-2xl font-bold mt-1">{total ? moedaTexto(total) : disparo ? "Aguardando informação dos disparos" : "—"}</p>
              </div>
            </ClinicaBelezaPanel>
          </div>
          <ClinicaBelezaPanel className="p-4 sm:p-5 !bg-white dark:!bg-neutral-900">
            <p className={SECTION}>Observações</p>
            <textarea className={ESTOQUE_INPUT_CLASS} rows={3} maxLength={500} value={observacoes} disabled={bloqueado} onChange={(e) => setObservacoes(e.target.value)} placeholder="Informações sobre a conferência da locação. A devolução e o pagamento continuam separados." />
          </ClinicaBelezaPanel>
          {futura && !bloqueado ? (
            <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-2 text-sm !bg-white dark:!bg-neutral-900">
              <p className={SECTION}>Finalização antes do período</p>
              <p>Esta locação ainda não começou. Ela só pode ser finalizada com autorização e justificativa, que ficam no histórico.</p>
              <label className="block">Justificativa
                <input className={ESTOQUE_INPUT_CLASS} value={motivoAntecipacao} onChange={(e) => setMotivoAntecipacao(e.target.value)} placeholder="Por que a locação será encerrada antes do período" />
              </label>
            </ClinicaBelezaPanel>
          ) : null}
          {confirma && calculo && disparosInformados ? (
            <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-2 text-sm !bg-white dark:!bg-neutral-900">
              <p className={SECTION}>Confirmar finalização</p>
              <p>Equipamento: {equipamento.nome}</p>
              <p>Locadora: {locacao.fornecedor_nome || "—"}</p>
              {disparo ? <p>Quantidade de disparos: {totalDisparos}</p> : null}
              {locacao.modalidade === "disparo_isencao" ? <p>Isenção da {unidade}: {isenta ? "Isenta" : "Não isenta"}</p> : null}
              <p className="font-semibold">Valor total a pagar: {moedaTexto(calculo.valor_total)}</p>
              {futura ? (
                <label className="block">Justificativa da finalização antecipada
                  <input className={ESTOQUE_INPUT_CLASS} value={motivoAntecipacao} onChange={(e) => setMotivoAntecipacao(e.target.value)} placeholder="Por que a locação será encerrada antes do período" />
                </label>
              ) : null}
              <p className="text-gray-500">A confirmação registra o responsável, a data e o horário. Não registra devolução nem pagamento.</p>
            </ClinicaBelezaPanel>
          ) : null}
          {envio ? (
            <div className="rounded-xl border px-4 py-3 text-sm flex flex-wrap items-center gap-2">
              <input className={ESTOQUE_INPUT_CLASS} value={destinatario} onChange={(e) => setDestinatario(e.target.value)} placeholder={envio === "email" ? "E-mail da locadora" : "WhatsApp da locadora"} />
              <button type="button" className="px-3 py-1.5 rounded-lg text-white" style={{ background: "var(--cb-primary, #8B3D52)" }} onClick={() => void enviar()}>Enviar</button>
              <button type="button" className="px-3 py-1.5 rounded-lg border" onClick={() => setEnvio("")}>Cancelar</button>
            </div>
          ) : null}
          {fechamento?.responsavel_nome ? (
            <p className="text-sm text-gray-500">Finalizada por {fechamento.responsavel_nome}{fechamento.confirmado_em ? ` em ${formatarDataHora(fechamento.confirmado_em)}` : ""}.</p>
          ) : null}
        </div>
        <div className="sticky bottom-0 z-10 shrink-0 border-t border-gray-200 dark:border-neutral-700 px-4 md:px-6 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] flex flex-wrap items-center justify-end gap-2 bg-white dark:bg-neutral-900">
          {erro ? <p className="mr-auto text-sm text-red-600">{erro}</p> : precisaJustificativa ? <p className="mr-auto text-sm text-amber-800 dark:text-amber-200">Informe a justificativa para finalizar uma locação que ainda não começou.</p> : null}
          <button type="button" className={BOTAO} onClick={voltar}>{bloqueado ? "Voltar" : "Cancelar"}</button>
          {!bloqueado && confirma ? (
            <>
              <button type="button" className={BOTAO} onClick={() => setConfirma(false)}>Voltar à conferência</button>
              <button type="button" className="px-4 py-2 text-sm font-medium text-white rounded-lg disabled:opacity-50" style={{ background: "var(--cb-primary, #8B3D52)" }} disabled={salvando || precisaJustificativa} onClick={() => void confirmar()}>Confirmar finalização</button>
            </>
          ) : null}
          {!bloqueado && !confirma ? (
            <button type="button" className="px-4 py-2 text-sm font-medium text-white rounded-lg disabled:opacity-50" style={{ background: "var(--cb-primary, #8B3D52)" }} disabled={salvando || !disparosInformados || leituraInvalida || !calculo || precisaJustificativa} onClick={() => setConfirma(true)}>Confirmar e finalizar locação</button>
          ) : null}
          <button type="button" className={BOTAO} disabled={!fechamento} onClick={() => void abrirPdf(false)}>Imprimir</button>
          <button type="button" className={BOTAO} disabled={!fechamento} onClick={() => void abrirPdf(true)}>Baixar PDF</button>
          <button type="button" className={BOTAO} disabled={!fechamento} onClick={() => void prepararEnvio("email")}>Enviar e-mail</button>
          <button type="button" className={BOTAO} disabled={!fechamento} onClick={() => void prepararEnvio("whatsapp")}>WhatsApp</button>
        </div>
      </ClinicaBelezaPageContent>
      {ampliar && fotoUrl ? (
        <button type="button" className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-6" onClick={() => setAmpliar(false)}>
          <img src={fotoUrl} alt="Visor ampliado" className="max-h-full max-w-full object-contain" />
        </button>
      ) : null}
    </>
  );
}

function Campo({ rotulo, valor }: { rotulo: string; valor: string }) {
  return <p className="text-sm flex justify-between gap-3"><span className="text-gray-500">{rotulo}</span><span>{valor}</span></p>;
}

function Linha({ rotulo, valor }: { rotulo: string; valor: string }) {
  return <p className="text-sm flex justify-between gap-3"><span>{rotulo}</span><span>{valor}</span></p>;
}

function formatar(valor: string | null): string {
  if (!valor) return "—";
  const [ano, mes, dia] = valor.slice(0, 10).split("-");
  return dia ? `${dia}/${mes}/${ano}` : valor;
}

function formatarDataHora(valor: string): string {
  const data = new Date(valor);
  if (Number.isNaN(data.getTime())) return valor;
  return new Intl.DateTimeFormat("pt-BR", {
    timeZone: "America/Sao_Paulo",
    dateStyle: "short",
    timeStyle: "short",
  }).format(data);
}
