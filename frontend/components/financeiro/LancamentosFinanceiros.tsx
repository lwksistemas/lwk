"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { useSearchParams } from "next/navigation";
import {
  ArrowLeftRight, ArrowRight, Ban, Check, ChevronLeft, ChevronRight, Copy, Eye, Info, Paperclip, Pencil, Repeat, Search, ShoppingCart, Undo2, Wallet,
} from "lucide-react";
import apiClient from "@/lib/api-client";
import { formatarDataHoraFinanceira, hojeNoFuso } from "@/lib/financeiro-hora";
import {
  FORMAS_LANCAMENTO, alteraSaldo, classeSituacao, classeValor, filtrosAdicionaisAtivos, formasDoTipo, fraseLancamentos, mascaraReais, mensagemSaldo, reaisParaApi,
  saldoDepois, subcategoriasDa, PERIODOS_LANCAMENTO, PERIODOS_OBRIGACAO, PERIODOS_TRANSFERENCIA,
  deslocarMes, limitesDoMes, mesReferencia, rotuloNavegacaoPeriodo,
} from "@/lib/lancamento-financeiro";
import { JanelaFinanceira } from "./JanelaFinanceira";
import { CampoCompetenciaFinanceira, CampoDataFinanceira } from "./CampoDataFinanceira";
import { MarcaInstituicao } from "./ContaFormulario";
import { IconeCategoria } from "./CategoriasFinanceiras";
import { ItemMenu, MenuFlutuante } from "./MenuFlutuante";
import { SeletorLista, type OpcaoSeletor } from "./SeletorLista";
import { CalendarioFinanceiro } from "./CalendarioFinanceiro";
import { CompraCartaoJanela } from "./CompraCartaoJanela";
import { ComprovantesAnexados, LancamentoInteligente } from "./LancamentoInteligente";
import { aplicarSugestao, arquivoParaAnexo, comprovanteAceito, valorIaParaMascara, type SugestaoIa } from "@/lib/lancamento-inteligente";
import { CampoResponsavel } from "./CampoResponsavel";
import { combinaFiltroResponsavel } from "@/lib/financeiro-visao";
import { FiltroResponsavel } from "./FiltroResponsavel";
import type { CartaoCompraOpcao, FormularioCompra } from "@/lib/compra-financeiro";

type ContaOpcao = {
  id: number; nome: string; instituicao: string; instituicao_codigo: string; tipo: string;
  saldo_atual: string; data_saldo: string;
};
type SubOpcao = { id: number; nome: string; icone: string };
type CategoriaOpcao = { id: number; nome: string; tipo: string; cor: string; icone: string; subcategorias: SubOpcao[] };
type Indicador = { valor: string; quantidade?: number; base: string };
type Resumo = {
  periodo: { codigo: string; inicio: string; fim: string };
  indicadores: Record<string, Indicador>;
  obrigacoes?: { a_vencer: string; vence_hoje: string; vencido: string; parcial: string; total_aberto?: string; realizado_periodo: string; base_aberto: string; base_realizado: string; base_vencimento?: string; base_efetiva?: string } | null;
  lancamentos: LancamentoLinha[];
  contas: ContaOpcao[];
  categorias: CategoriaOpcao[];
};
type LancamentoLinha = {
  id: number; numero: number; tipo: string; tipo_rotulo: string; status: string; situacao: string;
  descricao: string; valor: string; valor_pago?: string; data_competencia: string; data_vencimento: string; data_pagamento: string;
  categoria: string; categoria_icone: string; categoria_cor: string; subcategoria: string;
  conta: string; instituicao: string; instituicao_codigo: string; conta_id: number | null;
  conta_destino_id: number | null; categoria_id: number | null; subcategoria_id: number | null;
  conta_destino: string; instituicao_destino: string; instituicao_destino_codigo: string; forma: string;
  responsavel_origem?: string; responsavel_destino?: string;
  forma_rotulo: string; observacoes: string; altera_saldo: boolean; criado_em: string; usuario?: string;
  competencia?: string; restante?: string; serie_id?: number | null; ocorrencia?: number | null; parcelas?: number | null;
  responsavel_usuario_id?: number | null; compartilhado?: boolean; responsavel?: string; conta_a_definir?: boolean;
  baixas?: {
    id: number; valor: string; data_efetiva: string; conta: string; forma: string; usuario?: string; estornada: boolean; situacao?: string;
    comprovantes?: { id: number; nome: string; tipo: string; tamanho: number }[];
    estorno?: { motivo: string; quando: string; usuario: string } | null;
  }[];
  comprovantes?: { id: number; nome: string; tipo: string; tamanho: number }[];
  historico?: { acao: string; quando: string; usuario: string; motivo?: string; origem?: number | null; efeito_origem?: string; efeito_destino?: string }[];
  versao?: string;
  estornos?: { motivo: string; data_efetiva: string; quando: string; usuario: string; efeito_origem: string; efeito_destino: string }[];
  saldo_origem?: string; saldo_destino?: string; mensagem_saldo?: string;
};
type Formulario = {
  tipo: "receita" | "despesa" | "transferencia";
  id: number | null;
  origemId: number | null;
  chave: string;
  descricao: string;
  valor: string;
  competencia: string;
  vencimento: string;
  efetiva: string;
  situacao: string;
  contaId: string;
  destinoId: string;
  categoriaId: string;
  subcategoriaId: string;
  forma: string;
  observacoes: string;
  confirmarNegativo: boolean;
  travado: boolean;
  comprovantes: Anexo[];
  identificador: string;
  memoriaChave: string;
  confirmarDuplicidade: boolean;
  modalidade: "unico" | "recorrente" | "parcelado";
  frequencia: string;
  intervalo: string;
  unidade: string;
  valorModo: string;
  ultimoDia: boolean;
  termino: string;
  quantidade: string;
  dataFim: string;
  competenciaManual: boolean;
  alcance: string;
  serieId: number | null;
  versao: string;
  responsavelId: string;
  compartilhado: boolean;
};
type Anexo = { nome: string; tipo: string; conteudo: string; tamanho: number; hash_arquivo?: string };
type Baixa = {
  item: LancamentoLinha;
  data: string;
  contaId: string;
  forma: string;
  observacoes: string;
  comprovantes: Anexo[];
  confirmarNegativo: boolean;
  valor: string;
};

const VAZIO: Resumo = {
  periodo: { codigo: "mes_atual", inicio: "", fim: "" },
  indicadores: {},
  lancamentos: [],
  contas: [],
  categorias: [],
};

function hoje(): string {
  return hojeNoFuso();
}

function serieInicial() {
  return {
    modalidade: "unico" as const, frequencia: "mensal", intervalo: "1", unidade: "meses", valorModo: "fixo",
    ultimoDia: false, termino: "sem_fim", quantidade: "2", dataFim: "", competenciaManual: false, alcance: "somente", serieId: null,
  };
}

function comVersao(base: Omit<Formulario, "versao">, versao = ""): Formulario {
  return { ...base, versao };
}

function novo(tipo: Formulario["tipo"]): Formulario {
  const dia = hoje();
  return comVersao({
    tipo, id: null, origemId: null, chave: crypto.randomUUID(), descricao: "", valor: "", competencia: dia.slice(0, 7), vencimento: dia,
    efetiva: "", situacao: tipo === "transferencia" ? "programada" : "previsto", contaId: "", destinoId: "",
    categoriaId: "", subcategoriaId: "", forma: "a_definir", observacoes: "", confirmarNegativo: false, travado: false, comprovantes: [],
    identificador: "", memoriaChave: "", confirmarDuplicidade: false,
    responsavelId: "", compartilhado: false,
    ...serieInicial(),
  });
}

function realizado(formulario: Formulario): boolean {
  return ["recebido", "pago", "realizada"].includes(formulario.situacao);
}

export function LancamentosFinanceiros({ perfil, demonstracao, onAtualizado, recorte }: { perfil: string; demonstracao: boolean; onAtualizado?: () => void; recorte?: "pagar" | "receber" | "transferencias" }) {
  const [resumo, setResumo] = useState<Resumo>(VAZIO);
  const [periodo, setPeriodo] = useState("mes_atual");
  const [inicio, setInicio] = useState("");
  const [fim, setFim] = useState("");
  const [busca, setBusca] = useState("");
  const [filtrosAbertos, setFiltrosAbertos] = useState(false);
  const obrigacaoPagina = recorte === "pagar" || recorte === "receber";
  const [tipoData, setTipoData] = useState(obrigacaoPagina ? "vencimento" : "movimento");
  const [tipo, setTipo] = useState(recorte === "pagar" ? "despesa" : recorte === "receber" ? "receita" : recorte === "transferencias" ? "transferencia" : "");
  const [contaId, setContaId] = useState("");
  const [contaOrigemId, setContaOrigemId] = useState("");
  const [contaDestinoId, setContaDestinoId] = useState("");
  const [categoriaId, setCategoriaId] = useState("");
  const [subcategoriaId, setSubcategoriaId] = useState("");
  const [situacao, setSituacao] = useState("");
  const [obrigacao, setObrigacao] = useState("");
  const [exibirCancelados, setExibirCancelados] = useState(false);
  const [origem, setOrigem] = useState("todos");
  const [responsavel, setResponsavel] = useState("");
  const [visao, setVisao] = useState<"lista" | "calendario">("lista");
  const [verCalendario, setVerCalendario] = useState(true);
  const [previa, setPrevia] = useState<{
    descricao?: string; tipo?: string; frequencia?: string; ocorrencias: { indice: number; competencia: string; vencimento: string; valor: string; situacao: string }[];
    quantidade_previa: number; quantidade?: number | null; valor_total: string; continua: boolean; mensagem: string;
  } | null>(null);
  const [marcaPrevia, setMarcaPrevia] = useState("");
  const consulta = useSearchParams();
  const [menu, setMenu] = useState<number | null>(null);
  const [formulario, setFormulario] = useState<Formulario | null>(null);
  const [compraCartao, setCompraCartao] = useState(false);
  const [cartoesCompra, setCartoesCompra] = useState<CartaoCompraOpcao[]>([]);
  const [sementeCompra, setSementeCompra] = useState<Partial<FormularioCompra>>({});
  const [formularioBase, setFormularioBase] = useState("");
  const [conflito, setConflito] = useState(false);
  const [descartar, setDescartar] = useState(false);
  const [detalhe, setDetalhe] = useState<LancamentoLinha | null>(null);
  const [confirmando, setConfirmando] = useState<Baixa | null>(null);
  const [estornando, setEstornando] = useState<LancamentoLinha | null>(null);
  const [cancelando, setCancelando] = useState<LancamentoLinha | null>(null);
  const [motivoCancelamento, setMotivoCancelamento] = useState("");
  const [motivo, setMotivo] = useState("");
  const gravacao = useRef(false);
  const formularioRef = useRef<Formulario | null>(null);
  formularioRef.current = formulario;
  const [dataEstorno, setDataEstorno] = useState(hoje());
  const [erro, setErro] = useState("");
  const [aviso, setAviso] = useState("");
  const [salvando, setSalvando] = useState(false);
  const adicionais = filtrosAdicionaisAtivos({ tipoData: obrigacaoPagina && tipoData === "vencimento" ? "movimento" : tipoData, tipo: recorte ? "" : tipo, contaId, categoriaId, subcategoriaId, situacao, exibirCancelados, origem, responsavel, contaOrigemId, contaDestinoId });
  const lancamentosVisiveis = resumo.lancamentos.filter((item) => combinaFiltroResponsavel(responsavel, item));

  function carregar() {
    if (demonstracao) return Promise.resolve(true);
    return apiClient.get<Resumo>("/financeiro/lancamentos/", {
      params: { periodo, inicio, fim, busca, tipo_data: tipoData, tipo: recorte === "pagar" ? "despesa" : recorte === "receber" ? "receita" : recorte === "transferencias" ? "transferencia" : tipo, origem, conta_id: recorte === "transferencias" ? "" : contaId, conta_origem_id: contaOrigemId, conta_destino_id: contaDestinoId, categoria_id: categoriaId, subcategoria_id: subcategoriaId, situacao, obrigacao, exibir_cancelados: exibirCancelados ? "1" : "", sem_cartao: recorte === "pagar" ? "1" : "" },
    }).then((resposta) => {
      setResumo(resposta.data);
      return true;
    }).catch((falha: { response?: { status?: number } }) => {
      setErro(falha.response?.status === 403 ? "Seu usuário não tem permissão para ver os lançamentos." : "Não foi possível carregar os lançamentos.");
      return false;
    });
  }

  useEffect(() => { carregar(); }, [periodo, inicio, fim, busca, tipoData, tipo, origem, contaId, contaOrigemId, contaDestinoId, categoriaId, subcategoriaId, situacao, obrigacao, exibirCancelados, demonstracao, recorte]);
  useEffect(() => {
    if (demonstracao) return;
    apiClient.get<{ permissoes?: Record<string, boolean> }>("/financeiro/eu/").then((resposta) => {
      setVerCalendario(resposta.data.permissoes?.ver_calendario !== false);
    }).catch(() => setVerCalendario(true));
  }, [demonstracao]);
  useEffect(() => {
    const tipoQ = consulta.get("tipo");
    const periodoQ = consulta.get("periodo");
    const inicioQ = consulta.get("inicio");
    const fimQ = consulta.get("fim");
    const tipoDataQ = consulta.get("tipo_data");
    const categoriaQ = consulta.get("categoria_id");
    const subcategoriaQ = consulta.get("subcategoria_id");
    const contaQ = consulta.get("conta_id");
    const obrigacaoQ = consulta.get("obrigacao");
    const situacaoQ = consulta.get("situacao");
    const buscaQ = consulta.get("busca");
    if (tipoQ && !recorte) setTipo(tipoQ);
    const origemContaQ = consulta.get("conta_origem_id");
    const destinoContaQ = consulta.get("conta_destino_id");
    if (origemContaQ) setContaOrigemId(origemContaQ);
    if (destinoContaQ) setContaDestinoId(destinoContaQ);
    if (periodoQ) setPeriodo(periodoQ);
    if (inicioQ) setInicio(inicioQ);
    if (fimQ) setFim(fimQ);
    if (tipoDataQ) setTipoData(tipoDataQ);
    if (categoriaQ) setCategoriaId(categoriaQ);
    if (subcategoriaQ) setSubcategoriaId(subcategoriaQ);
    if (contaQ) setContaId(contaQ);
    if (obrigacaoQ) setObrigacao(obrigacaoQ);
    if (situacaoQ) setSituacao(situacaoQ);
    if (buscaQ) setBusca(buscaQ);
    const id = consulta.get("lancamento");
    if (id) void abrirDetalhe(Number(id));
  }, [consulta, recorte]);

  const subsFiltro = subcategoriasDa(resumo.categorias, categoriaId);
  const categoriasDoTipo = formulario ? resumo.categorias.filter((item) => item.tipo === formulario.tipo) : [];
  const subsFormulario = formulario ? subcategoriasDa(categoriasDoTipo, formulario.categoriaId) : [];
  const contaEscolhida = resumo.contas.find((item) => String(item.id) === formulario?.contaId);
  const destinoEscolhido = resumo.contas.find((item) => String(item.id) === formulario?.destinoId);
  const valorNumero = Number(reaisParaApi(formulario?.valor || "")) || 0;
  const mudaSaldo = formulario ? alteraSaldo(realizado(formulario), formulario.efetiva, contaEscolhida?.data_saldo || "") : false;
  const saldoAtual = Number(contaEscolhida?.saldo_atual || 0);
  const saldoPosterior = formulario ? saldoDepois(saldoAtual, formulario.tipo, valorNumero, mudaSaldo) : saldoAtual;
  const destinoAtual = Number(destinoEscolhido?.saldo_atual || 0);
  const destinoMuda = formulario ? alteraSaldo(realizado(formulario), formulario.efetiva, destinoEscolhido?.data_saldo || "") : false;
  const dataSimulacao = formulario ? (realizado(formulario) ? formulario.efetiva : formulario.vencimento) : "";
  const origemProjetada = formulario ? saldoDepois(saldoAtual, formulario.tipo, valorNumero, alteraSaldo(true, dataSimulacao, contaEscolhida?.data_saldo || "")) : saldoAtual;
  const destinoProjetado = formulario ? saldoDepois(destinoAtual, formulario.tipo, valorNumero, alteraSaldo(true, dataSimulacao, destinoEscolhido?.data_saldo || ""), true) : destinoAtual;
  const negativo = Boolean(formulario && formulario.tipo !== "receita" && mudaSaldo && saldoPosterior < 0);
  const textoSaldo = formulario ? mensagemSaldo(formulario.tipo, realizado(formulario), mudaSaldo, negativo) : "";
  const serieNova = Boolean(formulario && !formulario.id && formulario.modalidade !== "unico" && formulario.tipo !== "transferencia");
  const previaValida = Boolean(serieNova && previa && formulario && marcaPrevia === assinaturaSerie(formulario));
  const textoGravar = formulario ? (serieNova && !previaValida ? "Confira a prévia" : rotuloSalvar(formulario, negativo)) : "";

  function payload(extra: Partial<Formulario> = {}) {
    if (!formulario) return {};
    const atual = { ...formulario, ...extra };
    return {
      tipo: atual.tipo, descricao: atual.descricao, valor: reaisParaApi(atual.valor), situacao: atual.situacao,
      data_competencia: atual.competencia.length === 7 ? `${atual.competencia}-01` : atual.competencia,
      data_vencimento: atual.tipo === "transferencia" ? atual.efetiva || atual.vencimento : atual.vencimento,
      alcance: atual.alcance,
      data: atual.tipo === "transferencia" ? (atual.efetiva || atual.vencimento) : undefined,
      data_pagamento: realizado(atual) ? atual.efetiva : "",
      conta_id: atual.contaId, conta_destino_id: atual.destinoId || null,
      responsavel_usuario_id: atual.compartilhado ? "" : atual.responsavelId,
      compartilhado: atual.compartilhado,
      categoria_id: atual.categoriaId || null, subcategoria_id: atual.subcategoriaId || null,
      forma: atual.tipo === "transferencia" ? "" : atual.forma, observacoes: atual.observacoes,
      comprovantes: atual.comprovantes, confirmar_negativo: atual.confirmarNegativo, chave_idempotencia: atual.chave,
      identificador_transacao: atual.identificador, memoria_chave: atual.memoriaChave,
      origem_id: atual.origemId || undefined, versao: atual.id ? atual.versao : undefined,
    };
  }

  async function mostrarPrevia() {
    if (!formulario) return;
    const corpo = payload();
    const resposta = await apiClient.post<NonNullable<typeof previa>>("/financeiro/series/previa/", {
      ...corpo, modalidade: formulario.modalidade, valor_total: corpo.valor, valor_modo: formulario.valorModo,
      frequencia: formulario.frequencia, intervalo: Number(formulario.intervalo || 1), unidade: formulario.unidade,
      competencia_inicial: corpo.data_competencia, primeiro_vencimento: formulario.vencimento,
      ultimo_dia_mes: formulario.ultimoDia, termino: formulario.modalidade === "parcelado" ? "quantidade" : formulario.termino,
      quantidade: Number(formulario.quantidade || 0), data_fim: formulario.dataFim || null,
    });
    setPrevia(resposta.data);
    setMarcaPrevia(assinaturaSerie(formulario));
  }

  function aplicarSugestaoNoFormulario(sugestao: SugestaoIa) {
    const atual = formularioRef.current;
    if (!atual || atual.tipo === "transferencia") return;
    if (sugestao.destino === "cartao" && atual.tipo === "despesa") {
      setSementeCompra({
        descricao: sugestao.descricao || atual.descricao,
        estabelecimento: sugestao.estabelecimento || "",
        valor: sugestao.valor ? valorIaParaMascara(sugestao.valor) : atual.valor,
        categoria_id: sugestao.categoria_id ? String(sugestao.categoria_id) : atual.categoriaId,
        subcategoria_id: sugestao.subcategoria_id ? String(sugestao.subcategoria_id) : atual.subcategoriaId,
        competencia: (sugestao.data_competencia || atual.competencia).slice(0, 7),
        data_compra: sugestao.data_vencimento || atual.vencimento,
        tipo: sugestao.parcelas && sugestao.parcelas > 1 ? "parcelada" : "avista",
        parcelas: sugestao.parcelas && sugestao.parcelas > 1 ? String(sugestao.parcelas) : "2",
        observacoes: sugestao.observacoes || atual.observacoes,
        comprovantes: atual.comprovantes,
        identificador: sugestao.identificador_transacao || atual.identificador,
        responsavel_usuario_id: atual.responsavelId,
        compartilhado: atual.compartilhado,
      });
      formularioRef.current = null;
      setFormulario(null);
      void apiClient.get<{ cartoes: CartaoCompraOpcao[] }>("/financeiro/cartoes/").then((resposta) => setCartoesCompra(resposta.data.cartoes || [])).catch(() => setCartoesCompra([]));
      setCompraCartao(true);
      setAviso("A IA identificou compra no cartão. Confira o cartão e as parcelas no fluxo de compras.");
      return;
    }
    const base = {
      descricao: atual.descricao, valor: atual.valor, competencia: atual.competencia, vencimento: atual.vencimento,
      efetiva: atual.efetiva, situacao: atual.situacao, contaId: atual.contaId, categoriaId: atual.categoriaId,
      subcategoriaId: atual.subcategoriaId, forma: atual.forma, observacoes: atual.observacoes,
      modalidade: atual.modalidade, quantidade: atual.quantidade, frequencia: atual.frequencia,
    };
    let resultado = aplicarSugestao(base, sugestao, atual.tipo, false);
    if (resultado.conflitos.length) {
      const aceitar = window.confirm("Alguns campos já preenchidos são diferentes da sugestão da IA. Deseja substituir esses campos?");
      resultado = aplicarSugestao(base, sugestao, atual.tipo, aceitar);
    }
    const proximo = {
      ...atual,
      ...resultado.proximo,
      identificador: sugestao.identificador_transacao || atual.identificador,
      memoriaChave: sugestao.memoria_chave || atual.memoriaChave,
      confirmarDuplicidade: false,
    };
    formularioRef.current = proximo;
    setFormulario(proximo);
  }

  async function salvar(confirmarNegativo = false) {
    if (!formulario || gravacao.current) return;
    gravacao.current = true;
    setSalvando(true);
    setErro("");
    try {
      const corpo = payload({ confirmarNegativo });
      if (!formulario.id && formulario.tipo !== "transferencia" && !formulario.confirmarDuplicidade) {
        const duplicidade = await apiClient.post<{ possiveis: { id: number; descricao: string; valor: string; data_vencimento: string }[] }>("/financeiro/ia/duplicidades/", corpo);
        if (duplicidade.data.possiveis?.length) {
          const primeiro = duplicidade.data.possiveis[0];
          setFormulario({ ...formulario, confirmarDuplicidade: true });
          setErro(`Possível duplicidade com o lançamento nº ${primeiro.id}: ${primeiro.descricao}, ${primeiro.valor}, ${primeiro.data_vencimento}. Confira e clique em Salvar de novo para gravar mesmo assim.`);
          return;
        }
      }
      if (!formulario.id && formulario.modalidade !== "unico" && formulario.tipo !== "transferencia") {
        if (marcaPrevia !== assinaturaSerie(formulario)) {
          setErro("Confira a prévia antes de gravar. Se você alterou valor, frequência, vencimento, competência, quantidade ou término, abra a prévia de novo.");
          return;
        }
        await apiClient.post("/financeiro/series/", {
          ...corpo, modalidade: formulario.modalidade, valor_total: corpo.valor, valor_modo: formulario.valorModo,
          frequencia: formulario.frequencia, intervalo: Number(formulario.intervalo || 1), unidade: formulario.unidade,
          competencia_inicial: corpo.data_competencia, primeiro_vencimento: formulario.vencimento,
          ultimo_dia_mes: formulario.ultimoDia, termino: formulario.modalidade === "parcelado" ? "quantidade" : formulario.termino,
          quantidade: Number(formulario.quantidade || 0), data_fim: formulario.dataFim || null, previa_confirmada: true,
        });
      } else if (formulario.id) await apiClient.patch(`/financeiro/lancamentos/${formulario.id}/`, corpo);
      else await apiClient.post("/financeiro/lancamentos/", corpo);
      setFormulario(null);
      setConflito(false);
      if (await carregar()) {
        onAtualizado?.();
        setAviso("Lançamento gravado.");
      }
    } catch (falha: unknown) {
      const resposta = (falha as { response?: { status?: number; data?: { detail?: string; exige_confirmacao?: boolean; conflito?: boolean; valor?: string } } }).response;
      if (resposta?.status === 409 && resposta.data?.exige_confirmacao) setFormulario({ ...formulario, confirmarNegativo: true });
      else if (resposta?.status === 409 && resposta.data?.conflito) {
        setConflito(true);
        setErro(resposta.data.detail || "Este lançamento foi atualizado por outro usuário. Atualize os dados e tente de novo.");
      } else setErro(textoErro(resposta?.data) || "Não foi possível gravar o lançamento.");
    } finally {
      gravacao.current = false;
      setSalvando(false);
    }
  }

  async function editar(item: LancamentoLinha) {
    setMenu(null);
    try {
      const resposta = await apiClient.get<LancamentoLinha>(`/financeiro/lancamentos/${item.id}/`);
      prepararEdicao(resposta.data, (valor) => { setFormulario(valor); setFormularioBase(JSON.stringify(valor)); setConflito(false); }, setMenu);
    } catch {
      prepararEdicao(item, (valor) => { setFormulario(valor); setFormularioBase(JSON.stringify(valor)); setConflito(false); }, setMenu);
    }
  }

  function formularioAlterado() {
    return Boolean(formulario && formularioBase && JSON.stringify(formulario) !== formularioBase);
  }

  function pedirFecharFormulario() {
    if (formularioAlterado()) {
      setDescartar(true);
      return;
    }
    setFormulario(null);
    setConflito(false);
  }

  async function atualizarDadosConflito() {
    if (!formulario?.id) return;
    const resposta = await apiClient.get<LancamentoLinha>(`/financeiro/lancamentos/${formulario.id}/`);
    prepararEdicao(resposta.data, (valor) => { setFormulario(valor); setFormularioBase(JSON.stringify(valor)); }, setMenu);
    setConflito(false);
    setErro("");
  }

  async function abrirDetalhe(id: number) {
    setMenu(null);
    const resposta = await apiClient.get<LancamentoLinha>(`/financeiro/lancamentos/${id}/`);
    setDetalhe(resposta.data);
  }

  async function acao(caminho: string, corpo: object, fechar: () => void, avisoOperacao = "Operação registrada no histórico.") {
    if (gravacao.current) return;
    gravacao.current = true;
    setSalvando(true);
    setErro("");
    try {
      await apiClient.post(caminho, corpo);
      fechar();
      if (await carregar()) {
        onAtualizado?.();
        setAviso(avisoOperacao);
      }
    } catch (falha: unknown) {
      const resposta = (falha as { response?: { status?: number; data?: { detail?: string; motivo?: string; valor_efetivo?: string; exige_confirmacao?: boolean } } }).response;
      if (resposta?.status === 409 && resposta.data?.exige_confirmacao) {
        setConfirmando((atual) => atual ? { ...atual, confirmarNegativo: true } : atual);
        setErro("A conta de origem ficará negativa. Confirme novamente para concluir.");
        return;
      }
      setErro(mensagemErro(resposta?.data, "Não foi possível concluir a operação."));
    } finally {
      gravacao.current = false;
      setSalvando(false);
    }
  }

  async function baixar(id: number, nome: string, visualizar: boolean) {
    const resposta = await apiClient.get(`/financeiro/comprovantes/${id}/${visualizar ? "" : "?baixar=1"}`, { responseType: "blob" });
    const url = URL.createObjectURL(resposta.data);
    if (visualizar) window.open(url, "_blank", "noopener");
    else {
      const link = document.createElement("a");
      link.href = url;
      link.download = nome;
      link.click();
    }
  }

  const indicadores = resumo.indicadores;
  const cartoes = [
    ["Receitas realizadas", "Recebimento efetivo", indicadores.receitas_realizadas, "border-emerald-100 bg-emerald-50 text-emerald-800", <Wallet className="h-4 w-4" />],
    ["Despesas realizadas", "Pagamento efetivo", indicadores.despesas_realizadas, "border-rose-100 bg-rose-50 text-rose-800", <ShoppingCart className="h-4 w-4" />],
    ["Resultado do período", "Receitas menos despesas", indicadores.resultado, "border-slate-200 bg-slate-50 text-slate-700", <span className="text-sm font-bold">=</span>],
    ["Transferências realizadas", "Fora do resultado", indicadores.transferencias_realizadas, "border-blue-100 bg-blue-50 text-blue-800", <ArrowLeftRight className="h-4 w-4" />],
    ["Receitas previstas em aberto", "Vencimento em aberto", indicadores.receitas_previstas, "border-emerald-100 bg-emerald-50/60 text-emerald-800", <Wallet className="h-4 w-4" />],
    ["Despesas previstas em aberto", "Vencimento em aberto", indicadores.despesas_previstas, "border-rose-100 bg-rose-50/60 text-rose-800", <ShoppingCart className="h-4 w-4" />],
  ] as const;

  return (
    <div className="min-w-0 space-y-4" onClick={() => setMenu(null)}>
      <section className="sm:relative sm:min-h-[7.5rem] sm:overflow-hidden sm:rounded-3xl sm:bg-[#0B3A4A] sm:text-white sm:shadow-sm">
        <div className="absolute inset-y-0 right-0 hidden w-[46%] sm:block" aria-hidden>
          <img src="/financeiro/banner.jpg" alt="" className="h-full w-full object-cover object-right" />
          <div className="absolute inset-0 bg-gradient-to-r from-[#0B3A4A] via-[#0B3A4A]/50 to-transparent" />
        </div>
        <div className="relative z-10 sm:w-[60%] sm:p-6">
          <h1 className="text-2xl font-bold text-slate-900 sm:text-3xl sm:text-white">{recorte === "pagar" ? "Contas a pagar" : recorte === "receber" ? "Contas a receber" : recorte === "transferencias" ? "Transferências" : "Extrato financeiro"}</h1>
          <p className="mt-1 text-sm text-slate-500 sm:text-cyan-50">{recorte === "pagar" ? "Gerencie suas despesas, pagamentos e vencimentos." : recorte === "receber" ? "Gerencie suas receitas, recebimentos e vencimentos." : recorte === "transferencias" ? "Gerencie as transferências entre suas contas bancárias." : fraseLancamentos(perfil)}</p>
        </div>
      </section>
      <div className="grid grid-cols-1 gap-2 sm:flex sm:justify-end">
        {recorte !== "pagar" && recorte !== "transferencias" && <button type="button" className="rounded-xl bg-emerald-600 px-4 py-3 text-sm font-semibold text-white" onClick={() => { const aberto = novo("receita"); setErro(""); setPrevia(null); setMarcaPrevia(""); setFormulario(aberto); setFormularioBase(JSON.stringify(aberto)); setConflito(false); }}>Nova receita</button>}
        {recorte !== "receber" && recorte !== "transferencias" && <button type="button" className="rounded-xl bg-rose-600 px-4 py-3 text-sm font-semibold text-white" onClick={() => { const aberto = novo("despesa"); setErro(""); setPrevia(null); setMarcaPrevia(""); setFormulario(aberto); setFormularioBase(JSON.stringify(aberto)); setConflito(false); }}>Nova despesa</button>}
        {(!recorte || recorte === "transferencias") && <button type="button" className="rounded-xl bg-blue-700 px-4 py-3 text-sm font-semibold text-white" onClick={() => { const aberto = novo("transferencia"); setErro(""); setFormulario(aberto); setFormularioBase(JSON.stringify(aberto)); setConflito(false); }}>{recorte === "transferencias" ? "+ Nova transferência" : "Nova transferência"}</button>}
      </div>
      {(aviso || erro) && !formulario && <p className={`rounded-xl px-3 py-2 text-sm ${erro ? "bg-rose-50 text-rose-800" : "bg-emerald-50 text-emerald-900"}`}>{erro || aviso}</p>}
      {!recorte && (
      <section className="grid grid-cols-2 gap-2 lg:grid-cols-3">
        {cartoes.map(([titulo, curto, dados, classe, icone]) => (
          <article key={titulo} className={`rounded-2xl border p-2 sm:p-3 ${classe}`}>
            <div className="flex items-center gap-1.5">{icone}<p className="text-[11px] font-semibold leading-tight sm:text-sm">{titulo}</p></div>
            <p className="mt-1 whitespace-nowrap text-base font-bold tabular-nums text-slate-950 sm:text-2xl">{dinheiro(dados?.valor)}</p>
            <p className="truncate text-[10px] text-slate-500 sm:hidden">{curto}</p>
            <p className="hidden text-[11px] leading-snug text-slate-500 sm:block">{dados?.quantidade != null ? `${dados.quantidade} lançamento${dados.quantidade === 1 ? "" : "s"} · ` : ""}{dados?.base}</p>
          </article>
        ))}
      </section>
      )}
      {recorte === "transferencias" && (
        <section className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          {[
            ["Transferências realizadas", indicadores.transferencias_realizadas, "border-emerald-200 bg-emerald-50 text-emerald-950", "realizado", "realizacao", false],
            ["Transferências programadas", indicadores.transferencias_programadas, "border-sky-200 bg-sky-50 text-sky-950", "programada", "vencimento", false],
            ["Transferências canceladas", indicadores.transferencias_canceladas, "border-slate-200 bg-slate-100 text-slate-800", "cancelado", "vencimento", true],
          ].map(([titulo, dados, classe, situacaoAlvo, tipoDataAlvo, canceladas]) => {
            const ativo = situacao === situacaoAlvo;
            const indicador = dados as Indicador | undefined;
            return (
              <button
                key={String(titulo)}
                type="button"
                onClick={() => {
                  if (ativo) {
                    setSituacao("");
                    setTipoData("movimento");
                    setExibirCancelados(false);
                    return;
                  }
                  setSituacao(String(situacaoAlvo));
                  setTipoData(String(tipoDataAlvo));
                  setExibirCancelados(Boolean(canceladas));
                }}
                className={`rounded-2xl border p-3 text-left ${classe} ${ativo ? "ring-2 ring-offset-1 ring-slate-400" : ""}`}
              >
                <p className="text-xs font-semibold">{String(titulo)}</p>
                <p className="mt-1 text-xl font-bold tabular-nums">{dinheiro(indicador?.valor)}</p>
                <p className="text-[11px] text-slate-600">{indicador?.quantidade ?? 0} transferência{(indicador?.quantidade ?? 0) === 1 ? "" : "s"}</p>
                <p className="mt-1 text-[11px] leading-snug text-slate-500">{indicador?.base}</p>
              </button>
            );
          })}
        </section>
      )}
      {(recorte === "pagar" || recorte === "receber") && resumo.obrigacoes && (
        <section className="space-y-2">
          <p className="text-xs text-slate-500">
            {resumo.obrigacoes.base_vencimento || "Obrigações em aberto usam a data de vencimento."}
            {" "}
            {resumo.obrigacoes.base_efetiva || (recorte === "pagar" ? "Pagamentos realizados usam a data efetiva." : "Recebimentos realizados usam a data efetiva.")}
          </p>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
          {[
            ["A vencer", resumo.obrigacoes.a_vencer, "Vencimento", resumo.obrigacoes.base_aberto],
            ["Vence hoje", resumo.obrigacoes.vence_hoje, "Vencimento", resumo.obrigacoes.base_aberto],
            ["Vencido", resumo.obrigacoes.vencido, "Vencimento", resumo.obrigacoes.base_aberto],
            ["Parcial", resumo.obrigacoes.parcial, "Saldo restante", resumo.obrigacoes.base_aberto],
            [recorte === "pagar" ? "Pago no período" : "Recebido no período", resumo.obrigacoes.realizado_periodo, "Data efetiva", resumo.obrigacoes.base_realizado],
            ["Total em aberto", resumo.obrigacoes.total_aberto || "0.00", "Vencimento", resumo.obrigacoes.base_aberto],
          ].map(([titulo, valor, curto, base], indice) => {
            const codigo = ["a_vencer", "vence_hoje", "vencido", "parcial", "realizado", "aberto"][indice];
            const ativo = obrigacao === codigo;
            return (
            <button
              key={titulo}
              type="button"
              onClick={() => {
                if (obrigacao === codigo) {
                  setObrigacao("");
                  setTipoData("vencimento");
                  return;
                }
                setObrigacao(codigo);
                if (codigo === "realizado") setTipoData("realizacao");
                else setTipoData("vencimento");
              }}
              className={`rounded-2xl border bg-white p-3 text-left ${ativo ? "border-emerald-500 ring-1 ring-emerald-500" : "border-slate-200"}`}
            >
              <p className="flex items-center gap-1 text-xs font-semibold text-slate-500">
                {titulo}
                <span title={base} aria-label={base} className="inline-flex text-slate-400"><Info className="h-3.5 w-3.5" /></span>
              </p>
              <p className="text-lg font-bold">{dinheiro(valor)}</p>
              <p className="text-[10px] text-slate-400">{ativo ? "Filtro ativo" : curto}</p>
            </button>
            );
          })}
          </div>
        </section>
      )}
      <section className="rounded-3xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <SeletorLista rotulo="Período" valor={periodo} opcoes={(recorte === "transferencias" ? PERIODOS_TRANSFERENCIA : obrigacaoPagina ? PERIODOS_OBRIGACAO.filter(([valor]) => valor !== "mes" || periodo === "mes") : PERIODOS_LANCAMENTO).map(([valor, nome]) => ({ valor, rotulo: nome }))} onChange={(valor) => { setPeriodo(valor); if (valor !== "personalizado" && valor !== "mes") { setInicio(""); setFim(""); } }} />
          {obrigacaoPagina && (
            <div className="flex items-center gap-1 self-end">
              <button type="button" className="rounded-xl border border-slate-300 p-2" aria-label="Mês anterior" onClick={() => {
                const atual = mesReferencia(periodo, inicio || resumo.periodo.inicio, hoje());
                const alvo = deslocarMes(atual.ano, atual.mes, -1);
                const limites = limitesDoMes(alvo.ano, alvo.mes);
                setPeriodo("mes");
                setInicio(limites.inicio);
                setFim(limites.fim);
              }}><ChevronLeft className="h-4 w-4" /></button>
              <p className="min-w-[9.5rem] text-center text-sm font-semibold text-slate-800">{rotuloNavegacaoPeriodo(periodo, mesReferencia(periodo, inicio || resumo.periodo.inicio, hoje()).ano, mesReferencia(periodo, inicio || resumo.periodo.inicio, hoje()).mes)}</p>
              <button type="button" className="rounded-xl border border-slate-300 p-2" aria-label="Próximo mês" onClick={() => {
                const atual = mesReferencia(periodo, inicio || resumo.periodo.inicio, hoje());
                const alvo = deslocarMes(atual.ano, atual.mes, 1);
                const limites = limitesDoMes(alvo.ano, alvo.mes);
                setPeriodo("mes");
                setInicio(limites.inicio);
                setFim(limites.fim);
              }}><ChevronRight className="h-4 w-4" /></button>
            </div>
          )}
          {periodo === "personalizado" && (
            <>
              <Campo rotulo="Data inicial"><CampoDataFinanceira rotulo="Data inicial" valor={inicio} onChange={setInicio} className={seletor} /></Campo>
              <Campo rotulo="Data final"><CampoDataFinanceira rotulo="Data final" valor={fim} onChange={setFim} className={seletor} /></Campo>
            </>
          )}
          <label className="relative block sm:ml-auto sm:w-72">
            <span className="sr-only">Buscar descrição ou número</span>
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input value={busca} onChange={(evento) => setBusca(evento.target.value)} placeholder="Buscar descrição ou nº..." className="w-full rounded-xl border border-slate-200 py-2 pl-9 pr-3 text-sm" />
          </label>
          {verCalendario && <button type="button" className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold" onClick={() => setVisao((valor) => valor === "lista" ? "calendario" : "lista")}>{visao === "lista" ? "Calendário" : "Lista"}</button>}
          <button type="button" className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold" onClick={() => setFiltrosAbertos((valor) => !valor)}>
            Filtros {adicionais > 0 && <span className="ml-1 rounded-full bg-emerald-100 px-2 py-0.5 text-xs text-emerald-800">{adicionais}</span>}
          </button>
        </div>
        {filtrosAbertos && (
          <div className="mt-3 grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
            <SeletorLista rotulo="Tipo de data" valor={tipoData} opcoes={[{ valor: "movimento", rotulo: "Data do movimento" }, { valor: "competencia", rotulo: "Competência" }, { valor: "vencimento", rotulo: "Vencimento" }, { valor: "realizacao", rotulo: "Realização" }]} onChange={setTipoData} />
            {!recorte && <SeletorLista rotulo="Tipo de lançamento" valor={tipo} opcoes={[{ valor: "", rotulo: "Todos" }, { valor: "receita", rotulo: "Receita" }, { valor: "despesa", rotulo: "Despesa" }, { valor: "transferencia", rotulo: "Transferência" }]} onChange={setTipo} />}
            {recorte !== "transferencias" && <SeletorLista rotulo="Origem" valor={origem} opcoes={[{ valor: "todos", rotulo: "Todos os tipos" }, { valor: "unico", rotulo: "Únicos" }, { valor: "recorrente", rotulo: "Recorrentes" }, { valor: "parcelado", rotulo: "Parcelados" }]} onChange={setOrigem} />}
            {recorte === "transferencias" ? (
              <>
                <SeletorConta rotulo="Conta de origem" contas={resumo.contas} valor={contaOrigemId} vazio="Todas" pesquisar onChange={setContaOrigemId} />
                <SeletorConta rotulo="Conta de destino" contas={resumo.contas} valor={contaDestinoId} vazio="Todas" pesquisar onChange={setContaDestinoId} />
              </>
            ) : (
              <SeletorConta rotulo="Conta bancária" contas={resumo.contas} valor={contaId} vazio="Todas" pesquisar onChange={setContaId} />
            )}
            {recorte !== "transferencias" && <SeletorLista rotulo="Categoria" valor={categoriaId} placeholder="Todas" pesquisar rotuloBusca="Buscar categoria" opcoes={opcoesCategoria(resumo.categorias, "Todas")} onChange={(valor) => { setCategoriaId(valor); setSubcategoriaId(""); }} />}
            {recorte !== "transferencias" && <SeletorLista rotulo="Subcategoria" valor={subcategoriaId} placeholder="Todas" pesquisar={subsFiltro.length > 5} rotuloBusca="Buscar subcategoria" opcoes={opcoesSubcategoria(subsFiltro, "", "Todas")} onChange={setSubcategoriaId} />}
            <SeletorLista rotulo="Situação" valor={situacao} opcoes={opcoesSituacaoFiltro(recorte)} onChange={setSituacao} />
            <FiltroResponsavel valor={responsavel} itens={resumo.lancamentos} onChange={setResponsavel} />
            <label className="flex items-center gap-2 self-end pb-2 text-sm text-slate-700">
              <input type="checkbox" checked={exibirCancelados} onChange={(evento) => setExibirCancelados(evento.target.checked)} />
              {recorte === "transferencias" ? "Exibir transferências canceladas" : "Exibir lançamentos cancelados"}
            </label>
          </div>
        )}
        {obrigacao ? (
          <p className="mt-2 text-sm text-slate-600">Filtro ativo: {rotuloObrigacao(obrigacao, recorte, tipo)}{obrigacao === "realizado" ? " · data efetiva no período selecionado" : " · vencimento no período selecionado"}</p>
        ) : null}
        {(adicionais > 0 || busca || periodo !== "mes_atual" || obrigacao) && (
          <button type="button" className="mt-2 text-sm font-semibold text-emerald-700" onClick={() => { setBusca(""); setPeriodo("mes_atual"); setInicio(""); setFim(""); setTipoData(obrigacaoPagina ? "vencimento" : "movimento"); setTipo(recorte === "pagar" ? "despesa" : recorte === "receber" ? "receita" : recorte === "transferencias" ? "transferencia" : ""); setOrigem("todos"); setContaId(""); setContaOrigemId(""); setContaDestinoId(""); setCategoriaId(""); setSubcategoriaId(""); setSituacao(""); setObrigacao(""); setExibirCancelados(false); setResponsavel(""); }}>Limpar filtros</button>
        )}
        {visao === "calendario" ? <CalendarioFinanceiro referencia={resumo.periodo.inicio} itens={lancamentosVisiveis} onAbrir={(id) => void abrirDetalhe(id)} /> : null}
        {visao === "lista" && <div className="mt-4 hidden md:block">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-slate-500"><tr><th className="py-2">Descrição</th><th>Datas</th>{recorte !== "transferencias" && <th>Classificação</th>}<th>{recorte === "transferencias" ? "Contas" : "Conta"}</th><th>Situação</th><th>Valor</th><th /></tr></thead>
            <tbody>
              {lancamentosVisiveis.map((item) => (
                <tr key={item.id} className="border-t border-slate-100">
                  <td className="py-3"><b>{item.descricao}</b> {item.serie_id && !item.parcelas ? <Repeat className="inline h-3.5 w-3.5 text-slate-400" /> : null} {item.parcelas ? <span className="text-xs text-slate-500">Parcela {item.ocorrencia}/{item.parcelas}</span> : null}<br /><span className="text-xs text-slate-500">nº {item.numero}</span><br /><Selo item={item} /></td>
                  <td>{datas(item, recorte === "transferencias" || item.tipo === "transferencia")}</td>
                  {recorte !== "transferencias" && <td>{item.categoria || "Sem categoria"}{item.subcategoria ? <><br />{item.subcategoria}</> : null}</td>}
                  <td className={recorte === "transferencias" || item.tipo === "transferencia" ? "min-w-[18rem] py-3" : undefined}><ContaResumo item={item} transferencia={recorte === "transferencias" || item.tipo === "transferencia"} /></td>
                  <td><Selo item={item} situacao transferencia={recorte === "transferencias" || item.tipo === "transferencia"} /></td>
                  <td className={classeValor(item.status, item.tipo)}>{dinheiro(item.valor)}</td>
                  <td><MenuAcoes item={item} aberto={menu === item.id} onAbrir={() => setMenu(menu === item.id ? null : item.id)} onFechar={() => setMenu(null)} onDetalhe={() => void abrirDetalhe(item.id)} onEditar={() => void editar(item)} onConfirmar={() => abrirConfirmacao(item, setConfirmando, setMenu)} onDuplicar={() => prepararDuplicacao(item, (valor) => { setFormulario(valor); setFormularioBase(JSON.stringify(valor)); setConflito(false); }, setMenu)} onCancelar={() => abrirCancelamento(item, setCancelando, setMotivoCancelamento, setMenu, setErro)} onEstornar={() => { setMenu(null); setEstornando(item); setMotivo(""); }} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>}
        {visao === "lista" && <div className="mt-3 space-y-2 md:hidden">
          {lancamentosVisiveis.map((item) => (
            <article key={item.id} className="flex items-start gap-3 border-t border-slate-100 py-3">
              <span className={`mt-0.5 inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-white ${fundoTipo(item.tipo)}`} style={item.categoria_cor ? { background: item.categoria_cor } : undefined}><IconeCategoria id={item.categoria_icone || ""} /></span>
              <div className="min-w-0 flex-1">
                <p className="truncate font-semibold">{item.descricao} {item.parcelas ? `· Parcela ${item.ocorrencia}/${item.parcelas}` : ""} {item.serie_id && !item.parcelas ? "· Recorrente" : ""}</p>
                <p className="text-xs text-slate-500">nº {item.numero}</p>
                <p className="truncate text-xs text-slate-500">{recorte === "transferencias" || item.tipo === "transferencia" ? <ContaResumo item={item} transferencia /> : <>{item.categoria || item.tipo_rotulo} · {item.conta}{item.conta_destino ? ` → ${item.conta_destino}` : ""}</>}</p>
                <p className="text-xs text-slate-500"><span className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${classeSituacao(item.situacao)}`}>{item.tipo === "transferencia" && item.situacao === "Transferido" ? "Realizada" : item.situacao}</span> · {dataPrincipal(item)}</p>
              </div>
              <div className="text-right">
                <p className={`whitespace-nowrap font-bold ${classeValor(item.status, item.tipo)}`}>{dinheiro(item.valor)}</p>
                <MenuAcoes item={item} aberto={menu === item.id} onAbrir={() => setMenu(menu === item.id ? null : item.id)} onFechar={() => setMenu(null)} onDetalhe={() => void abrirDetalhe(item.id)} onEditar={() => void editar(item)} onConfirmar={() => abrirConfirmacao(item, setConfirmando, setMenu)} onDuplicar={() => prepararDuplicacao(item, (valor) => { setFormulario(valor); setFormularioBase(JSON.stringify(valor)); setConflito(false); }, setMenu)} onCancelar={() => abrirCancelamento(item, setCancelando, setMotivoCancelamento, setMenu, setErro)} onEstornar={() => { setMenu(null); setEstornando(item); setMotivo(""); }} />
              </div>
            </article>
          ))}
        </div>}
        {lancamentosVisiveis.length === 0 && <p className="py-10 text-center text-sm text-slate-500">{mensagemListaVazia(obrigacao, recorte, exibirCancelados, tipo)}</p>}
      </section>

      {compraCartao && (
        <CompraCartaoJanela
          cartoes={cartoesCompra}
          categorias={resumo.categorias}
          semente={sementeCompra}
          onFechar={() => setCompraCartao(false)}
          onGravada={() => { setCompraCartao(false); void carregar(); onAtualizado?.(); setAviso("Compra no cartão gravada."); }}
        />
      )}
      {formulario && (
        <Janela ampla={formulario.tipo !== "transferencia"} titulo={formulario.id ? (formulario.tipo === "transferencia" ? "Editar transferência" : "Editar lançamento") : formulario.tipo === "receita" ? "Nova receita" : formulario.tipo === "despesa" ? "Nova despesa" : "Nova transferência"} onFechar={pedirFecharFormulario} rodape={<div className="flex justify-end gap-2"><button type="button" className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold" onClick={pedirFecharFormulario}>Cancelar</button><button type="button" disabled={salvando || conflito || (serieNova && !previaValida)} className={`rounded-xl px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60 ${formulario.tipo === "receita" ? "bg-emerald-600" : formulario.tipo === "despesa" ? "bg-rose-600" : "bg-blue-700"}`} onClick={() => void salvar(formulario.confirmarNegativo || negativo)}>{textoGravar}</button></div>}>
          {formulario.origemId ? <p className="mb-3 rounded-xl bg-slate-50 px-3 py-2 text-sm text-slate-600">Cópia do lançamento nº {formulario.origemId}. Nada é gravado até salvar, e o novo registro nasce {formulario.tipo === "transferencia" ? "programado" : "previsto"}.</p> : null}
          {formulario.tipo !== "transferencia" && !formulario.id && (
            <LancamentoInteligente
              tipo={formulario.tipo}
              anexos={formulario.comprovantes}
              onAnexos={(anexos) => setFormulario((atual) => {
                if (!atual) return atual;
                const proximo = { ...atual, comprovantes: anexos };
                formularioRef.current = proximo;
                return proximo;
              })}
              onErro={setErro}
              onSugestao={(sugestao) => aplicarSugestaoNoFormulario(sugestao)}
            />
          )}
          <div className={`grid gap-3 ${formulario.tipo === "transferencia" ? "sm:grid-cols-2" : "sm:grid-cols-2 lg:grid-cols-3"}`}>
            <Campo rotulo="Descrição"><input value={formulario.descricao} onChange={(evento) => setFormulario({ ...formulario, descricao: evento.target.value })} className={seletor} /></Campo>
            <Campo rotulo={formulario.modalidade === "parcelado" ? "Valor total" : formulario.valorModo === "variavel" ? "Valor estimado" : "Valor"}><input inputMode="numeric" aria-label="Valor" value={formulario.valor} disabled={formulario.travado} onChange={(evento) => setFormulario({ ...formulario, valor: mascaraReais(evento.target.value) })} className={seletor} /></Campo>
            {formulario.tipo !== "transferencia" ? (
              <>
                {!formulario.id && (
                  <SeletorLista rotulo="Tipo de lançamento" valor={formulario.modalidade} opcoes={[{ valor: "unico", rotulo: "Único" }, { valor: "recorrente", rotulo: "Recorrente" }, { valor: "parcelado", rotulo: "Parcelado" }]} onChange={(valor) => { setPrevia(null); setFormulario({ ...formulario, modalidade: valor as Formulario["modalidade"] }); }} />
                )}
                {formulario.serieId ? <SeletorLista rotulo="Alcance da alteração" valor={formulario.alcance} opcoes={[{ valor: "somente", rotulo: "Somente esta ocorrência" }, { valor: "proximas", rotulo: "Esta e as próximas" }, { valor: "serie", rotulo: "Toda a série" }]} onChange={(valor) => setFormulario({ ...formulario, alcance: valor })} /> : null}
                <Campo rotulo={formulario.modalidade === "unico" ? "Competência" : "Competência inicial"}><CampoCompetenciaFinanceira rotulo="Competência" valor={formulario.competencia.slice(0, 7)} desabilitado={formulario.travado} onChange={(valor) => setFormulario({ ...formulario, competencia: valor, competenciaManual: true })} className={seletor} /></Campo>
                <Campo rotulo={formulario.modalidade === "unico" ? "Vencimento" : "Primeiro vencimento"}><CampoDataFinanceira rotulo="Vencimento" valor={formulario.vencimento} desabilitado={formulario.travado} onChange={(valor) => setFormulario({ ...formulario, vencimento: valor, competencia: formulario.competenciaManual ? formulario.competencia : valor.slice(0, 7) })} className={seletor} /></Campo>
                {formulario.modalidade !== "unico" && !formulario.id && (
                  <>
                    <SeletorLista rotulo="Frequência" valor={formulario.frequencia} opcoes={[{ valor: "diaria", rotulo: "Diária" }, { valor: "semanal", rotulo: "Semanal" }, { valor: "quinzenal", rotulo: "Quinzenal" }, { valor: "mensal", rotulo: "Mensal" }, { valor: "anual", rotulo: "Anual" }, { valor: "personalizada", rotulo: "Personalizada" }]} onChange={(valor) => setFormulario({ ...formulario, frequencia: valor })} />
                    {formulario.frequencia === "personalizada" && (
                      <>
                        <Campo rotulo="A cada"><input inputMode="numeric" aria-label="Intervalo" value={formulario.intervalo} onChange={(evento) => setFormulario({ ...formulario, intervalo: evento.target.value.replace(/\D/g, "") })} className={seletor} /></Campo>
                        <SeletorLista rotulo="Unidade" valor={formulario.unidade} opcoes={[{ valor: "dias", rotulo: "Dias" }, { valor: "semanas", rotulo: "Semanas" }, { valor: "meses", rotulo: "Meses" }, { valor: "anos", rotulo: "Anos" }]} onChange={(valor) => setFormulario({ ...formulario, unidade: valor })} />
                      </>
                    )}
                    {formulario.modalidade === "recorrente" && <SeletorLista rotulo="Valor" valor={formulario.valorModo} opcoes={[{ valor: "fixo", rotulo: "Fixo" }, { valor: "variavel", rotulo: "Variável" }]} onChange={(valor) => setFormulario({ ...formulario, valorModo: valor })} />}
                    <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={formulario.ultimoDia} onChange={(evento) => setFormulario({ ...formulario, ultimoDia: evento.target.checked })} />Vencimento no último dia do mês</label>
                    {formulario.modalidade === "parcelado" ? (
                      <Campo rotulo="Quantidade de parcelas"><input inputMode="numeric" aria-label="Parcelas" value={formulario.quantidade} onChange={(evento) => setFormulario({ ...formulario, quantidade: evento.target.value.replace(/\D/g, "") })} className={seletor} /></Campo>
                    ) : (
                      <SeletorLista rotulo="Término" valor={formulario.termino} opcoes={[{ valor: "sem_fim", rotulo: "Sem data de término" }, { valor: "quantidade", rotulo: "Após uma quantidade" }, { valor: "data", rotulo: "Em uma data" }]} onChange={(valor) => setFormulario({ ...formulario, termino: valor })} />
                    )}
                    {formulario.modalidade === "recorrente" && formulario.termino === "quantidade" && <Campo rotulo="Quantidade"><input inputMode="numeric" aria-label="Quantidade de lançamentos" value={formulario.quantidade} onChange={(evento) => setFormulario({ ...formulario, quantidade: evento.target.value.replace(/\D/g, "") })} className={seletor} /></Campo>}
                    {formulario.termino === "data" && formulario.modalidade === "recorrente" && <Campo rotulo="Encerra em"><CampoDataFinanceira rotulo="Data de término" valor={formulario.dataFim} onChange={(valor) => setFormulario({ ...formulario, dataFim: valor })} className={seletor} /></Campo>}
                    <button type="button" className="rounded-xl border border-slate-300 px-3 py-2 text-sm font-semibold sm:col-span-2" onClick={() => void mostrarPrevia()}>{previaValida ? "Prévia conferida" : "Ver prévia"}</button>
                    {serieNova && previa && !previaValida ? <p className="text-sm text-amber-800 sm:col-span-2">A prévia ficou desatualizada. Confira de novo antes de gravar.</p> : null}
                    {previa && previaValida && (
                      <div className="sm:col-span-2 text-xs">
                        <p className="font-semibold text-slate-800">{previa.descricao}</p>
                        <p className="mt-1 text-slate-600">{rotuloTipo(previa.tipo)} · {rotuloFrequencia(previa.frequencia)} · {previa.continua ? "Sem término" : `${previa.quantidade_previa} lançamentos${previa.valor_total ? ` · total ${dinheiro(previa.valor_total)}` : ""}`}</p>
                        <p className="mt-1 text-slate-600">{previa.mensagem}</p>
                        <ul className="mt-2 space-y-2">
                          {previa.ocorrencias.map((linha) => (
                            <li key={linha.indice} className="grid grid-cols-2 gap-1 rounded-xl bg-slate-50 px-3 py-2 sm:grid-cols-5">
                              <span>{previa.tipo === "parcelado" || formulario.modalidade === "parcelado" ? `Parcela ${linha.indice}` : `Ocorrência ${linha.indice}`}</span>
                              <span>Comp. {formatarMes(linha.competencia)}</span>
                              <span>Venc. {formatar(linha.vencimento)}</span>
                              <span>{dinheiro(linha.valor)}</span>
                              <span>{linha.situacao}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </>
                )}
                <SeletorLista rotulo="Situação" valor={formulario.situacao} desabilitado={formulario.travado || Boolean(formulario.origemId)} opcoes={opcoesSituacao(formulario.tipo)} onChange={(valor) => setFormulario({ ...formulario, situacao: valor, efetiva: valor === "previsto" ? formulario.efetiva : (formulario.efetiva || hoje()) })} />
                {realizado(formulario) && <Campo rotulo={formulario.tipo === "receita" ? "Recebido em" : "Pago em"}><CampoDataFinanceira rotulo="Data efetiva" valor={formulario.efetiva} desabilitado={formulario.travado} onChange={(valor) => setFormulario({ ...formulario, efetiva: valor })} className={seletor} /></Campo>}
                <SeletorConta rotulo="Conta bancária" contas={resumo.contas} valor={formulario.contaId} desabilitado={formulario.travado} onChange={(valor) => setFormulario({ ...formulario, contaId: valor })} />
                <CampoResponsavel valor={formulario.responsavelId} compartilhado={formulario.compartilhado} preservarVazio={Boolean(formulario.id && !formulario.responsavelId && !formulario.compartilhado)} onChange={(proximo) => setFormulario({ ...formulario, responsavelId: proximo.responsavel_usuario_id, compartilhado: proximo.compartilhado })} />
                <SeletorLista rotulo="Categoria" valor={formulario.categoriaId} placeholder="Sem classificação" pesquisar rotuloBusca="Buscar categoria" opcoes={opcoesCategoria(categoriasDoTipo, "Sem classificação")} onChange={(valor) => setFormulario({ ...formulario, categoriaId: valor, subcategoriaId: "" })} />
                <SeletorLista rotulo="Subcategoria" valor={formulario.subcategoriaId} placeholder={formulario.categoriaId ? "Opcional" : "Selecione a categoria"} pesquisar rotuloBusca="Buscar subcategoria" desabilitado={!formulario.categoriaId} opcoes={opcoesSubcategoria(subsFormulario, categoriasDoTipo.find((item) => String(item.id) === formulario.categoriaId)?.cor || "", "Opcional")} onChange={(valor) => setFormulario({ ...formulario, subcategoriaId: valor })} />
                <div>
                  <SeletorLista rotulo={formulario.tipo === "receita" ? "Forma de recebimento" : "Forma de pagamento"} valor={formulario.forma} pesquisar rotuloBusca="Buscar forma" opcoes={opcoesForma(formulario.tipo)} onChange={(valor) => {
                    if (valor === "cartao_credito" && !formulario.id) {
                      setSementeCompra({
                        descricao: formulario.descricao,
                        estabelecimento: formulario.descricao,
                        valor: formulario.valor,
                        data_compra: formulario.vencimento || formulario.efetiva,
                        categoria_id: formulario.categoriaId,
                        subcategoria_id: formulario.subcategoriaId,
                        competencia: formulario.competencia,
                        observacoes: formulario.observacoes,
                        comprovantes: formulario.comprovantes,
                        identificador: formulario.identificador,
                        responsavel_usuario_id: formulario.responsavelId,
                        compartilhado: formulario.compartilhado,
                        tipo: formulario.modalidade === "parcelado" ? "parcelada" : "avista",
                        parcelas: formulario.quantidade || "2",
                      });
                      setFormulario(null);
                      void apiClient.get<{ cartoes: CartaoCompraOpcao[] }>("/financeiro/cartoes/").then((resposta) => setCartoesCompra(resposta.data.cartoes || [])).catch(() => setCartoesCompra([]));
                      setCompraCartao(true);
                      return;
                    }
                    setFormulario({ ...formulario, forma: valor });
                  }} />
                  <span className="mt-1 block text-[11px] font-normal text-slate-500">Forma deste lançamento. Transferência entre contas próprias fica em Nova transferência.</span>
                </div>
              </>
            ) : (
              <>
                <SeletorLista rotulo="Situação" valor={formulario.situacao} desabilitado={formulario.travado || Boolean(formulario.origemId)} opcoes={opcoesSituacao("transferencia")} onChange={(valor) => setFormulario({ ...formulario, situacao: valor, efetiva: valor === "realizada" ? (formulario.efetiva || formulario.vencimento || hoje()) : formulario.efetiva })} />
                <Campo rotulo={realizado(formulario) ? "Data efetiva" : "Data prevista"}><CampoDataFinanceira rotulo={realizado(formulario) ? "Data efetiva" : "Data prevista"} valor={realizado(formulario) ? formulario.efetiva : formulario.vencimento} desabilitado={formulario.travado} onChange={(valor) => setFormulario(realizado(formulario) ? { ...formulario, efetiva: valor } : { ...formulario, vencimento: valor })} className={seletor} /></Campo>
                <SeletorConta rotulo="Conta de origem" contas={resumo.contas} valor={formulario.contaId} desabilitado={formulario.travado} onChange={(valor) => setFormulario({ ...formulario, contaId: valor, destinoId: formulario.destinoId === valor ? "" : formulario.destinoId })} />
                <SeletorConta rotulo="Conta de destino" contas={resumo.contas.filter((conta) => String(conta.id) !== formulario.contaId)} valor={formulario.destinoId} desabilitado={formulario.travado} onChange={(valor) => setFormulario({ ...formulario, destinoId: valor })} />
                {formulario.contaId && formulario.destinoId && formulario.contaId === formulario.destinoId && <p className="text-sm text-rose-700 sm:col-span-2">A origem e o destino precisam ser contas diferentes.</p>}
                <div className="grid gap-3 sm:col-span-2 sm:grid-cols-2">
                  {contaEscolhida && <CartaoTransferencia conta={contaEscolhida} sentido="saida" valor={valorNumero} projetado={origemProjetada} legenda={legendaTransferencia(realizado(formulario), mudaSaldo)} aviso={origemProjetada < 0} />}
                  {destinoEscolhido && <CartaoTransferencia conta={destinoEscolhido} sentido="entrada" valor={valorNumero} projetado={destinoProjetado} legenda={legendaTransferencia(realizado(formulario), destinoMuda)} />}
                </div>
              </>
            )}
            <label className={`block text-sm ${formulario.tipo === "transferencia" ? "sm:col-span-2" : "sm:col-span-2 lg:col-span-3"}`}>Observações<textarea value={formulario.observacoes} onChange={(evento) => setFormulario({ ...formulario, observacoes: evento.target.value })} rows={2} className={`${seletor} mt-1`} /></label>
            {formulario.tipo !== "transferencia" && (
              formulario.id
                ? <ComprovantesCampo anexos={formulario.comprovantes} onChange={(anexos) => setFormulario({ ...formulario, comprovantes: anexos })} onInvalido={setErro} />
                : <ComprovantesAnexados anexos={formulario.comprovantes} onChange={(anexos) => setFormulario({ ...formulario, comprovantes: anexos })} onInvalido={setErro} />
            )}
          </div>
          {formulario.travado && <p className="mt-3 rounded-xl bg-slate-50 px-3 py-2 text-sm text-slate-600">Valor, conta e datas de um lançamento realizado permanecem. A correção do dinheiro é feita pelo estorno.</p>}
          <p className={`mt-3 rounded-xl px-3 py-2 text-sm ${negativo ? "bg-amber-50 text-amber-900" : "text-slate-600"}`}>{textoSaldo}</p>
          {erro && <p className="mt-2 text-sm text-rose-700">{erro}</p>}
          {conflito && <button type="button" className="mt-2 rounded-xl bg-slate-900 px-3 py-2 text-sm font-semibold text-white" onClick={() => void atualizarDadosConflito()}>Atualizar dados</button>}
        </Janela>
      )}

      {descartar && (
        <Janela titulo="Descartar alterações?" onFechar={() => setDescartar(false)} estreita rodape={<div className="flex justify-end gap-2"><button type="button" className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold" onClick={() => setDescartar(false)}>Continuar editando</button><button type="button" className="rounded-xl bg-rose-600 px-4 py-2.5 text-sm font-semibold text-white" onClick={() => { setDescartar(false); setFormulario(null); setConflito(false); }}>Descartar</button></div>}>
          <p className="text-sm text-slate-600">Há alterações não salvas. Se sair agora, elas serão perdidas.</p>
        </Janela>
      )}

      {detalhe && (
        <Janela titulo="Detalhes do lançamento" onFechar={() => setDetalhe(null)} estreita rodape={<div className="flex justify-end"><button type="button" className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold" onClick={() => setDetalhe(null)}>Fechar</button></div>}>
          <dl className="grid gap-3 sm:grid-cols-2">
            <Leitura rotulo="Número">{detalhe.numero}</Leitura>
            <Leitura rotulo="Descrição">{detalhe.descricao}</Leitura>
            <Leitura rotulo="Valor previsto"><span className={classeValor(detalhe.status, detalhe.tipo)}>{dinheiro(detalhe.valor)}</span></Leitura>
            {detalhe.status === "realizado" && <Leitura rotulo="Valor efetivo">{dinheiro(detalhe.valor_pago || detalhe.valor)}</Leitura>}
            <Leitura rotulo="Situação"><span className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${classeSituacao(detalhe.situacao)}`}>{detalhe.situacao}</span></Leitura>
            <Leitura rotulo="Tipo">{detalhe.tipo_rotulo}</Leitura>
            <Leitura rotulo="Conta bancária"><ContaResumo item={detalhe} /></Leitura>
            {detalhe.conta_destino ? <Leitura rotulo="Conta de destino"><span className="inline-flex items-center gap-2"><MarcaInstituicao codigo={detalhe.instituicao_destino_codigo} nome={detalhe.instituicao_destino || detalhe.conta_destino} />{detalhe.conta_destino}</span></Leitura> : null}
            <Leitura rotulo="Categoria">{detalhe.categoria || "Sem categoria"}</Leitura>
            <Leitura rotulo="Subcategoria">{detalhe.subcategoria || "—"}</Leitura>
            <Leitura rotulo={detalhe.tipo === "receita" ? "Forma de recebimento" : "Forma de pagamento"}>{detalhe.forma_rotulo || "—"}</Leitura>
            <Leitura rotulo="Competência">{formatarMes(detalhe.competencia || detalhe.data_competencia)}</Leitura>
            {detalhe.restante && detalhe.situacao === "Parcial" && <Leitura rotulo="Saldo restante">{dinheiro(detalhe.restante)}</Leitura>}
            {detalhe.parcelas ? <Leitura rotulo="Parcela">{detalhe.ocorrencia}/{detalhe.parcelas}</Leitura> : null}
            <Leitura rotulo={detalhe.tipo === "transferencia" ? "Data prevista" : "Vencimento"}>{formatar(detalhe.data_vencimento)}</Leitura>
            <Leitura rotulo="Data efetiva">{formatar(detalhe.data_pagamento)}</Leitura>
            <div className="sm:col-span-2"><Leitura rotulo="Observações">{detalhe.observacoes || "—"}</Leitura></div>
          </dl>
          {detalhe.baixas && detalhe.baixas.length > 0 && (
            <>
              <h3 className="mt-4 text-sm font-semibold">Baixas</h3>
              <ul className="mt-2 space-y-2 text-sm">
                {detalhe.baixas.map((baixa) => (
                  <li key={baixa.id} className="rounded-xl bg-slate-50 px-3 py-2">
                    <p className="font-semibold">Baixa nº {baixa.id} · {baixa.situacao || (baixa.estornada ? "Estornada" : "Ativa")}</p>
                    <p>{dinheiro(baixa.valor)} · {formatar(baixa.data_efetiva)} · {baixa.conta}</p>
                    <p className="text-slate-600">{rotuloForma(baixa.forma)} · {baixa.usuario || "usuário"}</p>
                    {baixa.comprovantes && baixa.comprovantes.length > 0 ? (
                      <ul className="mt-2 space-y-2">{baixa.comprovantes.map((anexo) => <ComprovanteSalvo key={anexo.id} nome={anexo.nome} tipo={anexo.tipo} tamanho={anexo.tamanho} onVer={() => void baixar(anexo.id, anexo.nome, true)} onBaixar={() => void baixar(anexo.id, anexo.nome, false)} />)}</ul>
                    ) : <p className="mt-1 text-slate-500">Nenhum comprovante nesta baixa.</p>}
                    {baixa.estorno ? <p className="mt-1 text-amber-800">Estorno{baixa.estorno.quando ? ` em ${formatarDataHoraFinanceira(baixa.estorno.quando)}` : ""}{baixa.estorno.usuario ? ` · ${baixa.estorno.usuario}` : ""}. Motivo: {baixa.estorno.motivo}</p> : null}
                    {!baixa.estornada && <button type="button" className="mt-2 font-semibold text-amber-800" onClick={() => { const motivoBaixa = window.prompt("Motivo do estorno desta baixa"); if (motivoBaixa && motivoBaixa.trim()) void acao(`/financeiro/baixas/${baixa.id}/estornar/`, { motivo: motivoBaixa.trim() }, () => setDetalhe(null), "Baixa estornada."); }}>Estornar esta baixa</button>}
                  </li>
                ))}
              </ul>
            </>
          )}
          <h3 className="mt-4 text-sm font-semibold">Comprovantes</h3>
          {detalhe.comprovantes && detalhe.comprovantes.length > 0 ? (
            <ul className="mt-2 space-y-2">{detalhe.comprovantes.map((anexo) => <ComprovanteSalvo key={anexo.id} nome={anexo.nome} tipo={anexo.tipo} tamanho={anexo.tamanho} onVer={() => void baixar(anexo.id, anexo.nome, true)} onBaixar={() => void baixar(anexo.id, anexo.nome, false)} />)}</ul>
          ) : <p className="mt-1 text-sm text-slate-500">Nenhum comprovante.</p>}
          <h3 className="mt-4 text-sm font-semibold">Histórico</h3>
          {detalhe.historico && detalhe.historico.length > 0 ? (
            <ol className="mt-2 space-y-2 border-l border-slate-200 pl-3">
              {detalhe.historico.map((evento, indice) => (
                <li key={indice} className="text-sm">
                  <p className={`font-semibold ${evento.acao === "estornada" ? "text-amber-800" : evento.acao === "cancelada" ? "text-slate-500" : "text-slate-800"}`}>{textoEvento(evento)}</p>
                  <p className="text-slate-500">{formatarDataHoraFinanceira(evento.quando)} · {evento.usuario || "usuário"}</p>
                  {evento.motivo ? <p className="text-slate-600">Motivo: {evento.motivo}</p> : null}
                  {evento.acao === "estornada" && evento.efeito_origem ? <p className="text-slate-600">Efeito na origem {dinheiro(evento.efeito_origem)}{evento.efeito_destino && evento.efeito_destino !== "0.00" ? ` e no destino ${dinheiro(evento.efeito_destino)}` : ""}.</p> : null}
                </li>
              ))}
            </ol>
          ) : <p className="mt-1 text-sm text-slate-500">Incluído por {detalhe.usuario || "usuário"} em {formatarDataHoraFinanceira(detalhe.criado_em)}.</p>}
        </Janela>
      )}

      {confirmando && (
        <Janela titulo={confirmando.item.tipo === "receita" ? "Confirmar recebimento" : confirmando.item.tipo === "despesa" ? "Confirmar pagamento" : "Confirmar transferência"} onFechar={() => setConfirmando(null)} estreita rodape={<div className="flex justify-end gap-2"><button type="button" className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold" onClick={() => setConfirmando(null)}>Cancelar</button><button type="button" disabled={salvando} className="rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60" onClick={() => void acao(`/financeiro/lancamentos/${confirmando.item.id}/confirmar/`, { data_efetiva: confirmando.data, valor_efetivo: confirmando.item.tipo === "transferencia" ? confirmando.item.valor : reaisParaApi(confirmando.valor), conta_id: confirmando.contaId || undefined, forma: confirmando.item.tipo === "transferencia" ? undefined : confirmando.forma, observacoes: confirmando.observacoes, comprovantes: confirmando.comprovantes, confirmar_negativo: confirmando.confirmarNegativo }, () => setConfirmando(null))}>{confirmando.confirmarNegativo ? "Confirmar mesmo assim" : "Confirmar"}</button></div>}>
          <p className="font-semibold">{confirmando.item.descricao}</p>
          <p className="mt-2 text-sm">Valor previsto {dinheiro(confirmando.item.valor)}. Nesta etapa a baixa é integral: o valor realizado permanece igual ao previsto e o histórico do valor original é preservado.</p>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <Campo rotulo="Data efetiva"><CampoDataFinanceira rotulo="Data da confirmação" valor={confirmando.data} onChange={(valor) => setConfirmando({ ...confirmando, data: valor })} className={seletor} /></Campo>
            {confirmando.item.tipo !== "transferencia" && <Campo rotulo="Valor desta baixa"><input inputMode="numeric" aria-label="Valor da baixa" value={confirmando.valor} onChange={(evento) => setConfirmando({ ...confirmando, valor: mascaraReais(evento.target.value) })} className={seletor} /></Campo>}
            <Campo rotulo="Valor efetivo"><input aria-label="Valor efetivo" value={dinheiro(confirmando.item.valor)} readOnly className={seletor} /></Campo>
            {confirmando.item.tipo === "transferencia" ? (
              <p className="text-sm sm:col-span-2">{confirmando.item.conta} → {confirmando.item.conta_destino}. A transferência só altera os saldos nesta confirmação.</p>
            ) : (
              <>
                <SeletorConta rotulo="Conta bancária" contas={resumo.contas} valor={confirmando.contaId} onChange={(valor) => setConfirmando({ ...confirmando, contaId: valor })} />
                <SeletorLista rotulo={confirmando.item.tipo === "receita" ? "Forma de recebimento" : "Forma de pagamento"} valor={confirmando.forma} pesquisar rotuloBusca="Buscar forma" opcoes={opcoesForma(confirmando.item.tipo)} onChange={(valor) => setConfirmando({ ...confirmando, forma: valor })} />
              </>
            )}
            <label className="block text-sm sm:col-span-2">Observações<textarea aria-label="Observações da confirmação" value={confirmando.observacoes} onChange={(evento) => setConfirmando({ ...confirmando, observacoes: evento.target.value })} rows={2} className={`${seletor} mt-1`} /></label>
            {confirmando.item.tipo !== "transferencia" && (
              <ComprovantesCampo anexos={confirmando.comprovantes} onChange={(anexos) => setConfirmando({ ...confirmando, comprovantes: anexos })} onInvalido={setErro} legenda="PDF, JPG ou PNG, até 5 MB. Até 3 comprovantes nesta baixa." />
            )}
          </div>
          {erro && <p className="mt-2 text-sm text-rose-700">{erro}</p>}
        </Janela>
      )}

      {cancelando && (
        <Janela titulo={cancelando.tipo === "transferencia" ? "Cancelar transferência" : "Cancelar lançamento"} onFechar={() => setCancelando(null)} estreita rodape={<div className="flex justify-end gap-2"><button type="button" className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold" onClick={() => setCancelando(null)}>Voltar</button><button type="button" disabled={salvando || !motivoCancelamento.trim()} className="rounded-xl bg-red-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60" onClick={() => void acao(`/financeiro/lancamentos/${cancelando.id}/cancelar/`, { motivo: motivoCancelamento }, () => setCancelando(null), "Lançamento cancelado.")}>Confirmar cancelamento</button></div>}>
          <dl className="grid gap-3 sm:grid-cols-2">
            <Leitura rotulo="Número">{cancelando.numero}</Leitura>
            <Leitura rotulo="Descrição">{cancelando.descricao}</Leitura>
            <Leitura rotulo="Valor">{dinheiro(cancelando.valor)}</Leitura>
            <Leitura rotulo="Conta bancária"><ContaResumo item={cancelando} /></Leitura>
            <Leitura rotulo={cancelando.tipo === "transferencia" ? "Data prevista" : "Vencimento"}>{formatar(cancelando.data_vencimento)}</Leitura>
          </dl>
          <p className="mt-3 text-sm text-slate-600">O registro permanece no histórico e o saldo bancário não muda. O valor sai dos previstos em aberto.</p>
          <Campo rotulo="Motivo do cancelamento"><textarea aria-label="Motivo do cancelamento" value={motivoCancelamento} onChange={(evento) => setMotivoCancelamento(evento.target.value)} rows={2} className={`${seletor} mt-1`} /></Campo>
          {erro && <p className="mt-2 text-sm text-rose-700">{erro}</p>}
        </Janela>
      )}

      {estornando && (
        <Janela titulo={estornando.tipo === "transferencia" ? "Estornar transferência" : "Estornar lançamento"} onFechar={() => setEstornando(null)} estreita rodape={<div className="flex justify-end gap-2"><button type="button" className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold" onClick={() => setEstornando(null)}>Cancelar</button><button type="button" disabled={salvando || !motivo.trim()} className="rounded-xl bg-red-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60" onClick={() => void acao(`/financeiro/lancamentos/${estornando.id}/estornar/`, { motivo, data_efetiva: dataEstorno }, () => setEstornando(null))}>Confirmar estorno</button></div>}>
          <p className="text-sm">{estornando.descricao} · {dinheiro(estornando.valor)}. O lançamento original permanece e a obrigação volta a ficar em aberto. Não é criado outro lançamento.</p>
          {estornando.tipo === "transferencia" && <p className="mt-2 text-sm">As duas contas são revertidas juntas.</p>}
          <Campo rotulo="Data efetiva do estorno"><CampoDataFinanceira rotulo="Data efetiva do estorno" valor={dataEstorno} onChange={setDataEstorno} className={seletor} /></Campo>
          <Campo rotulo="Motivo"><textarea aria-label="Motivo do estorno" value={motivo} onChange={(evento) => setMotivo(evento.target.value)} rows={2} className={`${seletor} mt-1`} /></Campo>
          <p className="mt-2 text-sm text-slate-600">O valor sai dos indicadores realizados e volta para os previstos em aberto, se o vencimento estiver no período.</p>
          {erro && <p className="mt-2 text-sm text-rose-700">{erro}</p>}
        </Janela>
      )}
    </div>
  );
}

const seletor = "mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-normal text-slate-900 disabled:bg-slate-100";

function Campo({ rotulo, children }: { rotulo: string; children: ReactNode }) {
  return <label className="block text-xs font-medium text-slate-600">{rotulo}{children}</label>;
}

function ponto(cor: string) {
  return <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: cor }} />;
}

function opcoesCategoria(categorias: { id: number; nome: string; cor: string; icone: string }[], vazio: string): OpcaoSeletor[] {
  return [
    { valor: "", rotulo: vazio },
    ...categorias.map((categoria) => ({
      valor: String(categoria.id),
      rotulo: categoria.nome,
      cor: categoria.cor || undefined,
      icone: categoria.icone ? <IconeCategoria id={categoria.icone} className="h-4 w-4" /> : undefined,
    })),
  ];
}

function opcoesSubcategoria(subs: { id: number; nome: string; icone: string }[], cor: string, vazio: string): OpcaoSeletor[] {
  return [
    { valor: "", rotulo: vazio },
    ...subs.map((sub) => ({
      valor: String(sub.id),
      rotulo: sub.nome,
      cor: cor || undefined,
      icone: sub.icone ? <IconeCategoria id={sub.icone} className="h-4 w-4" /> : undefined,
    })),
  ];
}

function opcoesSituacao(tipo: string): OpcaoSeletor[] {
  if (tipo === "transferencia") {
    return [
      { valor: "programada", rotulo: "Programada", icone: ponto("#1D4ED8") },
      { valor: "realizada", rotulo: "Transferido", icone: ponto("#059669") },
    ];
  }
  return [
    { valor: "previsto", rotulo: "Previsto", icone: ponto("#1D4ED8") },
    tipo === "receita"
      ? { valor: "recebido", rotulo: "Recebido", icone: ponto("#059669") }
      : { valor: "pago", rotulo: "Pago", icone: ponto("#059669") },
  ];
}

function rotuloObrigacao(codigo: string, recorte?: "pagar" | "receber" | "transferencias", tipo = ""): string {
  if (codigo === "a_vencer") return "A vencer";
  if (codigo === "vence_hoje") return "Vence hoje";
  if (codigo === "vencido") return "Vencido";
  if (codigo === "parcial") return "Parcial";
  if (codigo === "realizado") return recorte === "receber" || tipo === "receita" ? "Recebido no período" : "Pago no período";
  if (codigo === "aberto") return "Total em aberto";
  return codigo;
}

function mensagemListaVazia(obrigacao: string, recorte: "pagar" | "receber" | "transferencias" | undefined, exibirCancelados: boolean, tipo = ""): string {
  if (recorte === "transferencias") return exibirCancelados ? "Nenhuma transferência neste período." : "Nenhuma transferência em aberto neste período. As canceladas ficam ocultas.";
  if (obrigacao === "a_vencer") return recorte === "receber" ? "Nenhuma conta a vencer." : "Nenhuma conta a vencer.";
  if (obrigacao === "vence_hoje") return "Nenhuma conta vence hoje.";
  if (obrigacao === "vencido") return "Nenhuma conta vencida.";
  if (obrigacao === "parcial") return "Nenhuma conta parcial.";
  if (obrigacao === "realizado") return recorte === "receber" || tipo === "receita" ? "Nenhum recebimento neste período." : "Nenhum pagamento neste período.";
  if (obrigacao === "aberto") return recorte === "receber" || tipo === "receita" ? "Nenhuma conta a receber em aberto." : "Nenhuma conta em aberto.";
  return exibirCancelados ? "Nenhum lançamento neste período." : "Nenhum lançamento em aberto neste período. Os cancelados ficam ocultos.";
}

function opcoesSituacaoFiltro(recorte?: "pagar" | "receber" | "transferencias"): OpcaoSeletor[] {
  if (recorte === "transferencias") {
    return [
      { valor: "", rotulo: "Todas" },
      { valor: "programada", rotulo: "Programada", icone: ponto("#1D4ED8") },
      { valor: "realizado", rotulo: "Realizada", icone: ponto("#059669") },
      { valor: "cancelado", rotulo: "Cancelada", icone: ponto("#64748B") },
    ];
  }
  return [
    { valor: "", rotulo: "Todas" },
    { valor: "Previsto", rotulo: "Previsto", icone: ponto("#1D4ED8") },
    { valor: "Programada", rotulo: "Programada", icone: ponto("#1D4ED8") },
    { valor: "Recebido", rotulo: "Recebido", icone: ponto("#059669") },
    { valor: "Pago", rotulo: "Pago", icone: ponto("#059669") },
    { valor: "Transferido", rotulo: "Transferido", icone: ponto("#059669") },
    { valor: "Vencido", rotulo: "Vencido", icone: ponto("#E11D48") },
    { valor: "Cancelado", rotulo: "Cancelado", icone: ponto("#64748B") },
  ];
}

function opcoesForma(tipo: string): OpcaoSeletor[] {
  return formasDoTipo(tipo).map(([valor, rotulo]) => ({ valor, rotulo }));
}

function SeletorConta({ rotulo, contas, valor, onChange, desabilitado = false, vazio = "Escolha a conta", pesquisar = true }: { rotulo: string; contas: ContaOpcao[]; valor: string; onChange: (valor: string) => void; desabilitado?: boolean; vazio?: string; pesquisar?: boolean }) {
  const opcoes: OpcaoSeletor[] = [
    ...(vazio === "Escolha a conta" ? [] : [{ valor: "", rotulo: vazio }]),
    ...contas.map((conta) => ({
      valor: String(conta.id),
      rotulo: conta.instituicao ? `${conta.nome} · ${conta.instituicao}` : conta.nome,
      titulo: conta.nome,
      detalhe: conta.instituicao || "Sem instituição",
      busca: `${conta.nome} ${conta.instituicao}`,
      icone: <MarcaInstituicao codigo={conta.instituicao_codigo} nome={conta.instituicao || conta.nome} />,
    })),
  ];
  return <SeletorLista rotulo={rotulo} valor={valor} opcoes={opcoes} onChange={onChange} desabilitado={desabilitado} placeholder={vazio} pesquisar={pesquisar} rotuloBusca="Buscar conta ou instituição" vazio="Nenhuma conta encontrada." />;
}

function ComprovantesCampo({ anexos, onChange, onInvalido, legenda = "PDF, JPG ou PNG, até 5 MB. Até 3 comprovantes por lançamento." }: { anexos: Anexo[]; onChange: (anexos: Anexo[]) => void; onInvalido?: (mensagem: string) => void; legenda?: string }) {
  const entrada = useRef<HTMLInputElement>(null);
  const troca = useRef<number | null>(null);
  async function incluir(lista: FileList | null) {
    if (!lista) return;
    const indice = troca.current;
    troca.current = null;
    const lidos: Anexo[] = [];
    for (const arquivo of Array.from(lista)) {
      if (!comprovanteAceito(arquivo)) {
        onInvalido?.("O comprovante precisa ser PDF, JPG ou PNG de até 5 MB.");
        continue;
      }
      const anexo = await arquivoParaAnexo(arquivo);
      if (!["application/pdf", "image/jpeg", "image/png"].includes(anexo.tipo) || anexo.tamanho > 5_000_000) {
        onInvalido?.("O comprovante precisa ser PDF, JPG ou PNG de até 5 MB.");
        continue;
      }
      lidos.push(anexo);
    }
    if (indice !== null && lidos[0]) onChange(anexos.map((anexo, posicao) => posicao === indice ? lidos[0] : anexo));
    else onChange([...anexos, ...lidos].slice(0, 3));
  }
  return (
    <div className="space-y-2 sm:col-span-2">
      <button type="button" disabled={anexos.length >= 3} className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-800 disabled:opacity-50" onClick={() => { troca.current = null; entrada.current?.click(); }}>
        <Paperclip className="h-4 w-4" /> Anexar comprovante
      </button>
      <input ref={entrada} type="file" accept="application/pdf,image/jpeg,image/png" multiple className="sr-only" onChange={(evento) => { void incluir(evento.target.files); evento.target.value = ""; }} />
      <p className="text-xs text-slate-500">{legenda}</p>
      {anexos.map((anexo, indice) => (
        <article key={`${anexo.nome}-${indice}`} className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 px-3 py-2 text-sm">
          <Paperclip className="h-4 w-4 text-slate-500" />
          <div className="min-w-0 flex-1">
            <p className="truncate font-semibold">{anexo.nome}</p>
            <p className="text-xs text-slate-500">{formatoArquivo(anexo.tipo, anexo.nome)} · {tamanhoLegivel(anexo.tamanho)}</p>
          </div>
          <button type="button" className="font-semibold text-emerald-700" onClick={() => verAnexo(anexo)}>Visualizar</button>
          <button type="button" className="font-semibold text-slate-700" onClick={() => { troca.current = indice; entrada.current?.click(); }}>Substituir</button>
          <button type="button" className="font-semibold text-rose-700" onClick={() => onChange(anexos.filter((_, posicao) => posicao !== indice))}>Remover</button>
        </article>
      ))}
    </div>
  );
}

function ComprovanteSalvo({ nome, tipo, tamanho, onVer, onBaixar }: { nome: string; tipo: string; tamanho: number; onVer: () => void; onBaixar: () => void }) {
  return (
    <li className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200 px-3 py-2 text-sm">
      <Paperclip className="h-4 w-4 text-slate-500" />
      <div className="min-w-0 flex-1">
        <p className="truncate font-semibold">{nome}</p>
        <p className="text-xs text-slate-500">{formatoArquivo(tipo, nome)} · {tamanhoLegivel(tamanho)}</p>
      </div>
      <button type="button" className="font-semibold text-emerald-700" onClick={onVer}>Visualizar</button>
      <button type="button" className="font-semibold text-emerald-700" onClick={onBaixar}>Baixar</button>
    </li>
  );
}

function legendaTransferencia(realizada: boolean, altera: boolean) {
  if (!realizada) return "O saldo real permanece até a confirmação.";
  return altera ? "Este valor entra no saldo nesta gravação." : "A data é anterior à referência. O saldo desta conta não muda.";
}

function CartaoTransferencia({ conta, sentido, valor, projetado, legenda, aviso = false }: { conta: ContaOpcao; sentido: "saida" | "entrada"; valor: number; projetado: number; legenda: string; aviso?: boolean }) {
  return (
    <article className="rounded-2xl border border-slate-200 p-3">
      <div className="flex items-center gap-2">
        <MarcaInstituicao codigo={conta.instituicao_codigo} nome={conta.instituicao || conta.nome} />
        <div className="min-w-0">
          <p className="text-xs text-slate-500">{sentido === "saida" ? "Origem" : "Destino"}</p>
          <p className="truncate font-semibold">{conta.nome}</p>
        </div>
      </div>
      <p className="mt-2 text-sm">Saldo atual {dinheiro(conta.saldo_atual)}</p>
      <p className="text-sm">{sentido === "saida" ? "Saída" : "Entrada"} {dinheiro(valor.toFixed(2))}</p>
      <p className="text-sm font-semibold">Saldo projetado {dinheiro(projetado.toFixed(2))}</p>
      <p className="mt-1 text-xs text-slate-500">{legenda}</p>
      {aviso && <p className="mt-1 text-xs font-semibold text-amber-800">O saldo projetado fica negativo.</p>}
    </article>
  );
}

function formatoArquivo(tipo: string, nome: string) {
  const texto = `${tipo} ${nome}`.toLowerCase();
  if (texto.includes("pdf")) return "PDF";
  if (texto.includes("png")) return "PNG";
  return "JPG";
}

function tamanhoLegivel(bytes: number) {
  if (!bytes) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function verAnexo(anexo: Anexo) {
  const binario = Uint8Array.from(atob(anexo.conteudo), (caractere) => caractere.charCodeAt(0));
  const url = URL.createObjectURL(new Blob([binario], { type: anexo.tipo }));
  window.open(url, "_blank", "noopener");
}

function MenuAcoes({ item, aberto, onAbrir, onFechar, onDetalhe, onEditar, onConfirmar, onDuplicar, onCancelar, onEstornar }: {
  item: LancamentoLinha; aberto: boolean; onAbrir: () => void; onFechar: () => void; onDetalhe: () => void; onEditar: () => void;
  onConfirmar: () => void; onDuplicar: () => void; onCancelar: () => void; onEstornar: () => void;
}) {
  const transferencia = item.tipo === "transferencia";
  const duplicar = transferencia ? "Duplicar transferência" : "Duplicar lançamento";
  const confirmar = item.tipo === "receita" ? "Confirmar recebimento" : item.tipo === "despesa" ? "Confirmar pagamento" : "Confirmar transferência";
  const estornar = item.tipo === "receita" ? "Estornar recebimento" : item.tipo === "despesa" ? "Estornar pagamento" : "Estornar transferência";
  const icone = "h-4 w-4";
  return (
    <MenuFlutuante aberto={aberto} onAbrir={onAbrir} onFechar={onFechar} rotulo={`Ações de ${item.descricao}`}>
      <ItemMenu icone={<Eye className={icone} />} onClick={() => { onFechar(); onDetalhe(); }}>Visualizar detalhes</ItemMenu>
      {item.status === "previsto" && item.forma !== "cartao_credito" && <ItemMenu icone={<Pencil className={icone} />} onClick={() => { onFechar(); onEditar(); }}>{transferencia ? "Editar transferência" : "Editar lançamento"}</ItemMenu>}
      {item.status === "previsto" && item.forma !== "cartao_credito" && <ItemMenu tom="confirmar" icone={<Check className={icone} />} onClick={() => { onFechar(); onConfirmar(); }}>{confirmar}</ItemMenu>}
      <ItemMenu icone={<Copy className={icone} />} onClick={() => { onFechar(); onDuplicar(); }}>{duplicar}</ItemMenu>
      {item.status === "previsto" && item.forma !== "cartao_credito" && Number(item.valor_pago || 0) === 0 && <ItemMenu tom="cancelar" icone={<Ban className={icone} />} onClick={() => { onFechar(); onCancelar(); }}>{transferencia ? "Cancelar transferência" : "Cancelar lançamento"}</ItemMenu>}
      {item.status === "realizado" && <ItemMenu tom="estorno" icone={<Undo2 className={icone} />} onClick={() => { onFechar(); onEstornar(); }}>{estornar}</ItemMenu>}
    </MenuFlutuante>
  );
}

function Janela({ titulo, onFechar, children, estreita = false, ampla = false, rodape }: { titulo: string; onFechar: () => void; children: ReactNode; estreita?: boolean; ampla?: boolean; rodape?: ReactNode }) {
  return <JanelaFinanceira titulo={titulo} onFechar={onFechar} estreita={estreita} ampla={ampla} rodape={rodape}>{children}</JanelaFinanceira>;
}

function prepararEdicao(item: LancamentoLinha, definir: (valor: Formulario) => void, fecharMenu: (valor: number | null) => void) {
  fecharMenu(null);
  definir(comVersao({
    tipo: item.tipo as Formulario["tipo"], id: item.id, origemId: null, chave: "", descricao: item.descricao, valor: dinheiro(item.valor),
    competencia: item.data_competencia.slice(0, 7), vencimento: item.data_vencimento, efetiva: item.data_pagamento,
    situacao: item.tipo === "transferencia" ? (item.status === "realizado" ? "realizada" : "programada") : item.status === "realizado" ? (item.tipo === "receita" ? "recebido" : "pago") : "previsto",
    contaId: item.conta_id ? String(item.conta_id) : "", destinoId: item.conta_destino_id ? String(item.conta_destino_id) : "",
    categoriaId: item.categoria_id ? String(item.categoria_id) : "", subcategoriaId: item.subcategoria_id ? String(item.subcategoria_id) : "",
    forma: item.forma || "a_definir", observacoes: item.observacoes || "", confirmarNegativo: false,
    travado: item.status === "realizado" || Number(item.valor_pago || 0) > 0, comprovantes: [],
    identificador: "", memoriaChave: "", confirmarDuplicidade: false,
    responsavelId: item.responsavel_usuario_id ? String(item.responsavel_usuario_id) : "", compartilhado: Boolean(item.compartilhado),
    ...serieInicial(), competenciaManual: true, serieId: item.serie_id || null,
  }, item.versao || ""));
}

function prepararDuplicacao(item: LancamentoLinha, definir: (valor: Formulario) => void, fecharMenu: (valor: number | null) => void) {
  fecharMenu(null);
  definir(comVersao({
    tipo: item.tipo as Formulario["tipo"], id: null, origemId: item.id, chave: crypto.randomUUID(),
    descricao: item.descricao, valor: dinheiro(item.valor), competencia: item.data_competencia.slice(0, 7), vencimento: item.data_vencimento,
    efetiva: "", situacao: item.tipo === "transferencia" ? "programada" : "previsto",
    contaId: item.conta_id ? String(item.conta_id) : "", destinoId: item.conta_destino_id ? String(item.conta_destino_id) : "",
    categoriaId: item.categoria_id ? String(item.categoria_id) : "", subcategoriaId: item.subcategoria_id ? String(item.subcategoria_id) : "",
    forma: item.forma || "a_definir", observacoes: item.observacoes || "", confirmarNegativo: false, travado: false, comprovantes: [],
    identificador: "", memoriaChave: "", confirmarDuplicidade: false,
    responsavelId: item.responsavel_usuario_id ? String(item.responsavel_usuario_id) : "", compartilhado: Boolean(item.compartilhado),
    ...serieInicial(), competenciaManual: true,
  }));
}

function abrirCancelamento(
  item: LancamentoLinha,
  definir: (valor: LancamentoLinha | null) => void,
  definirMotivo: (valor: string) => void,
  fecharMenu: (valor: number | null) => void,
  definirErro: (valor: string) => void,
) {
  fecharMenu(null);
  definirErro("");
  definirMotivo("");
  definir(item);
}

function abrirConfirmacao(item: LancamentoLinha, definir: (valor: Baixa) => void, fecharMenu: (valor: number | null) => void) {
  fecharMenu(null);
  definir({
    item, data: hoje(), contaId: item.conta_id ? String(item.conta_id) : "", forma: item.forma || "a_definir",
    valor: dinheiro(item.restante || item.valor),
    observacoes: item.observacoes || "", comprovantes: [], confirmarNegativo: false,
  });
}

function Selo({ item, situacao = false, transferencia = false }: { item: LancamentoLinha; situacao?: boolean; transferencia?: boolean }) {
  const classe = situacao
    ? classeSituacao(item.situacao)
    : item.tipo === "receita" ? "bg-emerald-100 text-emerald-800" : item.tipo === "despesa" ? "bg-rose-100 text-rose-800" : "bg-blue-100 text-blue-800";
  const rotulo = situacao ? (transferencia && item.situacao === "Transferido" ? "Realizada" : item.situacao) : item.tipo_rotulo;
  return <span className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${classe}`}>{rotulo}</span>;
}
function fundoTipo(tipo: string) { return tipo === "receita" ? "bg-emerald-600" : tipo === "despesa" ? "bg-rose-600" : "bg-blue-700"; }
function datas(item: LancamentoLinha, transferencia = false) {
  if (transferencia) return <span>Prev. {formatar(item.data_vencimento)}<br />{item.data_pagamento ? `Efetiva ${formatar(item.data_pagamento)}` : "Sem realização"}</span>;
  return <span>Comp. {formatarMes(item.competencia || item.data_competencia)}<br />Venc. {formatar(item.data_vencimento)}<br />{item.data_pagamento ? formatar(item.data_pagamento) : "Sem realização"}</span>;
}
function dataPrincipal(item: LancamentoLinha) { return formatar(item.data_pagamento || item.data_vencimento); }
function Leitura({ rotulo, children }: { rotulo: string; children: ReactNode }) {
  return <div><dt className="text-xs font-medium text-slate-500">{rotulo}</dt><dd className="mt-0.5 text-sm text-slate-900">{children}</dd></div>;
}
function formatar(valor?: string) { if (!valor) return "—"; const [ano, mes, dia] = valor.slice(0, 10).split("-"); return dia && mes && ano ? `${dia}/${mes}/${ano}` : "—"; }
function assinaturaSerie(form: Formulario) {
  return [
    form.descricao, form.tipo, form.modalidade, form.valor, form.valorModo, form.frequencia, form.intervalo, form.unidade,
    form.competencia, form.vencimento, form.quantidade, form.termino, form.dataFim, form.ultimoDia ? "1" : "0",
  ].join("|");
}

function rotuloTipo(tipo?: string) {
  if (tipo === "receita") return "Receita";
  if (tipo === "despesa") return "Despesa";
  return "Lançamento";
}

function rotuloFrequencia(frequencia?: string) {
  const nomes: Record<string, string> = { diaria: "Diária", semanal: "Semanal", quinzenal: "Quinzenal", mensal: "Mensal", anual: "Anual", personalizada: "Personalizada" };
  return nomes[frequencia || ""] || "Recorrente";
}

function rotuloForma(codigo?: string) {
  return FORMAS_LANCAMENTO.find(([valor]) => valor === codigo)?.[1] || codigo || "—";
}

function textoErro(dados?: { detail?: string; valor?: string }) {
  if (!dados) return "";
  if (dados.detail) return dados.detail;
  if (dados.valor) return dados.valor;
  const texto = Object.values(dados).find((valor) => typeof valor === "string");
  return typeof texto === "string" ? texto : "";
}

function formatarMes(valor?: string) {
  if (!valor) return "—";
  if (valor.includes("/")) {
    const [mes, ano] = valor.split("/");
    return mes && ano ? `${mes.padStart(2, "0")}/${ano}` : "—";
  }
  const [ano, mes] = valor.slice(0, 7).split("-");
  return mes && ano ? `${mes}/${ano}` : "—";
}
function dinheiro(valor?: string) { const numero = Number(String(valor || "0").replace(",", ".")); return numero.toLocaleString("pt-BR", { style: "currency", currency: "BRL" }); }
function rotuloAcao(acao: string) { return ({ criada: "Inclusão", alterada: "Edição", confirmada: "Confirmação", cancelada: "Cancelamento", estornada: "Estorno", duplicada: "Duplicação" } as Record<string, string>)[acao] || acao; }
function textoEvento(evento: { acao: string; origem?: number | null }) {
  const base = rotuloAcao(evento.acao);
  return evento.origem ? `${base} do lançamento nº ${evento.origem}` : base;
}
function rotuloSalvar(formulario: Formulario, negativo: boolean) {
  if (negativo) return "Confirmar saldo negativo";
  if (formulario.id) return "Salvar alterações";
  if (formulario.tipo === "receita") return "Salvar receita";
  if (formulario.tipo === "despesa") return "Salvar despesa";
  return "Salvar transferência";
}
function mensagemErro(dados: unknown, padrao: string) {
  if (typeof dados === "string" && dados.trim()) return dados;
  if (!dados || typeof dados !== "object") return padrao;
  const registro = dados as Record<string, unknown>;
  for (const chave of ["detail", "motivo", "valor_efetivo", "descricao", "origem_id"]) {
    const valor = registro[chave];
    if (typeof valor === "string" && valor.trim()) return valor;
    if (Array.isArray(valor) && typeof valor[0] === "string") return valor[0];
  }
  return padrao;
}
function ContaResumo({ item, transferencia = false }: { item: LancamentoLinha; transferencia?: boolean }) {
  if (!transferencia || !item.conta_destino) {
    return <span className="inline-flex items-center gap-2"><MarcaInstituicao codigo={item.instituicao_codigo} nome={item.instituicao || item.conta} />{item.conta}{item.conta_destino ? ` → ${item.conta_destino}` : ""}</span>;
  }
  const cruzada = Boolean(item.responsavel_origem && item.responsavel_destino && item.responsavel_origem !== item.responsavel_destino);
  return (
    <span className="inline-flex max-w-full flex-col gap-1" aria-label={`${item.conta} para ${item.conta_destino}`}>
      <span className="inline-flex items-center gap-1.5">
        <MarcaInstituicao codigo={item.instituicao_codigo} nome={item.instituicao || item.conta} />
        <span>
          <span className="block whitespace-nowrap">{item.conta}</span>
          {item.responsavel_origem ? <span className="block text-[11px] text-slate-500">{item.responsavel_origem}</span> : null}
        </span>
        <ArrowRight className="h-3.5 w-3.5 shrink-0 text-slate-500" aria-hidden />
      </span>
      <span className="inline-flex items-center gap-1.5">
        <MarcaInstituicao codigo={item.instituicao_destino_codigo} nome={item.instituicao_destino || item.conta_destino} />
        <span>
          <span className="block whitespace-nowrap">{item.conta_destino}</span>
          {item.responsavel_destino ? <span className={`block text-[11px] ${cruzada ? "font-semibold text-slate-700" : "text-slate-500"}`}>{item.responsavel_destino}</span> : null}
        </span>
      </span>
    </span>
  );
}
