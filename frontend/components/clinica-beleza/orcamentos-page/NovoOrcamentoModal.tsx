"use client";

import { useEffect, useMemo, useState } from "react";
import { Trash2, X } from "lucide-react";
import apiClient from "@/lib/api-client";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api";
import { useToast } from "@/components/ui/Toast";
import { formatApiErrorBody } from "@/lib/api-errors";
import { formatCurrency } from "@/lib/financeiro-helpers";
import { toUpperCase } from "@/lib/format-br";
import { entityName } from "@/lib/clinica-beleza-entities";
import type { ClinicaProfessionalOption } from "@/lib/clinica-beleza-cadastros-api";
import {
  formatCategoriaLabelDisplay,
  procedureCategoriaLabel,
  procedureItemCategoriaSlug,
  procedureSelectLabel,
  type CategoriaCatalogItem,
} from "@/lib/clinica-beleza-categories";
import { FORM_INPUT_CLASS, FORM_LABEL_CLASS } from "@/components/clinica-beleza/procedimentos-page/procedimentos-page-types";
import {
  ProcedimentoCategoriaChips,
  useProcedimentoCategoriaFiltro,
} from "@/components/clinica-beleza/consultas/procedimentos-consulta/procedimento-categoria-filtro";
import type {
  ItemForm,
  Orcamento,
  Procedure,
} from "@/components/clinica-beleza/consultas/tab-panels/orcamento-tab/types";
import {
  VALIDADE_MAX_DIAS,
  VALIDADE_PADRAO_DIAS,
  aplicarDescontoNosItens,
  dataValidadeDesdeHoje,
  descontoEmCentavos,
  type DescontoTipo,
  montarObservacoesOrcamento,
  separarObservacoesOrcamento,
  subtotalItensCentavos,
  totaisOrcamentoExibicao,
  validadeDiasAteData,
} from "./orcamentos-page-utils";

type ClienteBusca = { id: number; nome: string; cpf?: string };

export interface OrcamentoEdicao {
  orcamento: Orcamento;
  /** Data limite atual (AAAA-MM-DD), vinda da listagem. */
  dataValidade?: string;
}

interface Props {
  open: boolean;
  profissionais: ClinicaProfessionalOption[];
  /** Quando informado, abre pré-preenchido; ao salvar cria o novo e remove o anterior. */
  edicao?: OrcamentoEdicao | null;
  /** No prontuário o cliente já está definido e não pode ser trocado. */
  pacienteFixo?: { id: number; nome: string } | null;
  onClose: () => void;
  onSaved: () => void;
}

const INPUT = FORM_INPUT_CLASS;

export function NovoOrcamentoModal({ open, profissionais, edicao, pacienteFixo, onClose, onSaved }: Props) {
  const toast = useToast();
  const [procedures, setProcedures] = useState<Procedure[]>([]);
  const [catalog, setCatalog] = useState<CategoriaCatalogItem[]>([]);
  const [carregandoProcs, setCarregandoProcs] = useState(false);
  const [termoCliente, setTermoCliente] = useState("");
  const [clientes, setClientes] = useState<ClienteBusca[]>([]);
  const [buscando, setBuscando] = useState(false);
  const [cliente, setCliente] = useState<ClienteBusca | null>(null);
  const [professionalId, setProfessionalId] = useState("");
  const [dataValidade, setDataValidade] = useState(() => dataValidadeDesdeHoje(VALIDADE_PADRAO_DIAS));
  const [condicoes, setCondicoes] = useState("");
  const [observacoes, setObservacoes] = useState("");
  const [itens, setItens] = useState<ItemForm[]>([]);
  const [desconto, setDesconto] = useState("");
  const [descontoTipo, setDescontoTipo] = useState<DescontoTipo>("reais");
  const [salvando, setSalvando] = useState(false);
  const [showProcSelector, setShowProcSelector] = useState(true);
  const [selectedProc, setSelectedProc] = useState("");
  const [valorCustom, setValorCustom] = useState("");
  const [quantidade, setQuantidade] = useState("1");
  const [podeEditarValor, setPodeEditarValor] = useState(false);

  const { categoriaAtiva, setCategoriaAtiva, categoriasDisponiveis, filtrados } =
    useProcedimentoCategoriaFiltro(procedures, catalog);

  const editando = Boolean(edicao);
  const minValidade = dataValidadeDesdeHoje(1);
  const maxValidade = dataValidadeDesdeHoje(VALIDADE_MAX_DIAS);

  // Reinicia o formulário a cada abertura (novo ou edição).
  useEffect(() => {
    if (!open) return;
    setTermoCliente("");
    setClientes([]);
    setCategoriaAtiva("");
    setDesconto("");
    setDescontoTipo("reais");
    setSelectedProc("");
    setValorCustom("");
    setQuantidade("1");
    setShowProcSelector(true);
    if (edicao) {
      const orc = edicao.orcamento;
      setCliente(orc.patient_id ? { id: orc.patient_id, nome: orc.patient_name } : null);
      setProfessionalId(orc.professional_id ? String(orc.professional_id) : "");
      setDataValidade(
        edicao.dataValidade || dataValidadeDesdeHoje(orc.validade_dias || VALIDADE_PADRAO_DIAS),
      );
      const partes = separarObservacoesOrcamento(orc.observacoes);
      setCondicoes(partes.condicoes);
      setObservacoes(partes.observacoes);
      // Reabre com preços negociados (valor_original) e o desconto já concedido,
      // para não ratear de novo sobre valores líquidos.
      const itensEdit = orc.itens
        .filter((it) => it.procedure_id)
        .map((it) => ({
          procedure_id: it.procedure_id as number,
          nome: it.nome_procedimento,
          valor: it.valor_original || it.valor_customizado,
          qtd: it.quantidade,
        }));
      setItens(itensEdit);
      const totais = totaisOrcamentoExibicao(orc.itens, orc.valor_total);
      if (totais.desconto > 0) {
        setDescontoTipo("reais");
        setDesconto(String(totais.desconto));
      }
      setShowProcSelector(itensEdit.length === 0);
    } else {
      setCliente(pacienteFixo ? { id: pacienteFixo.id, nome: pacienteFixo.nome } : null);
      setProfessionalId("");
      setDataValidade(dataValidadeDesdeHoje(VALIDADE_PADRAO_DIAS));
      setCondicoes("");
      setObservacoes("");
      setItens([]);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, edicao, pacienteFixo]);

  useEffect(() => {
    if (!open) return;
    let ativo = true;
    setCarregandoProcs(true);
    Promise.all([
      apiClient.get("/clinica-beleza/procedures/?page_size=200&active=true"),
      ClinicaBelezaAPI.procedures.categorias.list().catch(() => []),
      ClinicaBelezaAPI.me.get().catch(() => null),
    ])
      .then(([procsRes, cats, me]) => {
        if (!ativo) return;
        setProcedures(procsRes.data.results || procsRes.data || []);
        setCatalog(Array.isArray(cats) ? cats.map((c) => ({ slug: c.slug, nome: c.nome })) : []);
        setPodeEditarValor(Boolean(me?.is_administrador));
      })
      .catch(() => {
        if (ativo) toast.error("Não foi possível carregar os procedimentos.");
      })
      .finally(() => {
        if (ativo) setCarregandoProcs(false);
      });
    return () => {
      ativo = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  useEffect(() => {
    if (!open || cliente) return;
    const q = termoCliente.trim();
    if (q.length < 2) {
      setClientes([]);
      return;
    }
    let ativo = true;
    setBuscando(true);
    const timer = window.setTimeout(() => {
      apiClient
        .get<ClienteBusca[]>("/clinica-beleza/orcamentos/", { params: { search: q } })
        .then((res) => {
          if (ativo) setClientes(Array.isArray(res.data) ? res.data : []);
        })
        .catch(() => {
          if (ativo) setClientes([]);
        })
        .finally(() => {
          if (ativo) setBuscando(false);
        });
    }, 250);
    return () => {
      ativo = false;
      window.clearTimeout(timer);
    };
  }, [termoCliente, cliente, open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !salvando) onClose();
    };
    document.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [open, salvando, onClose]);

  const subtotalCent = subtotalItensCentavos(itens);
  const descontoCent = descontoEmCentavos(desconto, descontoTipo, subtotalCent);
  const totalCent = subtotalCent - descontoCent;

  const categoriaLabelAtiva = useMemo(
    () => formatCategoriaLabelDisplay(procedureCategoriaLabel(categoriaAtiva, catalog) || categoriaAtiva),
    [categoriaAtiva, catalog],
  );

  if (!open) return null;

  const adicionarItem = () => {
    if (!selectedProc) return;
    const proc = procedures.find((p) => p.id === Number(selectedProc));
    if (!proc) return;
    const valor = valorCustom || String(proc.preco ?? "0");
    const qtd = Math.max(1, Math.floor(Number(quantidade)) || 1);
    setItens((prev) => {
      const idx = prev.findIndex((it) => it.procedure_id === proc.id);
      if (idx >= 0) {
        return prev.map((it, i) => (i === idx ? { ...it, qtd: it.qtd + qtd, valor } : it));
      }
      return [...prev, { procedure_id: proc.id, nome: proc.nome, valor, qtd }];
    });
    setSelectedProc("");
    setValorCustom("");
    setQuantidade("1");
    setShowProcSelector(false);
  };

  const atualizarItem = (idx: number, patch: Partial<ItemForm>) =>
    setItens((prev) => prev.map((it, i) => (i === idx ? { ...it, ...patch } : it)));

  const salvar = async () => {
    if (!cliente) {
      toast.warning("Selecione o cliente.");
      return;
    }
    if (itens.length === 0) {
      toast.warning("Adicione ao menos um procedimento.");
      return;
    }
    if (dataValidade && dataValidade < minValidade) {
      toast.warning("A validade deve ser uma data futura.");
      return;
    }
    setSalvando(true);
    try {
      const payload: Record<string, unknown> = {
        patient_id: cliente.id,
        observacoes: montarObservacoesOrcamento(condicoes, observacoes),
        validade_dias: validadeDiasAteData(dataValidade),
        itens: aplicarDescontoNosItens(itens, descontoCent),
      };
      if (professionalId) payload.professional_id = Number(professionalId);
      await apiClient.post("/clinica-beleza/orcamentos/", payload);

      if (edicao) {
        try {
          await apiClient.delete(`/clinica-beleza/orcamentos/${edicao.orcamento.id}/`);
        } catch {
          toast.warning("Novo orçamento criado, mas não foi possível excluir o anterior.");
        }
        toast.success("Orçamento atualizado.");
      } else {
        toast.success("Orçamento criado.");
      }
      onSaved();
      onClose();
    } catch (e: unknown) {
      toast.error(formatApiErrorBody(e) || "Erro ao salvar orçamento.");
    } finally {
      setSalvando(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm p-2 sm:p-4"
      onClick={() => {
        if (!salvando) onClose();
      }}
    >
      <div
        className="bg-white dark:bg-neutral-800 rounded-2xl shadow-2xl w-full min-w-0 max-w-6xl h-[min(92vh,52rem)] flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby="novo-orcamento-titulo"
        data-resizable-columns="off"
      >
        <div className="shrink-0 flex items-center justify-between gap-3 px-5 sm:px-6 py-3.5 border-b border-gray-200 dark:border-neutral-700">
          <h3 id="novo-orcamento-titulo" className="text-lg font-semibold text-gray-900 dark:text-white">
            {editando ? `Editar orçamento Nº ${edicao?.orcamento.id}` : "Novo orçamento"}
          </h3>
          <button
            type="button"
            onClick={onClose}
            disabled={salvando}
            className="p-1.5 rounded-lg hover:bg-gray-100 dark:hover:bg-neutral-700 text-gray-500 shrink-0"
            aria-label="Fechar"
          >
            <X size={18} />
          </button>
        </div>

        <div className="flex-1 min-h-0 overflow-y-auto lg:overflow-hidden grid grid-cols-1 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
          <div className="p-5 sm:p-6 space-y-4 lg:overflow-y-auto lg:border-r border-gray-100 dark:border-neutral-700">
            <section className="space-y-1.5">
              <label className={FORM_LABEL_CLASS} htmlFor="orc-cliente">
                Cliente *
              </label>
              {cliente ? (
                <div className="flex items-center justify-between gap-3 rounded-lg border border-gray-200 dark:border-neutral-600 px-3 py-2">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-gray-900 dark:text-white truncate uppercase">
                      {toUpperCase(cliente.nome)}
                    </p>
                    {cliente.cpf ? <p className="text-xs text-gray-500">{cliente.cpf}</p> : null}
                  </div>
                  {!editando && !pacienteFixo ? (
                    <button
                      type="button"
                      className="text-sm font-medium shrink-0"
                      style={{ color: "var(--cb-primary, #8B3D52)" }}
                      onClick={() => {
                        setCliente(null);
                        setTermoCliente("");
                      }}
                    >
                      Trocar
                    </button>
                  ) : null}
                </div>
              ) : (
                <>
                  <input
                    id="orc-cliente"
                    value={termoCliente}
                    onChange={(e) => setTermoCliente(e.target.value)}
                    placeholder="Nome ou CPF"
                    className={INPUT}
                    autoComplete="off"
                  />
                  {buscando ? <p className="text-xs text-gray-500">Buscando...</p> : null}
                  {clientes.length > 0 ? (
                    <ul className="max-h-44 overflow-y-auto rounded-lg border border-gray-200 dark:border-neutral-600 divide-y divide-gray-100 dark:divide-neutral-700">
                      {clientes.map((c) => (
                        <li key={c.id}>
                          <button
                            type="button"
                            className="w-full text-left px-3 py-2 text-sm hover:bg-gray-50 dark:hover:bg-neutral-700"
                            onClick={() => setCliente(c)}
                          >
                            <span className="block font-medium text-gray-900 dark:text-white truncate">
                              {c.nome}
                            </span>
                            {c.cpf ? <span className="block text-xs text-gray-500">{c.cpf}</span> : null}
                          </button>
                        </li>
                      ))}
                    </ul>
                  ) : null}
                </>
              )}
            </section>

            <section>
              <label className={FORM_LABEL_CLASS} htmlFor="orc-profissional">
                Profissional
              </label>
              <select
                id="orc-profissional"
                value={professionalId}
                onChange={(e) => setProfessionalId(e.target.value)}
                className={`${INPUT} max-w-full`}
                title={
                  (() => {
                    const atual = profissionais.find((p) => String(p.id) === professionalId);
                    return atual ? entityName(atual) : "Profissional logado / não informado";
                  })()
                }
              >
                <option value="">Profissional logado / não informado</option>
                {profissionais.map((p) => (
                  <option key={p.id} value={p.id}>
                    {entityName(p)}
                  </option>
                ))}
              </select>
            </section>

            <section>
              <label className={FORM_LABEL_CLASS} htmlFor="orc-validade">
                Validade até
              </label>
              <input
                id="orc-validade"
                type="date"
                value={dataValidade}
                min={minValidade}
                max={maxValidade}
                onChange={(e) => setDataValidade(e.target.value)}
                className={INPUT}
              />
            </section>

            <section>
              <label className={FORM_LABEL_CLASS} htmlFor="orc-condicoes">
                Condições de pagamento
              </label>
              <textarea
                id="orc-condicoes"
                value={condicoes}
                onChange={(e) => setCondicoes(e.target.value)}
                rows={3}
                className={INPUT}
                placeholder="Ex.: entrada + parcelas, formas de pagamento…"
              />
            </section>

            <section>
              <label className={FORM_LABEL_CLASS} htmlFor="orc-observacoes">
                Observações
              </label>
              <textarea
                id="orc-observacoes"
                value={observacoes}
                onChange={(e) => setObservacoes(e.target.value)}
                rows={5}
                className={INPUT}
                placeholder="Aparecem no PDF; o WhatsApp envia o resumo + anexo."
              />
            </section>
          </div>

          <div className="p-5 sm:p-6 space-y-4 flex flex-col min-h-0 lg:overflow-y-auto">
            <section className="space-y-2">
              <p className={FORM_LABEL_CLASS}>Procedimentos</p>
              {itens.length === 0 || showProcSelector ? (
                <div className="space-y-2 rounded-lg border border-gray-200 dark:border-neutral-600 p-3 bg-gray-50/70 dark:bg-neutral-900/30">
                  <ProcedimentoCategoriaChips
                    categoriasDisponiveis={categoriasDisponiveis}
                    categoriaAtiva={categoriaAtiva}
                    onChange={(slug) => {
                      setCategoriaAtiva(slug);
                      setSelectedProc("");
                      setValorCustom("");
                    }}
                  />
                  {carregandoProcs ? (
                    <p className="text-sm text-gray-500">Carregando procedimentos…</p>
                  ) : (
                    <div className="flex flex-wrap gap-2 items-end">
                      <div className="flex-1 min-w-[200px]">
                        <select
                          value={selectedProc}
                          onChange={(e) => {
                            setSelectedProc(e.target.value);
                            const p = procedures.find((pr) => pr.id === Number(e.target.value));
                            if (p) setValorCustom(String(p.preco ?? "0"));
                          }}
                          className={INPUT}
                        >
                          <option value="">
                            {categoriaAtiva
                              ? `Selecione de ${categoriaLabelAtiva}…`
                              : "Selecione…"}
                          </option>
                          {filtrados.map((p) => (
                            <option key={p.id} value={p.id}>
                              {procedureSelectLabel(
                                toUpperCase(p.nome),
                                procedureItemCategoriaSlug(p),
                                { includeCategorySuffix: !categoriaAtiva, catalog },
                              )}{" "}
                              — {formatCurrency(p.preco)}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div className="w-28">
                        <label className="block text-xs text-gray-500 mb-1" htmlFor="orc-valor-novo">
                          Valor (R$)
                        </label>
                        <input
                          id="orc-valor-novo"
                          type="number"
                          step="0.01"
                          min="0"
                          value={valorCustom}
                          onChange={(e) => setValorCustom(e.target.value)}
                          disabled={!podeEditarValor}
                          className={`${INPUT} ${!podeEditarValor ? "opacity-70" : ""}`}
                          title={
                            podeEditarValor
                              ? undefined
                              : "Somente administradores alteram o valor unitário"
                          }
                        />
                      </div>
                      <div className="w-16">
                        <label className="block text-xs text-gray-500 mb-1" htmlFor="orc-qtd-novo">
                          Qtd
                        </label>
                        <input
                          id="orc-qtd-novo"
                          type="number"
                          min="1"
                          value={quantidade}
                          onChange={(e) => setQuantidade(e.target.value)}
                          className={INPUT}
                        />
                      </div>
                      <button
                        type="button"
                        onClick={adicionarItem}
                        disabled={!selectedProc}
                        className="px-3 py-2 text-sm text-white rounded-lg disabled:opacity-50"
                        style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
                      >
                        Adicionar
                      </button>
                      {itens.length > 0 ? (
                        <button
                          type="button"
                          onClick={() => setShowProcSelector(false)}
                          className="px-3 py-2 text-sm text-gray-600 dark:text-gray-300"
                        >
                          Recolher
                        </button>
                      ) : null}
                    </div>
                  )}
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => setShowProcSelector(true)}
                  className="text-sm font-medium"
                  style={{ color: "var(--cb-primary, #8B3D52)" }}
                >
                  + Adicionar mais procedimentos
                </button>
              )}
            </section>

            <section className="space-y-2 flex-1 min-h-0">
              <p className={FORM_LABEL_CLASS}>Itens do orçamento</p>
              {itens.length === 0 ? (
                <p className="rounded-lg border border-dashed border-gray-300 dark:border-neutral-600 p-4 text-center text-sm text-gray-500">
                  Inclua um procedimento para montar o orçamento.
                </p>
              ) : (
                <div className="rounded-lg border border-gray-200 dark:border-neutral-600 overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead className="bg-gray-50 dark:bg-neutral-900/80 text-gray-600 dark:text-gray-400">
                      <tr>
                        <th className="px-3 py-2 text-left font-medium">Procedimento</th>
                        <th className="px-2 py-2 text-right font-medium w-28">Valor (R$)</th>
                        <th className="px-2 py-2 text-center font-medium w-20">Qtd</th>
                        <th className="px-3 py-2 text-right font-medium">Subtotal</th>
                        <th className="w-8" aria-label="Remover" />
                      </tr>
                    </thead>
                    <tbody>
                      {itens.map((it, idx) => (
                        <tr key={`${it.procedure_id}-${idx}`} className="border-t border-gray-100 dark:border-neutral-700">
                          <td className="px-3 py-2 text-gray-900 dark:text-gray-100">{it.nome}</td>
                          <td className="px-2 py-1.5">
                            {podeEditarValor ? (
                              <input
                                type="number"
                                min="0"
                                step="0.01"
                                value={it.valor}
                                onChange={(e) => atualizarItem(idx, { valor: e.target.value })}
                                className={`${INPUT} text-right`}
                                aria-label={`Valor de ${it.nome}`}
                              />
                            ) : (
                              <span className="block text-right tabular-nums px-1">
                                {formatCurrency(it.valor)}
                              </span>
                            )}
                          </td>
                          <td className="px-2 py-1.5">
                            <input
                              type="number"
                              min="1"
                              value={it.qtd}
                              onChange={(e) =>
                                atualizarItem(idx, {
                                  qtd: Math.max(1, Math.floor(Number(e.target.value)) || 1),
                                })
                              }
                              className={`${INPUT} text-center`}
                              aria-label={`Quantidade de ${it.nome}`}
                            />
                          </td>
                          <td className="px-3 py-2 text-right font-medium tabular-nums whitespace-nowrap">
                            {formatCurrency(Number(it.valor || 0) * it.qtd)}
                          </td>
                          <td className="pr-2">
                            <button
                              type="button"
                              onClick={() => setItens((prev) => prev.filter((_, i) => i !== idx))}
                              className="p-1 text-red-500 hover:text-red-700"
                              aria-label={`Remover ${it.nome}`}
                            >
                              <Trash2 size={14} />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <section className="shrink-0 rounded-xl border border-gray-200 dark:border-neutral-600 bg-gray-50/60 dark:bg-neutral-900/40 p-3 space-y-2">
              <div className="flex items-center justify-between text-sm text-gray-600 dark:text-gray-300">
                <span>Subtotal</span>
                <span className="tabular-nums">{formatCurrency(subtotalCent / 100)}</span>
              </div>
              <div className="flex items-center justify-between gap-3 text-sm text-gray-600 dark:text-gray-300">
                <label htmlFor="orc-desconto" className="shrink-0">
                  Desconto
                </label>
                <div className="flex items-center gap-2">
                  <select
                    value={descontoTipo}
                    onChange={(e) => setDescontoTipo(e.target.value as DescontoTipo)}
                    className={`${INPUT} w-[4.5rem]`}
                    aria-label="Tipo de desconto"
                  >
                    <option value="reais">R$</option>
                    <option value="percentual">%</option>
                  </select>
                  <input
                    id="orc-desconto"
                    type="number"
                    min="0"
                    step="0.01"
                    value={desconto}
                    onChange={(e) => setDesconto(e.target.value)}
                    className={`${INPUT} w-28 text-right`}
                    placeholder={descontoTipo === "percentual" ? "0" : "0,00"}
                  />
                </div>
              </div>
              {descontoCent > 0 ? (
                <div className="flex items-center justify-between text-xs text-gray-500">
                  <span>Desconto aplicado</span>
                  <span className="tabular-nums">− {formatCurrency(descontoCent / 100)}</span>
                </div>
              ) : null}
              <div className="flex items-center justify-between pt-2 border-t border-gray-200 dark:border-neutral-600">
                <span className="font-semibold text-gray-900 dark:text-white">Total</span>
                <span className="text-lg font-bold tabular-nums text-gray-900 dark:text-white">
                  {formatCurrency(totalCent / 100)}
                </span>
              </div>
            </section>
          </div>
        </div>

        <div className="shrink-0 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 px-5 sm:px-6 py-3 border-t border-gray-200 dark:border-neutral-700 bg-white/90 dark:bg-neutral-800/90">
          <p className="text-xs text-gray-500">
            Este orçamento não abre atendimento. O desconto é distribuído proporcionalmente nos itens.
          </p>
          <div className="flex gap-2 justify-end">
            <button
              type="button"
              onClick={onClose}
              disabled={salvando}
              className="px-4 py-2 text-sm border rounded-lg border-gray-300 dark:border-neutral-600 text-gray-800 dark:text-gray-100 disabled:opacity-50"
            >
              Cancelar
            </button>
            <button
              type="button"
              onClick={() => void salvar()}
              disabled={salvando || !cliente || itens.length === 0}
              className="px-4 py-2 text-sm text-white rounded-lg disabled:opacity-50"
              style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
            >
              {salvando ? "Salvando..." : "Salvar"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
