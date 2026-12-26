"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, FileText, PlusCircle, Search, Upload } from "lucide-react";
import apiClient from "@/lib/api-client";
import { dinheiro } from "@/lib/financeiro-tipos";
import { dataBr } from "@/lib/cartao-financeiro";
import type { CategoriaCompra } from "@/lib/compra-financeiro";
import { CampoCompetenciaFinanceira } from "./CampoDataFinanceira";
import { JanelaFinanceira } from "./JanelaFinanceira";
import { SeletorLista } from "./SeletorLista";

type CartaoOpcao = { id: number; nome: string; final: string; instituicao_codigo?: string };

type Candidata = { id: number; descricao: string; estabelecimento?: string; data_compra: string; valor_total: string; valor_parcela?: string; parcela?: string; cartao?: string; final?: string };
type DespesaParecida = { id: number; descricao: string; valor: string; forma: string; data_vencimento: string };

type ItemImportacao = {
  id: number;
  linha: number;
  data_compra: string;
  descricao: string;
  estabelecimento?: string;
  valor: string;
  natureza: string;
  parcela: string;
  situacao: string;
  acao: string;
  categoria_sugerida: string;
  subcategoria_sugerida?: string;
  categoria_id?: number | null;
  subcategoria_id?: number | null;
  compra_id?: number | null;
  compra_descricao: string;
  compra_categoria?: string;
  compra_subcategoria?: string;
  compra_responsavel?: string;
  identificacao_externa?: string;
  candidatas?: Candidata[];
  despesas_parecidas?: DespesaParecida[];
  justificativa?: string;
  revisao_feita?: boolean;
};

type Contagens = { criadas: number; conciliadas: number; ignoradas: number; desfeitas: number; linhas: number };

type Previa = {
  id?: number;
  hash_arquivo?: string;
  precisa_mapeamento?: boolean;
  cabecalhos?: string[];
  competencia?: string;
  fechamento?: string;
  vencimento?: string;
  fatura_situacao?: string;
  formato?: string;
  exige_fatura_fechada?: boolean;
  aviso_cartao?: string;
  aviso_ia?: string;
  aviso_classificacao?: string;
  paginas?: number;
  cartao_sugerido_id?: number | null;
  totais?: {
    valor_informado: string;
    compras_cadastradas: string;
    compras_existentes?: string;
    compras_novas: string;
    possiveis_duplicidades?: string;
    creditos: string;
    tarifas: string;
    compras_nao_encontradas?: Candidata[];
    total_calculado: string;
    diferenca: string;
    divergente: boolean;
    origem_divergencia?: string[];
    leitura_incompleta?: boolean;
  };
  itens?: ItemImportacao[];
  contagens?: Contagens;
  retencao?: string;
  situacao?: string;
};

const CAMPOS = [
  ["data", "Data"],
  ["descricao", "Descrição"],
  ["valor", "Valor"],
  ["parcela", "Parcela"],
  ["cartao", "Cartão"],
  ["id", "Identificador"],
] as const;

const FILTROS = [
  ["todas", "Todas"],
  ["existentes", "Compras existentes"],
  ["novas", "Novas compras"],
  ["revisao", "Revisão necessária"],
  ["divergencias", "Divergências"],
  ["sem_classificacao", "Sem classificação"],
] as const;

function rotuloSituacao(situacao: string) {
  return ({
    nova: "Nova compra",
    existente: "Compra existente identificada",
    possivel_duplicata: "Revisão necessária",
    revisao_necessaria: "Revisão necessária",
    ignorada: "Linha ignorada",
    conciliada: "Compra conciliada",
    criada: "Nova compra",
  } as Record<string, string>)[situacao] || situacao;
}

function rotuloNatureza(natureza: string) {
  return ({ compra: "Compra", tarifa: "Tarifa", credito: "Crédito" } as Record<string, string>)[natureza] || natureza;
}

function tamanhoArquivo(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1).replace(".", ",")} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2).replace(".", ",")} MB`;
}

function arquivoAceito(arquivo: File) {
  const nome = arquivo.name.toLowerCase();
  const pdf = nome.endsWith(".pdf");
  const ofx = nome.endsWith(".ofx");
  const csv = nome.endsWith(".csv") || nome.endsWith(".txt");
  if (!pdf && !ofx && !csv) return "Envie a fatura em PDF, OFX ou CSV.";
  if (pdf && arquivo.size > 5 * 1024 * 1024) return "O PDF da fatura precisa ter até 5 MB.";
  if (!pdf && arquivo.size > 2 * 1024 * 1024) return "O arquivo OFX ou CSV precisa ter até 2 MB.";
  return "";
}

function precisaRevisao(item: ItemImportacao) {
  return item.situacao === "revisao_necessaria" || item.situacao === "possivel_duplicata" || (item.despesas_parecidas || []).length > 0;
}

export function ImportarFatura({
  cartoes,
  cartaoInicial = "",
  onFechar,
  onConcluido,
}: {
  cartoes: CartaoOpcao[];
  cartaoInicial?: string;
  onFechar: () => void;
  onConcluido: () => void;
}) {
  const entrada = useRef<HTMLInputElement>(null);
  const gravando = useRef(false);
  const [cartao, setCartao] = useState(cartaoInicial || (cartoes[0] ? String(cartoes[0].id) : ""));
  const [competencia, setCompetencia] = useState("");
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [arrastando, setArrastando] = useState(false);
  const [previa, setPrevia] = useState<Previa | null>(null);
  const [itens, setItens] = useState<ItemImportacao[]>([]);
  const [categorias, setCategorias] = useState<CategoriaCompra[]>([]);
  const [erro, setErro] = useState("");
  const [salvando, setSalvando] = useState(false);
  const [confirmarFechada, setConfirmarFechada] = useState(false);
  const [confirmarDivergencia, setConfirmarDivergencia] = useState(false);
  const [confirmarCartao, setConfirmarCartao] = useState(false);
  const [mapeamento, setMapeamento] = useState<Record<string, string>>({});
  const [salvarPadrao, setSalvarPadrao] = useState(true);
  const [resultado, setResultado] = useState<Previa | null>(null);
  const [filtro, setFiltro] = useState<(typeof FILTROS)[number][0]>("todas");
  const [busca, setBusca] = useState("");
  const [detalheId, setDetalheId] = useState<number | null>(null);

  useEffect(() => {
    void apiClient.get<{ categorias: CategoriaCompra[] }>("/financeiro/categorias/").then((resposta) => {
      setCategorias((resposta.data.categorias || []).filter((item) => item.tipo === "despesa"));
    }).catch(() => setCategorias([]));
  }, []);

  function atualizar(id: number, parcial: Partial<ItemImportacao>) {
    setItens((atuais) => atuais.map((item) => item.id === id ? { ...item, ...parcial } : item));
  }

  function receberArquivo(proximo: File | null) {
    if (!proximo) {
      setArquivo(null);
      return;
    }
    const falha = arquivoAceito(proximo);
    if (falha) {
      setErro(falha);
      setArquivo(null);
      return;
    }
    setErro("");
    setArquivo(proximo);
    setPrevia(null);
    setItens([]);
  }

  const motivoBloqueio = useMemo(() => {
    if (salvando) return previa?.id ? "A importação está sendo gravada." : "O arquivo está sendo processado.";
    if (!previa?.id) {
      if (!cartao) return "Escolha o cartão da fatura.";
      if (!arquivo) return "Selecione o arquivo PDF, OFX ou CSV.";
      return "";
    }
    if (previa.totais?.leitura_incompleta) return "A leitura do documento ficou incompleta. Envie o arquivo novamente.";
    if (previa.precisa_mapeamento) return "Confira o mapeamento das colunas do CSV.";
    const pendente = itens.find((item) => precisaRevisao(item) && (!item.revisao_feita || item.acao === "revisar" || !item.acao));
    if (pendente) return "Revise cada possível duplicidade antes de confirmar.";
    if (itens.some((item) => item.acao === "ignorar" && precisaRevisao(item) && !String(item.justificativa || "").trim())) {
      return "Informe a justificativa das linhas ignoradas.";
    }
    if (itens.some((item) => item.acao === "conciliar" && !item.compra_id)) return "Escolha a compra correspondente das linhas conciliadas.";
    const usadas = itens.filter((item) => item.acao === "conciliar" && item.compra_id).map((item) => item.compra_id);
    if (new Set(usadas).size !== usadas.length) return "A mesma compra não pode conciliar duas linhas da fatura.";
    if (previa.aviso_cartao && !confirmarCartao) return "Confirme o cartão da fatura antes de gravar.";
    if (previa.exige_fatura_fechada && !confirmarFechada) return "Confirme a conciliação nesta fatura fechada.";
    if (previa.totais?.divergente && !confirmarDivergencia) return "Resolva a diferença de valores ou confirme a origem da divergência.";
    return "";
  }, [arquivo, cartao, confirmarCartao, confirmarDivergencia, confirmarFechada, itens, previa, salvando]);

  const visiveis = useMemo(() => {
    const termo = busca.trim().toLocaleLowerCase("pt-BR");
    return itens.filter((item) => {
      if (filtro === "existentes" && item.situacao !== "existente" && item.acao !== "conciliar") return false;
      if (filtro === "novas" && item.situacao !== "nova" && item.acao !== "criar") return false;
      if (filtro === "revisao" && !precisaRevisao(item)) return false;
      if (filtro === "divergencias" && !(precisaRevisao(item) || item.acao === "revisar")) return false;
      if (filtro === "sem_classificacao" && (item.acao === "conciliar" || item.categoria_id)) return false;
      if (!termo) return true;
      const valor = `${item.valor} ${dinheiro(item.valor)}`.toLocaleLowerCase("pt-BR");
      return `${item.descricao} ${item.estabelecimento || ""} ${item.compra_descricao} ${valor}`.toLocaleLowerCase("pt-BR").includes(termo);
    });
  }, [busca, filtro, itens]);

  const contagensFiltro = useMemo(() => ({
    todas: itens.length,
    existentes: itens.filter((item) => item.situacao === "existente" || item.acao === "conciliar").length,
    novas: itens.filter((item) => item.situacao === "nova" || item.acao === "criar").length,
    revisao: itens.filter((item) => precisaRevisao(item)).length,
    divergencias: itens.filter((item) => precisaRevisao(item) || item.acao === "revisar").length,
    sem_classificacao: itens.filter((item) => item.acao !== "conciliar" && !item.categoria_id).length,
  }), [itens]);

  const resumoCategorias = useMemo(() => {
    const mapa = new Map<string, { existentes: number; novas: number }>();
    for (const item of itens) {
      if (item.acao === "ignorar") continue;
      const nome = item.acao === "conciliar"
        ? (item.compra_categoria || "Sem classificação")
        : (categorias.find((cat) => cat.id === item.categoria_id)?.nome || "Sem classificação");
      const atual = mapa.get(nome) || { existentes: 0, novas: 0 };
      if (item.acao === "conciliar") atual.existentes += Number(item.valor || 0);
      else atual.novas += Number(item.valor || 0);
      mapa.set(nome, atual);
    }
    return [...mapa.entries()];
  }, [categorias, itens]);

  async function enviarPrevia() {
    if (motivoBloqueio && !previa?.id) {
      setErro(motivoBloqueio);
      return;
    }
    if (!arquivo || !cartao) {
      setErro("Escolha o cartão e o arquivo PDF, OFX ou CSV.");
      return;
    }
    setSalvando(true);
    setErro("");
    try {
      const corpo = new FormData();
      corpo.append("arquivo", arquivo);
      corpo.append("cartao_id", cartao);
      if (competencia) corpo.append("competencia", competencia);
      if (Object.keys(mapeamento).length) corpo.append("mapeamento", JSON.stringify(mapeamento));
      if (salvarPadrao) corpo.append("salvar_mapeamento", "true");
      const resposta = await apiClient.post<Previa>("/financeiro/faturas/importar/previa/", corpo);
      if (resposta.data.precisa_mapeamento) {
        setErro("Confira o mapeamento das colunas do CSV.");
        setPrevia(resposta.data);
        return;
      }
      setPrevia(resposta.data);
      setItens(resposta.data.itens || []);
      if (resposta.data.cartao_sugerido_id) setCartao(String(resposta.data.cartao_sugerido_id));
    } catch (falha: unknown) {
      const dados = (falha as { response?: { data?: { detail?: string; arquivo?: string } } }).response?.data;
      setErro(dados?.detail || dados?.arquivo || "Não foi possível ler o arquivo.");
    } finally {
      setSalvando(false);
    }
  }

  async function confirmar() {
    if (!previa?.id || gravando.current) return;
    if (motivoBloqueio) {
      setErro(motivoBloqueio);
      return;
    }
    gravando.current = true;
    setSalvando(true);
    setErro("");
    try {
      const resposta = await apiClient.post<Previa>(`/financeiro/faturas/importacoes/${previa.id}/confirmar/`, {
        previa_id: previa.id,
        hash_arquivo: previa.hash_arquivo,
        itens: itens.map((item) => ({
          id: item.id,
          acao: item.acao,
          compra_id: item.compra_id || undefined,
          categoria_id: item.categoria_id || undefined,
          subcategoria_id: item.subcategoria_id || undefined,
          justificativa: item.justificativa || "",
          revisao_feita: Boolean(item.revisao_feita),
        })),
        confirmar_fatura_fechada: confirmarFechada,
        confirmar_divergencia: confirmarDivergencia,
        confirmar_cartao: confirmarCartao,
      });
      setResultado(resposta.data);
      onConcluido();
    } catch (falha: unknown) {
      const dados = (falha as { response?: { data?: { detail?: string } } }).response?.data;
      setErro(dados?.detail || "Não foi possível confirmar a importação.");
    } finally {
      gravando.current = false;
      setSalvando(false);
    }
  }

  if (resultado) {
    const contagens = resultado.contagens;
    return (
      <JanelaFinanceira titulo="Importação confirmada" larga onFechar={onFechar} rodape={(
        <div className="flex justify-end"><button type="button" className="rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white" onClick={onFechar}>Fechar</button></div>
      )}>
        <p className="text-sm text-slate-600">A fatura {resultado.competencia} recebeu a importação. O saldo bancário permanece igual.</p>
        {contagens && (
          <dl className="mt-4 grid gap-2 rounded-xl bg-slate-50 p-3 text-sm sm:grid-cols-2">
            <div><dt className="text-xs text-slate-500">Compras criadas</dt><dd className="font-semibold">{contagens.criadas}</dd></div>
            <div><dt className="text-xs text-slate-500">Compras conciliadas</dt><dd className="font-semibold">{contagens.conciliadas}</dd></div>
            <div><dt className="text-xs text-slate-500">Linhas ignoradas</dt><dd className="font-semibold">{contagens.ignoradas}</dd></div>
            <div><dt className="text-xs text-slate-500">Linhas lidas</dt><dd className="font-semibold">{contagens.linhas}</dd></div>
          </dl>
        )}
      </JanelaFinanceira>
    );
  }

  const diferencaZerada = previa?.totais ? !previa.totais.divergente : false;

  return (
    <JanelaFinanceira
      titulo="Importar fatura"
      larga
      onFechar={onFechar}
      rodape={(
        <div className="space-y-2">
          {previa?.id && motivoBloqueio && <p className="text-xs text-amber-800">{motivoBloqueio}</p>}
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <button type="button" className="rounded-xl border px-4 py-2 text-sm" onClick={onFechar}>Cancelar</button>
            {!previa?.id ? (
              <button type="button" disabled={salvando || Boolean(motivoBloqueio)} className="rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60" onClick={() => void enviarPrevia()}>{salvando ? "Lendo arquivo..." : "Ler arquivo"}</button>
            ) : (
              <button type="button" disabled={salvando || Boolean(motivoBloqueio)} className="rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60" onClick={() => void confirmar()}>{salvando ? "Gravando..." : "Confirmar importação"}</button>
            )}
          </div>
        </div>
      )}
    >
      {!previa?.id && <p className="text-sm text-slate-600">Envie a fatura em PDF, OFX ou CSV. A leitura só monta a conferência. Nada é gravado antes da confirmação.</p>}
      <p className="mt-2 text-xs text-slate-500">O documento será processado por inteligência artificial quando for PDF. Confira os dados antes de confirmar.</p>
      {erro && <p className="mt-3 rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-800">{erro}</p>}
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <SeletorLista rotulo="Cartão" valor={cartao} opcoes={cartoes.map((item) => ({ valor: String(item.id), rotulo: `${item.nome} · ${item.final}` }))} onChange={setCartao} />
        <label className="text-sm">Competência
          <CampoCompetenciaFinanceira rotulo="Competência" valor={competencia} onChange={setCompetencia} className="mt-1 w-full rounded-xl border px-3 py-2" />
        </label>
        <div
          className={`sm:col-span-2 rounded-2xl border border-dashed ${previa?.id ? "p-3" : "p-4"} ${arrastando ? "border-emerald-500 bg-emerald-50" : "border-slate-300 bg-slate-50"}`}
          onDragOver={(evento) => { evento.preventDefault(); setArrastando(true); }}
          onDragLeave={() => setArrastando(false)}
          onDrop={(evento) => { evento.preventDefault(); setArrastando(false); receberArquivo(evento.dataTransfer.files?.[0] || null); }}
        >
          {!previa?.id && (
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-start gap-3">
                <span className="rounded-xl bg-white p-2 text-slate-700"><Upload className="h-5 w-5" /></span>
                <div>
                  <p className="text-sm font-semibold text-slate-900">Selecionar fatura</p>
                  <p className="text-xs text-slate-500">PDF, OFX ou CSV. No computador, também é possível arrastar o arquivo.</p>
                </div>
              </div>
              <button type="button" className="rounded-xl bg-slate-900 px-3 py-2 text-sm font-semibold text-white" onClick={() => entrada.current?.click()}>Selecionar fatura</button>
            </div>
          )}
          <input ref={entrada} type="file" accept=".pdf,.ofx,.csv,.txt,application/pdf" className="sr-only" onChange={(evento) => { receberArquivo(evento.target.files?.[0] || null); evento.target.value = ""; }} />
          {arquivo && (
            <div className={`${previa?.id ? "" : "mt-3"} flex flex-wrap items-center gap-2 rounded-xl bg-white px-3 py-2 text-sm`}>
              <FileText className="h-4 w-4 text-slate-500" />
              <div className="min-w-0 flex-1">
                <p className="truncate font-semibold">{arquivo.name}</p>
                <p className="text-xs text-slate-500">{tamanhoArquivo(arquivo.size)}</p>
              </div>
              <button type="button" className="font-semibold text-slate-700" onClick={() => entrada.current?.click()}>Substituir</button>
              <button type="button" className="font-semibold text-rose-700" onClick={() => receberArquivo(null)}>Remover</button>
            </div>
          )}
          {salvando && !previa?.id && <p className="mt-3 text-sm font-medium text-slate-700">Lendo o arquivo da fatura...</p>}
        </div>
      </div>
      {previa?.aviso_ia && <p className="mt-3 rounded-xl bg-violet-50 px-3 py-2 text-xs text-violet-950">{previa.aviso_ia}{previa.paginas ? ` Páginas lidas: ${previa.paginas}.` : ""}</p>}
      {previa?.aviso_classificacao && <p className="mt-3 rounded-xl bg-amber-50 px-3 py-2 text-xs text-amber-950">{previa.aviso_classificacao}</p>}
      {previa?.aviso_cartao && (
        <label className="mt-3 flex items-start gap-2 text-sm"><input type="checkbox" checked={confirmarCartao} onChange={(e) => setConfirmarCartao(e.target.checked)} />{previa.aviso_cartao}</label>
      )}
      {previa?.precisa_mapeamento && (
        <div className="mt-4 space-y-2 rounded-xl border border-slate-200 p-3">
          <p className="text-sm font-semibold">Mapeamento das colunas</p>
          {CAMPOS.map(([campo, rotulo]) => (
            <SeletorLista
              key={campo}
              rotulo={rotulo}
              valor={mapeamento[campo] || ""}
              opcoes={[{ valor: "", rotulo: "Não usar" }, ...(previa.cabecalhos || []).map((nome) => ({ valor: nome, rotulo: nome }))]}
              onChange={(valor) => setMapeamento({ ...mapeamento, [campo]: valor })}
            />
          ))}
          <label className="flex items-start gap-2 text-sm"><input type="checkbox" checked={salvarPadrao} onChange={(e) => setSalvarPadrao(e.target.checked)} />Salvar este padrão para a instituição do cartão.</label>
        </div>
      )}
      {previa?.totais && (
        <div className="mt-4 space-y-2">
          <div className="grid grid-cols-2 gap-2 lg:grid-cols-5">
            <div className="rounded-2xl border border-slate-200 bg-white p-2 sm:p-3"><p className="text-[11px] text-slate-500">Valor informado pela instituição</p><p className="mt-1 text-sm font-bold">{dinheiro(previa.totais.valor_informado)}</p></div>
            <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-2 sm:p-3"><p className="flex items-center gap-1 text-[11px] text-emerald-800"><CheckCircle2 className="h-3.5 w-3.5" /> Compras existentes identificadas</p><p className="mt-1 text-sm font-bold text-emerald-900">{dinheiro(previa.totais.compras_existentes || previa.totais.compras_cadastradas)}</p></div>
            <div className="rounded-2xl border border-sky-200 bg-sky-50 p-2 sm:p-3"><p className="flex items-center gap-1 text-[11px] text-sky-800"><PlusCircle className="h-3.5 w-3.5" /> Novas compras</p><p className="mt-1 text-sm font-bold text-sky-900">{dinheiro(previa.totais.compras_novas)}</p></div>
            <div className="rounded-2xl border border-slate-200 bg-slate-50 p-2 sm:p-3"><p className="text-[11px] text-slate-500">Total calculado</p><p className="mt-1 text-sm font-bold">{dinheiro(previa.totais.total_calculado)}</p></div>
            <div className={`col-span-2 rounded-2xl border p-2 sm:col-span-1 sm:p-3 ${diferencaZerada ? "border-emerald-200 bg-emerald-50" : "border-rose-200 bg-rose-50"}`}><p className={`flex items-center gap-1 text-[11px] ${diferencaZerada ? "text-emerald-800" : "text-rose-800"}`}>{diferencaZerada ? <CheckCircle2 className="h-3.5 w-3.5" /> : <AlertTriangle className="h-3.5 w-3.5" />} Diferença a conciliar</p><p className={`mt-1 text-sm font-bold ${diferencaZerada ? "text-emerald-900" : "text-rose-900"}`}>{dinheiro(previa.totais.diferenca)}</p></div>
          </div>
          <dl className="grid grid-cols-2 gap-2 rounded-xl bg-slate-50 p-2 text-sm sm:p-3">
            <div><dt className="text-xs text-slate-500">Possíveis duplicidades</dt><dd className="flex items-center gap-1 font-semibold text-amber-800"><AlertTriangle className="h-3.5 w-3.5" />{dinheiro(previa.totais.possiveis_duplicidades || "0")}</dd></div>
            <div><dt className="text-xs text-slate-500">Créditos, descontos e estornos</dt><dd>{dinheiro(previa.totais.creditos)}</dd></div>
            <div><dt className="text-xs text-slate-500">Juros, multas, IOF e tarifas</dt><dd>{dinheiro(previa.totais.tarifas)}</dd></div>
            <div><dt className="text-xs text-slate-500">Compras existentes não encontradas no documento</dt><dd>{(previa.totais.compras_nao_encontradas || []).length}</dd></div>
          </dl>
        </div>
      )}
      {(previa?.totais?.compras_nao_encontradas || []).length > 0 && (
        <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">
          <p className="font-semibold">Compras existentes não encontradas no documento</p>
          <ul className="mt-1 list-disc pl-5">{previa?.totais?.compras_nao_encontradas?.map((item) => <li key={item.id}>{item.descricao} · {dinheiro(item.valor_parcela || item.valor_total)}</li>)}</ul>
        </div>
      )}
      {(previa?.totais?.origem_divergencia || []).length > 0 && (
        <ul className="mt-3 list-disc rounded-xl bg-rose-50 px-5 py-2 text-sm text-rose-800">{previa?.totais?.origem_divergencia?.map((texto) => <li key={texto}>{texto}</li>)}</ul>
      )}
      {previa?.competencia && <p className="mt-3 text-sm text-slate-600">Fatura {previa.competencia} · fechamento {dataBr(previa.fechamento || "")} · vencimento {dataBr(previa.vencimento || "")} · {previa.fatura_situacao}{previa.formato ? ` · ${previa.formato.toUpperCase()}` : ""}</p>}
      {previa?.exige_fatura_fechada && (
        <label className="mt-3 flex items-start gap-2 text-sm"><input type="checkbox" checked={confirmarFechada} onChange={(e) => setConfirmarFechada(e.target.checked)} />Confirmo conciliar as compras nesta fatura fechada.</label>
      )}
      {previa?.totais?.divergente && (
        <label className="mt-2 flex items-start gap-2 text-sm"><input type="checkbox" checked={confirmarDivergencia} onChange={(e) => setConfirmarDivergencia(e.target.checked)} />Conferi a origem da diferença de {dinheiro(previa.totais.diferenca)} e confirmo sem criar ajuste automático.</label>
      )}
      {itens.length > 0 && (
        <div className="mt-4 space-y-3">
          <div className="flex flex-wrap gap-2">
            {FILTROS.map(([id, rotulo]) => (
              <button key={id} type="button" className={`rounded-full px-3 py-1.5 text-xs font-semibold ${filtro === id ? "bg-slate-900 text-white" : "bg-slate-100 text-slate-700"}`} onClick={() => setFiltro(id)}>{rotulo} ({contagensFiltro[id]})</button>
            ))}
          </div>
          <label className="relative block">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input value={busca} onChange={(evento) => setBusca(evento.target.value)} placeholder="Pesquisar descrição, estabelecimento ou valor" className="w-full rounded-xl border py-2 pl-9 pr-3 text-sm" />
          </label>
          {resumoCategorias.length > 0 && (
            <div className="rounded-xl border border-slate-200 p-3 text-sm">
              <p className="font-semibold">Resumo por categoria</p>
              <ul className="mt-2 space-y-1 text-xs text-slate-600">
                {resumoCategorias.map(([nome, valores]) => (
                  <li key={nome}>{nome}: existentes {dinheiro(valores.existentes.toFixed(2))} · novas {dinheiro(valores.novas.toFixed(2))}</li>
                ))}
              </ul>
            </div>
          )}
          {visiveis.map((item) => {
            const revisao = precisaRevisao(item);
            const divergente = revisao || item.acao === "revisar";
            const conciliada = item.acao === "conciliar" || item.situacao === "existente" || item.situacao === "conciliada";
            const ignorada = item.acao === "ignorar" || item.situacao === "ignorada";
            const subs = categorias.find((cat) => cat.id === item.categoria_id)?.subcategorias || [];
            const faixa = ignorada ? "border-slate-200 bg-slate-50" : divergente ? "border-amber-200 bg-amber-50/40" : conciliada ? "border-emerald-200" : "border-sky-200";
            return (
              <article key={item.id} className={`rounded-2xl border p-3 text-sm ${faixa}`}>
                <div className="flex flex-col gap-1 sm:flex-row sm:justify-between">
                  <p className="font-semibold">{item.descricao}</p>
                  <p className="font-semibold">{dinheiro(item.valor)}</p>
                </div>
                <p className="mt-1 flex flex-wrap items-center gap-1 text-xs text-slate-600">
                  {divergente ? <AlertTriangle className="h-3.5 w-3.5 text-amber-700" /> : conciliada ? <CheckCircle2 className="h-3.5 w-3.5 text-emerald-700" /> : <PlusCircle className="h-3.5 w-3.5 text-sky-700" />}
                  <span>{dataBr(item.data_compra)}</span>
                  {item.parcela && item.parcela !== "1/1" ? <span>· Parcela {item.parcela}</span> : null}
                  <span>· {rotuloNatureza(item.natureza)}</span>
                  <span>· {ignorada ? "Linha ignorada" : divergente ? "Revisão necessária" : conciliada ? "Compra existente identificada" : "Nova compra"}</span>
                  {item.estabelecimento ? <span>· {item.estabelecimento}</span> : null}
                </p>
                {item.compra_descricao && <p className="mt-1 text-xs text-slate-600">No sistema: {item.compra_descricao}{item.compra_categoria ? ` · ${item.compra_categoria}` : ""}{item.compra_subcategoria ? ` / ${item.compra_subcategoria}` : ""}{item.compra_responsavel ? ` · ${item.compra_responsavel}` : ""}</p>}
                {(item.despesas_parecidas || []).length > 0 && (
                  <div className="mt-2 rounded-xl bg-amber-50 px-3 py-2 text-xs text-amber-950">
                    <p className="font-semibold">Há despesa comum parecida. Nada será alterado automaticamente.</p>
                    {item.despesas_parecidas?.map((despesa) => <p key={despesa.id}>Lançamento nº {despesa.id}: {despesa.descricao} · {despesa.forma} · {dinheiro(despesa.valor)} · {dataBr(despesa.data_vencimento)}</p>)}
                  </div>
                )}
                {(item.candidatas || []).length > 0 && (
                  <label className="mt-2 block text-xs">Compra correspondente
                    <select className="mt-1 w-full rounded-xl border px-2 py-2 text-sm" value={item.compra_id || ""} onChange={(e) => atualizar(item.id, { compra_id: e.target.value ? Number(e.target.value) : null, acao: e.target.value ? "conciliar" : item.acao, revisao_feita: true })}>
                      <option value="">Escolher compra</option>
                      {item.candidatas?.map((candidata) => <option key={candidata.id} value={candidata.id}>{candidata.descricao} · {dataBr(candidata.data_compra)} · {dinheiro(candidata.valor_parcela || candidata.valor_total)}</option>)}
                    </select>
                  </label>
                )}
                <div className="mt-2 grid gap-2 sm:grid-cols-2">
                  <select className="rounded-xl border px-2 py-2 text-sm" value={item.acao} onChange={(e) => atualizar(item.id, { acao: e.target.value, revisao_feita: revisao ? true : item.revisao_feita })}>
                    {revisao && <option value="revisar">Revisão necessária</option>}
                    <option value="criar">Confirmar que é compra nova</option>
                    <option value="conciliar">Conciliar com compra existente</option>
                    <option value="ignorar">Ignorar linha</option>
                  </select>
                  {item.acao === "conciliar" ? (
                    <p className="rounded-xl bg-white px-3 py-2 text-sm text-slate-600">Categoria, responsável, descrição, comprovantes e observações da compra existente permanecem.</p>
                  ) : (
                    <>
                      <select className="rounded-xl border px-2 py-2 text-sm" value={item.categoria_id || ""} onChange={(e) => atualizar(item.id, { categoria_id: e.target.value ? Number(e.target.value) : null, subcategoria_id: null })}>
                        <option value="">Sem classificação</option>
                        {categorias.map((cat) => <option key={cat.id} value={cat.id}>{cat.nome}</option>)}
                      </select>
                      <select className="rounded-xl border px-2 py-2 text-sm" value={item.subcategoria_id || ""} disabled={!item.categoria_id} onChange={(e) => atualizar(item.id, { subcategoria_id: e.target.value ? Number(e.target.value) : null })}>
                        <option value="">Subcategoria opcional</option>
                        {subs.map((sub) => <option key={sub.id} value={sub.id}>{sub.nome}</option>)}
                      </select>
                    </>
                  )}
                </div>
                {item.acao === "ignorar" && (
                  <input className="mt-2 w-full rounded-xl border px-3 py-2 text-sm" placeholder="Justificativa para ignorar" value={item.justificativa || ""} onChange={(e) => atualizar(item.id, { justificativa: e.target.value, revisao_feita: true })} />
                )}
                {revisao && (
                  <label className="mt-2 flex items-start gap-2 text-xs"><input type="checkbox" checked={Boolean(item.revisao_feita)} onChange={(e) => atualizar(item.id, { revisao_feita: e.target.checked })} />Revisei esta linha individualmente.</label>
                )}
                <button type="button" className="mt-2 text-xs font-semibold text-slate-600" onClick={() => setDetalheId(detalheId === item.id ? null : item.id)}>{detalheId === item.id ? "Ocultar detalhes" : "Ver detalhes"}</button>
                {detalheId === item.id && (
                  <p className="mt-1 text-xs text-slate-500">Linha {item.linha}{item.identificacao_externa ? ` · identificador ${item.identificacao_externa}` : ""}{item.compra_id ? ` · compra nº ${item.compra_id}` : ""}</p>
                )}
              </article>
            );
          })}
          {visiveis.length === 0 && <p className="text-sm text-slate-500">Nenhuma linha corresponde a este filtro. Os totais da fatura permanecem os mesmos.</p>}
        </div>
      )}
      {previa?.retencao && <p className="mt-3 text-xs text-slate-500">{previa.retencao}</p>}
    </JanelaFinanceira>
  );
}
