"use client";

import { useState } from "react";
import apiClient from "@/lib/api-client";
import { dinheiro } from "@/lib/financeiro-tipos";
import { CampoCompetenciaFinanceira } from "./CampoDataFinanceira";
import { JanelaFinanceira } from "./JanelaFinanceira";
import { SeletorLista } from "./SeletorLista";

type CartaoOpcao = { id: number; nome: string; final: string; instituicao_codigo?: string };

type ItemImportacao = {
  id: number;
  linha: number;
  data_compra: string;
  descricao: string;
  valor: string;
  natureza: string;
  parcela: string;
  situacao: string;
  acao: string;
  categoria_sugerida: string;
  compra_descricao: string;
  identificacao_externa?: string;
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
  totais?: {
    valor_informado: string;
    compras_cadastradas: string;
    compras_novas: string;
    creditos: string;
    tarifas: string;
    total_calculado: string;
    diferenca: string;
    divergente: boolean;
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
  const [erro, setErro] = useState("");
  const [salvando, setSalvando] = useState(false);
  const [confirmarFechada, setConfirmarFechada] = useState(false);
  const [confirmarDivergencia, setConfirmarDivergencia] = useState(false);
  const [confirmarCreditos, setConfirmarCreditos] = useState(false);
  const [mapeamento, setMapeamento] = useState<Record<string, string>>({});
  const [salvarPadrao, setSalvarPadrao] = useState(true);
  const [resultado, setResultado] = useState<Previa | null>(null);

  async function enviarPrevia() {
    if (!arquivo || !cartao) {
      setErro("Escolha o cartão e o arquivo OFX ou CSV.");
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
    } catch (falha: unknown) {
      const dados = (falha as { response?: { data?: { detail?: string; arquivo?: string } } }).response?.data;
      setErro(dados?.detail || dados?.arquivo || "Não foi possível ler o arquivo.");
    } finally {
      setSalvando(false);
    }
  }

  async function confirmar() {
    if (!previa?.id) return;
    setSalvando(true);
    setErro("");
    try {
      const resposta = await apiClient.post<Previa>(`/financeiro/faturas/importacoes/${previa.id}/confirmar/`, {
        itens: itens.map((item) => ({ id: item.id, acao: item.acao })),
        confirmar_fatura_fechada: confirmarFechada,
        confirmar_divergencia: confirmarDivergencia,
        confirmar_creditos: confirmarCreditos,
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
      <p className="text-sm text-slate-600">Envie a fatura em OFX ou CSV. A leitura só monta a conferência. Nada é gravado antes da confirmação.</p>
      {erro && <p className="mt-3 rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-800">{erro}</p>}
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <SeletorLista rotulo="Cartão" valor={cartao} opcoes={cartoes.map((item) => ({ valor: String(item.id), rotulo: `${item.nome} · ${item.final}` }))} onChange={setCartao} />
        <label className="text-sm">Competência
          <CampoCompetenciaFinanceira rotulo="Competência" valor={competencia} onChange={setCompetencia} className="mt-1 w-full rounded-xl border px-3 py-2" />
        </label>
        <label className="text-sm sm:col-span-2">Arquivo
          <input type="file" accept=".ofx,.csv,.txt" className="mt-1 w-full text-sm" onChange={(e) => setArquivo(e.target.files?.[0] || null)} />
        </label>
      </div>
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
          <div><dt className="text-xs text-slate-500">Compras já cadastradas</dt><dd>{dinheiro(previa.totais.compras_cadastradas)}</dd></div>
          <div><dt className="text-xs text-slate-500">Novas compras</dt><dd>{dinheiro(previa.totais.compras_novas)}</dd></div>
          <div><dt className="text-xs text-slate-500">Créditos, descontos e estornos</dt><dd>{dinheiro(previa.totais.creditos)}</dd></div>
          <div><dt className="text-xs text-slate-500">Juros, multas, IOF e tarifas</dt><dd>{dinheiro(previa.totais.tarifas)}</dd></div>
          <div><dt className="text-xs text-slate-500">Total calculado</dt><dd className="font-semibold">{dinheiro(previa.totais.total_calculado)}</dd></div>
          <div className="sm:col-span-2"><dt className="text-xs text-slate-500">Diferença a conciliar</dt><dd className={previa.totais.divergente ? "font-semibold text-rose-700" : ""}>{dinheiro(previa.totais.diferenca)}</dd></div>
        </dl>
      )}
      {previa?.competencia && <p className="mt-3 text-sm text-slate-600">Fatura {previa.competencia} · fechamento {previa.fechamento} · vencimento {previa.vencimento} · {previa.fatura_situacao}{previa.formato ? ` · ${previa.formato.toUpperCase()}` : ""}</p>}
      {previa?.exige_fatura_fechada && (
        <label className="mt-3 flex items-start gap-2 text-sm"><input type="checkbox" checked={confirmarFechada} onChange={(e) => setConfirmarFechada(e.target.checked)} />Confirmo conciliar as compras nesta fatura fechada.</label>
      )}
      {previa?.totais?.divergente && (
        <label className="mt-2 flex items-start gap-2 text-sm"><input type="checkbox" checked={confirmarDivergencia} onChange={(e) => setConfirmarDivergencia(e.target.checked)} />Confirmo a diferença de {dinheiro(previa.totais.diferenca)} sem criar ajuste automático.</label>
      )}
      {itens.some((item) => item.natureza === "credito" || item.situacao === "possivel_duplicata") && (
        <label className="mt-2 flex items-start gap-2 text-sm"><input type="checkbox" checked={confirmarCreditos} onChange={(e) => setConfirmarCreditos(e.target.checked)} />Conferi créditos, estornos e possíveis duplicidades.</label>
      )}
      {itens.length > 0 && (
        <div className="mt-4 space-y-2">
          {itens.map((item) => (
            <article key={item.id} className="rounded-xl border border-slate-100 p-3 text-sm">
              <div className="flex justify-between gap-2">
                <p className="font-semibold">{item.descricao}</p>
                <p className="font-semibold">{dinheiro(item.valor)}</p>
              </div>
              <p className="mt-1 text-xs text-slate-500">{item.data_compra} · {item.parcela} · {item.natureza} · {item.situacao}{item.identificacao_externa ? ` · ${item.identificacao_externa}` : ""}{item.categoria_sugerida ? ` · ${item.categoria_sugerida}` : ""}{item.compra_descricao ? ` · ${item.compra_descricao}` : ""}</p>
              <select className="mt-2 rounded-xl border px-2 py-1 text-sm" value={item.acao} onChange={(e) => setItens(itens.map((atual) => atual.id === item.id ? { ...atual, acao: e.target.value } : atual))}>
                <option value="criar">Criar compra</option>
                <option value="conciliar">Conciliar com compra existente</option>
                <option value="ignorar">Ignorar</option>
              </select>
            </article>
          ))}
        </div>
      )}
      {previa?.retencao && <p className="mt-3 text-xs text-slate-500">{previa.retencao}</p>}
    </JanelaFinanceira>
  );
}
