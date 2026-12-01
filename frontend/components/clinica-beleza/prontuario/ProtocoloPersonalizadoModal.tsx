"use client";

import { useEffect, useMemo, useState } from "react";
import { X } from "lucide-react";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api";
import { formatApiErrorBody } from "@/lib/api-errors";
import { formatCurrency } from "@/lib/financeiro-helpers";
import { useToast } from "@/components/ui/Toast";
import { PROTOCOLO_FORM_FIELDS_RIGHT } from "@/components/clinica-beleza/protocolos-page/protocolos-page-types";
import { precoDaPromocao } from "@/components/clinica-beleza/protocolos-page/protocolos-page-utils";
import {
  montarResumoFinanceiroProtocoloForm,
  rotuloSituacaoProtocolo,
  type DescontoTipo,
} from "./protocolo-personalizado-utils";
import { useParams, useRouter } from "next/navigation";

interface Opcao {
  id: number;
  nome: string;
}

interface ProcedimentoOpcao extends Opcao {
  preco: string;
  categoria: string;
  categoria_nome: string;
}

interface ProdutoOpcao extends Opcao {
  unidade_medida: string;
  categoria: string;
  categoria_nome: string;
}

interface CategoriaOpcao {
  slug: string;
  nome: string;
}

interface OpcoesProtocolo {
  locais: Opcao[];
  procedimentos: ProcedimentoOpcao[];
  produtos: ProdutoOpcao[];
}

interface ProcedimentoEscolhido extends ProcedimentoOpcao {
  desconto_tipo: DescontoTipo;
  desconto_valor: string;
}

interface ProtocoloSalvo {
  id: number;
  nome: string;
  sessoes: number;
  intervalo_quantidade: number;
  intervalo_unidade: string;
  tempo_minutos: number;
  materiais_necessarios?: string;
  preparacao?: string;
  execucao?: string;
  pos_procedimento?: string;
  contraindicacoes?: string;
  cuidados_especiais?: string;
  desconto_escopo?: "total" | "individual";
  desconto_tipo: DescontoTipo;
  desconto_valor: string;
  valor_total: string;
  valor_recebido?: string;
  saldo?: string;
  na_agenda: number;
  sessoes_realizadas?: number;
  sessoes_agendadas?: number;
  sessoes_restantes?: number;
  progresso_percentual?: number;
  situacao?: string;
  created_at?: string | null;
  profissional_nome?: string;
  proxima_sessao?: { data?: string | null; sessao_numero?: number | null } | null;
  pode_editar: boolean;
  pode_excluir: boolean;
  pode_reagendar?: boolean;
  procedimentos: ProcedimentoEscolhido[];
  produtos: ProdutoEscolhido[];
}

interface ProdutoEscolhido {
  produto_id: number;
  nome: string;
  quantidade: string;
  unidade: string;
}

interface ProtocoloPersonalizadoModalProps {
  patientId: number;
  onClose: () => void;
}

const ETAPAS_VAZIAS = {
  materiais_necessarios: "",
  preparacao: "",
  execucao: "",
  pos_procedimento: "",
  contraindicacoes: "",
  cuidados_especiais: "",
};

const CAMPO = "w-full min-w-0 border border-gray-300 dark:border-neutral-600 rounded-lg px-3 py-2 text-sm bg-white dark:bg-neutral-900";
const SECAO = "text-sm font-semibold text-gray-800 dark:text-gray-200 border-b border-gray-100 dark:border-neutral-700 pb-2";

function categoriasDe(itens: Array<{ categoria: string; categoria_nome: string }>): CategoriaOpcao[] {
  const mapa = new Map<string, string>();
  for (const item of itens) {
    if (!mapa.has(item.categoria)) mapa.set(item.categoria, item.categoria_nome || item.categoria);
  }
  return [...mapa.entries()]
    .map(([slug, nome]) => ({ slug, nome }))
    .sort((a, b) => a.nome.localeCompare(b.nome, "pt-BR"));
}

export function ProtocoloPersonalizadoModal({ patientId, onClose }: ProtocoloPersonalizadoModalProps) {
  const toast = useToast();
  const router = useRouter();
  const params = useParams();
  const slug = typeof params?.slug === "string" ? params.slug : "";
  const [opcoes, setOpcoes] = useState<OpcoesProtocolo | null>(null);
  const [salvos, setSalvos] = useState<ProtocoloSalvo[]>([]);
  const [editandoId, setEditandoId] = useState<number | null>(null);
  const [somenteLeitura, setSomenteLeitura] = useState(false);
  const [criandoNovo, setCriandoNovo] = useState(false);
  const [carregando, setCarregando] = useState(true);
  const [salvando, setSalvando] = useState(false);
  const [excluindoId, setExcluindoId] = useState<number | null>(null);
  const [erro, setErro] = useState("");
  const [categoriaProcedimento, setCategoriaProcedimento] = useState("");
  const [procedimentoId, setProcedimentoId] = useState("");
  const [escolhidos, setEscolhidos] = useState<ProcedimentoEscolhido[]>([]);
  const [descontoEscopo, setDescontoEscopo] = useState<"total" | "individual">("total");
  const [categoriaProduto, setCategoriaProduto] = useState("");
  const [produtoId, setProdutoId] = useState("");
  const [quantidade, setQuantidade] = useState("1");
  const [erroProduto, setErroProduto] = useState("");
  const [produtos, setProdutos] = useState<ProdutoEscolhido[]>([]);
  const [descontoTipo, setDescontoTipo] = useState<DescontoTipo>("percentual");
  const [descontoValor, setDescontoValor] = useState("0");
  const [sessoes, setSessoes] = useState("4");
  const [intervalo, setIntervalo] = useState("15");
  const [unidade, setUnidade] = useState("dias");
  const [tempo, setTempo] = useState("40");
  const [nome, setNome] = useState("");
  const [etapas, setEtapas] = useState(ETAPAS_VAZIAS);

  const carregarSalvos = async () => {
    const lista = await ClinicaBelezaAPI.get<ProtocoloSalvo[]>(
      `/protocolos/personalizados/?patient=${patientId}`,
    );
    setSalvos(Array.isArray(lista) ? lista : []);
  };

  useEffect(() => {
    let ativo = true;
    Promise.all([
      ClinicaBelezaAPI.get<OpcoesProtocolo>(
        `/protocolos/personalizados/opcoes/?patient=${patientId}`,
      ),
      ClinicaBelezaAPI.get<ProtocoloSalvo[]>(
        `/protocolos/personalizados/?patient=${patientId}`,
      ),
    ])
      .then(([opcoesData, lista]) => {
        if (!ativo) return;
        setOpcoes(opcoesData);
        setSalvos(Array.isArray(lista) ? lista : []);
      })
      .catch((err) => {
        if (ativo) setErro(formatApiErrorBody(err) || "Não foi possível carregar os procedimentos.");
      })
      .finally(() => {
        if (ativo) setCarregando(false);
      });
    return () => {
      ativo = false;
    };
  }, [patientId]);

  const limparFormulario = () => {
    setEditandoId(null);
    setSomenteLeitura(false);
    setCriandoNovo(false);
    setEscolhidos([]);
    setProdutos([]);
    setDescontoEscopo("total");
    setDescontoTipo("percentual");
    setDescontoValor("0");
    setSessoes("4");
    setIntervalo("15");
    setUnidade("dias");
    setTempo("40");
    setNome("");
    setEtapas(ETAPAS_VAZIAS);
    setCategoriaProcedimento("");
    setProcedimentoId("");
    setCategoriaProduto("");
    setProdutoId("");
    setQuantidade("1");
    setErro("");
  };

  const preencherFormulario = (item: ProtocoloSalvo) => {
    setEscolhidos(item.procedimentos.map((procedimento) => ({
      ...procedimento,
      desconto_tipo: procedimento.desconto_tipo === "fixo" ? "fixo" : "percentual",
      desconto_valor: procedimento.desconto_valor || "0",
    })));
    setProdutos(item.produtos);
    setDescontoEscopo(item.desconto_escopo === "individual" ? "individual" : "total");
    setDescontoTipo(item.desconto_tipo === "fixo" ? "fixo" : "percentual");
    setDescontoValor(item.desconto_valor);
    setSessoes(String(item.sessoes));
    setIntervalo(String(item.intervalo_quantidade));
    setUnidade(item.intervalo_unidade || "dias");
    setTempo(String(item.tempo_minutos));
    setNome(item.nome === "Protocolo personalizado" ? "" : item.nome);
    setEtapas({
      materiais_necessarios: item.materiais_necessarios || "",
      preparacao: item.preparacao || "",
      execucao: item.execucao || "",
      pos_procedimento: item.pos_procedimento || "",
      contraindicacoes: item.contraindicacoes || "",
      cuidados_especiais: item.cuidados_especiais || "",
    });
  };

  const visualizar = (item: ProtocoloSalvo) => {
    setErro("");
    setCriandoNovo(false);
    setSomenteLeitura(true);
    setEditandoId(item.id);
    preencherFormulario(item);
  };

  const editar = (item: ProtocoloSalvo) => {
    if (!item.pode_editar) {
      setErro("Este protocolo já está na agenda. Exclua o pacote para tirar as sessões que ainda não foram atendidas.");
      return;
    }
    setErro("");
    setCriandoNovo(false);
    setSomenteLeitura(false);
    setEditandoId(item.id);
    preencherFormulario(item);
  };

  const iniciarNovo = () => {
    limparFormulario();
    setCriandoNovo(true);
  };

  const excluir = async (item: ProtocoloSalvo) => {
    if (!item.pode_excluir) {
      setErro("Este protocolo já teve sessão com a cliente presente ou pagamento. Ele permanece no prontuário.");
      return;
    }
    const aviso = item.na_agenda > 0
      ? `Excluir "${item.nome}"? As ${item.na_agenda} sessões que ainda não foram atendidas saem da agenda.`
      : `Excluir "${item.nome}"?`;
    if (!window.confirm(aviso)) return;
    setErro("");
    setExcluindoId(item.id);
    try {
      await ClinicaBelezaAPI.delete(`/protocolos/personalizados/${item.id}/`);
      if (editandoId === item.id) limparFormulario();
      await carregarSalvos();
      toast.success("Protocolo excluído.");
    } catch (err) {
      setErro(formatApiErrorBody(err) || "Não foi possível excluir o protocolo.");
    } finally {
      setExcluindoId(null);
    }
  };

  const conta = precoDaPromocao(
    escolhidos.map((item) => ({
      preco: Number(item.preco) || 0,
      desconto_tipo: item.desconto_tipo,
      desconto_valor: Number(String(item.desconto_valor).replace(",", ".")) || 0,
    })),
    descontoEscopo,
    descontoTipo,
    Number(String(descontoValor).replace(",", ".")) || 0,
  );
  const resumoFinanceiro = montarResumoFinanceiroProtocoloForm(conta, sessoes);

  const irParaAgenda = () => {
    onClose();
    if (slug) router.push(`/loja/${slug}/clinica-beleza/agenda`);
  };

  const procedimentosClinica = useMemo(
    () => (opcoes?.procedimentos ?? []).filter((item) => item.categoria !== "protocolo"),
    [opcoes],
  );
  const categoriasProcedimento = useMemo(
    () => categoriasDe(procedimentosClinica),
    [procedimentosClinica],
  );
  const procedimentosDaCategoria = useMemo(
    () =>
      procedimentosClinica.filter(
        (item) => item.categoria === categoriaProcedimento && !escolhidos.some((escolhido) => escolhido.id === item.id),
      ),
    [procedimentosClinica, categoriaProcedimento, escolhidos],
  );
  const categoriasProduto = useMemo(
    () => categoriasDe(opcoes?.produtos ?? []),
    [opcoes],
  );
  const produtosDaCategoria = useMemo(
    () =>
      (opcoes?.produtos ?? []).filter(
        (item) => item.categoria === categoriaProduto && !produtos.some((escolhido) => escolhido.produto_id === item.id),
      ),
    [opcoes, categoriaProduto, produtos],
  );

  const adicionarProcedimento = () => {
    if (!categoriaProcedimento) {
      setErro("Escolha a categoria do procedimento.");
      return;
    }
    const item = procedimentosDaCategoria.find((p) => String(p.id) === procedimentoId);
    if (!item) {
      setErro("Escolha o procedimento.");
      return;
    }
    if (escolhidos.some((p) => p.id === item.id)) {
      setErro("Este procedimento já está no protocolo.");
      return;
    }
    setErro("");
    setEscolhidos((lista) => [...lista, { ...item, desconto_tipo: "percentual", desconto_valor: "0" }]);
    setProcedimentoId("");
  };

  const adicionarProduto = () => {
    if (!categoriaProduto) {
      setErroProduto("Escolha a categoria do produto.");
      return;
    }
    const item = produtosDaCategoria.find((p) => String(p.id) === produtoId);
    if (!item) {
      setErroProduto("Escolha o produto.");
      return;
    }
    const qtd = quantidade.replace(",", ".").trim();
    const numero = Number(qtd);
    if (!qtd || !Number.isFinite(numero) || numero <= 0) {
      setErroProduto("Informe uma quantidade maior que zero.");
      return;
    }
    setProdutos((lista) => [
      ...lista,
      { produto_id: item.id, nome: item.nome, quantidade: qtd, unidade: item.unidade_medida },
    ]);
    setProdutoId("");
    setQuantidade("1");
    setErroProduto("");
  };

  const mostrarFormulario = salvos.length === 0 || editandoId !== null || criandoNovo;
  const formularioBloqueado = somenteLeitura;

  const salvar = async () => {
    setErro("");
    setSalvando(true);
    const corpo = {
      procedimentos: escolhidos.map((item) => ({
        procedure: item.id,
        desconto_tipo: descontoEscopo === "individual" ? item.desconto_tipo : "",
        desconto_valor: descontoEscopo === "individual" ? item.desconto_valor || "0" : "0",
      })),
      produtos: produtos.map((item) => ({
        produto_id: item.produto_id,
        quantidade: item.quantidade,
      })),
      desconto_escopo: descontoEscopo,
      desconto_tipo: descontoTipo,
      desconto_valor: descontoValor || "0",
      sessoes: Number(sessoes),
      intervalo_quantidade: Number(intervalo),
      intervalo_unidade: unidade,
      tempo_minutos: Number(tempo),
      nome,
      ...etapas,
    };
    try {
      if (editandoId) {
        await ClinicaBelezaAPI.patch(`/protocolos/personalizados/${editandoId}/`, corpo);
        toast.success("Protocolo atualizado.");
      } else {
        await ClinicaBelezaAPI.post("/protocolos/personalizados/", { patient: patientId, ...corpo });
        toast.success("Protocolo salvo. A secretaria agenda e escolhe a profissional.");
      }
      limparFormulario();
      await carregarSalvos();
    } catch (err) {
      setErro(formatApiErrorBody(err) || "Não foi possível salvar o protocolo.");
    } finally {
      setSalvando(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-3 sm:p-4" onClick={onClose}>
      <div
        className={`bg-white dark:bg-neutral-800 rounded-2xl shadow-2xl max-h-[min(88vh,820px)] min-h-0 flex flex-col overflow-hidden ${mostrarFormulario ? "w-[min(96vw,1280px)]" : "w-[min(96vw,720px)]"}`}
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby="protocolo-personalizado-titulo"
      >
        <div className="shrink-0 flex items-start justify-between gap-3 px-5 py-3.5 border-b border-gray-200 dark:border-neutral-700">
          <div className="min-w-0">
            <h3 id="protocolo-personalizado-titulo" className="text-lg font-semibold text-gray-900 dark:text-white">
              Protocolo personalizado
            </h3>
            <p className="text-sm text-gray-500 mt-0.5">
              Crie um plano de tratamento exclusivo para o paciente, definindo procedimentos, sessões,
              produtos e condições comerciais.
            </p>
          </div>
          <button type="button" onClick={onClose} className="p-1.5 rounded-lg text-gray-500" aria-label="Fechar">
            <X size={18} />
          </button>
        </div>

        <div className="flex-1 min-h-0 min-w-0 overflow-y-auto overflow-x-hidden p-5 space-y-4">
          {carregando ? (
            <p className="text-sm text-gray-500">Carregando procedimentos...</p>
          ) : (
            <>
              <div className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-sm font-medium text-gray-900 dark:text-white">Protocolos do paciente</p>
                  {salvos.length > 0 && !criandoNovo && editandoId === null ? (
                    <button
                      type="button"
                      onClick={iniciarNovo}
                      className="rounded-lg border border-gray-300 px-2.5 py-1 text-xs dark:border-neutral-600"
                    >
                      Novo protocolo
                    </button>
                  ) : null}
                </div>
                {salvos.length === 0 ? (
                  <p className="text-sm text-gray-500">Nenhum protocolo personalizado ainda.</p>
                ) : (
                  salvos.map((item) => {
                    const realizadas = item.sessoes_realizadas ?? 0;
                    const restantes = item.sessoes_restantes ?? Math.max(0, item.sessoes - realizadas);
                    const progresso = item.progresso_percentual ?? 0;
                    const situacao = rotuloSituacaoProtocolo(item.situacao || "aguardando_inicio");
                    const proxima = item.proxima_sessao?.data
                      ? new Date(item.proxima_sessao.data).toLocaleString("pt-BR", {
                          day: "2-digit",
                          month: "2-digit",
                          year: "numeric",
                          hour: "2-digit",
                          minute: "2-digit",
                        })
                      : null;
                    return (
                      <div
                        key={item.id}
                        className="rounded-xl border border-gray-200 px-3 py-2.5 dark:border-neutral-700"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="min-w-0 flex-1 text-sm">
                            <div className="flex flex-wrap items-center gap-2">
                              <p className="font-semibold break-words text-gray-900 dark:text-gray-50">{item.nome}</p>
                              <span className="rounded-full bg-gray-100 px-2 py-0.5 text-[11px] font-medium text-gray-600 dark:bg-neutral-800 dark:text-gray-300">
                                {situacao}
                              </span>
                            </div>
                            <p className="mt-0.5 text-xs text-gray-500">
                              {item.created_at
                                ? `Cadastro ${new Date(item.created_at).toLocaleDateString("pt-BR")}`
                                : null}
                              {item.profissional_nome ? ` · ${item.profissional_nome}` : ""}
                            </p>
                            <div className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-xs text-gray-600 dark:text-gray-300 sm:grid-cols-4">
                              <span>Total {item.sessoes}</span>
                              <span>Feitas {realizadas}</span>
                              <span>Agenda {item.sessoes_agendadas ?? item.na_agenda}</span>
                              <span>Restam {restantes}</span>
                              <span>Contratado {formatCurrency(item.valor_total)}</span>
                              <span>Recebido {formatCurrency(item.valor_recebido || 0)}</span>
                              <span>Saldo {formatCurrency(item.saldo || item.valor_total)}</span>
                              <span>{proxima ? `Próxima ${proxima}` : "Sem próxima sessão"}</span>
                            </div>
                            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-gray-100 dark:bg-neutral-800">
                              <div
                                className="h-full rounded-full transition-all"
                                style={{
                                  width: `${Math.min(100, progresso)}%`,
                                  backgroundColor: "var(--cb-primary)",
                                }}
                              />
                            </div>
                          </div>
                          <div className="flex shrink-0 flex-wrap gap-1.5">
                            <button
                              type="button"
                              onClick={() => visualizar(item)}
                              className="rounded-lg border border-gray-300 px-2.5 py-1 text-xs dark:border-neutral-600"
                            >
                              Visão
                            </button>
                            <button
                              type="button"
                              onClick={() => editar(item)}
                              disabled={!item.pode_editar}
                              title={item.pode_editar ? "Editar" : "Já está na agenda"}
                              className="rounded-lg border border-gray-300 px-2.5 py-1 text-xs disabled:opacity-40 dark:border-neutral-600"
                            >
                              Editar
                            </button>
                            {item.pode_reagendar || item.na_agenda === 0 ? (
                              <button
                                type="button"
                                onClick={irParaAgenda}
                                className="rounded-lg border border-gray-300 px-2.5 py-1 text-xs dark:border-neutral-600"
                              >
                                Agendar
                              </button>
                            ) : null}
                            <button
                              type="button"
                              onClick={() => void excluir(item)}
                              disabled={!item.pode_excluir || excluindoId === item.id}
                              title={item.pode_excluir ? "Excluir" : "Já teve atendimento ou pagamento"}
                              className="rounded-lg border border-red-300 px-2.5 py-1 text-xs text-red-600 disabled:opacity-40 dark:border-red-800"
                            >
                              {excluindoId === item.id ? "Excluindo..." : "Excluir"}
                            </button>
                          </div>
                        </div>
                      </div>
                    );
                  })
                )}
              </div>
              {mostrarFormulario ? (
              <fieldset disabled={formularioBloqueado} className="min-w-0 border-0 p-0 m-0 disabled:opacity-90">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-x-8 gap-y-4 items-start">
              <div className="space-y-4 min-w-0">
              <div className="space-y-4 border-t border-gray-200 dark:border-neutral-700 pt-4">
                <p className={SECAO}>
                  {somenteLeitura
                    ? "Visão do protocolo"
                    : editandoId
                      ? "Editar protocolo"
                      : "Dados do protocolo"}
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-[minmax(0,1fr)_8rem] gap-3">
                  <label className="text-sm block min-w-0">
                    Nome do protocolo *
                    <input value={nome} onChange={(e) => setNome(e.target.value)} placeholder="Protocolo personalizado" className={`${CAMPO} mt-1`} />
                  </label>
                  <label className="text-sm block min-w-0">
                    Tempo estimado (min) *
                    <input value={tempo} onChange={(e) => setTempo(e.target.value)} className={`${CAMPO} mt-1`} inputMode="numeric" />
                  </label>
                </div>
                <p className="text-xs text-gray-500">
                  Protocolo exclusivo deste paciente. Ele é diferente do protocolo global da clínica.
                </p>
              </div>
              <div className="space-y-4 border-t border-gray-200 dark:border-neutral-700 pt-4">
                <p className={SECAO}>Condições comerciais</p>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <label className="text-sm min-w-0">Sessões *
                    <input value={sessoes} onChange={(e) => setSessoes(e.target.value)} className={`${CAMPO} mt-1`} inputMode="numeric" />
                  </label>
                  <label className="text-sm min-w-0">Intervalo entre sessões *
                    <input value={intervalo} onChange={(e) => setIntervalo(e.target.value)} className={`${CAMPO} mt-1`} inputMode="numeric" />
                  </label>
                  <label className="text-sm min-w-0">Unidade *
                    <select value={unidade} onChange={(e) => setUnidade(e.target.value)} className={`${CAMPO} mt-1`}>
                      <option value="dias">Dias</option>
                      <option value="semanas">Semanas</option>
                      <option value="meses">Meses</option>
                    </select>
                  </label>
                </div>
                <p className="text-xs text-gray-500">
                  O intervalo é entre uma sessão e a outra. Na agenda, a secretaria escolhe o tipo Protocolo, a profissional, o local e a primeira sessão. Depois de Cliente presente, o recebimento escolhe o valor total com desconto ou o parcelamento por sessão.
                </p>
              </div>
              </div>
              <div className="space-y-4 min-w-0 border-t border-gray-200 dark:border-neutral-700 pt-4">
                <p className={SECAO}>Procedimentos do protocolo</p>
                <p className="text-xs text-gray-500">
                  Inclua os procedimentos já cadastrados. O valor cobrado é a soma deles, com o desconto abaixo. O preço segue o convênio do paciente.
                </p>
              <div className="grid grid-cols-1 sm:grid-cols-[minmax(0,11rem)_minmax(0,1fr)_auto] gap-2 min-w-0">
                <select
                  value={categoriaProcedimento}
                  onChange={(e) => {
                    setCategoriaProcedimento(e.target.value);
                    setProcedimentoId("");
                    setErro("");
                  }}
                  className={CAMPO}
                  aria-label="Categoria do procedimento"
                >
                  <option value="">Categoria</option>
                  {categoriasProcedimento.map((item) => (
                    <option key={item.slug} value={item.slug}>{item.nome}</option>
                  ))}
                </select>
                <select
                  value={procedimentoId}
                  onChange={(e) => {
                    setProcedimentoId(e.target.value);
                    setErro("");
                  }}
                  disabled={!categoriaProcedimento}
                  className={CAMPO}
                  aria-label="Procedimento"
                >
                  <option value="">{categoriaProcedimento ? "Procedimento" : "Escolha a categoria"}</option>
                  {procedimentosDaCategoria.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.nome} — {formatCurrency(item.preco)}
                    </option>
                  ))}
                </select>
                <button type="button" onClick={adicionarProcedimento} className="px-3 py-2 text-sm rounded-lg border shrink-0">
                  Incluir
                </button>
              </div>
              {escolhidos.length > 0 ? (
                <div className="space-y-2">
                  <label className="text-sm block">
                    Desconto
                    <select
                      value={descontoEscopo}
                      onChange={(e) => setDescontoEscopo(e.target.value as "total" | "individual")}
                      className={`${CAMPO} mt-1 max-w-sm`}
                    >
                      <option value="total">No total dos procedimentos</option>
                      <option value="individual">Em cada procedimento</option>
                    </select>
                  </label>
                  {escolhidos.map((item) => (
                    <div
                      key={item.id}
                      className="grid grid-cols-1 sm:grid-cols-[minmax(0,1fr)_9rem_7rem_auto] gap-2 items-center"
                    >
                      <span className="text-sm min-w-0 break-words">
                        {item.nome}
                        <span className="text-gray-500"> · {formatCurrency(item.preco)}</span>
                      </span>
                      {descontoEscopo === "individual" ? (
                        <>
                          <select
                            value={item.desconto_tipo}
                            aria-label={`Tipo de desconto de ${item.nome}`}
                            onChange={(e) =>
                              setEscolhidos((lista) =>
                                lista.map((atual) =>
                                  atual.id === item.id
                                    ? { ...atual, desconto_tipo: e.target.value as DescontoTipo }
                                    : atual,
                                ),
                              )
                            }
                            className={CAMPO}
                          >
                            <option value="percentual">Porcentagem</option>
                            <option value="fixo">Valor fixo (R$)</option>
                          </select>
                          <input
                            value={item.desconto_valor}
                            aria-label={`Desconto de ${item.nome}`}
                            onChange={(e) =>
                              setEscolhidos((lista) =>
                                lista.map((atual) =>
                                  atual.id === item.id ? { ...atual, desconto_valor: e.target.value } : atual,
                                ),
                              )
                            }
                            className={CAMPO}
                            inputMode="decimal"
                          />
                        </>
                      ) : (
                        <span className="hidden sm:block" />
                      )}
                      <button
                        type="button"
                        className="text-sm text-red-600"
                        onClick={() => setEscolhidos((lista) => lista.filter((p) => p.id !== item.id))}
                      >
                        Remover
                      </button>
                    </div>
                  ))}
                  {descontoEscopo === "total" ? (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-w-md">
                      <label className="text-sm">
                        Tipo
                        <select value={descontoTipo} onChange={(e) => setDescontoTipo(e.target.value as DescontoTipo)} className={`${CAMPO} mt-1`}>
                          <option value="percentual">Porcentagem</option>
                          <option value="fixo">Valor fixo (R$)</option>
                        </select>
                      </label>
                      <label className="text-sm">
                        {descontoTipo === "percentual" ? "Porcentagem" : "Valor (R$)"}
                        <input value={descontoValor} onChange={(e) => setDescontoValor(e.target.value)} className={`${CAMPO} mt-1`} inputMode="decimal" />
                      </label>
                    </div>
                  ) : null}
                  <p className="text-xs text-gray-500">
                    Subtotal da sessão {formatCurrency(conta.liquido)} (após desconto da composição).
                  </p>
                </div>
              ) : (
                <p className="text-sm text-gray-500">Nenhum procedimento incluído.</p>
              )}
              <div className="min-w-0 space-y-2 border-t border-gray-200 dark:border-neutral-700 pt-4">
                <p className={SECAO}>Produtos por sessão</p>
                <div className="grid grid-cols-1 sm:grid-cols-[minmax(0,11rem)_minmax(0,1fr)_5rem_auto] gap-2 min-w-0">
                  <select
                    value={categoriaProduto}
                    onChange={(e) => {
                      setCategoriaProduto(e.target.value);
                      setProdutoId("");
                      setErroProduto("");
                    }}
                    className={CAMPO}
                    aria-label="Categoria do produto"
                  >
                    <option value="">Categoria</option>
                    {categoriasProduto.map((item) => (
                      <option key={item.slug} value={item.slug}>{item.nome}</option>
                    ))}
                  </select>
                  <select
                    value={produtoId}
                    onChange={(e) => {
                      setProdutoId(e.target.value);
                      setErroProduto("");
                    }}
                    disabled={!categoriaProduto}
                    className={CAMPO}
                    aria-label="Produto"
                  >
                    <option value="">{categoriaProduto ? "Produto" : "Escolha a categoria"}</option>
                    {produtosDaCategoria.map((item) => (
                      <option key={item.id} value={item.id}>{item.nome}</option>
                    ))}
                  </select>
                  <input
                    value={quantidade}
                    onChange={(e) => setQuantidade(e.target.value)}
                    aria-label="Quantidade por sessão"
                    className={CAMPO}
                    inputMode="decimal"
                  />
                  <button type="button" onClick={adicionarProduto} className="px-3 py-2 text-sm rounded-lg border shrink-0">
                    Incluir
                  </button>
                </div>
                {erroProduto ? <p className="text-sm text-red-600">{erroProduto}</p> : null}
              {produtos.map((item) => (
                <div key={item.produto_id} className="flex items-start gap-2 text-sm min-w-0">
                  <span className="min-w-0 flex-1 break-words">{item.nome}</span>
                  <input
                    value={item.quantidade}
                    onChange={(e) =>
                      setProdutos((lista) =>
                        lista.map((atual) =>
                          atual.produto_id === item.produto_id
                            ? { ...atual, quantidade: e.target.value }
                            : atual,
                        ),
                      )
                    }
                    aria-label={`Quantidade de ${item.nome}`}
                    className="w-20 shrink-0 border border-gray-300 dark:border-neutral-600 rounded-lg px-2 py-1 text-sm bg-white dark:bg-neutral-900"
                    inputMode="decimal"
                  />
                  <span className="shrink-0 text-gray-500">{item.unidade || "por sessão"}</span>
                  <button
                    type="button"
                    className="shrink-0 text-red-600"
                    onClick={() => setProdutos((lista) => lista.filter((p) => p.produto_id !== item.produto_id))}
                  >
                    Remover
                  </button>
                </div>
              ))}
              <p className="text-xs text-gray-500">
                Escolha a categoria e depois o produto. A quantidade é por sessão. O estoque baixa quando a sessão é finalizada.
              </p>
              </div>
              </div>
              <details className="md:col-span-2">
                <summary className={`${SECAO} cursor-pointer list-none [&::-webkit-details-marker]:hidden`}>
                  Etapas e cuidados
                </summary>
                <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {PROTOCOLO_FORM_FIELDS_RIGHT.map(([chave, rotulo]) => (
                    <label key={chave} className={`text-sm block min-w-0 ${chave === "execucao" ? "sm:col-span-2" : ""}`}>
                      {rotulo}
                      <textarea
                        value={etapas[chave]}
                        onChange={(e) => setEtapas((atual) => ({ ...atual, [chave]: e.target.value }))}
                        rows={chave === "execucao" ? 4 : 3}
                        className={`${CAMPO} mt-1 resize-y min-h-[72px]`}
                      />
                    </label>
                  ))}
                </div>
              </details>
              </div>
              </fieldset>
              ) : null}
            </>
          )}
          {erro ? <p className="text-sm text-red-600">{erro}</p> : null}
        </div>

        {mostrarFormulario && escolhidos.length > 0 ? (
          <div className="shrink-0 border-t border-gray-200 bg-gray-50 px-5 py-3 dark:border-neutral-700 dark:bg-neutral-900/60">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400">
              Resumo financeiro
            </p>
            <div className="mt-1.5 grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-3 lg:grid-cols-6">
              <p>
                <span className="text-gray-500">Valor/sessão </span>
                <span className="font-medium tabular-nums">{formatCurrency(resumoFinanceiro.valorPorSessao)}</span>
              </p>
              <p>
                <span className="text-gray-500">Sessões </span>
                <span className="font-medium tabular-nums">{resumoFinanceiro.quantidadeSessoes}</span>
              </p>
              <p>
                <span className="text-gray-500">Total </span>
                <span className="font-medium tabular-nums">{formatCurrency(resumoFinanceiro.valorTotalSemDesconto)}</span>
              </p>
              <p>
                <span className="text-gray-500">Desconto </span>
                <span className="font-medium tabular-nums">{formatCurrency(resumoFinanceiro.desconto)}</span>
              </p>
              <p>
                <span className="text-gray-500">Final </span>
                <span className="font-semibold tabular-nums" style={{ color: "var(--cb-primary)" }}>
                  {formatCurrency(resumoFinanceiro.valorFinal)}
                </span>
              </p>
              <p>
                <span className="text-gray-500">Final/sessão </span>
                <span className="font-medium tabular-nums">{formatCurrency(resumoFinanceiro.valorPorSessaoComDesconto)}</span>
              </p>
            </div>
            <p className="mt-1 text-[11px] text-gray-500">
              O cadastro não gera recebimento. A forma (integral ou por sessão) é escolhida no Receber.
            </p>
          </div>
        ) : null}

        <div className="shrink-0 flex justify-end gap-2 px-5 py-3 border-t border-gray-200 dark:border-neutral-700">
          {editandoId || criandoNovo ? (
            <button type="button" onClick={limparFormulario} className="px-4 py-2 text-sm border rounded-lg">
              {somenteLeitura ? "Fechar visão" : editandoId ? "Cancelar edição" : "Cancelar cadastro"}
            </button>
          ) : null}
          <button type="button" onClick={onClose} className="px-4 py-2 text-sm border rounded-lg">
            {mostrarFormulario && !somenteLeitura ? "Cancelar" : "Fechar"}
          </button>
          {mostrarFormulario && !somenteLeitura ? (
          <button
            type="button"
            onClick={() => void salvar()}
            disabled={salvando || carregando || escolhidos.length === 0}
            className="px-4 py-2 text-sm text-white rounded-lg disabled:opacity-50"
            style={{ backgroundColor: "var(--cb-primary)" }}
          >
            {salvando ? "Salvando..." : editandoId ? "Salvar alterações" : "Cadastrar protocolo"}
          </button>
          ) : null}
        </div>
      </div>
    </div>
  );
}
