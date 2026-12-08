"use client";

import { useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { clinicaBelezaFetch } from "@/lib/clinica-beleza-api";
import { ESTOQUE_INPUT_CLASS } from "@/components/clinica-beleza/estoque/estoque-types";
import { moedaTexto, rotuloUnidade, usaDisparo } from "./equipamento-locacao";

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
  quantidade: number;
  quantidade_sugerida: number;
  valor_hora: string;
  valor_utilizacao: string;
  fornecedor_email: string;
  fornecedor_telefone: string;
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
}

const MODALIDADE: Record<string, string> = {
  valor_fixo: "Valor fixo",
  por_disparo: "Por disparo",
  disparo_isencao: "Por disparo com isenção do aluguel",
  fixo_disparo: "Valor fixo + valor por disparo",
  por_hora: "Por hora",
  por_utilizacao: "Por atendimento ou utilização",
};

export function FinalizarLocacaoPageContent() {
  const params = useParams();
  const router = useRouter();
  const slug = params.slug as string;
  const equipamentoId = Number(params.id);
  const [equipamento, setEquipamento] = useState<Equipamento | null>(null);
  const [locacao, setLocacao] = useState<Locacao | null>(null);
  const [quantidade, setQuantidade] = useState(1);
  const [leituraInicial, setLeituraInicial] = useState("");
  const [leituraFinal, setLeituraFinal] = useState("");
  const [disparos, setDisparos] = useState("");
  const [dias, setDias] = useState<string[]>([]);
  const [foto, setFoto] = useState<File | null>(null);
  const [fotoUrl, setFotoUrl] = useState("");
  const [observacoes, setObservacoes] = useState("");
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
      });
  }, [equipamentoId]);

  const separarDias = Boolean(locacao && locacao.modalidade === "disparo_isencao" && locacao.periodo === "diario" && quantidade > 1);

  const corpo = useMemo(() => {
    const base: Record<string, unknown> = { quantidade, observacoes, preview: true };
    if (separarDias) base.dias = dias.map((valor) => ({ disparos: valor === "" ? 0 : Number(valor) }));
    else if (locacao && usaDisparo(locacao.modalidade)) {
      const pelasLeituras = leituraInicial !== "" && leituraFinal !== "";
      base.total_disparos = pelasLeituras ? Number(leituraFinal) - Number(leituraInicial) : disparos === "" ? 0 : Number(disparos);
      if (pelasLeituras) {
        base.leitura_inicial = Number(leituraInicial);
        base.leitura_final = Number(leituraFinal);
      }
    }
    return base;
  }, [dias, disparos, leituraFinal, leituraInicial, locacao, observacoes, quantidade, separarDias]);

  useEffect(() => {
    if (!locacao || fechamento) return;
    const timer = setTimeout(() => {
      void clinicaBelezaFetch(`/estoque/equipamentos/${equipamentoId}/finalizar/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(corpo),
      }).then(async (res) => {
        const data = await res.json();
        if (res.ok) setCalculo(data);
      });
    }, 250);
    return () => clearTimeout(timer);
  }, [corpo, equipamentoId, fechamento, locacao]);

  const confirmar = async () => {
    if (!locacao) return;
    setSalvando(true);
    setErro("");
    const dados = new FormData();
    dados.append("quantidade", String(quantidade));
    dados.append("observacoes", observacoes);
    if (separarDias) dados.append("dias", JSON.stringify(dias.map((valor) => ({ disparos: Number(valor || 0) }))));
    else if (usaDisparo(locacao.modalidade)) {
      const pelasLeituras = leituraInicial !== "" && leituraFinal !== "";
      dados.append("total_disparos", String(pelasLeituras ? Number(leituraFinal) - Number(leituraInicial) : disparos || "0"));
      if (pelasLeituras) {
        dados.append("leitura_inicial", leituraInicial);
        dados.append("leitura_final", leituraFinal);
      }
    }
    if (foto) dados.append("foto_visor", foto);
    const res = await clinicaBelezaFetch(`/estoque/equipamentos/${equipamentoId}/finalizar/`, { method: "POST", body: dados });
    const data = await res.json();
    setSalvando(false);
    setConfirma(false);
    if (!res.ok) {
      setErro(data.error || "Não foi possível finalizar a locação.");
      return;
    }
    setFechamento(data);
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

  if (!equipamento || !locacao) {
    return <p className="p-6 text-sm text-gray-600">{erro || "Carregando a locação..."}</p>;
  }

  const unidade = rotuloUnidade(locacao.periodo);
  const disparo = usaDisparo(locacao.modalidade);
  const total = fechamento?.valor_total || calculo?.valor_total;

  return (
    <div className="p-4 md:p-6 space-y-4">
      <button type="button" className="text-sm text-gray-500" onClick={() => router.push(`/loja/${slug}/clinica-beleza/estoque/equipamentos`)}>Voltar</button>
      <div>
        <h1 className="text-xl font-semibold text-gray-900 dark:text-gray-100">Finalizar locação</h1>
        <p className="text-sm text-gray-500">Confira o período contratado e conclua a locação do equipamento.</p>
      </div>
      <section className="rounded-2xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 p-4 flex gap-4">
        {equipamento.foto ? <img src={equipamento.foto} alt="" className="h-20 w-20 object-contain" /> : null}
        <div>
          <p className="font-semibold">{equipamento.nome}</p>
          <p className="text-sm text-gray-500">Número de série: {equipamento.numero_serie || "—"}</p>
          <p className="text-sm text-gray-500">Locadora: {locacao.fornecedor_nome || "—"}</p>
          <p className="text-sm text-gray-500">Período contratado: {formatar(locacao.data_inicio)} a {formatar(locacao.data_fim)}</p>
          <p className="text-sm text-gray-500">Quantidade contratada: {quantidade} {unidade}</p>
          {locacao.previsao_devolucao ? <p className="text-sm text-gray-500">Previsão de retirada: {formatar(locacao.previsao_devolucao)}</p> : null}
          <p className="text-sm text-[var(--cb-primary,#8B3D52)]">Locação em andamento</p>
        </div>
      </section>
      {erro ? <p className="text-sm text-red-600">{erro}</p> : null}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section className="rounded-2xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 p-4 space-y-3">
          <h2 className="font-semibold text-[var(--cb-primary,#8B3D52)]">{disparo ? "Disparos realizados" : "Período da locação"}</h2>
          <Campo rotulo="Modalidade da locação" valor={MODALIDADE[locacao.modalidade] || locacao.modalidade} />
          <Campo rotulo="Período de cobrança" valor={unidade} />
          <Campo rotulo={`Valor da ${unidade}`} valor={moedaTexto(locacao.modalidade === "por_hora" ? locacao.valor_hora : locacao.modalidade === "por_utilizacao" ? locacao.valor_utilizacao : locacao.valor_fixo)} />
          <Campo rotulo={`Quantidade de ${unidade}s contratadas`} valor={String(quantidade)} />
          {disparo ? (
            separarDias ? (
              <div className="space-y-2">
                {dias.map((valor, indice) => (
                  <label key={indice} className="block text-sm">Diária {indice + 1}
                    <input className={ESTOQUE_INPUT_CLASS} inputMode="numeric" value={valor} onChange={(e) => setDias(dias.map((item, posicao) => posicao === indice ? e.target.value : item))} />
                  </label>
                ))}
              </div>
            ) : (
              <label className="block text-sm font-medium">Total de disparos realizados *
                <input required className={ESTOQUE_INPUT_CLASS} inputMode="numeric" value={disparos} onChange={(e) => setDisparos(e.target.value.replace(/\D/g, ""))} disabled={Boolean(fechamento)} />
              </label>
            )
          ) : null}
          {disparo && !separarDias && !fechamento ? (
            <div className="grid grid-cols-2 gap-3">
              <label className="block text-sm">Leitura inicial
                <input className={ESTOQUE_INPUT_CLASS} inputMode="numeric" value={leituraInicial} onChange={(e) => setLeituraInicial(e.target.value.replace(/\D/g, ""))} />
              </label>
              <label className="block text-sm">Leitura final
                <input className={ESTOQUE_INPUT_CLASS} inputMode="numeric" value={leituraFinal} onChange={(e) => setLeituraFinal(e.target.value.replace(/\D/g, ""))} />
              </label>
            </div>
          ) : null}
          {disparo ? (
            <div>
              <p className="text-sm">Foto do visor do equipamento (opcional)</p>
              {fotoUrl ? <img src={fotoUrl} alt="" className="mt-2 h-24 object-contain" /> : null}
              {!fechamento ? (
                <label className="mt-2 inline-flex text-sm text-[var(--cb-primary,#8B3D52)] cursor-pointer">
                  {foto ? "Substituir foto" : "Anexar foto do visor"}
                  <input type="file" accept="image/*,.pdf" className="hidden" onChange={(e) => {
                    const arquivo = e.target.files?.[0];
                    if (!arquivo) return;
                    setFoto(arquivo);
                    setFotoUrl(URL.createObjectURL(arquivo));
                  }} />
                </label>
              ) : null}
              {foto && !fechamento ? <button type="button" className="ml-3 text-xs text-gray-500" onClick={() => { setFoto(null); setFotoUrl(""); }}>Remover</button> : null}
            </div>
          ) : null}
        </section>
        <section className="rounded-2xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 p-4 space-y-2">
          <h2 className="font-semibold text-[var(--cb-primary,#8B3D52)]">Cálculo da locação</h2>
          <Linha rotulo={`Valor da ${unidade}`} valor={moedaTexto(locacao.valor_fixo)} />
          {locacao.modalidade === "disparo_isencao" ? <Linha rotulo="Mínimo para isenção" valor={`${locacao.minimo_disparos} disparos`} /> : null}
          {disparo && calculo ? <Linha rotulo="Valor por disparo" valor={moedaTexto(calculo.valor_unitario)} /> : null}
          {locacao.modalidade === "disparo_isencao" && calculo ? <Linha rotulo={`${unidade} a pagar`} valor={calculo.isenta ? "Isenta" : moedaTexto(calculo.valor_periodo)} /> : null}
          {disparo && calculo ? <Linha rotulo="Custo dos disparos" valor={moedaTexto(calculo.valor_disparos)} /> : null}
          {!disparo ? <Linha rotulo={`Quantidade de ${unidade}s`} valor={String(quantidade)} /> : null}
          <div className="mt-3 rounded-xl bg-[var(--cb-primary,#8B3D52)] text-white px-4 py-3 flex items-center justify-between">
            <span>Valor total a pagar à locadora</span>
            <strong>{total ? moedaTexto(total) : "—"}</strong>
          </div>
        </section>
      </div>
      <section className="rounded-2xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 p-4">
        <h2 className="font-semibold text-[var(--cb-primary,#8B3D52)] mb-2">Observações</h2>
        <textarea className={ESTOQUE_INPUT_CLASS} rows={3} maxLength={500} value={observacoes} disabled={Boolean(fechamento)} onChange={(e) => setObservacoes(e.target.value)} placeholder="Informações sobre a conferência, devolução do equipamento ou outras observações..." />
      </section>
      {confirma && calculo ? (
        <div className="rounded-xl border px-4 py-3 text-sm flex flex-wrap items-center gap-3">
          <span>Confirmar o fechamento no valor de {moedaTexto(calculo.valor_total)}?</span>
          <button type="button" className="px-3 py-1.5 rounded-lg text-white" style={{ background: "var(--cb-primary, #8B3D52)" }} onClick={() => void confirmar()} disabled={salvando}>Confirmar</button>
          <button type="button" className="px-3 py-1.5 rounded-lg border" onClick={() => setConfirma(false)}>Voltar</button>
        </div>
      ) : null}
      {envio ? (
        <div className="rounded-xl border px-4 py-3 text-sm flex flex-wrap items-center gap-2">
          <input className={ESTOQUE_INPUT_CLASS} value={destinatario} onChange={(e) => setDestinatario(e.target.value)} placeholder={envio === "email" ? "E-mail da locadora" : "WhatsApp da locadora"} />
          <button type="button" className="px-3 py-1.5 rounded-lg text-white" style={{ background: "var(--cb-primary, #8B3D52)" }} onClick={() => void enviar()}>Enviar</button>
          <button type="button" className="px-3 py-1.5 rounded-lg border" onClick={() => setEnvio("")}>Cancelar</button>
        </div>
      ) : null}
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className="px-4 py-2 rounded-lg border" onClick={() => router.push(`/loja/${slug}/clinica-beleza/estoque/equipamentos`)}>Cancelar</button>
        <button type="button" className="px-4 py-2 rounded-lg text-white disabled:opacity-50" style={{ background: "var(--cb-primary, #8B3D52)" }} disabled={Boolean(fechamento) || salvando || (disparo && !separarDias && disparos === "" && (leituraInicial === "" || leituraFinal === "")) || (separarDias && dias.some((valor) => valor === ""))} onClick={() => setConfirma(true)}>Confirmar e finalizar locação</button>
        <button type="button" className="px-4 py-2 rounded-lg border disabled:opacity-40" disabled={!fechamento} onClick={() => void abrirPdf(false)}>Imprimir</button>
        <button type="button" className="px-4 py-2 rounded-lg border disabled:opacity-40" disabled={!fechamento} onClick={() => void abrirPdf(true)}>Baixar PDF</button>
        <button type="button" className="px-4 py-2 rounded-lg border disabled:opacity-40" disabled={!fechamento} onClick={() => void prepararEnvio("email")}>Enviar e-mail</button>
        <button type="button" className="px-4 py-2 rounded-lg border disabled:opacity-40" disabled={!fechamento} onClick={() => void prepararEnvio("whatsapp")}>WhatsApp</button>
      </div>
    </div>
  );
}

function Campo({ rotulo, valor }: { rotulo: string; valor: string }) {
  return <p className="text-sm"><span className="text-gray-500">{rotulo}</span><span className="float-right">{valor}</span></p>;
}

function Linha({ rotulo, valor }: { rotulo: string; valor: string }) {
  return <p className="text-sm flex justify-between gap-3"><span>{rotulo}</span><span>{valor}</span></p>;
}

function formatar(valor: string | null): string {
  if (!valor) return "—";
  const [ano, mes, dia] = valor.slice(0, 10).split("-");
  return dia ? `${dia}/${mes}/${ano}` : valor;
}
