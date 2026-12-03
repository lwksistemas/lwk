"use client";

import { useEffect, useState } from "react";
import { AlertCircle, Loader2, Plus, Trash2, X } from "lucide-react";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api/client";
import type {
  FornecedorItem,
  FornecedorProdutoItem,
  PedidoCompraItem,
} from "@/lib/clinica-beleza-api/client-ops";
import { formatCurrency } from "@/lib/financeiro-helpers";
import { ESTOQUE_INPUT_CLASS, extractEstoqueApiError } from "./estoque-types";
import { abrirPdfPedido, canalResultado, nomeArquivoPedidoPdf, numeroPedidoLabel } from "./pedido-compra-utils";

type Linha = {
  catalogo_id?: number;
  codigo: string;
  nome: string;
  unidade: string;
  quantidade: string;
  preco: string;
};

type PacienteLinha = {
  patient_id?: number;
  nome: string;
  cpf: string;
};

const linhaVazia = (): Linha => ({ codigo: "", nome: "", unidade: "un", quantidade: "1", preco: "0" });

function maskCpf(raw: string): string {
  const d = String(raw || "").replace(/\D/g, "").slice(0, 11);
  return d
    .replace(/(\d{3})(\d)/, "$1.$2")
    .replace(/(\d{3})(\d)/, "$1.$2")
    .replace(/(\d{3})(\d{1,2})$/, "$1-$2");
}

function cpfDigits(raw: string): string {
  return String(raw || "").replace(/\D/g, "");
}

function numeroPedido(raw: string): number {
  const s = String(raw || "").replace("R$", "").trim();
  if (!s) return 0;
  const n = s.includes(",")
    ? Number(s.replace(/\./g, "").replace(",", "."))
    : Number(s);
  return Number.isFinite(n) ? n : 0;
}

export function EstoquePedidoModal({
  open,
  pedidoId,
  onClose,
  onDeleted,
}: {
  open: boolean;
  pedidoId: number | null;
  onClose: () => void;
  onDeleted?: () => void;
}) {
  const [fornecedores, setFornecedores] = useState<FornecedorItem[]>([]);
  const [fornecedorId, setFornecedorId] = useState<number | "">("");
  const [sugestoes, setSugestoes] = useState<FornecedorProdutoItem[]>([]);
  const [busca, setBusca] = useState("");
  const [itens, setItens] = useState<Linha[]>([linhaVazia()]);
  const [pacientes, setPacientes] = useState<PacienteLinha[]>([]);
  const [buscaPaciente, setBuscaPaciente] = useState("");
  const [sugestoesPaciente, setSugestoesPaciente] = useState<{ id: number; nome: string; cpf: string }[]>([]);
  const [nomeLivre, setNomeLivre] = useState("");
  const [cpfLivre, setCpfLivre] = useState("");
  const [obs, setObs] = useState("");
  const [pedido, setPedido] = useState<PedidoCompraItem | null>(null);
  const [profissionais, setProfissionais] = useState<{ id: number; nome: string; conselho?: string }[]>([]);
  const [profissionalId, setProfissionalId] = useState<number | "">("");
  const [error, setError] = useState("");
  const [ok, setOk] = useState("");
  const [saving, setSaving] = useState(false);
  const [mostrarPacientes, setMostrarPacientes] = useState(false);

  useEffect(() => {
    if (!open) return;
    setError("");
    setOk("");
    setProfissionalId("");
    setMostrarPacientes(false);
    void ClinicaBelezaAPI.estoque.fornecedores.list().then(setFornecedores).catch(() => setFornecedores([]));
    void Promise.all([
      ClinicaBelezaAPI.estoque.pedidos.assinantes(),
      ClinicaBelezaAPI.me.get().catch(() => null),
    ]).then(([rows, me]) => {
      const lista = (rows || []).filter((p) => p.nome);
      setProfissionais(lista);
      const meuId = me?.professional_id;
      if (meuId && lista.some((p) => p.id === meuId)) {
        setProfissionalId(meuId);
      } else if (lista.length === 1) {
        setProfissionalId(lista[0].id);
      }
    }).catch(() => setProfissionais([]));
    if (pedidoId) {
      void ClinicaBelezaAPI.estoque.pedidos.get(pedidoId).then((p) => {
        setPedido(p);
        setFornecedorId(p.fornecedor.id);
        setObs(p.observacoes);
        const pacs = (p.pacientes || []).map((row) => ({
          patient_id: row.patient_id ?? undefined,
          nome: row.nome,
          cpf: row.cpf || "",
        }));
        setPacientes(pacs);
        setMostrarPacientes(pacs.length > 0);
        setItens(
          p.itens.map((i) => ({
            catalogo_id: i.catalogo_id ?? undefined,
            codigo: i.codigo,
            nome: i.nome,
            unidade: i.unidade,
            quantidade: i.quantidade,
            preco: i.preco,
          })),
        );
      }).catch((err) => setError(extractEstoqueApiError(err, "Erro ao carregar pedido.")));
    } else {
      setPedido(null);
      setFornecedorId("");
      setObs("");
      setPacientes([]);
      setBuscaPaciente("");
      setSugestoesPaciente([]);
      setNomeLivre("");
      setCpfLivre("");
      setItens([linhaVazia()]);
      setMostrarPacientes(false);
    }
  }, [open, pedidoId]);

  useEffect(() => {
    if (!fornecedorId || busca.trim().length < 1) {
      setSugestoes([]);
      return;
    }
    const t = setTimeout(() => {
      void ClinicaBelezaAPI.estoque.fornecedores.produtos(Number(fornecedorId), busca)
        .then(setSugestoes)
        .catch(() => setSugestoes([]));
    }, 250);
    return () => clearTimeout(t);
  }, [fornecedorId, busca]);

  useEffect(() => {
    if (!open || buscaPaciente.trim().length < 2) {
      setSugestoesPaciente([]);
      return;
    }
    const t = setTimeout(() => {
      void ClinicaBelezaAPI.estoque.pedidos.buscarPacientes(buscaPaciente.trim())
        .then(setSugestoesPaciente)
        .catch(() => setSugestoesPaciente([]));
    }, 250);
    return () => clearTimeout(t);
  }, [open, buscaPaciente]);

  const adicionarPaciente = (row: PacienteLinha) => {
    const nome = row.nome.trim();
    if (!nome) return;
    const cpf = maskCpf(row.cpf || "");
    const digits = cpfDigits(cpf);
    setPacientes((prev) => {
      if (row.patient_id && prev.some((p) => p.patient_id === row.patient_id)) return prev;
      if (digits && prev.some((p) => cpfDigits(p.cpf) === digits)) return prev;
      if (!digits && prev.some((p) => !p.patient_id && p.nome.trim().toLowerCase() === nome.toLowerCase())) return prev;
      return [...prev, { patient_id: row.patient_id, nome, cpf }];
    });
    setBuscaPaciente("");
    setSugestoesPaciente([]);
    setNomeLivre("");
    setCpfLivre("");
  };

  const rascunho = !pedido || pedido.status === "rascunho";
  const totalPedido = itens.reduce(
    (acc, item) => acc + numeroPedido(item.quantidade) * numeroPedido(item.preco),
    0,
  );

  const payload = () => ({
    fornecedor_id: Number(fornecedorId),
    observacoes: obs,
    itens: itens.filter((i) => i.codigo && i.nome).map((i) => ({
      catalogo_id: i.catalogo_id,
      codigo: i.codigo,
      nome: i.nome,
      unidade: i.unidade,
      quantidade: i.quantidade,
      preco: i.preco,
    })),
    pacientes: pacientes.map((p) => ({
      patient_id: p.patient_id,
      nome: p.nome,
      cpf: p.cpf,
    })),
  });

  const salvar = async () => {
    setSaving(true);
    setError("");
    try {
      const p = pedido
        ? await ClinicaBelezaAPI.estoque.pedidos.update(pedido.id, payload())
        : await ClinicaBelezaAPI.estoque.pedidos.create(payload());
      setPedido(p);
      setOk(`Pedido nº ${numeroPedidoLabel(p.numero)} salvo.`);
    } catch (err) {
      setError(extractEstoqueApiError(err, "Erro ao salvar pedido."));
    } finally {
      setSaving(false);
    }
  };

  const assinar = async () => {
    if (!pedido) return;
    if (!profissionalId) {
      setError("Selecione o profissional que assina pela clínica.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      setPedido(await ClinicaBelezaAPI.estoque.pedidos.assinarClinica(pedido.id, Number(profissionalId)));
      setOk("Profissional assinou. Envie o PDF ao fornecedor.");
    } catch (err) {
      setError(extractEstoqueApiError(err, "Erro ao assinar."));
    } finally {
      setSaving(false);
    }
  };

  const excluirPedido = async () => {
    if (!pedido) return;
    const st = (pedido.status || "").toLowerCase();
    if (st === "assinado" || st === "enviado") {
      setError("Pedidos assinados ou enviados não podem ser excluídos.");
      return;
    }
    if (!confirm(`Excluir o pedido nº ${numeroPedidoLabel(pedido.numero)}? Esta ação não pode ser desfeita.`)) return;
    setSaving(true);
    setError("");
    try {
      await ClinicaBelezaAPI.estoque.pedidos.delete(pedido.id);
      onDeleted?.();
      onClose();
    } catch (err) {
      setError(extractEstoqueApiError(err, "Erro ao excluir pedido."));
    } finally {
      setSaving(false);
    }
  };

  const enviarPdf = async (canal: "email" | "whatsapp") => {
    if (!pedido) return;
    setSaving(true);
    setError("");
    try {
      const res = await ClinicaBelezaAPI.estoque.pedidos.enviar(pedido.id, canal);
      setPedido(res.pedido);
      setOk(canalResultado(res, canal));
    } catch (err) {
      setError(extractEstoqueApiError(err, "Erro ao enviar pedido."));
    } finally {
      setSaving(false);
    }
  };

  if (!open) return null;

  const SECTION = "rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900/40 p-4 space-y-3";
  const SECTION_TITLE = "text-sm font-semibold text-[var(--cb-primary,#8B3D52)]";
  const podeExcluir =
    !!pedido && !["assinado", "enviado"].includes((pedido.status || "").toLowerCase());

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <div className="bg-white dark:bg-neutral-900 rounded-xl shadow-xl w-full max-w-4xl max-h-[92vh] flex flex-col">
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200 dark:border-neutral-700">
          <div>
            <h2 className="text-lg font-semibold">
              {pedido ? `Pedido nº ${numeroPedidoLabel(pedido.numero)}` : "Criar pedido"}
            </h2>
            <p className="text-xs text-gray-500 mt-0.5">
              {pedido ? pedido.status_display : "Rascunho — não movimenta o estoque."}
            </p>
          </div>
          <button type="button" onClick={onClose} className="p-1.5 rounded-lg hover:bg-gray-100 dark:hover:bg-neutral-800">
            <X size={20} className="text-gray-500" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto px-6 py-4 space-y-4">
          {error && (
            <div className="p-3 rounded-lg bg-red-50 text-red-600 text-sm flex gap-2">
              <AlertCircle size={16} className="shrink-0 mt-0.5" />
              {error}
            </div>
          )}
          {ok && <div className="p-3 rounded-lg bg-green-50 text-green-700 text-sm">{ok}</div>}

          <section className={SECTION}>
            <h3 className={SECTION_TITLE}>Fornecedor</h3>
            <select
              className={ESTOQUE_INPUT_CLASS}
              value={fornecedorId}
              disabled={!rascunho}
              onChange={(e) => setFornecedorId(e.target.value ? Number(e.target.value) : "")}
            >
              <option value="">Selecione o fornecedor</option>
              {fornecedores.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.nome_fantasia || f.razao_social} — {f.cnpj}
                </option>
              ))}
            </select>
          </section>

          <section className={SECTION}>
            <div className="flex items-center justify-between gap-2">
              <h3 className={SECTION_TITLE}>Pacientes vinculados (opcional)</h3>
              {rascunho && !mostrarPacientes ? (
                <button
                  type="button"
                  onClick={() => setMostrarPacientes(true)}
                  className="text-xs px-2.5 py-1.5 rounded-lg border border-gray-300 dark:border-neutral-600"
                >
                  Incluir pacientes
                </button>
              ) : null}
            </div>
            {!mostrarPacientes ? (
              <p className="text-xs text-gray-500">
                Disponível quando o fornecedor precisar dos nomes. O rascunho não movimenta estoque.
              </p>
            ) : (
              <div className="space-y-2">
                <p className="text-[11px] text-gray-500">
                  Busque no cadastro ou informe nome e CPF.
                </p>
                {rascunho && (
                  <>
                    <div className="relative">
                      <input
                        className={ESTOQUE_INPUT_CLASS}
                        placeholder="Buscar paciente no cadastro (nome ou CPF)"
                        value={buscaPaciente}
                        onChange={(e) => setBuscaPaciente(e.target.value)}
                      />
                      {sugestoesPaciente.length > 0 && (
                        <div className="absolute z-10 mt-1 w-full bg-white dark:bg-neutral-800 border rounded-lg shadow max-h-40 overflow-y-auto">
                          {sugestoesPaciente.map((s) => (
                            <button
                              key={s.id}
                              type="button"
                              className="w-full text-left px-3 py-2 text-sm hover:bg-gray-50 dark:hover:bg-neutral-700"
                              onClick={() => adicionarPaciente({ patient_id: s.id, nome: s.nome, cpf: s.cpf })}
                            >
                              {s.nome}{s.cpf ? ` · CPF ${s.cpf}` : ""}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                    <div className="grid grid-cols-12 gap-2">
                      <input
                        className={`${ESTOQUE_INPUT_CLASS} col-span-6`}
                        placeholder="Nome (digitado)"
                        value={nomeLivre}
                        onChange={(e) => setNomeLivre(e.target.value)}
                      />
                      <input
                        className={`${ESTOQUE_INPUT_CLASS} col-span-4`}
                        placeholder="CPF"
                        value={cpfLivre}
                        onChange={(e) => setCpfLivre(maskCpf(e.target.value))}
                      />
                      <button
                        type="button"
                        disabled={!nomeLivre.trim()}
                        onClick={() => adicionarPaciente({ nome: nomeLivre, cpf: cpfLivre })}
                        className="col-span-2 px-2 py-2 text-sm rounded-lg border disabled:opacity-50"
                      >
                        Incluir
                      </button>
                    </div>
                  </>
                )}
                {pacientes.length === 0 ? (
                  <p className="text-xs text-gray-400">Nenhum paciente neste pedido.</p>
                ) : (
                  <div className="space-y-1">
                    {pacientes.map((p, idx) => (
                      <div
                        key={`${p.patient_id || "livre"}-${p.cpf}-${idx}`}
                        className="flex items-center justify-between gap-2 rounded-lg border border-gray-200 dark:border-neutral-700 px-3 py-2 text-sm"
                      >
                        <span className="min-w-0 truncate">
                          {p.nome}
                          {p.cpf ? ` · CPF ${p.cpf}` : ""}
                          {!p.patient_id && <span className="text-[11px] text-gray-400"> · digitado</span>}
                        </span>
                        {rascunho && (
                          <button
                            type="button"
                            onClick={() => setPacientes((prev) => prev.filter((_, i) => i !== idx))}
                            className="text-gray-400 hover:text-red-500"
                          >
                            <Trash2 size={14} />
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </section>

          <section className={SECTION}>
            <h3 className={SECTION_TITLE}>Produtos do pedido</h3>
            {rascunho && fornecedorId && (
              <div className="relative">
                <input
                  className={ESTOQUE_INPUT_CLASS}
                  placeholder="Buscar código ou nome no catálogo do fornecedor"
                  value={busca}
                  onChange={(e) => setBusca(e.target.value)}
                />
                {sugestoes.length > 0 && (
                  <div className="absolute z-10 mt-1 w-full bg-white dark:bg-neutral-800 border rounded-lg shadow max-h-40 overflow-y-auto">
                    {sugestoes.map((s) => (
                      <button
                        key={s.id}
                        type="button"
                        className="w-full text-left px-3 py-2 text-sm hover:bg-gray-50 dark:hover:bg-neutral-700"
                        onClick={() => {
                          setItens((prev) => [
                            ...prev.filter((i) => i.codigo || i.nome),
                            {
                              catalogo_id: s.id,
                              codigo: s.codigo,
                              nome: s.nome,
                              unidade: s.unidade,
                              quantidade: "1",
                              preco: s.preco_ref,
                            },
                          ]);
                          setBusca("");
                          setSugestoes([]);
                        }}
                      >
                        {s.codigo} — {s.nome}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}
            <div className="space-y-2">
              <div className="hidden sm:grid grid-cols-12 gap-2 text-[11px] text-gray-500 px-0.5">
                <span className="col-span-2">Código</span>
                <span className="col-span-5">Produto</span>
                <span className="col-span-1">Qtd</span>
                <span className="col-span-2">Preço</span>
                <span className="col-span-1 text-right">Subtotal</span>
              </div>
              {itens.map((item, idx) => {
                const subtotal = numeroPedido(item.quantidade) * numeroPedido(item.preco);
                return (
                  <div key={idx} className="grid grid-cols-12 gap-2 items-center">
                    <input
                      className={`${ESTOQUE_INPUT_CLASS} col-span-4 sm:col-span-2`}
                      placeholder="Código"
                      disabled={!rascunho}
                      value={item.codigo}
                      onChange={(e) =>
                        setItens((p) => p.map((x, i) => (i === idx ? { ...x, codigo: e.target.value } : x)))
                      }
                    />
                    <input
                      className={`${ESTOQUE_INPUT_CLASS} col-span-8 sm:col-span-5`}
                      placeholder="Nome do produto"
                      disabled={!rascunho}
                      value={item.nome}
                      onChange={(e) =>
                        setItens((p) => p.map((x, i) => (i === idx ? { ...x, nome: e.target.value } : x)))
                      }
                    />
                    <input
                      className={`${ESTOQUE_INPUT_CLASS} col-span-3 sm:col-span-1`}
                      placeholder="Qtd"
                      disabled={!rascunho}
                      value={item.quantidade}
                      onChange={(e) =>
                        setItens((p) =>
                          p.map((x, i) => (i === idx ? { ...x, quantidade: e.target.value } : x)),
                        )
                      }
                    />
                    <input
                      className={`${ESTOQUE_INPUT_CLASS} col-span-4 sm:col-span-2`}
                      placeholder="Preço"
                      disabled={!rascunho}
                      value={item.preco}
                      onChange={(e) =>
                        setItens((p) => p.map((x, i) => (i === idx ? { ...x, preco: e.target.value } : x)))
                      }
                    />
                    <div className="col-span-4 sm:col-span-1 text-right text-sm font-medium whitespace-nowrap">
                      {formatCurrency(subtotal)}
                    </div>
                    {rascunho && (
                      <button
                        type="button"
                        onClick={() => setItens((p) => p.filter((_, i) => i !== idx))}
                        className="col-span-1 text-gray-400 hover:text-red-500 justify-self-end"
                      >
                        <Trash2 size={16} />
                      </button>
                    )}
                  </div>
                );
              })}
              {rascunho && (
                <button
                  type="button"
                  onClick={() => setItens((p) => [...p, linhaVazia()])}
                  className="text-sm inline-flex items-center gap-1 text-gray-600"
                >
                  <Plus size={14} /> Item
                </button>
              )}
            </div>
          </section>

          <section className={SECTION}>
            <h3 className={SECTION_TITLE}>Observações</h3>
            <textarea
              className={ESTOQUE_INPUT_CLASS}
              rows={2}
              placeholder="Observações do pedido"
              disabled={!rascunho}
              value={obs}
              onChange={(e) => setObs(e.target.value)}
            />
          </section>

          <section className={SECTION}>
            <h3 className={SECTION_TITLE}>Resumo financeiro</h3>
            <div className="flex justify-between items-center text-sm">
              <span className="text-gray-600 dark:text-gray-400">
                {itens.filter((i) => i.codigo || i.nome).length} item(ns)
              </span>
              <span className="text-base font-semibold" style={{ color: "var(--cb-primary, #8B3D52)" }}>
                Total {formatCurrency(totalPedido)}
              </span>
            </div>
          </section>

          {pedido && (
            <div className="text-xs text-gray-600 dark:text-gray-400 space-y-1">
              <p>
                Profissional:{" "}
                {pedido.assinaturas.clinica.assinado
                  ? `assinado por ${pedido.assinaturas.clinica.nome}${pedido.assinaturas.clinica.cpf ? ` · CPF ${pedido.assinaturas.clinica.cpf}` : ""}${pedido.assinaturas.clinica.conselho ? ` · ${pedido.assinaturas.clinica.conselho}` : ""}`
                  : "pendente"}
              </p>
              <p>Fornecedor: recebe o PDF assinado para processar o pedido.</p>
            </div>
          )}

          {pedido && !pedido.assinaturas.clinica.assinado && pedido.status !== "cancelado" && (
            <div className="space-y-1">
              <label className="text-xs text-gray-500">Quem assina pela clínica</label>
              <div className="flex gap-2">
                <select
                  className={ESTOQUE_INPUT_CLASS}
                  value={profissionalId}
                  onChange={(e) => setProfissionalId(e.target.value ? Number(e.target.value) : "")}
                >
                  <option value="">Selecione o profissional</option>
                  {profissionais.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.conselho ? `${p.nome} — ${p.conselho}` : p.nome}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  disabled={saving || !profissionalId}
                  onClick={() => void assinar()}
                  className="px-3 py-2 text-sm rounded-lg text-white whitespace-nowrap disabled:opacity-50"
                  style={{ background: "var(--cb-primary, #8B3D52)" }}
                >
                  Assinar
                </button>
              </div>
              {profissionais.length === 0 && (
                <p className="text-xs text-gray-500">Nenhum profissional ativo. Cadastre em Profissionais.</p>
              )}
            </div>
          )}

          {pedido?.pode_enviar_pdf && (
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => {
                  const fornSel = fornecedores.find((f) => f.id === Number(fornecedorId));
                  const nome = nomeArquivoPedidoPdf({
                    numero: pedido.numero,
                    fornecedor: pedido.fornecedor || fornSel,
                  });
                  void abrirPdfPedido(pedido.id, nome)
                    .then((salvo) => setOk(`PDF salvo: ${salvo}`))
                    .catch((e) => setError(String(e.message || e)));
                }}
                className="px-3 py-2 text-sm rounded-lg border"
              >
                Visualizar / imprimir
              </button>
              <button type="button" disabled={saving} onClick={() => void enviarPdf("email")} className="px-3 py-2 text-sm rounded-lg border">
                E-mail
              </button>
              <button type="button" disabled={saving} onClick={() => void enviarPdf("whatsapp")} className="px-3 py-2 text-sm rounded-lg border">
                WhatsApp
              </button>
            </div>
          )}
        </div>
        <div className="px-6 py-3 border-t flex justify-between gap-2">
          <div className="flex gap-2">
            <button type="button" onClick={onClose} className="px-3 py-2 text-sm rounded-lg border">Fechar</button>
            {pedido && podeExcluir && (
              <button
                type="button"
                disabled={saving}
                onClick={() => void excluirPedido()}
                className="inline-flex items-center gap-1.5 px-3 py-2 text-sm rounded-lg border border-red-200 text-red-600 hover:bg-red-50 disabled:opacity-50"
              >
                <Trash2 size={14} />
                Excluir
              </button>
            )}
          </div>
          {rascunho && (
            <button
              type="button"
              disabled={saving || !fornecedorId}
              onClick={() => void salvar()}
              className="inline-flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg text-white disabled:opacity-50"
              style={{ background: "var(--cb-primary, #8B3D52)" }}
            >
              {saving && <Loader2 size={16} className="animate-spin" />}
              Salvar rascunho
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
