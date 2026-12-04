"use client";

import { useEffect, useState } from "react";
import { Download, ExternalLink, Loader2, X } from "lucide-react";
import {
  ClinicaBelezaAPI,
  type DocumentoClinicoItem,
  type PacienteFotoItem,
  type PrescricaoMemedItem,
} from "@/lib/clinica-beleza-api";
import { CLINICA_CONSULTA_STATUS_LABEL } from "@/lib/clinica-beleza-constants";
import { imprimirConsultaPdfLazy, imprimirDocumentoPdfLazy } from "@/lib/consulta-print-lazy";
import { abrirPdfPrescricaoMemed } from "@/lib/memed-prescricao-pdf";
import { useToast } from "@/components/ui/Toast";
import type { Consulta } from "@/components/clinica-beleza/consultas/consultas-types";
import { PacienteFotoZoomModal } from "@/components/clinica-beleza/consultas/PacienteFotoZoomModal";
import {
  classificarSecaoPrescricaoMemed,
  tituloPrescricaoMemed,
} from "@/components/clinica-beleza/consultas/historico/historico-utils";
import { DOCUMENTO_TIPO_LABEL } from "@/components/clinica-beleza/consultas/documentos/documentos-types";
import { numeroAtendimentoLabel } from "./prontuario-consultas-utils";
import { descricaoProcedimentosAtendimento } from "./prontuario-resumo-utils";
import { filtrarFotosDaConsulta } from "./prontuario-atendimento-indicadores";
import { formatProntuarioDate as formatDate } from "./prontuario-utils";

type EvolucaoItem = {
  id: number;
  descricao?: string;
  conteudo?: string;
  texto?: string;
  procedimento_realizado?: string;
  produtos_utilizados?: string;
  orientacoes?: string;
  procedimentos?: string[];
  professional_name?: string | null;
  professional_conselho?: string | null;
  created_at?: string | null;
};

type ProdutoItem = {
  id: number;
  produto_nome?: string;
  produto?: { nome?: string };
  quantidade?: number | string;
  lote?: string | null;
};

interface ProntuarioAtendimentoDetalheProps {
  consulta: Consulta;
  pacienteNome: string;
  onClose: () => void;
  onAbrirConsulta: (consultaId: number) => void;
}

export function ProntuarioAtendimentoDetalhe({
  consulta,
  pacienteNome,
  onClose,
  onAbrirConsulta,
}: ProntuarioAtendimentoDetalheProps) {
  const toast = useToast();
  const [loading, setLoading] = useState(true);
  const [pdfLoading, setPdfLoading] = useState(false);
  const [evolucoes, setEvolucoes] = useState<EvolucaoItem[]>([]);
  const [produtos, setProdutos] = useState<ProdutoItem[]>([]);
  const [fotos, setFotos] = useState<PacienteFotoItem[]>([]);
  const [prescricoes, setPrescricoes] = useState<PrescricaoMemedItem[]>([]);
  const [documentos, setDocumentos] = useState<DocumentoClinicoItem[]>([]);
  const [resultados, setResultados] = useState<
    Array<{ id: number; nome_arquivo: string; pdf_url: string; created_at: string | null }>
  >([]);
  const [termos, setTermos] = useState<
    Array<{
      id: number;
      procedure_id: number;
      procedure_nome: string;
      termo_nome?: string;
      status: string;
      status_display: string;
    }>
  >([]);
  const [zoomFoto, setZoomFoto] = useState<PacienteFotoItem | null>(null);
  const [termoBaixandoId, setTermoBaixandoId] = useState<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      setLoading(true);
      try {
        const [ev, prod, fot, presc, docs, resEx, termosRes] = await Promise.all([
          ClinicaBelezaAPI.consultas.evolucoes.list(consulta.id).catch(() => []),
          ClinicaBelezaAPI.consultas.produtos.list(consulta.id).catch(() => []),
          ClinicaBelezaAPI.consultas.fotos.list(consulta.id).catch(() => ({ fotos: [] })),
          ClinicaBelezaAPI.memed.listarPrescricoesConsulta(consulta.id).catch(() => []),
          ClinicaBelezaAPI.documentos.list(consulta.id).catch(() => []),
          ClinicaBelezaAPI.consultas.resultadosExame.list(consulta.id).catch(() => ({ resultados: [] })),
          ClinicaBelezaAPI.consultas.termoConsentimento.get(consulta.id).catch(() => null),
        ]);
        if (cancelled) return;
        // Ordem cronológica (igual ao PDF).
        const listaEv = Array.isArray(ev) ? ([...ev] as EvolucaoItem[]) : [];
        listaEv.sort((a, b) => {
          const ta = a.created_at ? Date.parse(a.created_at) : 0;
          const tb = b.created_at ? Date.parse(b.created_at) : 0;
          return ta - tb;
        });
        setEvolucoes(listaEv);
        setProdutos(Array.isArray(prod) ? (prod as ProdutoItem[]) : []);
        // Endpoint devolve todas as fotos do paciente — restringe por consulta_id.
        const todas = Array.isArray(fot?.fotos) ? fot.fotos : [];
        setFotos(filtrarFotosDaConsulta(todas, consulta.id));
        setPrescricoes(Array.isArray(presc) ? presc : []);
        setDocumentos(Array.isArray(docs) ? docs : []);
        // Só laudos importados nesta consulta (não consulta_origem / não paciente inteiro).
        const resultadosConsulta = Array.isArray(resEx?.resultados)
          ? resEx.resultados.filter((r) => r.consulta_id === consulta.id)
          : [];
        setResultados(resultadosConsulta);
        setTermos(Array.isArray(termosRes?.termos_procedimentos) ? termosRes.termos_procedimentos : []);
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, [consulta.id]);

  const statusLabel = CLINICA_CONSULTA_STATUS_LABEL[consulta.status] || consulta.status;
  const notas = (consulta.observacoes_gerais || consulta.protocolo_notas || "").trim();
  const numero = numeroAtendimentoLabel(consulta);
  const dataRef = consulta.data_inicio || consulta.appointment_date || consulta.data_fim;

  const baixarPdf = async () => {
    if (pdfLoading) return;
    setPdfLoading(true);
    try {
      // "baixar" = só <a download> com Content-Disposition (evita UUID do viewer blob:).
      await imprimirConsultaPdfLazy(consulta.id, "atendimento", "baixar");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Não foi possível gerar o PDF do atendimento.");
    } finally {
      setPdfLoading(false);
    }
  };

  const baixarTermoPdf = async (procedureId: number) => {
    if (termoBaixandoId != null) return;
    setTermoBaixandoId(procedureId);
    try {
      const { blob, filename } = await ClinicaBelezaAPI.consultas.termoConsentimento.downloadPdf(
        consulta.id,
        procedureId,
      );
      const { downloadBlobFile } = await import("@/lib/download-blob");
      downloadBlobFile(blob, filename);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Não foi possível baixar o termo.");
    } finally {
      setTermoBaixandoId(null);
    }
  };

  const receitas = prescricoes.filter((p) => classificarSecaoPrescricaoMemed(p) === "receituario");
  const exames = prescricoes.filter((p) => classificarSecaoPrescricaoMemed(p) === "pedido_exame");
  const atestados = prescricoes.filter((p) => classificarSecaoPrescricaoMemed(p) === "atestado");

  return (
    <div className="fixed inset-0 z-[55] flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4">
      <div
        role="dialog"
        aria-modal
        aria-label={`Atendimento #${numero}`}
        className="flex max-h-[92vh] w-full max-w-[1100px] flex-col overflow-hidden rounded-t-2xl bg-white shadow-xl dark:bg-neutral-950 sm:rounded-2xl"
      >
        <div className="flex shrink-0 items-start justify-between gap-3 border-b border-gray-100 px-4 py-3 dark:border-neutral-800 sm:px-6">
          <div className="min-w-0">
            <p className="text-sm font-semibold text-gray-900 dark:text-gray-100">
              Atendimento #{numero}
            </p>
            <p className="mt-0.5 text-xs text-gray-500 dark:text-gray-400">
              {pacienteNome}
              {dataRef ? ` · ${formatDate(dataRef)}` : ""}
              {consulta.professional_name ? ` · ${consulta.professional_name}` : ""}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-2 text-gray-500 hover:bg-gray-100 dark:hover:bg-neutral-800"
            title="Fechar"
          >
            <X size={18} />
          </button>
        </div>

        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-4 sm:px-6">
          <section className="rounded-xl border border-gray-100 bg-gray-50/80 p-3 text-sm dark:border-neutral-800 dark:bg-neutral-900/50">
            <p>
              <span className="font-medium text-gray-700 dark:text-gray-200">Situação:</span>{" "}
              {statusLabel}
            </p>
            <p className="mt-1">
              <span className="font-medium text-gray-700 dark:text-gray-200">Procedimentos:</span>{" "}
              {descricaoProcedimentosAtendimento(consulta)}
            </p>
            {consulta.protocol_name ? (
              <p className="mt-1">
                <span className="font-medium text-gray-700 dark:text-gray-200">Protocolo:</span>{" "}
                {consulta.protocol_name}
              </p>
            ) : null}
          </section>

          {loading ? (
            <div className="flex items-center justify-center gap-2 py-10 text-sm text-gray-500">
              <Loader2 size={16} className="animate-spin" />
              Carregando registros deste atendimento…
            </div>
          ) : (
            <>
              <Bloco titulo="Orientações / notas do atendimento">
                {notas ? (
                  <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed text-gray-700 dark:text-gray-300">
                    {notas}
                  </pre>
                ) : (
                  <Vazio texto="Nenhuma anotação registrada neste atendimento." />
                )}
              </Bloco>

              <Bloco titulo="Evolução clínica">
                {evolucoes.length === 0 ? (
                  <Vazio texto="Nenhuma evolução vinculada a este atendimento." />
                ) : (
                  <ul className="space-y-3">
                    {evolucoes.map((ev) => {
                      const texto = (ev.descricao || ev.conteudo || ev.texto || "").trim();
                      const procedimentos =
                        (ev.procedimentos && ev.procedimentos.length > 0
                          ? ev.procedimentos
                          : (ev.procedimento_realizado || "")
                              .split(",")
                              .map((p) => p.trim())
                              .filter(Boolean)
                        );
                      const produtosEvo = (ev.produtos_utilizados || "").trim();
                      const orientacoes = (ev.orientacoes || "").trim();
                      const conselho = (ev.professional_conselho || "").trim();
                      return (
                        <li
                          key={ev.id}
                          className="space-y-2 rounded-lg border border-gray-100 p-3 text-sm dark:border-neutral-800"
                        >
                          <p className="text-xs text-gray-500">
                            {ev.created_at ? formatDate(ev.created_at) : "—"}
                            {ev.professional_name ? ` · ${ev.professional_name}` : ""}
                            {conselho ? ` · ${conselho}` : ""}
                          </p>
                          {texto ? (
                            <pre className="whitespace-pre-wrap font-sans text-sm text-gray-700 dark:text-gray-300">
                              {texto}
                            </pre>
                          ) : null}
                          {procedimentos.length > 0 ? (
                            <p className="text-sm text-gray-700 dark:text-gray-300">
                              <span className="font-medium text-gray-800 dark:text-gray-100">
                                {procedimentos.length > 1 ? "Procedimentos:" : "Procedimento:"}
                              </span>{" "}
                              {procedimentos.join(", ")}
                            </p>
                          ) : null}
                          {produtosEvo ? (
                            <p className="text-sm text-gray-700 dark:text-gray-300">
                              <span className="font-medium text-gray-800 dark:text-gray-100">
                                Produtos (evolução clínica):
                              </span>{" "}
                              {produtosEvo}
                            </p>
                          ) : null}
                          {orientacoes ? (
                            <p className="text-sm text-gray-700 dark:text-gray-300">
                              <span className="font-medium text-gray-800 dark:text-gray-100">
                                Orientações:
                              </span>{" "}
                              <span className="whitespace-pre-wrap">{orientacoes}</span>
                            </p>
                          ) : null}
                          <p className="text-[11px] text-gray-500 dark:text-gray-400">
                            Situação da assinatura: sem assinatura eletrônica válida neste registro.
                            Cópia para consulta do histórico clínico.
                          </p>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </Bloco>

              <Bloco titulo="Produtos utilizados (estoque)">
                {produtos.length === 0 ? (
                  <Vazio texto="Nenhum produto lançado no estoque deste atendimento. Itens citados só na evolução clínica permanecem no texto da evolução." />
                ) : (
                  <ul className="space-y-1 text-sm text-gray-700 dark:text-gray-300">
                    {produtos.map((p) => (
                      <li key={p.id}>
                        {(p.produto_nome || p.produto?.nome || "Produto").trim()}
                        {p.quantidade != null ? ` · qtd ${p.quantidade}` : ""}
                        {p.lote ? ` · lote ${p.lote}` : ""}
                      </li>
                    ))}
                  </ul>
                )}
              </Bloco>

              <Bloco titulo="Fotografias">
                {fotos.length === 0 ? (
                  <Vazio texto="Nenhuma fotografia vinculada a este atendimento." />
                ) : (
                  <div className="grid grid-cols-3 gap-2 sm:grid-cols-4 md:grid-cols-5">
                    {fotos.map((f) => (
                      <button
                        key={f.id}
                        type="button"
                        onClick={() => setZoomFoto(f)}
                        className="overflow-hidden rounded-lg border border-gray-100 text-left transition hover:border-[var(--cb-primary,#8B3D52)] dark:border-neutral-800"
                        title="Ampliar fotografia"
                      >
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={f.url}
                          alt={f.consulta_data || "Foto"}
                          className="aspect-square object-cover"
                        />
                      </button>
                    ))}
                  </div>
                )}
              </Bloco>

              <ListaMemed
                titulo="Receitas"
                itens={receitas}
                vazio="Nenhuma receita vinculada a este atendimento."
                onErro={(m) => toast.error(m)}
              />
              <ListaMemed
                titulo="Pedidos de exame"
                itens={exames}
                vazio="Nenhum pedido de exame vinculado a este atendimento."
                onErro={(m) => toast.error(m)}
              />
              <ListaMemed
                titulo="Atestados e declarações"
                itens={atestados}
                vazio="Nenhum atestado vinculado a este atendimento."
                onErro={(m) => toast.error(m)}
              />

              <Bloco titulo="Resultados de exames">
                {resultados.length === 0 ? (
                  <Vazio texto="Nenhum resultado vinculado a este atendimento." />
                ) : (
                  <ul className="space-y-2 text-sm">
                    {resultados.map((r) => (
                      <li key={r.id} className="flex items-center justify-between gap-2">
                        <span className="truncate text-gray-700 dark:text-gray-300">
                          {r.nome_arquivo || "Resultado"}
                          {r.created_at ? ` · ${formatDate(r.created_at)}` : ""}
                        </span>
                        {r.pdf_url ? (
                          <button
                            type="button"
                            className="shrink-0 text-xs font-semibold"
                            style={{ color: "var(--cb-primary, #8B3D52)" }}
                            onClick={() => {
                              void import("@/lib/consulta-print")
                                .then(({ baixarPdfUrlComNome }) =>
                                  baixarPdfUrlComNome(
                                    r.pdf_url,
                                    (r.nome_arquivo || `Resultado_${r.id}`).replace(/\.pdf$/i, "") +
                                      ".pdf",
                                    "visualizar",
                                  ),
                                )
                                .catch((e) =>
                                  toast.error(
                                    e instanceof Error ? e.message : "Não foi possível abrir o PDF.",
                                  ),
                                );
                            }}
                          >
                            Abrir
                          </button>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                )}
              </Bloco>

              <Bloco titulo="Outros documentos clínicos">
                {documentos.length === 0 ? (
                  <Vazio texto="Nenhum documento clínico vinculado a este atendimento." />
                ) : (
                  <ul className="space-y-2 text-sm">
                    {documentos.map((d) => (
                      <li
                        key={d.id}
                        className="flex items-center justify-between gap-2 rounded-lg border border-gray-100 px-3 py-2 dark:border-neutral-800"
                      >
                        <span className="truncate text-gray-700 dark:text-gray-300">
                          {d.titulo ||
                            DOCUMENTO_TIPO_LABEL[d.tipo as keyof typeof DOCUMENTO_TIPO_LABEL] ||
                            d.tipo ||
                            "Documento"}
                          {d.created_at ? ` · ${formatDate(d.created_at)}` : ""}
                        </span>
                        <button
                          type="button"
                          className="shrink-0 text-xs font-semibold"
                          style={{ color: "var(--cb-primary, #8B3D52)" }}
                          onClick={() => {
                            void imprimirDocumentoPdfLazy(d).catch((e) =>
                              toast.error(
                                e instanceof Error ? e.message : "Não foi possível abrir o documento.",
                              ),
                            );
                          }}
                        >
                          Visualizar
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </Bloco>

              <Bloco titulo="Termos de consentimento">
                {termos.length === 0 ? (
                  <Vazio texto="Nenhum termo de consentimento vinculado a este atendimento." />
                ) : (
                  <ul className="space-y-2 text-sm">
                    {termos.map((t) => (
                      <li
                        key={t.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-gray-100 px-3 py-2 dark:border-neutral-800"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-gray-800 dark:text-gray-100">
                            {(t.termo_nome || t.procedure_nome || "Termo").trim()}
                          </p>
                          <p className="mt-0.5 text-xs text-gray-500 dark:text-gray-400">
                            Procedimento: {(t.procedure_nome || "—").trim()}
                            {" · "}
                            Situação: {(t.status_display || t.status || "—").trim()}
                          </p>
                        </div>
                        <button
                          type="button"
                          disabled={termoBaixandoId === t.procedure_id}
                          className="inline-flex shrink-0 items-center gap-1 text-xs font-semibold disabled:opacity-50"
                          style={{ color: "var(--cb-primary, #8B3D52)" }}
                          onClick={() => void baixarTermoPdf(t.procedure_id)}
                        >
                          {termoBaixandoId === t.procedure_id ? (
                            <Loader2 size={12} className="animate-spin" />
                          ) : (
                            <Download size={12} />
                          )}
                          Documento original
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </Bloco>
            </>
          )}
        </div>

        <div className="flex shrink-0 flex-wrap items-center justify-end gap-2 border-t border-gray-100 px-4 py-3 dark:border-neutral-800 sm:px-6">
          <button
            type="button"
            onClick={() => onAbrirConsulta(consulta.id)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-gray-200 px-3 py-2 text-xs font-semibold text-gray-700 hover:bg-gray-50 dark:border-neutral-700 dark:text-gray-200 dark:hover:bg-neutral-800"
          >
            <ExternalLink size={14} />
            Abrir no fluxo de atendimento
          </button>
          <button
            type="button"
            disabled={pdfLoading}
            onClick={() => void baixarPdf()}
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold text-white disabled:opacity-50"
            style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
          >
            {pdfLoading ? <Loader2 size={14} className="animate-spin" /> : <Download size={14} />}
            Baixar PDF do atendimento
          </button>
        </div>
      </div>

      {zoomFoto ? (
        <PacienteFotoZoomModal
          foto={zoomFoto}
          fotos={fotos}
          onClose={() => setZoomFoto(null)}
          onChangeFoto={setZoomFoto}
        />
      ) : null}
    </div>
  );
}

function Bloco({ titulo, children }: { titulo: string; children: React.ReactNode }) {
  return (
    <section>
      <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400">
        {titulo}
      </h3>
      {children}
    </section>
  );
}

function Vazio({ texto }: { texto: string }) {
  return <p className="text-sm text-gray-500 dark:text-gray-400">{texto}</p>;
}

function ListaMemed({
  titulo,
  itens,
  vazio,
  onErro,
}: {
  titulo: string;
  itens: PrescricaoMemedItem[];
  vazio: string;
  onErro: (m: string) => void;
}) {
  return (
    <Bloco titulo={titulo}>
      {itens.length === 0 ? (
        <Vazio texto={vazio} />
      ) : (
        <ul className="space-y-2">
          {itens.map((p) => (
            <li
              key={p.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-gray-100 px-3 py-2 text-sm dark:border-neutral-800"
            >
              <div className="min-w-0">
                <p className="font-medium text-gray-800 dark:text-gray-100">
                  {tituloPrescricaoMemed(p)}
                </p>
                <p className="truncate text-xs text-gray-500">
                  {p.created_at ? formatDate(p.created_at) : "—"}
                  {p.resumo ? ` · ${p.resumo.slice(0, 80)}` : ""}
                </p>
              </div>
              <button
                type="button"
                className="shrink-0 text-xs font-semibold"
                style={{ color: "var(--cb-primary, #8B3D52)" }}
                onClick={() => {
                  void abrirPdfPrescricaoMemed({ id: p.id, pdf_url: p.pdf_url }).catch((e) =>
                    onErro(e instanceof Error ? e.message : "PDF Memed indisponível."),
                  );
                }}
              >
                Original Memed
              </button>
            </li>
          ))}
        </ul>
      )}
    </Bloco>
  );
}
