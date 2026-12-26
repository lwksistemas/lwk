"use client";

import { useEffect, useState } from "react";
import apiClient from "@/lib/api-client";
import { dinheiro } from "@/lib/financeiro-tipos";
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
  identificacao_externa?: string;
  candidatas?: Candidata[];
  despesas_parecidas?: DespesaParecida[];
  justificativa?: string;
  revisao_feita?: boolean;
};

type Contagens = { criadas: number; conciliadas: number; ignoradas: number; desfeitas: number; linhas: number };

type Previa = {
  id?: number;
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
  custo_ia?: string;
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

function rotuloSituacao(situacao: string) {
  return ({
    nova: "Nova compra",
    existente: "Compra existente",
    possivel_duplicata: "Revisão necessária",
    revisao_necessaria: "Revisão necessária",
    ignorada: "Ignorada",
    conciliada: "Conciliada",
    criada: "Criada",
  } as Record<string, string>)[situacao] || situacao;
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
  const [cartao, setCartao] = useState(cartaoInicial || (cartoes[0] ? String(cartoes[0].id) : ""));
  const [competencia, setCompetencia] = useState("");
  const [arquivo, setArquivo] = useState<File | null>(null);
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

  useEffect(() => {
    void apiClient.get<{ categorias: CategoriaCompra[] }>("/financeiro/categorias/").then((resposta) => {
      setCategorias((resposta.data.categorias || []).filter((item) => item.tipo === "despesa"));
    }).catch(() => setCategorias([]));
  }, []);

  function atualizar(id: number, parcial: Partial<ItemImportacao>) {
    setItens((atuais) => atuais.map((item) => item.id === id ? { ...item, ...parcial } : item));
  }

  async function enviarPrevia() {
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
    if (!previa?.id) return;
    const pendente = itens.find((item) => (item.situacao === "revisao_necessaria" || item.situacao === "possivel_duplicata" || (item.despesas_parecidas || []).length > 0) && (!item.revisao_feita || item.acao === "revisar" || !item.acao));
    if (pendente) {
      setErro("Revise cada possível duplicidade antes de confirmar.");
      return;
    }
    if (previa.aviso_cartao && !confirmarCartao) {
      setErro("Confirme o cartão da fatura antes de gravar.");
      return;
    }
    setSalvando(true);
    setErro("");
    try {
      const resposta = await apiClient.post<Previa>(`/financeiro/faturas/importacoes/${previa.id}/confirmar/`, {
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

  return (
    <JanelaFinanceira
      titulo="Importar fatura"
      larga
      onFechar={onFechar}
      rodape={(
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <button type="button" className="rounded-xl border px-4 py-2 text-sm" onClick={onFechar}>Cancelar</button>
          {!previa?.id ? (
            <button type="button" disabled={salvando} className="rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60" onClick={() => void enviarPrevia()}>Ler arquivo</button>
          ) : (
            <button type="button" disabled={salvando} className="rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60" onClick={() => void confirmar()}>Confirmar importação</button>
          )}
        </div>
      )}
    >
      <p className="text-sm text-slate-600">Envie a fatura em PDF, OFX ou CSV. A leitura só monta a conferência. Nada é gravado antes da confirmação.</p>
      <p className="mt-2 text-xs text-slate-500">PDF com várias páginas: cerca de R$ 0,002 por página, mais a classificação das compras novas. O conteúdo é processado por um serviço externo de IA e conferido antes de gravar.</p>
      {erro && <p className="mt-3 rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-800">{erro}</p>}
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <SeletorLista rotulo="Cartão" valor={cartao} opcoes={cartoes.map((item) => ({ valor: String(item.id), rotulo: `${item.nome} · ${item.final}` }))} onChange={setCartao} />
        <label className="text-sm">Competência
          <CampoCompetenciaFinanceira rotulo="Competência" valor={competencia} onChange={setCompetencia} className="mt-1 w-full rounded-xl border px-3 py-2" />
        </label>
        <label className="text-sm sm:col-span-2">Arquivo
          <input type="file" accept=".pdf,.ofx,.csv,.txt,application/pdf" className="mt-1 w-full text-sm" onChange={(e) => setArquivo(e.target.files?.[0] || null)} />
        </label>
      </div>
      {previa?.aviso_ia && <p className="mt-3 rounded-xl bg-violet-50 px-3 py-2 text-xs text-violet-950">{previa.aviso_ia}{previa.paginas ? ` Páginas lidas: ${previa.paginas}.` : ""}{previa.custo_ia ? ` Custo estimado: R$ ${previa.custo_ia}.` : ""}</p>}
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
        <dl className="mt-4 grid gap-2 rounded-xl bg-slate-50 p-3 text-sm sm:grid-cols-2">
          <div><dt className="text-xs text-slate-500">Valor informado pela instituição</dt><dd>{dinheiro(previa.totais.valor_informado)}</dd></div>
          <div><dt className="text-xs text-slate-500">Compras existentes identificadas</dt><dd>{dinheiro(previa.totais.compras_existentes || previa.totais.compras_cadastradas)}</dd></div>
          <div><dt className="text-xs text-slate-500">Novas compras</dt><dd>{dinheiro(previa.totais.compras_novas)}</dd></div>
          <div><dt className="text-xs text-slate-500">Possíveis duplicidades</dt><dd>{dinheiro(previa.totais.possiveis_duplicidades || "0")}</dd></div>
          <div><dt className="text-xs text-slate-500">Créditos, descontos e estornos</dt><dd>{dinheiro(previa.totais.creditos)}</dd></div>
          <div><dt className="text-xs text-slate-500">Juros, multas, IOF e tarifas</dt><dd>{dinheiro(previa.totais.tarifas)}</dd></div>
          <div><dt className="text-xs text-slate-500">Compras existentes não encontradas no documento</dt><dd>{(previa.totais.compras_nao_encontradas || []).length}</dd></div>
          <div><dt className="text-xs text-slate-500">Total calculado</dt><dd className="font-semibold">{dinheiro(previa.totais.total_calculado)}</dd></div>
          <div><dt className="text-xs text-slate-500">Diferença a conciliar</dt><dd className={previa.totais.divergente ? "font-semibold text-rose-700" : ""}>{dinheiro(previa.totais.diferenca)}</dd></div>
        </dl>
      )}
      {(previa?.totais?.compras_nao_encontradas || []).length > 0 && (
        <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">
          <p className="font-semibold">Compras existentes não encontradas no documento</p>
          <ul className="mt-1 list-disc pl-5">{previa?.totais?.compras_nao_encontradas?.map((item) => <li key={item.id}>{item.descricao} · {dinheiro(item.valor_total)}</li>)}</ul>
        </div>
      )}
      {(previa?.totais?.origem_divergencia || []).length > 0 && (
        <ul className="mt-3 list-disc rounded-xl bg-rose-50 px-5 py-2 text-sm text-rose-800">{previa?.totais?.origem_divergencia?.map((texto) => <li key={texto}>{texto}</li>)}</ul>
      )}
      {previa?.competencia && <p className="mt-3 text-sm text-slate-600">Fatura {previa.competencia} · fechamento {previa.fechamento} · vencimento {previa.vencimento} · {previa.fatura_situacao}{previa.formato ? ` · ${previa.formato.toUpperCase()}` : ""}</p>}
      {previa?.exige_fatura_fechada && (
        <label className="mt-3 flex items-start gap-2 text-sm"><input type="checkbox" checked={confirmarFechada} onChange={(e) => setConfirmarFechada(e.target.checked)} />Confirmo conciliar as compras nesta fatura fechada.</label>
      )}
      {previa?.totais?.divergente && (
        <label className="mt-2 flex items-start gap-2 text-sm"><input type="checkbox" checked={confirmarDivergencia} onChange={(e) => setConfirmarDivergencia(e.target.checked)} />Conferi a origem da diferença de {dinheiro(previa.totais.diferenca)} e confirmo sem criar ajuste automático.</label>
      )}
      {itens.length > 0 && (
        <div className="mt-4 space-y-3">
          {itens.map((item) => {
            const revisao = item.situacao === "revisao_necessaria" || item.situacao === "possivel_duplicata" || (item.despesas_parecidas || []).length > 0;
            const subs = categorias.find((cat) => cat.id === item.categoria_id)?.subcategorias || [];
            return (
              <article key={item.id} className="rounded-2xl border border-slate-200 p-3 text-sm">
                <div className="flex flex-col gap-1 sm:flex-row sm:justify-between">
                  <p className="font-semibold">{item.descricao}</p>
                  <p className="font-semibold">{dinheiro(item.valor)}</p>
                </div>
                <p className="mt-1 text-xs text-slate-500">{item.data_compra} · {item.parcela} · {item.natureza} · {rotuloSituacao(item.situacao)}{item.estabelecimento ? ` · ${item.estabelecimento}` : ""}{item.identificacao_externa ? ` · ${item.identificacao_externa}` : ""}</p>
                {item.compra_descricao && <p className="mt-1 text-xs text-slate-600">Compra correspondente: {item.compra_descricao}{item.compra_categoria ? ` · ${item.compra_categoria}` : ""}{item.compra_subcategoria ? ` / ${item.compra_subcategoria}` : ""}</p>}
                {(item.despesas_parecidas || []).length > 0 && (
                  <div className="mt-2 rounded-xl bg-amber-50 px-3 py-2 text-xs text-amber-950">
                    <p className="font-semibold">Há despesa comum parecida. Nada será alterado automaticamente.</p>
                    {item.despesas_parecidas?.map((despesa) => <p key={despesa.id}>Lançamento nº {despesa.id}: {despesa.descricao} · {despesa.forma} · {dinheiro(despesa.valor)}</p>)}
                  </div>
                )}
                {(item.candidatas || []).length > 0 && (
                  <label className="mt-2 block text-xs">Compra correspondente
                    <select className="mt-1 w-full rounded-xl border px-2 py-2 text-sm" value={item.compra_id || ""} onChange={(e) => atualizar(item.id, { compra_id: e.target.value ? Number(e.target.value) : null, acao: e.target.value ? "conciliar" : item.acao, revisao_feita: true })}>
                      <option value="">Escolher compra</option>
                      {item.candidatas?.map((candidata) => <option key={candidata.id} value={candidata.id}>{candidata.descricao} · {candidata.data_compra} · {dinheiro(candidata.valor_parcela || candidata.valor_total)}</option>)}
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
                    <p className="rounded-xl bg-slate-50 px-3 py-2 text-sm text-slate-600">Categoria, responsável, descrição, comprovantes e observações da compra existente permanecem.</p>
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
              </article>
            );
          })}
        </div>
      )}
      {previa?.retencao && <p className="mt-3 text-xs text-slate-500">{previa.retencao}</p>}
    </JanelaFinanceira>
  );
}
