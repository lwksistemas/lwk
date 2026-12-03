"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Loader2, Package, Save } from "lucide-react";
import { ClinicaBelezaPageContent, ClinicaBelezaPanel } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import {
  ESTOQUE_CATEGORIAS,
  ESTOQUE_INPUT_CLASS,
  extractEstoqueApiError,
  type EstoqueCategoria,
  type EstoqueProduto,
} from "@/components/clinica-beleza/estoque/estoque-types";
import { EstoqueProdutoCompras } from "@/components/clinica-beleza/estoque/EstoqueProdutoCompras";
import { EstoqueUnidadeMedidaSelect } from "@/components/clinica-beleza/estoque/EstoqueUnidadeMedidaSelect";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api";
import { formatCurrency } from "@/lib/financeiro-helpers";
import { toUpperCase } from "@/lib/format-br";
import { useToast } from "@/components/ui/Toast";

const SECTION =
  "text-sm font-semibold text-[var(--cb-primary,#8B3D52)] flex items-center gap-2 mb-3";
const LABEL = "block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1";

type FormState = {
  nome: string;
  marca: string;
  categoria_id: number | "";
  unidade_medida: string;
  quantidade_atual: number;
  quantidade_minima: number;
  preco_custo: number;
  preco_venda: number;
  tipo_item: "consumo" | "equipamento";
  vende_ao_cliente: boolean;
  uso_em_procedimentos: boolean;
  uso_interno: boolean;
  finalidade_revisada: boolean;
  ncm: string;
  validade: string;
  lote: string;
  numero_nota: string;
  dias_alerta_validade: number;
  exige_lote: boolean;
};

function resolveCategoriaId(
  produto: EstoqueProduto | null,
  categorias: EstoqueCategoria[],
  defaultSlug?: string,
): number | "" {
  if (produto?.categoria != null) return produto.categoria;
  if (produto?.categoria_slug) {
    const found = categorias.find((c) => c.slug === produto.categoria_slug);
    if (found) return found.id;
  }
  if (defaultSlug) {
    const found = categorias.find((c) => c.slug === defaultSlug);
    if (found) return found.id;
  }
  if (categorias.length) {
    const outro = categorias.find((c) => c.slug === "outro");
    return outro?.id ?? categorias[0].id;
  }
  return "";
}

export function EstoqueProdutoFormPageContent() {
  const params = useParams();
  const router = useRouter();
  const searchParams = useSearchParams();
  const toast = useToast();
  const slug = params.slug as string;
  const produtoId = params.id ? Number(params.id) : null;
  const isEditing = Boolean(produtoId && !Number.isNaN(produtoId));
  const somenteLeitura = searchParams.get("modo") === "visualizar";
  const defaultCategoria = searchParams.get("categoria") || "";
  const basePath = `/loja/${slug}/clinica-beleza/estoque`;
  const lojaCtx = useMemo(() => ({ slug }), [slug]);

  const [categorias, setCategorias] = useState<EstoqueCategoria[]>([]);
  const [loading, setLoading] = useState(isEditing);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [temMovimentacao, setTemMovimentacao] = useState(false);
  const [form, setForm] = useState<FormState>({
    nome: "",
    marca: "",
    categoria_id: "",
    unidade_medida: "unidade",
    quantidade_atual: 0,
    quantidade_minima: 0,
    preco_custo: 0,
    preco_venda: 0,
    tipo_item: "consumo",
    vende_ao_cliente: false,
    uso_em_procedimentos: false,
    uso_interno: false,
    finalidade_revisada: false,
    ncm: "",
    validade: "",
    lote: "",
    numero_nota: "",
    dias_alerta_validade: 90,
    exige_lote: false,
  });

  const voltar = useCallback(() => {
    router.push(basePath);
  }, [router, basePath]);

  useEffect(() => {
    void ClinicaBelezaAPI.estoque.categorias.list(lojaCtx).then((data) => {
      const cats = Array.isArray(data) ? (data as EstoqueCategoria[]) : [];
      setCategorias(cats);
      if (!isEditing) {
        setForm((prev) => ({
          ...prev,
          categoria_id: resolveCategoriaId(null, cats, defaultCategoria || undefined),
        }));
      }
    });
  }, [lojaCtx, isEditing, defaultCategoria]);

  useEffect(() => {
    if (!isEditing || !produtoId) return;
    let ativo = true;
    setLoading(true);
    void ClinicaBelezaAPI.estoque
      .get(produtoId, lojaCtx)
      .then((data) => {
        if (!ativo) return;
        const p = data as EstoqueProduto;
        const und = (p.unidade_medida || "unidade").trim() || "unidade";
        setTemMovimentacao(Number(p.quantidade_atual ?? 0) !== 0);
        setForm({
          nome: p.nome ?? "",
          marca: p.marca ?? "",
          categoria_id: resolveCategoriaId(p, categorias, defaultCategoria || undefined),
          unidade_medida: und,
          quantidade_atual: p.quantidade_atual ?? 0,
          quantidade_minima: p.quantidade_minima ?? 0,
          preco_custo: Number(p.preco_custo || 0),
          preco_venda: Number(p.preco_venda || 0),
          tipo_item: p.tipo_item === "equipamento" ? "equipamento" : "consumo",
          vende_ao_cliente: p.vende_ao_cliente ?? false,
          uso_em_procedimentos: p.uso_em_procedimentos ?? true,
          uso_interno: p.uso_interno ?? false,
          finalidade_revisada: p.finalidade_revisada ?? false,
          ncm: p.ncm ?? "",
          validade: p.validade ? String(p.validade).slice(0, 10) : "",
          lote: p.lote ?? "",
          numero_nota: p.numero_nota ?? "",
          dias_alerta_validade: p.dias_alerta_validade ?? 90,
          exige_lote: p.exige_lote ?? false,
        });
        void ClinicaBelezaAPI.estoque
          .historicoMovimentacoes(produtoId)
          .then((h: unknown) => {
            if (!ativo) return;
            if (Array.isArray(h) && h.length > 0) setTemMovimentacao(true);
          })
          .catch(() => {});
      })
      .catch((err) => {
        if (ativo) setError(extractEstoqueApiError(err, "Não foi possível carregar o produto."));
      })
      .finally(() => {
        if (ativo) setLoading(false);
      });
    return () => {
      ativo = false;
    };
  }, [isEditing, produtoId, lojaCtx]); // eslint-disable-line react-hooks/exhaustive-deps -- categorias loaded separately

  const unidadeAtual = form.unidade_medida.trim() || "unidade";
  const options =
    categorias.length > 0
      ? categorias.map((c) => ({ value: c.id, label: c.nome }))
      : ESTOQUE_CATEGORIAS.map((c, i) => ({ value: i + 1, label: c.label }));

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => {
    setForm((prev) => ({ ...prev, [key]: value }));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (somenteLeitura) return;
    const semFinalidade = !form.uso_em_procedimentos && !form.uso_interno && !form.vende_ao_cliente;
    if (!isEditing && semFinalidade) {
      setError("Marque ao menos uma finalidade do produto.");
      return;
    }
    setSaving(true);
    setError(null);
    const equipamento = form.tipo_item === "equipamento";
    const payload: Record<string, unknown> = {
      nome: form.nome,
      marca: form.marca,
      unidade_medida: unidadeAtual.slice(0, 30),
      preco_custo: Number(form.preco_custo),
      preco_venda: Number(form.preco_venda),
      tipo_item: form.tipo_item,
      vende_ao_cliente: form.vende_ao_cliente,
      uso_em_procedimentos: form.uso_em_procedimentos,
      uso_interno: form.uso_interno,
      finalidade_revisada: form.finalidade_revisada,
      ncm: form.ncm.replace(/\D/g, ""),
      numero_nota: form.numero_nota,
    };
    if (!equipamento) {
      payload.quantidade_minima = form.quantidade_minima;
      payload.validade = form.validade || null;
      payload.lote = form.lote;
      payload.dias_alerta_validade = form.dias_alerta_validade;
      payload.exige_lote = form.exige_lote;
    }
    // Quantidade só no cadastro inicial; edição usa Entrada/Saída (movimentação).
    if (!isEditing) payload.quantidade_atual = form.quantidade_atual;
    if (form.categoria_id !== "") payload.categoria = form.categoria_id;
    try {
      if (isEditing && produtoId) {
        await ClinicaBelezaAPI.estoque.update(produtoId, payload, lojaCtx);
        toast.success("Produto atualizado.");
      } else {
        await ClinicaBelezaAPI.estoque.create(payload, lojaCtx);
        toast.success("Produto cadastrado.");
      }
      voltar();
    } catch (err) {
      setError(extractEstoqueApiError(err, "Não foi possível salvar o produto."));
    } finally {
      setSaving(false);
    }
  };

  const disabled = somenteLeitura || saving;

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title={
          somenteLeitura ? "Visualizar produto" : isEditing ? "Editar produto" : "Novo produto"
        }
        subtitle="Cadastro de produtos e insumos"
        icon={Package}
        onBack={voltar}
      />
      <ClinicaBelezaPageContent className="flex flex-col flex-1 min-h-0 !p-0">
        <form onSubmit={handleSubmit} className="flex flex-col flex-1 min-h-0">
          <div className="flex-1 min-h-0 overflow-y-auto p-4 md:p-6 space-y-4">
            {loading ? (
              <div className="flex items-center justify-center py-16 text-gray-500">
                <Loader2 size={24} className="animate-spin mr-2" />
                Carregando produto…
              </div>
            ) : (
              <>
                {error ? (
                  <div className="p-3 rounded-lg bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-300 text-sm">
                    {error}
                  </div>
                ) : null}

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  <ClinicaBelezaPanel className="order-1 p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
                    <p className={SECTION}>Identificação</p>
                    <div>
                      <label className={LABEL}>Nome do produto *</label>
                      <input
                        required
                        disabled={disabled}
                        value={form.nome}
                        onChange={(e) => set("nome", toUpperCase(e.target.value))}
                        className={ESTOQUE_INPUT_CLASS}
                        placeholder="Informe o nome do produto"
                      />
                    </div>
                    <div>
                      <label className={LABEL}>Categoria *</label>
                      <select
                        required
                        disabled={disabled}
                        value={form.categoria_id === "" ? "" : String(form.categoria_id)}
                        onChange={(e) =>
                          set("categoria_id", e.target.value ? Number(e.target.value) : "")
                        }
                        className={ESTOQUE_INPUT_CLASS}
                      >
                        <option value="" disabled>
                          Selecione a categoria
                        </option>
                        {options.map((c) => (
                          <option key={c.value} value={c.value}>
                            {c.label}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className={LABEL}>Marca / fabricante</label>
                      <input
                        disabled={disabled}
                        value={form.marca}
                        onChange={(e) => set("marca", toUpperCase(e.target.value))}
                        className={ESTOQUE_INPUT_CLASS}
                        placeholder="Ex.: laboratório ou marca comercial"
                      />
                      <p className="text-[11px] text-gray-500 mt-1">
                        A empresa da NF-e fica no histórico de compras e no vínculo do fornecedor.
                        A importação XML não preenche este campo automaticamente.
                      </p>
                    </div>
                    <div>
                      <label className={LABEL}>Código de barras / GTIN</label>
                      <input
                        disabled
                        className={`${ESTOQUE_INPUT_CLASS} opacity-70`}
                        placeholder="Informe o código de barras ou GTIN"
                        title="Vinculado via fornecedor / importação XML"
                      />
                      <p className="text-[11px] text-gray-500 mt-1">
                        GTIN e códigos do fornecedor são gerenciados no vínculo e na importação XML.
                      </p>
                    </div>
                  </ClinicaBelezaPanel>

                  <ClinicaBelezaPanel className="order-3 p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
                    <p className={SECTION}>Controle de estoque</p>
                    <div>
                      <label className={LABEL}>Unidade de medida *</label>
                      <EstoqueUnidadeMedidaSelect
                        required
                        disabled={disabled}
                        value={form.unidade_medida}
                        onChange={(u) => set("unidade_medida", u)}
                        bloqueado={isEditing && temMovimentacao}
                        hintBloqueio={
                          isEditing && temMovimentacao
                            ? "Há saldo ou movimentações: a API aceita só aliases equivalentes (ex.: un ↔ unidade). Troca para outra unidade exige conversão controlada."
                            : undefined
                        }
                      />
                    </div>
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className={LABEL}>
                          {isEditing ? "Quantidade atual" : "Quantidade inicial"}
                        </label>
                        <input
                          type="number"
                          min={0}
                          step="0.01"
                          disabled={disabled || isEditing}
                          value={form.quantidade_atual}
                          onChange={(e) => set("quantidade_atual", Number(e.target.value))}
                          className={`${ESTOQUE_INPUT_CLASS} ${isEditing ? "opacity-80" : ""}`}
                          title={
                            isEditing
                              ? "Saldo somente via Entrada/Saída no estoque"
                              : undefined
                          }
                        />
                        {isEditing ? (
                          <p className="text-[11px] text-gray-500 mt-1">
                            O saldo não é alterado neste formulário. Use Entrada ou Saída no estoque.
                          </p>
                        ) : null}
                      </div>
                      {form.tipo_item === "equipamento" ? null : (
                      <div>
                        <label className={LABEL}>Estoque mínimo</label>
                        <input
                          type="number"
                          min={0}
                          step="0.01"
                          disabled={disabled}
                          value={form.quantidade_minima}
                          onChange={(e) => set("quantidade_minima", Number(e.target.value))}
                          className={ESTOQUE_INPUT_CLASS}
                        />
                      </div>
                      )}
                    </div>
                    <div>
                      <label className={LABEL}>Preço de custo unitário</label>
                      <input
                        type="number"
                        step="0.01"
                        min={0}
                        disabled={disabled}
                        value={form.preco_custo}
                        onChange={(e) => set("preco_custo", Number(e.target.value))}
                        className={ESTOQUE_INPUT_CLASS}
                      />
                      <p className="text-[11px] text-gray-500 mt-1">
                        {formatCurrency(form.preco_custo)}
                        {form.tipo_item === "equipamento"
                          ? " Este custo permanece no cadastro original e não entra no valor do estoque de consumo."
                          : ""}
                      </p>
                    </div>
                  </ClinicaBelezaPanel>

                  <ClinicaBelezaPanel className="order-4 p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
                    <p className={SECTION}>{form.tipo_item === "equipamento" ? "Nota de aquisição" : "Lote e rastreabilidade"}</p>
                    <div className={form.tipo_item === "equipamento" ? "" : "grid grid-cols-2 gap-3"}>
                      <div>
                        <label className={LABEL}>Nº da nota fiscal</label>
                        <input
                          disabled={disabled}
                          value={form.numero_nota}
                          onChange={(e) => set("numero_nota", e.target.value)}
                          className={ESTOQUE_INPUT_CLASS}
                          placeholder="Ex.: 12345"
                        />
                      </div>
                      {form.tipo_item === "equipamento" ? null : (
                      <div>
                        <label className={LABEL}>Nº do lote</label>
                        <input
                          disabled={disabled}
                          value={form.lote}
                          onChange={(e) => set("lote", e.target.value)}
                          className={ESTOQUE_INPUT_CLASS}
                          placeholder="Informe o lote"
                        />
                      </div>
                      )}
                    </div>
                    {form.tipo_item === "equipamento" ? (
                      <p className="text-[11px] text-gray-500">
                        Lote e validade não se aplicam ao equipamento. O que já estiver gravado no produto permanece no histórico.
                      </p>
                    ) : (
                    <>
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className={LABEL}>Validade</label>
                        <input
                          type="date"
                          disabled={disabled}
                          value={form.validade}
                          onChange={(e) => set("validade", e.target.value)}
                          className={ESTOQUE_INPUT_CLASS}
                        />
                      </div>
                      <div>
                        <label className={LABEL}>Alerta de validade (dias)</label>
                        <input
                          type="number"
                          min={1}
                          max={365}
                          disabled={disabled}
                          value={form.dias_alerta_validade}
                          onChange={(e) => set("dias_alerta_validade", Number(e.target.value))}
                          className={ESTOQUE_INPUT_CLASS}
                        />
                      </div>
                    </div>
                    <label className="flex items-start gap-2 text-sm text-gray-700 dark:text-gray-300">
                      <input
                        type="checkbox"
                        className="mt-1"
                        disabled={disabled}
                        checked={form.exige_lote}
                        onChange={(e) => set("exige_lote", e.target.checked)}
                      />
                      <span>Exigir lote e validade na entrada</span>
                    </label>
                    </>
                    )}
                  </ClinicaBelezaPanel>

                  <ClinicaBelezaPanel className="order-2 p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
                    <p className={SECTION}>Classificação do produto</p>
                    <fieldset className="space-y-2" disabled={disabled}>
                      <legend className="text-sm font-medium text-gray-800 dark:text-gray-100">
                        Tipo de item
                      </legend>
                      <label className="flex items-start gap-2 text-sm text-gray-700 dark:text-gray-300">
                        <input
                          type="radio"
                          name="tipo_item"
                          className="mt-1"
                          checked={form.tipo_item === "consumo"}
                          onChange={() => set("tipo_item", "consumo")}
                        />
                        <span>Produto de consumo</span>
                      </label>
                      <label className="flex items-start gap-2 text-sm text-gray-700 dark:text-gray-300">
                        <input
                          type="radio"
                          name="tipo_item"
                          className="mt-1"
                          checked={form.tipo_item === "equipamento"}
                          onChange={() => set("tipo_item", "equipamento")}
                        />
                        <span>
                          Equipamento / bem durável
                          <span className="block text-xs text-gray-500">
                            O atendimento registra o uso e não baixa a quantidade.
                          </span>
                        </span>
                      </label>
                    </fieldset>
                    {form.tipo_item === "equipamento" ? (
                      <p className="text-xs text-gray-600 dark:text-gray-300 rounded-lg border border-gray-200 dark:border-neutral-700 px-3 py-2">
                        Neste atendimento o equipamento não perde quantidade. A ficha, com propriedade e série, é cadastrada direto em{" "}
                        <a className="underline" href={`${basePath}/equipamentos${isEditing && produtoId ? `?produto=${produtoId}` : ""}`}>
                          equipamentos
                        </a>
                        , sem criar outro produto.
                      </p>
                    ) : null}
                    <p className="text-sm font-medium text-gray-800 dark:text-gray-100 pt-1">
                      Finalidade do produto
                    </p>
                    <p className="text-xs text-gray-500 dark:text-gray-400 -mt-1">
                      A categoria continua à parte. Pode marcar mais de uma finalidade no mesmo produto.
                      {!isEditing ? " Nenhuma vem selecionada." : ""}
                    </p>
                    <label className="flex items-start gap-2 text-sm text-gray-700 dark:text-gray-300">
                      <input
                        type="checkbox"
                        className="mt-1"
                        disabled={disabled}
                        checked={form.uso_em_procedimentos}
                        onChange={(e) =>
                          setForm((prev) => ({
                            ...prev,
                            uso_em_procedimentos: e.target.checked,
                            finalidade_revisada: true,
                          }))
                        }
                      />
                      <span>
                        Uso em procedimentos
                        <span className="block text-xs text-gray-500">
                          Protocolos e consumo de materiais no atendimento.
                        </span>
                      </span>
                    </label>
                    <label className="flex items-start gap-2 text-sm text-gray-700 dark:text-gray-300">
                      <input
                        type="checkbox"
                        className="mt-1"
                        disabled={disabled}
                        checked={form.uso_interno}
                        onChange={(e) =>
                          setForm((prev) => ({
                            ...prev,
                            uso_interno: e.target.checked,
                            finalidade_revisada: true,
                          }))
                        }
                      />
                      <span>
                        Uso interno da clínica
                        <span className="block text-xs text-gray-500">
                          Saídas de consumo interno, sem venda ao paciente.
                        </span>
                      </span>
                    </label>
                    <label className="flex items-start gap-2 text-sm text-gray-700 dark:text-gray-300">
                      <input
                        type="checkbox"
                        className="mt-1"
                        disabled={disabled}
                        checked={form.vende_ao_cliente}
                        onChange={(e) =>
                          setForm((prev) => ({
                            ...prev,
                            vende_ao_cliente: e.target.checked,
                            finalidade_revisada: true,
                          }))
                        }
                      />
                      <span>
                        Venda ao cliente
                        <span className="block text-xs text-gray-500">
                          Disponível no PDV e como venda no atendimento.
                        </span>
                      </span>
                    </label>
                  </ClinicaBelezaPanel>

                  <ClinicaBelezaPanel className="order-5 lg:col-span-2 p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
                    <p className={SECTION}>Informações fiscais e preço</p>
                    {form.vende_ao_cliente ? (
                      <div className="grid grid-cols-2 gap-3">
                        <div>
                          <label className={LABEL}>Preço de venda</label>
                          <input
                            type="number"
                            step="0.01"
                            min={0}
                            disabled={disabled}
                            value={form.preco_venda}
                            onChange={(e) => set("preco_venda", Number(e.target.value))}
                            className={ESTOQUE_INPUT_CLASS}
                          />
                          <p className="text-[11px] text-gray-500 mt-1">
                            {formatCurrency(form.preco_venda)}
                          </p>
                        </div>
                        <div>
                          <label className={LABEL}>NCM</label>
                          <input
                            inputMode="numeric"
                            maxLength={8}
                            disabled={disabled}
                            value={form.ncm}
                            onChange={(e) =>
                              set("ncm", e.target.value.replace(/\D/g, "").slice(0, 8))
                            }
                            className={ESTOQUE_INPUT_CLASS}
                            placeholder="8 dígitos"
                          />
                        </div>
                      </div>
                    ) : (
                      <div>
                        <label className={LABEL}>NCM (fiscal / NF-e)</label>
                        <input
                          inputMode="numeric"
                          maxLength={8}
                          disabled={disabled}
                          value={form.ncm}
                          onChange={(e) =>
                            set("ncm", e.target.value.replace(/\D/g, "").slice(0, 8))
                          }
                          className={ESTOQUE_INPUT_CLASS}
                          placeholder="Opcional — 8 dígitos"
                        />
                        <p className="text-[11px] text-gray-500 mt-1">
                          Mantido para operações fiscais mesmo sem venda ao cliente.
                        </p>
                      </div>
                    )}
                  </ClinicaBelezaPanel>
                </div>

                {isEditing && produtoId ? (
                  <ClinicaBelezaPanel className="p-4 sm:p-5">
                    <EstoqueProdutoCompras produtoId={produtoId} />
                  </ClinicaBelezaPanel>
                ) : null}
              </>
            )}
          </div>

          <div className="shrink-0 border-t border-gray-200 dark:border-neutral-700 px-4 md:px-6 py-3 flex flex-wrap items-center justify-end gap-3 bg-white dark:bg-neutral-900">
            <button
              type="button"
              onClick={voltar}
              className="px-4 py-2 text-sm rounded-lg border border-gray-300 dark:border-neutral-600 text-gray-700 dark:text-gray-200"
            >
              Cancelar
            </button>
            {!somenteLeitura ? (
              <button
                type="submit"
                disabled={saving || loading}
                className="inline-flex items-center gap-2 px-5 py-2 text-white rounded-lg disabled:opacity-50 font-medium text-sm"
                style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
              >
                {saving ? <Loader2 size={16} className="animate-spin" /> : <Save size={16} />}
                {saving ? "Salvando…" : isEditing ? "Salvar alterações" : "Cadastrar produto"}
              </button>
            ) : null}
          </div>
        </form>
      </ClinicaBelezaPageContent>
    </>
  );
}
