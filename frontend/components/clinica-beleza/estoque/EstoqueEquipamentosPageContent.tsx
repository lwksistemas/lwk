"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Building2, CalendarClock, ChevronDown, Copy, Filter, History, Package, Pencil, Eye, RotateCcw, Receipt, MoreVertical, Trash2, Users, FileCheck } from "lucide-react";
import { createPortal } from "react-dom";
import { ClinicaBelezaPageContent, ClinicaBelezaPanel } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { clinicaBelezaFetch } from "@/lib/clinica-beleza-api";
import { ESTOQUE_INPUT_CLASS } from "@/components/clinica-beleza/estoque/estoque-types";
import { EquipamentoFichaForm, FotoEquipamento, type FichaEquipamento, type OpcaoVinculo } from "@/components/clinica-beleza/estoque/EquipamentoFichaForm";
import { arquivoDeDataUrl, arquivoParaDataUrl, guardarRascunho, lerRascunho, limparRascunho } from "@/components/clinica-beleza/estoque/equipamento-rascunho";
import { MODALIDADES, dataFimContratada, moedaCampo, unidadeContratada, usaDisparo } from "@/components/clinica-beleza/estoque/equipamento-locacao";
import { EstoqueIndicadorChip } from "@/components/clinica-beleza/estoque/EstoqueIndicadorChip";
import { calcularPosicaoMenuAcoes, MENU_ACOES_LARGURA } from "@/lib/estoque-menu-posicao";
import { formatCurrency } from "@/lib/financeiro-helpers";

type Propriedade = "proprio" | "alugado" | "comodato" | "emprestado";
type Modo = "lista" | "novo" | "editar" | "ver" | "historico";
type Indicador = "total" | "proprios" | "terceiros" | "devolucoes" | null;

interface Uso {
  id: number;
  consulta_id: number | null;
  locacao_id?: number | null;
  inicio: string | null;
  observacao: string;
}

interface Lancamento {
  id: number;
  descricao: string;
  valor: string;
  status: string;
  status_rotulo?: string;
  data_vencimento: string | null;
  categoria_nome?: string;
  numero_nota?: string;
  fornecedor_nome?: string;
}

interface Anexo {
  id: number;
  nome: string;
  tipo: string;
  arquivo: string;
  locacao_id?: number | null;
  pendente?: boolean;
}

interface Equipamento {
  id: number;
  produto_id: number | null;
  fornecedor_id: number | null;
  fornecedor_nome: string;
  nome: string;
  propriedade: Propriedade;
  marca: string;
  modelo: string;
  numero_serie: string;
  registro_anvisa: string;
  proprietario_nome: string;
  proprietario_documento: string;
  data_entrada: string | null;
  previsao_devolucao: string | null;
  data_devolucao: string | null;
  valor: string;
  modalidade_locacao: string;
  situacao: string;
  numero_nota: string;
  numero_remessa: string;
  numero_contrato: string;
  chave_nfe: string;
  observacoes: string;
  de_terceiro: boolean;
  foto?: string;
  exige_anvisa?: boolean;
  modalidade?: string;
  periodo?: string;
  valor_fixo?: string;
  minimo_disparos?: number;
  valor_disparo?: string;
  valor_disparo_abaixo?: string;
  valor_hora?: string;
  valor_utilizacao?: string;
  quantidade?: number;
  data_fim?: string | null;
  horario_inicio?: string;
  horario_encerramento?: string;
  locacao_aberta?: {
    id: number;
    situacao: string;
    modalidade?: string;
    periodo?: string;
    data_inicio: string | null;
    data_fim?: string | null;
    previsao_devolucao: string | null;
    fornecedor_nome: string;
    quantidade?: number;
    horario_inicio?: string;
    horario_encerramento?: string;
    valor_fixo?: string;
    valor_disparo?: string;
    valor_disparo_abaixo?: string;
    valor_hora?: string;
    valor_utilizacao?: string;
    minimo_disparos?: number;
    observacoes?: string;
    situacao_rotulo?: string;
    situacao_devolucao?: string;
    devolucao_em?: string | null;
    lancamento_id?: number | null;
    observacoes?: string;
    prorrogacoes?: { motivo: string; quantidade_anterior: number; quantidade_nova: number; responsavel_nome?: string; em?: string }[];
  } | null;
  locacoes?: { id: number; numero: number; numero_serie?: string; fornecedor_nome: string; data_inicio: string | null; data_fim?: string | null; data_encerramento: string | null; previsao_devolucao?: string | null; quantidade?: number; periodo?: string; horario_inicio?: string; horario_encerramento?: string; modalidade: string; valor_fixo?: string; valor_disparo?: string; valor_disparo_abaixo?: string; valor_hora?: string; valor_utilizacao?: string; minimo_disparos?: number; observacoes?: string; situacao: string; situacao_rotulo?: string; situacao_conferencia: string; situacao_devolucao: string; devolucao_em?: string | null; devolucao_responsavel?: string; devolucao_representante?: string; devolucao_condicao_rotulo?: string; devolucao_observacao?: string; devolucao_foto?: string; prorrogacoes?: { motivo: string; quantidade_anterior: number; quantidade_nova: number; responsavel_nome?: string }[]; fechamento: { id: number; valor_total: string; total_disparos: number | null; quantidade: number; responsavel_nome: string; motivo_antecipacao?: string; confirmado_em?: string | null; conferencia_em?: string | null; conferencia_responsavel?: string; conferencia_representante?: string; conferencia_observacao?: string; conferencia_motivo?: string; revisoes?: { motivo: string; responsavel_nome: string; created_at?: string | null; valor_anterior: string; valor_novo: string; disparos_anteriores: number | null; disparos_novos: number | null }[] } | null; lancamento_id?: number | null; lancamentos?: Lancamento[] }[];
  categorias?: { id: number; nome: string }[];
  procedimentos_ids?: number[];
  anexos: Anexo[];
  usos: Uso[];
  lancamentos: Lancamento[];
}

interface ProdutoEquipamento {
  id: number;
  nome: string;
}

const PROPRIEDADE: Record<Propriedade, string> = {
  proprio: "Próprio",
  alugado: "Alugado",
  comodato: "Comodato",
  emprestado: "Emprestado",
};

const SITUACAO: Record<string, string> = {
  disponivel: "Disponível",
  em_uso: "Em uso",
  manutencao: "Em manutenção",
  indisponivel: "Indisponível",
  baixado: "Baixado",
  a_devolver: "A devolver",
  devolvido: "Devolvido",
};

function situacoesDa(propriedade: Propriedade): [string, string][] {
  const base: [string, string][] = [
    ["disponivel", "Disponível"],
    ["em_uso", "Em uso"],
    ["manutencao", "Em manutenção"],
    ["indisponivel", "Indisponível"],
  ];
  if (propriedade === "proprio") return [...base, ["baixado", "Baixado"]];
  return [...base, ["a_devolver", "A devolver"], ["devolvido", "Devolvido"]];
}

const VAZIO = {
  nome: "",
  propriedade: "proprio" as Propriedade,
  marca: "",
  modelo: "",
  numero_serie: "",
  registro_anvisa: "",
  proprietario_nome: "",
  proprietario_documento: "",
  data_entrada: "",
  previsao_devolucao: "",
  valor: "",
  modalidade_locacao: "",
  situacao: "disponivel",
  fornecedor_id: "" as number | "",
  numero_nota: "",
  numero_remessa: "",
  numero_contrato: "",
  chave_nfe: "",
  observacoes: "",
  produto_id: "" as number | "",
  modalidade: "valor_fixo",
  periodo: "diario",
  quantidade: "1",
  data_fim: "",
  horario_inicio: "",
  horario_encerramento: "",
  motivo_prorrogacao: "",
  valor_fixo: "",
  minimo_disparos: "",
  valor_disparo: "",
  valor_disparo_abaixo: "",
  valor_hora: "",
  valor_utilizacao: "",
  observacoes_locacao: "",
};

const SECTION = "text-sm font-semibold text-[var(--cb-primary,#8B3D52)] mb-3";
const LABEL = "block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1";

function dataBr(valor: string | null | undefined): string {
  if (!valor) return "—";
  const [ano, mes, dia] = valor.slice(0, 10).split("-");
  if (!dia) return valor;
  return `${dia}/${mes}/${ano}`;
}

function inteiroBr(valor: number | null | undefined): string {
  if (valor == null || !Number.isFinite(Number(valor))) return "—";
  return new Intl.NumberFormat("pt-BR").format(Number(valor));
}

const FUSO_LOJA = "America/Sao_Paulo";

function dataHoraBr(valor: string | null | undefined): string {
  if (!valor) return "";
  if (valor.length <= 10) return dataBr(valor);
  const data = new Date(valor);
  if (Number.isNaN(data.getTime())) return dataBr(valor);
  const texto = new Intl.DateTimeFormat("pt-BR", {
    timeZone: FUSO_LOJA,
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(data);
  return texto.replace(",", " às");
}

function horaBr(valor: string | null | undefined): string {
  const texto = dataHoraBr(valor);
  const partes = texto.split(" às ");
  return partes[1] || "";
}

function locacaoVisivel(item: Equipamento) {
  const aberta = item.locacao_aberta;
  if (aberta?.data_inicio) return aberta;
  const comPeriodo = (item.locacoes || []).find((locacao) => locacao.data_inicio);
  return comPeriodo || aberta || item.locacoes?.[0] || null;
}

function linhasPeriodo(item: Equipamento): string[] {
  const locacao = locacaoVisivel(item);
  const linhas: string[] = [];
  if (locacao?.data_inicio) {
    const quantidade = Math.max(Number(locacao.quantidade || 1), 1);
    const unidade = unidadeContratada(locacao.periodo || item.periodo || "diario", quantidade);
    const inicio = locacao.data_inicio.slice(0, 10);
    const fim = (locacao.data_fim || "").slice(0, 10);
    const data = !fim || inicio === fim ? dataBr(inicio) : `${dataBr(inicio)} a ${dataBr(fim)}`;
    linhas.push(`${data} — ${quantidade} ${unidade}`);
    if (locacao.horario_encerramento) linhas.push(`Encerramento às ${locacao.horario_encerramento.slice(0, 5)}.`);
  } else {
    linhas.push("—");
  }
  const retirada = locacao?.previsao_devolucao || (item.de_terceiro ? item.previsao_devolucao : "");
  if (retirada) {
    linhas.push("Retirada prevista");
    linhas.push(dataBr(retirada));
  }
  const devolvida = locacao && "devolucao_em" in locacao ? locacao.devolucao_em : "";
  if (devolvida) {
    linhas.push("Devolvido em");
    linhas.push(dataBr(devolvida));
    const hora = horaBr(devolvida);
    if (hora) linhas.push(hora);
  } else if (item.situacao === "devolvido" && item.data_devolucao) {
    linhas.push("Devolvido em");
    linhas.push(dataBr(item.data_devolucao));
  }
  return linhas;
}

function rotuloLocacao(item: Equipamento): string {
  if (item.propriedade === "proprio") return "—";
  const rotulo = locacaoVisivel(item)?.situacao_rotulo || "—";
  if (rotulo === "Locação finalizada") return "Finalizado";
  return rotulo;
}

function dataDaLocacao(item: Equipamento, campo: "data_inicio" | "data_fim"): string {
  if (item.propriedade === "proprio") return "—";
  const locacao = locacaoVisivel(item);
  return dataBr(campo === "data_inicio" ? locacao?.data_inicio : locacao?.data_fim);
}

function motivoFinanceiro(item: Equipamento): string {
  const aberta = item.locacao_aberta;
  const modalidade = aberta?.modalidade || item.modalidade || "";
  if (!usaDisparo(modalidade)) return "";
  const fechada = (item.locacoes || []).some((locacao) => usaDisparo(locacao.modalidade) && locacao.situacao === "finalizada" && locacao.fechamento);
  if (aberta || !fechada) return "Finalize a locação e calcule os disparos antes de lançar o valor no financeiro.";
  return "";
}

function devolucaoProxima(item: Equipamento): boolean {
  if (item.situacao === "devolvido" || item.situacao === "baixado") return false;
  const locacao = locacaoVisivel(item);
  if (locacao?.situacao_devolucao === "devolvida") return false;
  const prevista = locacao?.previsao_devolucao || (item.de_terceiro ? item.previsao_devolucao : "");
  if (!prevista) return false;
  const limite = new Date();
  limite.setDate(limite.getDate() + 30);
  const data = new Date(`${prevista.slice(0, 10)}T00:00:00`);
  return data.getTime() <= limite.getTime();
}

function rotuloModalidade(valor: string | undefined): string {
  return MODALIDADES.find(([codigo]) => codigo === valor)?.[1] || valor || "—";
}

function textoMoeda(valor: string): string {
  const numero = Number(valor || 0);
  if (!Number.isFinite(numero) || numero <= 0) return "—";
  return formatCurrency(numero);
}

function agoraCampos() {
  const agora = new Date();
  const pad = (valor: number) => String(valor).padStart(2, "0");
  return {
    data: `${agora.getFullYear()}-${pad(agora.getMonth() + 1)}-${pad(agora.getDate())}`,
    hora: `${pad(agora.getHours())}:${pad(agora.getMinutes())}`,
    competencia: `${agora.getFullYear()}-${pad(agora.getMonth() + 1)}`,
  };
}

const CONDICOES_DEVOLUCAO = [
  ["boas", "Boas condições"],
  ["avaria_leve", "Avaria leve"],
  ["avaria_relevante", "Avaria relevante"],
  ["incompleto", "Incompleto"],
] as const;

function ModalDevolucao({ item, onFechar, onConfirmou }: { item: Equipamento; onFechar: () => void; onConfirmou: (aviso: string) => void }) {
  const inicio = agoraCampos();
  const [data, setData] = useState(inicio.data);
  const [hora, setHora] = useState(inicio.hora);
  const [representante, setRepresentante] = useState("");
  const [condicao, setCondicao] = useState("boas");
  const [observacao, setObservacao] = useState("");
  const [foto, setFoto] = useState<File | null>(null);
  const [preview, setPreview] = useState("");
  const [ampliar, setAmpliar] = useState(false);
  const [erro, setErro] = useState("");
  const [salvando, setSalvando] = useState(false);
  const locacao = locacaoVisivel(item);

  const confirmar = async () => {
    if (representante.trim().length < 2) {
      setErro("Informe o representante que recebeu o equipamento.");
      return;
    }
    setSalvando(true);
    setErro("");
    const corpo = new FormData();
    corpo.append("data_devolucao", data);
    corpo.append("horario_devolucao", hora);
    corpo.append("representante", representante.trim());
    corpo.append("condicao", condicao);
    corpo.append("observacao", observacao);
    if (foto) corpo.append("foto", foto);
    const res = await clinicaBelezaFetch(`/estoque/equipamentos/${item.id}/devolver/`, { method: "POST", body: corpo });
    const resposta = await res.json().catch(() => ({}));
    setSalvando(false);
    if (!res.ok) {
      setErro(resposta.error || "Não foi possível registrar a devolução.");
      return;
    }
    onConfirmou("Devolução registrada. O estoque, o cálculo e o pagamento não foram alterados.");
  };

  return (
    <>
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-3 sm:p-4" onClick={onFechar}>
      <div className="w-full max-w-lg max-h-[90vh] overflow-y-auto rounded-xl bg-white dark:bg-neutral-900 p-4 sm:p-5 space-y-3" role="dialog" aria-modal="true" aria-labelledby="titulo-devolucao" onClick={(evento) => evento.stopPropagation()}>
        <p id="titulo-devolucao" className="text-lg font-bold text-[var(--cb-primary,#8B3D52)]">Registrar devolução</p>
        <div className="flex items-center gap-3">
          <div className="h-14 w-14 shrink-0"><FotoEquipamento src={item.foto} tamanho="ficha" /></div>
          <div className="min-w-0 text-sm">
            <p className="font-semibold">{item.nome}</p>
            <p>{[item.marca, item.modelo].filter(Boolean).join(" ") || "—"}</p>
            <p>Série: {item.numero_serie || "—"}</p>
            <p>Locadora: {locacao?.fornecedor_nome || item.fornecedor_nome || item.proprietario_nome || "—"}</p>
          </div>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <label className={LABEL}>Data da devolução
            <input type="date" className={ESTOQUE_INPUT_CLASS} value={data} onChange={(e) => setData(e.target.value)} />
          </label>
          <label className={LABEL}>Horário
            <input type="time" className={ESTOQUE_INPUT_CLASS} value={hora} onChange={(e) => setHora(e.target.value)} />
          </label>
        </div>
        <p className="text-xs text-gray-500">Preenchidos com o horário atual. Quem pode editar o estoque pode ajustar a data e o horário.</p>
        <label className={LABEL}>Representante que recebeu
          <input className={ESTOQUE_INPUT_CLASS} value={representante} onChange={(e) => setRepresentante(e.target.value)} />
        </label>
        <label className={LABEL}>Condição do equipamento
          <select className={ESTOQUE_INPUT_CLASS} value={condicao} onChange={(e) => setCondicao(e.target.value)}>
            {CONDICOES_DEVOLUCAO.map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo}</option>)}
          </select>
        </label>
        <label className={LABEL}>Observações
          <textarea className={ESTOQUE_INPUT_CLASS} rows={3} value={observacao} onChange={(e) => setObservacao(e.target.value)} />
        </label>
        <div>
          <p className={LABEL}>Foto da devolução (opcional)</p>
          <div className="flex gap-3 items-start">
            <button type="button" className="h-24 w-24 shrink-0 rounded-xl border border-dashed border-gray-300 dark:border-neutral-600 bg-gray-50 dark:bg-neutral-800 overflow-hidden" onClick={() => preview && setAmpliar(true)}>
              <FotoEquipamento src={preview} tamanho="ficha" />
            </button>
            <div className="space-y-1 text-sm">
              <label className="block text-[var(--cb-primary,#8B3D52)] cursor-pointer">
                {preview ? "Alterar foto" : "Importar foto"}
                <input type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={(e) => {
                  const arquivo = e.target.files?.[0] || null;
                  e.target.value = "";
                  setFoto(arquivo);
                  setPreview(arquivo ? URL.createObjectURL(arquivo) : "");
                }} />
              </label>
              {preview ? <button type="button" className="block text-[var(--cb-primary,#8B3D52)]" onClick={() => setAmpliar(true)}>Ampliar</button> : null}
              {preview ? <button type="button" className="block text-gray-500" onClick={() => { setFoto(null); setPreview(""); }}>Remover</button> : null}
            </div>
          </div>
        </div>
        {erro ? <p className="text-sm text-red-600">{erro}</p> : null}
        <div className="flex justify-end gap-2">
          <button type="button" className="px-4 py-2 text-sm rounded-lg border" onClick={onFechar}>Cancelar</button>
          <button type="button" className="px-4 py-2 text-sm font-medium text-white rounded-lg disabled:opacity-50" style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }} disabled={salvando} onClick={() => void confirmar()}>Confirmar devolução</button>
        </div>
      </div>
    </div>
    {ampliar && preview ? (
      <button type="button" className="fixed inset-0 z-[60] bg-black/70 flex items-center justify-center p-6" onClick={() => setAmpliar(false)}>
        <img src={preview} alt="Foto da devolução" className="max-h-full max-w-full object-contain" />
      </button>
    ) : null}
    </>
  );
}

function ModalFinanceiro({ item, onFechar, onConfirmou }: { item: Equipamento; onFechar: () => void; onConfirmou: (aviso: string) => void }) {
  const inicio = agoraCampos();
  const [vencimento, setVencimento] = useState(inicio.data);
  const [competencia, setCompetencia] = useState(inicio.competencia);
  const [erro, setErro] = useState("");
  const [salvando, setSalvando] = useState(false);
  const locacao = item.locacoes?.[0];
  const disparo = usaDisparo(locacao?.modalidade || item.modalidade || "");
  const valor = disparo ? locacao?.fechamento?.valor_total || "" : item.valor;

  const confirmar = async () => {
    setSalvando(true);
    setErro("");
    const res = await clinicaBelezaFetch(`/estoque/equipamentos/${item.id}/locacao/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ competencia, vencimento }),
    });
    const resposta = await res.json().catch(() => ({}));
    setSalvando(false);
    if (!res.ok) {
      setErro(resposta.error || "Não foi possível lançar a locação.");
      return;
    }
    onConfirmou(resposta.ja_existia ? "Essa locação já estava nas contas a pagar e continua pendente." : "Locação lançada nas contas a pagar. O pagamento continua pendente.");
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-3 sm:p-4" onClick={onFechar}>
      <div className="w-full max-w-lg rounded-xl bg-white dark:bg-neutral-900 p-4 sm:p-5 space-y-3" role="dialog" aria-modal="true" aria-labelledby="titulo-financeiro" onClick={(evento) => evento.stopPropagation()}>
        <p id="titulo-financeiro" className="text-lg font-bold text-[var(--cb-primary,#8B3D52)]">Lançar no financeiro</p>
        <div className="text-sm space-y-1">
          <p>Equipamento: {item.nome}</p>
          {locacao ? <p>Locação {locacao.numero} · {rotuloModalidade(locacao.modalidade)} · {locacao.situacao_rotulo || locacao.situacao}</p> : null}
          <p>Locadora: {locacao?.fornecedor_nome || item.fornecedor_nome || item.proprietario_nome || "—"}</p>
          {linhasPeriodo(item).filter((linha) => linha !== "—").map((linha, indice) => <p key={`${indice}-${linha}`}>{linha}</p>)}
          <p>Valor total: {textoMoeda(valor)}</p>
          <p>A conta nasce pendente. A devolução e o pagamento continuam separados, e um novo clique não duplica o lançamento.</p>
        </div>
        <label className={LABEL}>Vencimento
          <input type="date" className={ESTOQUE_INPUT_CLASS} value={vencimento} onChange={(e) => setVencimento(e.target.value)} />
        </label>
        {!disparo ? (
          <label className={LABEL}>Competência
            <input type="month" className={ESTOQUE_INPUT_CLASS} value={competencia} onChange={(e) => setCompetencia(e.target.value)} />
          </label>
        ) : null}
        {erro ? <p className="text-sm text-red-600">{erro}</p> : null}
        <div className="flex justify-end gap-2">
          <button type="button" className="px-4 py-2 text-sm rounded-lg border" onClick={onFechar}>Cancelar</button>
          <button type="button" className="px-4 py-2 text-sm font-medium text-white rounded-lg disabled:opacity-50" style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }} disabled={salvando} onClick={() => void confirmar()}>Confirmar lançamento</button>
        </div>
      </div>
    </div>
  );
}

export function EstoqueEquipamentosPageContent() {
  const slug = useParams().slug as string;
  const router = useRouter();
  const searchParams = useSearchParams();
  const produtoParam = searchParams.get("produto");
  const rascunhoParam = searchParams.get("rascunho");
  const fornecedorParam = searchParams.get("fornecedor");
  const basePath = useMemo(() => `/loja/${slug}/clinica-beleza/estoque`, [slug]);
  const [lista, setLista] = useState<Equipamento[]>([]);
  const [produtos, setProdutos] = useState<ProdutoEquipamento[]>([]);
  const [modo, setModo] = useState<Modo>("lista");
  const [atual, setAtual] = useState<Equipamento | null>(null);
  const [editandoNova, setEditandoNova] = useState(false);
  const [form, setForm] = useState(VAZIO);
  const [erro, setErro] = useState("");
  const [aviso, setAviso] = useState("");
  const [busca, setBusca] = useState("");
  const [indicador, setIndicador] = useState<Indicador>("total");
  const [filtrosAbertos, setFiltrosAbertos] = useState(false);
  const [filtroPropriedade, setFiltroPropriedade] = useState("");
  const [filtroSituacao, setFiltroSituacao] = useState("");
  const [devolucao, setDevolucao] = useState<Equipamento | null>(null);
  const [financeiro, setFinanceiro] = useState<Equipamento | null>(null);
  const [fornecedores, setFornecedores] = useState<{ id: number; nome: string }[]>([]);
  const [exigeAnvisa, setExigeAnvisa] = useState(false);
  const [fotoPendente, setFotoPendente] = useState<File | null>(null);
  const [fotoPreview, setFotoPreview] = useState("");
  const [categorias, setCategorias] = useState<OpcaoVinculo[]>([]);
  const [procedimentosOpcoes, setProcedimentosOpcoes] = useState<OpcaoVinculo[]>([]);
  const [categoriasIds, setCategoriasIds] = useState<number[]>([]);
  const [procedimentosIds, setProcedimentosIds] = useState<number[]>([]);
  const [modoVinculo, setModoVinculo] = useState<"categoria" | "individual">("categoria");
  const [gerenciando, setGerenciando] = useState(false);
  const [anexosPendentes, setAnexosPendentes] = useState<{ id: number; arquivo: File; tipo: string; locacao: boolean }[]>([]);
  const [quantidadeOriginal, setQuantidadeOriginal] = useState(0);
  const [podeEditar, setPodeEditar] = useState(true);
  const [podeVerFinanceiro, setPodeVerFinanceiro] = useState(false);
  const abriuProduto = useRef(false);
  const restaurouRascunho = useRef(false);
  const terceiro = form.propriedade !== "proprio";
  const leitura = modo === "ver";

  const carregar = useCallback(async () => {
    const res = await clinicaBelezaFetch("/estoque/equipamentos/");
    const data = await res.json();
    if (res.ok && Array.isArray(data)) {
      setLista(data);
      return data as Equipamento[];
    }
    return [] as Equipamento[];
  }, []);

  useEffect(() => {
    void carregar();
    void clinicaBelezaFetch("/estoque/fornecedores/")
      .then((res) => res.json())
      .then((data) => {
        if (!Array.isArray(data)) return;
        setFornecedores(data.map((item) => ({
          id: item.id,
          nome: item.nome_fantasia || item.razao_social || `Fornecedor ${item.id}`,
        })));
      })
      .catch(() => setFornecedores([]));
    void clinicaBelezaFetch("/estoque/?tipo_item=equipamento&all=1")
      .then((res) => res.json())
      .then((data) => {
        const linhas = Array.isArray(data) ? data : data?.results;
        if (Array.isArray(linhas)) setProdutos(linhas.map((item) => ({ id: item.id, nome: item.nome })));
      })
      .catch(() => setProdutos([]));
    void clinicaBelezaFetch("/me/")
      .then((res) => res.json())
      .then((data) => {
        if (typeof data?.pode_editar_estoque === "boolean") setPodeEditar(data.pode_editar_estoque);
        if (typeof data?.pode_ver_financeiro === "boolean") setPodeVerFinanceiro(data.pode_ver_financeiro);
      })
      .catch(() => setPodeEditar(true));
    void clinicaBelezaFetch("/estoque/equipamentos/opcoes/")
      .then((res) => res.json())
      .then((data) => {
        if (Array.isArray(data?.categorias)) setCategorias(data.categorias);
        if (Array.isArray(data?.procedimentos)) setProcedimentosOpcoes(data.procedimentos);
      })
      .catch(() => {
        setCategorias([]);
        setProcedimentosOpcoes([]);
      });
  }, [carregar]);

  useEffect(() => {
    if (!produtoParam || abriuProduto.current) return;
    let ativo = true;
    void carregar().then((linhas) => {
      if (!ativo || abriuProduto.current) return;
      abriuProduto.current = true;
      const id = Number(produtoParam);
      const existente = linhas.find((item) => item.produto_id === id);
      if (existente) {
        setAtual(existente);
        setForm({
          ...VAZIO,
          nome: existente.nome,
          propriedade: existente.propriedade,
          marca: existente.marca,
          modelo: existente.modelo,
          numero_serie: existente.numero_serie,
          registro_anvisa: existente.registro_anvisa || "",
          proprietario_nome: existente.proprietario_nome,
          proprietario_documento: existente.proprietario_documento,
          data_entrada: existente.data_entrada || "",
          previsao_devolucao: existente.previsao_devolucao || "",
          valor: existente.valor && Number(existente.valor) > 0 ? existente.valor : "",
          modalidade_locacao: existente.modalidade_locacao,
          situacao: existente.situacao,
          numero_nota: existente.numero_nota,
          numero_remessa: existente.numero_remessa || "",
          numero_contrato: existente.numero_contrato || "",
          chave_nfe: existente.chave_nfe,
          observacoes: existente.observacoes,
          produto_id: existente.produto_id || "",
          fornecedor_id: existente.fornecedor_id || "",
        });
        setExigeAnvisa(Boolean(existente.registro_anvisa));
        setModo("editar");
        return;
      }
      const produto = produtos.find((item) => item.id === id);
      setAtual(null);
      setForm({ ...VAZIO, produto_id: id, nome: produto?.nome || "" });
      setExigeAnvisa(false);
      setModo("novo");
    });
    return () => {
      ativo = false;
    };
  }, [carregar, produtoParam, produtos]);

  useEffect(() => {
    if (modo !== "novo" || !produtoParam || form.nome) return;
    const produto = produtos.find((item) => item.id === Number(produtoParam));
    if (!produto) return;
    setForm((atualForm) => ({ ...atualForm, nome: atualForm.nome || produto.nome }));
  }, [form.nome, modo, produtoParam, produtos]);

  useEffect(() => {
    const ficha = modo === "novo" || modo === "editar" || modo === "ver";
    window.dispatchEvent(new CustomEvent("lwk-ficha-equipamento", { detail: ficha }));
    return () => {
      window.dispatchEvent(new CustomEvent("lwk-ficha-equipamento", { detail: false }));
    };
  }, [modo]);

  useEffect(() => {
    if (rascunhoParam !== "1" || restaurouRascunho.current) return;
    const rascunho = lerRascunho();
    if (!rascunho) return;
    if (rascunho.atualId && lista.length === 0) return;
    restaurouRascunho.current = true;
    setForm((atualForm) => ({
      ...atualForm,
      ...(rascunho.form as typeof atualForm),
      fornecedor_id: fornecedorParam ? Number(fornecedorParam) : (rascunho.form.fornecedor_id as number | "") || "",
    }));
    setExigeAnvisa(rascunho.exigeAnvisa);
    setCategoriasIds(rascunho.categoriasIds);
    setProcedimentosIds(rascunho.procedimentosIds);
    setModoVinculo(rascunho.modoVinculo);
    setModo(rascunho.modo);
    if (rascunho.atualId) {
      const existente = lista.find((item) => item.id === rascunho.atualId);
      if (existente) setAtual(existente);
    }
    if (rascunho.fotoDataUrl) {
      const arquivo = arquivoDeDataUrl(rascunho.fotoDataUrl, rascunho.fotoNome || "foto.jpg");
      if (arquivo) {
        setFotoPendente(arquivo);
        setFotoPreview(rascunho.fotoDataUrl);
      }
    }
    setAnexosPendentes(rascunho.anexos.map((anexo, indice) => {
      const arquivo = arquivoDeDataUrl(anexo.dataUrl, anexo.nome);
      return arquivo ? { id: -(indice + 1), arquivo, tipo: anexo.tipo, locacao: anexo.locacao } : null;
    }).filter((item): item is { id: number; arquivo: File; tipo: string; locacao: boolean } => item !== null));
    limparRascunho();
    router.replace(`${basePath}/equipamentos`);
  }, [basePath, fornecedorParam, lista, rascunhoParam, router]);

  const irCadastrarFornecedor = async () => {
    const fotoDataUrl = fotoPendente ? await arquivoParaDataUrl(fotoPendente) : fotoPreview.startsWith("data:") ? fotoPreview : "";
    const anexos = await Promise.all(anexosPendentes.map(async (item) => ({
      nome: item.arquivo.name,
      tipo: item.tipo,
      locacao: item.locacao,
      dataUrl: await arquivoParaDataUrl(item.arquivo),
    })));
    await guardarRascunho({
      modo: modo === "editar" ? "editar" : "novo",
      atualId: atual?.id || null,
      form,
      exigeAnvisa,
      categoriasIds,
      procedimentosIds,
      modoVinculo,
      fotoDataUrl,
      fotoNome: fotoPendente?.name || "foto.jpg",
      anexos,
    });
    router.push(`${basePath}/fornecedores?origem=equipamento`);
  };

  const resumo = useMemo(() => ({
    total: lista.length,
    proprios: lista.filter((item) => item.propriedade === "proprio").length,
    terceiros: lista.filter((item) => item.de_terceiro).length,
    devolucoes: lista.filter(devolucaoProxima).length,
  }), [lista]);

  const visiveis = useMemo(() => {
    const termo = busca.trim().toLowerCase();
    return lista.filter((item) => {
      if (indicador === "proprios" && item.propriedade !== "proprio") return false;
      if (indicador === "terceiros" && !item.de_terceiro) return false;
      if (indicador === "devolucoes" && !devolucaoProxima(item)) return false;
      if (filtroPropriedade && item.propriedade !== filtroPropriedade) return false;
      if (filtroSituacao && item.situacao !== filtroSituacao) return false;
      if (!termo) return true;
      return [item.nome, item.numero_serie, item.proprietario_nome, item.registro_anvisa]
        .some((campo) => (campo || "").toLowerCase().includes(termo));
    });
  }, [busca, filtroPropriedade, filtroSituacao, indicador, lista]);

  const preencher = (item: Equipamento, opcoes?: { nova?: boolean }) => {
    const visivel = opcoes?.nova ? null : locacaoVisivel(item);
    const fechada = visivel?.situacao === "finalizada" ? visivel : null;
    const dia = (valor?: string | null) => (valor || "").slice(0, 10);
    setEditandoNova(Boolean(opcoes?.nova));
    setAtual(item);
    setForm({
      nome: item.nome,
      propriedade: item.propriedade,
      marca: item.marca,
      modelo: item.modelo,
      numero_serie: item.numero_serie,
      registro_anvisa: item.registro_anvisa || "",
      fornecedor_id: item.fornecedor_id || "",
      proprietario_nome: item.proprietario_nome,
      proprietario_documento: item.proprietario_documento,
      data_entrada: opcoes?.nova ? "" : dia(fechada?.data_inicio || item.data_entrada),
      previsao_devolucao: opcoes?.nova ? "" : dia(fechada?.previsao_devolucao || item.previsao_devolucao),
      modalidade_locacao: item.modalidade_locacao,
      situacao: opcoes?.nova && item.situacao === "devolvido" ? "disponivel" : item.situacao,
      numero_nota: item.numero_nota,
      numero_remessa: item.numero_remessa || "",
      numero_contrato: item.numero_contrato || "",
      chave_nfe: item.chave_nfe,
      observacoes: item.observacoes,
      produto_id: item.produto_id || "",
      modalidade: fechada?.modalidade || item.modalidade || (item.modalidade_locacao === "por_uso" ? "por_utilizacao" : item.modalidade_locacao === "mensal" ? "valor_fixo" : item.propriedade === "alugado" ? "valor_fixo" : ""),
      periodo: fechada?.periodo || item.periodo || (item.modalidade_locacao === "mensal" ? "mensal" : "diario"),
      minimo_disparos: String(fechada?.minimo_disparos || item.minimo_disparos || ""),
      valor_utilizacao: moedaCampo(fechada?.valor_utilizacao || item.valor_utilizacao),
      observacoes_locacao: fechada?.observacoes || item.locacao_aberta?.observacoes || "",
      quantidade: String(fechada?.quantidade || item.quantidade || item.locacao_aberta?.quantidade || 1),
      data_fim: opcoes?.nova ? "" : dia(fechada?.data_fim || item.data_fim || item.locacao_aberta?.data_fim),
      horario_inicio: opcoes?.nova ? "" : (fechada?.horario_inicio || item.horario_inicio || ""),
      horario_encerramento: opcoes?.nova ? "" : (fechada?.horario_encerramento || item.horario_encerramento || ""),
      motivo_prorrogacao: "",
      valor: moedaCampo(item.valor),
      valor_fixo: moedaCampo(fechada?.valor_fixo || item.valor_fixo || (Number(item.valor) > 0 ? item.valor : "")),
      valor_disparo: moedaCampo(fechada?.valor_disparo || item.valor_disparo),
      valor_disparo_abaixo: moedaCampo(fechada?.valor_disparo_abaixo || item.valor_disparo_abaixo),
      valor_hora: moedaCampo(fechada?.valor_hora || item.valor_hora),
    });
    setQuantidadeOriginal(opcoes?.nova || item.locacao_aberta?.data_inicio ? Number(item.quantidade || item.locacao_aberta?.quantidade || 1) : 0);
    setAnexosPendentes([]);
    setExigeAnvisa(Boolean(item.exige_anvisa || item.registro_anvisa));
    setFotoPendente(null);
    setFotoPreview(item.foto || "");
    setCategoriasIds((item.categorias || []).map((categoria) => categoria.id));
    setProcedimentosIds(item.procedimentos_ids || []);
  };

  const abrirNovo = () => {
    setModo("novo");
    setAtual(null);
    setForm(VAZIO);
    setExigeAnvisa(false);
    setFotoPendente(null);
    setFotoPreview("");
    setAnexosPendentes([]);
    setQuantidadeOriginal(0);
    setCategoriasIds([]);
    setProcedimentosIds([]);
    setEditandoNova(false);
    setErro("");
    setAviso("");
  };

  const excluir = async (item: Equipamento) => {
    const confirma = window.confirm(`Excluir ${item.nome}?\n\nO cadastro, as locações e o lançamento ainda em aberto desta locação saem juntos. Atendimentos e clientes permanecem. Se o lançamento já foi pago, a exclusão é recusada.`);
    if (!confirma) return;
    setErro("");
    const res = await clinicaBelezaFetch(`/estoque/equipamentos/${item.id}/`, { method: "DELETE" });
    if (res.ok) {
      if (atual?.id === item.id) {
        setAtual(null);
        setModo("lista");
      }
      setAviso("Equipamento excluído.");
      await carregar();
      return;
    }
    const data = await res.json().catch(() => ({}));
    setErro(data.error || "Não foi possível excluir o equipamento.");
  };

  const duplicar = async (item: Equipamento) => {
    setErro("");
    const res = await clinicaBelezaFetch(`/estoque/equipamentos/${item.id}/duplicar/`, { method: "POST" });
    const data = await res.json();
    if (!res.ok) {
      setErro(data.error || "Não foi possível duplicar o cadastro.");
      return;
    }
    await carregar();
    preencher(data);
    setModo("editar");
    setAviso("Cadastro duplicado. Informe o número de série e a documentação desta máquina.");
  };

  const novaLocacao = (item: Equipamento) => {
    setErro("");
    preencher(item, { nova: true });
    setModo("editar");
    setAviso("Preencha a data de início e confirme. Cancelar não grava a locação.");
  };

  const abrirDocumento = async (anexo: { id: number; nome: string; arquivo?: string }) => {
    if (anexo.arquivo?.startsWith("http://") || anexo.arquivo?.startsWith("https://")) {
      window.open(anexo.arquivo, "_blank", "noopener");
      return;
    }
    if (!atual?.id || anexo.id < 0) return;
    const res = await clinicaBelezaFetch(`/estoque/equipamentos/${atual.id}/anexos/?anexo=${anexo.id}`);
    if (!res.ok) {
      setErro("Não foi possível abrir o documento.");
      return;
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    window.open(url, "_blank", "noopener");
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  };

  const salvar = async () => {
    setErro("");
    const quantidade = Math.max(Number(form.quantidade || 1), 1);
    if (editandoNova && !form.data_entrada) {
      setErro("Informe a data de início da locação.");
      return;
    }
    if (quantidadeOriginal > 0 && quantidade > quantidadeOriginal && form.motivo_prorrogacao.trim().length < 3) {
      setErro("Informe o motivo da prorrogação.");
      return;
    }
    const fimManual = form.periodo === "personalizado" || form.periodo === "por_utilizacao";
    const res = await clinicaBelezaFetch(atual && modo === "editar" ? `/estoque/equipamentos/${atual.id}/` : "/estoque/equipamentos/", {
      method: atual && modo === "editar" ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ...form,
        quantidade,
        data_fim: fimManual ? form.data_fim : dataFimContratada(form.data_entrada, form.periodo, quantidade, form.horario_inicio),
        produto_id: form.produto_id || null,
        fornecedor_id: form.fornecedor_id || null,
        registro_anvisa: exigeAnvisa ? form.registro_anvisa : "",
        exige_anvisa: exigeAnvisa,
        categorias: categoriasIds,
        procedimentos: procedimentosIds,
        valor: form.propriedade === "proprio" ? form.valor : form.valor_fixo,
        motivo_prorrogacao: quantidade > quantidadeOriginal ? form.motivo_prorrogacao : "",
        confirmar_nova_locacao: editandoNova,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      setErro(data.error || "Não foi possível salvar.");
      return;
    }
    if (fotoPendente && data.id) {
      const corpo = new FormData();
      corpo.append("foto", fotoPendente);
      const fotoRes = await clinicaBelezaFetch(`/estoque/equipamentos/${data.id}/foto/`, { method: "POST", body: corpo });
      if (!fotoRes.ok) {
        const fotoData = await fotoRes.json().catch(() => ({}));
        setAtual(data);
        setErro(fotoData.error || "O equipamento foi salvo, mas a foto não foi enviada.");
        setModo("editar");
        await carregar();
        return;
      }
      setFotoPendente(null);
    }
    if (data.id && anexosPendentes.length) {
      const locacaoId = data.locacao_aberta?.id;
      for (const pendente of anexosPendentes) {
        const corpo = new FormData();
        corpo.append("arquivo", pendente.arquivo);
        corpo.append("tipo", pendente.tipo);
        if (pendente.locacao && locacaoId) corpo.append("locacao", String(locacaoId));
        await clinicaBelezaFetch(`/estoque/equipamentos/${data.id}/anexos/`, { method: "POST", body: corpo });
      }
      setAnexosPendentes([]);
    }
    setAviso("Equipamento salvo. O estoque de consumo não foi alterado.");
    setModo("lista");
    await carregar();
  };

  const concluirOperacao = async (avisoTexto: string) => {
    setDevolucao(null);
    setFinanceiro(null);
    setErro("");
    setAviso(avisoTexto);
    await carregar();
  };

  const removerAnexo = async (anexoId: number) => {
    if (anexoId < 0) {
      setAnexosPendentes((listaAtual) => listaAtual.filter((item) => item.id !== anexoId));
      return;
    }
    if (!atual) return;
    const res = await clinicaBelezaFetch(`/estoque/equipamentos/${atual.id}/anexos/?anexo=${anexoId}`, { method: "DELETE" });
    if (!res.ok) {
      setErro("Não foi possível remover o anexo.");
      return;
    }
    const linhas = await carregar();
    const renovado = linhas.find((linha) => linha.id === atual.id);
    if (renovado) setAtual(renovado);
  };

  const anexar = async (arquivo: File, tipo: string, locacao = false) => {
    if (!atual) {
      setAnexosPendentes((listaAtual) => [...listaAtual, { id: -Date.now(), arquivo, tipo, locacao }]);
      return;
    }
    const body = new FormData();
    body.append("arquivo", arquivo);
    body.append("tipo", tipo);
    if (locacao && atual.locacao_aberta?.id) body.append("locacao", String(atual.locacao_aberta.id));
    const res = await clinicaBelezaFetch(`/estoque/equipamentos/${atual.id}/anexos/`, { method: "POST", body });
    const data = await res.json();
    if (!res.ok) {
      setErro(data.error || "Não foi possível anexar.");
      return;
    }
    setAviso(tipo === "fiscal" ? "Documento fiscal anexado." : "Contrato anexado.");
    const linhas = await carregar();
    const renovado = linhas.find((linha) => linha.id === atual.id);
    if (renovado) setAtual(renovado);
  };

  const vazio = indicador === "devolucoes"
    ? "Nenhuma devolução prevista nos próximos 30 dias."
    : indicador === "proprios"
      ? "Nenhum equipamento próprio."
      : indicador === "terceiros"
        ? "Nenhum equipamento de terceiro."
        : busca || filtroPropriedade || filtroSituacao
          ? "Nenhum equipamento encontrado com essa pesquisa."
          : "Nenhum equipamento cadastrado.";

  const titulo = modo === "novo" ? "Novo equipamento" : modo === "editar" ? "Editar equipamento" : modo === "ver" ? "Visualizar equipamento" : modo === "historico" ? "Histórico do equipamento" : "Equipamentos";

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title={titulo}
        subtitle={modo === "lista" ? "Próprios e de terceiros" : modo === "ver" ? "Consulta sem alterações" : "Ficha do equipamento"}
        icon={Package}
        onBack={() => {
          if (modo !== "lista") {
            setModo("lista");
            setErro("");
            return;
          }
          router.push(basePath);
        }}
        newLabel="Novo equipamento"
        onNew={modo === "lista" ? abrirNovo : undefined}
      />
      <ClinicaBelezaPageContent className={modo === "novo" || modo === "editar" || modo === "ver" ? "flex flex-col flex-1 min-h-0 !p-0" : undefined}>
        {modo === "lista" || modo === "historico" ? (
          <div className="space-y-3">
            <div className="flex flex-wrap items-stretch gap-2">
              <EstoqueIndicadorChip
                label="Total de equipamentos"
                value={resumo.total}
                icon={<Package size={15} />}
                ativo={indicador === "total"}
                onClick={() => setIndicador((atualIndicador) => (atualIndicador === "total" ? null : "total"))}
              />
              <EstoqueIndicadorChip
                label="Próprios"
                value={resumo.proprios}
                icon={<Building2 size={15} />}
                ativo={indicador === "proprios"}
                onClick={() => setIndicador((atualIndicador) => (atualIndicador === "proprios" ? null : "proprios"))}
              />
              <EstoqueIndicadorChip
                label="De terceiros"
                value={resumo.terceiros}
                icon={<Users size={15} />}
                ativo={indicador === "terceiros"}
                onClick={() => setIndicador((atualIndicador) => (atualIndicador === "terceiros" ? null : "terceiros"))}
              />
              <EstoqueIndicadorChip
                label="Devoluções próximas"
                value={resumo.devolucoes}
                icon={<CalendarClock size={15} />}
                toneClassName="text-amber-700 bg-amber-50 dark:text-amber-300 dark:bg-amber-950/40"
                ativo={indicador === "devolucoes"}
                onClick={() => setIndicador((atualIndicador) => (atualIndicador === "devolucoes" ? null : "devolucoes"))}
              />
            </div>
            <div className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 px-3 py-2.5 space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <input
                  value={busca}
                  onChange={(e) => setBusca(e.target.value)}
                  className={`${ESTOQUE_INPUT_CLASS} flex-1 min-w-[12rem]`}
                  placeholder="Pesquisar por nome, série, Anvisa ou proprietário"
                />
                <button
                  type="button"
                  onClick={() => setFiltrosAbertos((aberto) => !aberto)}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border text-sm"
                >
                  <Filter size={15} />
                  Filtros
                </button>
                {(filtroPropriedade || filtroSituacao || busca || (indicador && indicador !== "total")) ? (
                  <button
                    type="button"
                    className="text-sm text-gray-600 dark:text-gray-300 underline"
                    onClick={() => {
                      setBusca("");
                      setFiltroPropriedade("");
                      setFiltroSituacao("");
                      setIndicador("total");
                      setFiltrosAbertos(false);
                    }}
                  >
                    Limpar filtros
                  </button>
                ) : null}
              </div>
              {filtrosAbertos ? (
                <div className="flex flex-wrap gap-2">
                  <select className={ESTOQUE_INPUT_CLASS} value={filtroPropriedade} onChange={(e) => setFiltroPropriedade(e.target.value)}>
                    <option value="">Todas as propriedades</option>
                    {Object.entries(PROPRIEDADE).map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo}</option>)}
                  </select>
                  <select className={ESTOQUE_INPUT_CLASS} value={filtroSituacao} onChange={(e) => setFiltroSituacao(e.target.value)}>
                    <option value="">Todas as situações</option>
                    {Object.entries(SITUACAO).map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo}</option>)}
                  </select>
                </div>
              ) : null}
            </div>
            {erro ? <p className="text-sm text-red-600">{erro}</p> : null}
            {aviso ? <p className="text-sm text-gray-600 dark:text-gray-300">{aviso}</p> : null}
            <div className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 overflow-x-auto">
              <table className="w-full min-w-[820px] table-fixed text-sm">
                <thead className="text-left text-[11px] uppercase tracking-wide text-gray-500 bg-gray-50 dark:bg-neutral-800/80">
                  <tr>
                    <th className="px-3 py-2 font-medium w-[22%]">Equipamento</th>
                    <th className="px-3 py-2 font-medium w-[16%]">Marca / modelo</th>
                    <th className="px-3 py-2 font-medium w-[12%]">Situação</th>
                    <th className="px-3 py-2 font-medium w-[12%]">Locação</th>
                    <th className="px-3 py-2 font-medium w-[18%]">Locadora</th>
                    <th className="px-3 py-2 font-medium w-[10%]">Início</th>
                    <th className="px-3 py-2 font-medium w-[10%]">Fim</th>
                    <th className="px-2 py-2 w-[4%]" />
                  </tr>
                </thead>
                <tbody>
                  {visiveis.length === 0 ? (
                    <tr><td colSpan={8} className="px-3 py-8 text-center text-gray-500">{vazio}</td></tr>
                  ) : visiveis.map((item) => (
                    <tr key={item.id} className="border-t border-gray-100 dark:border-neutral-800">
                      <td className="px-3 py-2 align-top">
                        <span className="flex items-start gap-2">
                          <FotoEquipamento src={item.foto} />
                          <span className="min-w-0 font-medium text-gray-900 dark:text-gray-100 whitespace-normal break-words" title={item.nome}>{item.nome}</span>
                        </span>
                      </td>
                      <td className="px-3 py-2 align-top whitespace-normal break-words">{[item.marca, item.modelo].filter(Boolean).join(" ") || "—"}</td>
                      <td className="px-3 py-2 align-top whitespace-normal break-words">{SITUACAO[item.situacao] || item.situacao}</td>
                      <td className="px-3 py-2 align-top whitespace-normal break-words">{rotuloLocacao(item)}</td>
                      <td className="px-3 py-2 align-top whitespace-normal break-words" title={locacaoVisivel(item)?.fornecedor_nome || item.fornecedor_nome || item.proprietario_nome || ""}>{locacaoVisivel(item)?.fornecedor_nome || item.fornecedor_nome || item.proprietario_nome || "—"}</td>
                      <td className="px-3 py-2 align-top whitespace-nowrap">{dataDaLocacao(item, "data_inicio")}</td>
                      <td className="px-3 py-2 align-top whitespace-nowrap">{dataDaLocacao(item, "data_fim")}</td>
                      <td className="px-2 py-2 text-right">
                        <MenuEquipamento
                          item={item}
                          podeEditar={podeEditar}
                          podeVerFinanceiro={podeVerFinanceiro}
                          onVisualizar={() => { preencher(item); setErro(""); setGerenciando(true); setModo("ver"); }}
                          onEditar={() => { if (!podeEditar) return; preencher(item); setGerenciando(false); setModo("editar"); setErro(""); }}
                          onHistorico={() => { setAtual(item); setModo("historico"); }}
                          onDevolver={() => setDevolucao(item)}
                          onLocacao={() => {
                            const motivo = motivoFinanceiro(item);
                            if (motivo) {
                              setErro(motivo);
                              return;
                            }
                            setErro("");
                            setFinanceiro(item);
                          }}
                          onDuplicar={() => void duplicar(item)}
                          onExcluir={() => void excluir(item)}
                          onNovaLocacao={() => void novaLocacao(item)}
                          onFinalizar={() => router.push(`${basePath}/equipamentos/${item.id}/finalizar`)}
                          onConsultarFinanceiro={(despesaId) => router.push(`/loja/${slug}/clinica-beleza/financeiro?aba=despesas&despesa=${despesaId}`)}
                          onComprovante={() => { setAtual(item); setModo("historico"); }}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {modo === "historico" && atual ? (
              <PainelHistorico
                item={lista.find((linha) => linha.id === atual.id) || atual}
                podeVerFinanceiro={podeVerFinanceiro}
                onMudou={async () => {
                  const linhas = await carregar();
                  const renovado = linhas.find((linha) => linha.id === atual.id);
                  if (renovado) setAtual(renovado);
                }}
              />
            ) : null}
          </div>
        ) : (
          <form
            className="flex flex-col flex-1 min-h-0"
            onSubmit={(e) => {
              e.preventDefault();
              if (!leitura) void salvar();
            }}
          >
            <div className="flex-1 min-h-0 overflow-y-auto p-4 md:p-6 space-y-4">
              {erro ? <p className="text-sm text-red-600">{erro}</p> : null}
              <EquipamentoFichaForm
                form={form}
                setForm={(proxima) => setForm((atual) => ({ ...atual, ...proxima }))}
                leitura={leitura}
                locacaoTravada={Boolean(atual && !editandoNova && locacaoVisivel(atual)?.situacao === "finalizada")}
                exigeAnvisa={exigeAnvisa}
                setExigeAnvisa={setExigeAnvisa}
                fornecedores={fornecedores}
                foto={fotoPreview}
                onFoto={(arquivo) => { setFotoPendente(arquivo); setFotoPreview(URL.createObjectURL(arquivo)); }}
                onRemoverFoto={() => {
                  if (fotoPendente) {
                    setFotoPendente(null);
                    setFotoPreview(atual?.foto || "");
                    return;
                  }
                  setFotoPreview("");
                  if (atual) void clinicaBelezaFetch(`/estoque/equipamentos/${atual.id}/foto/`, { method: "DELETE" });
                }}
                onAnexar={(arquivo, tipo, locacao) => void anexar(arquivo, tipo, locacao)}
                onRemoverAnexo={(id) => void removerAnexo(id)}
                onAbrirDocumento={(anexo) => void abrirDocumento(anexo)}
                categorias={categorias}
                procedimentos={procedimentosOpcoes}
                categoriasIds={categoriasIds}
                setCategoriasIds={setCategoriasIds}
                procedimentosIds={procedimentosIds}
                setProcedimentosIds={setProcedimentosIds}
                modoVinculo={modoVinculo}
                setModoVinculo={setModoVinculo}
                gerenciando={gerenciando}
                setGerenciando={setGerenciando}
                onCadastrarFornecedor={leitura ? undefined : () => void irCadastrarFornecedor()}
                quantidadeOriginal={quantidadeOriginal}
                anexos={[...(atual?.anexos || []), ...anexosPendentes.map((item) => ({ id: item.id, nome: item.arquivo.name, tipo: item.tipo, arquivo: "", locacao_id: item.locacao ? atual?.locacao_aberta?.id || -1 : null, pendente: true }))]}
              />
            </div>
            <div className="shrink-0 border-t border-gray-200 dark:border-neutral-700 px-4 md:px-6 py-3 flex justify-end gap-3 bg-white dark:bg-neutral-900">
              <button type="button" className="px-4 py-2 text-sm rounded-lg border" onClick={() => { setEditandoNova(false); setModo("lista"); }}>{leitura ? "Voltar" : "Cancelar"}</button>
              {leitura && podeEditar ? (
                <button type="button" className="px-5 py-2 text-sm font-medium text-white rounded-lg" style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }} onClick={() => setModo("editar")}>Editar</button>
              ) : null}
              {!leitura ? (
                <button type="submit" className="px-5 py-2 text-sm font-medium text-white rounded-lg" style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}>
                  {modo === "editar" ? "Salvar alterações" : "Cadastrar equipamento"}
                </button>
              ) : null}
            </div>
          </form>
        )}
      </ClinicaBelezaPageContent>
      {devolucao ? <ModalDevolucao item={devolucao} onFechar={() => setDevolucao(null)} onConfirmou={(avisoTexto) => void concluirOperacao(avisoTexto)} /> : null}
      {financeiro ? <ModalFinanceiro item={financeiro} onFechar={() => setFinanceiro(null)} onConfirmou={(avisoTexto) => void concluirOperacao(avisoTexto)} /> : null}
    </>
  );
}

async function conferir(fechamentoId: number, situacao: string, motivo: string, onMudou: () => Promise<void>) {
  if (situacao === "divergencia" && motivo.trim().length < 3) return;
  const res = await clinicaBelezaFetch(`/estoque/equipamentos/fechamentos/${fechamentoId}/conferencia/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ situacao, motivo }),
  });
  if (res.ok) await onMudou();
}

async function corrigir(locacao: NonNullable<Equipamento["locacoes"]>[number], onMudou: () => Promise<void>) {
  if (!locacao.fechamento) return;
  const motivo = window.prompt("Motivo da correção") || "";
  if (motivo.trim().length < 3) return;
  const usaDisparos = locacao.modalidade === "por_disparo" || locacao.modalidade === "disparo_isencao" || locacao.modalidade === "fixo_disparo";
  const informado = window.prompt(
    usaDisparos && locacao.fechamento.quantidade > 1 ? "Disparos de cada período, separados por vírgula" : usaDisparos ? "Nova quantidade de disparos" : "Nova quantidade",
    String(usaDisparos ? locacao.fechamento.total_disparos || 0 : locacao.fechamento.quantidade),
  );
  if (informado === null) return;
  const varios = usaDisparos && informado.includes(",");
  const corpo = varios
    ? { motivo, quantidade: informado.split(",").length, dias: informado.split(",").map((valor) => ({ disparos: Number(valor.trim()) })) }
    : usaDisparos
      ? { motivo, quantidade: locacao.fechamento.quantidade || 1, total_disparos: Number(informado) }
      : { motivo, quantidade: Number(informado) };
  const res = await clinicaBelezaFetch(`/estoque/equipamentos/fechamentos/${locacao.fechamento.id}/corrigir/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(corpo),
  });
  if (res.ok) await onMudou();
}

async function baixarComprovante(fechamentoId: number) {
  const res = await clinicaBelezaFetch(`/estoque/equipamentos/fechamentos/${fechamentoId}/pdf/?baixar=1`);
  if (!res.ok) return;
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `comprovante-locacao-${fechamentoId}.pdf`;
  link.click();
  URL.revokeObjectURL(url);
}

const CONFERENCIA: Record<string, string> = {
  "": "Aguardando conferência",
  aguardando: "Aguardando conferência",
  conferida: "Conferida",
  divergencia: "Divergência",
};

const PAGAMENTO: Record<string, string> = {
  PENDING: "Pagamento pendente",
  PAID: "Pago",
  PARTIAL: "Pagamento parcial",
  CANCELLED: "Cancelado",
  DRAFT: "Rascunho",
};

function rotuloPagamento(lancamento: Lancamento): string {
  return lancamento.status_rotulo || PAGAMENTO[lancamento.status] || lancamento.status;
}

function rotuloConferencia(valor: string | undefined): string {
  if (!valor) return CONFERENCIA[""];
  return CONFERENCIA[valor] || valor;
}

function PainelHistorico({ item, podeVerFinanceiro, onMudou }: { item: Equipamento; podeVerFinanceiro: boolean; onMudou: () => Promise<void> }) {
  const slug = useParams().slug as string;
  const [fotoAmpliada, setFotoAmpliada] = useState("");
  const idsNasLocacoes = new Set((item.locacoes || []).flatMap((locacao) => (locacao.lancamentos || []).map((lancamento) => lancamento.id)));
  const outros = (item.lancamentos || []).filter((lancamento) => !idsNasLocacoes.has(lancamento.id));
  return (
    <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-4 !bg-white dark:!bg-neutral-900">
      <p className={SECTION}>{item.nome}</p>
      {item.locacoes?.length ? [...item.locacoes].filter((locacao) => locacao.data_inicio || locacao.situacao !== "em_andamento").sort((a, b) => b.numero - a.numero).map((locacao) => {
        const quantidade = Math.max(Number(locacao.quantidade || 1), 1);
        const unidade = unidadeContratada(locacao.periodo || "diario", quantidade);
        const periodo = locacao.data_inicio ? `${dataBr(locacao.data_inicio)} a ${dataBr(locacao.data_fim || locacao.data_encerramento)}` : "—";
        const financeiro = locacao.lancamentos?.[0];
        const situacao = locacao.situacao_rotulo === "Locação finalizada" ? "Finalizado" : (locacao.situacao_rotulo || locacao.situacao);
        return (
          <details key={locacao.id} className="group rounded-xl border border-gray-200 dark:border-neutral-700 text-sm">
            <summary className="cursor-pointer list-none p-3 space-y-2 [&::-webkit-details-marker]:hidden">
              <span className="flex items-center justify-between gap-2">
                <p className="font-semibold text-[var(--cb-primary,#8B3D52)]">Locação {locacao.numero}</p>
                <ChevronDown size={16} className="shrink-0 text-gray-400 transition-transform group-open:rotate-180" />
              </span>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-1">
                <p>Locadora: {locacao.fornecedor_nome || "—"}</p>
                <p>Período: {periodo}</p>
                <p>Diárias: {quantidade} {unidade}</p>
                <p>Situação: {situacao}</p>
                <p>Disparos: {locacao.fechamento?.total_disparos != null ? inteiroBr(locacao.fechamento.total_disparos) : "—"}</p>
                <p>Valor total: {locacao.fechamento ? textoMoeda(locacao.fechamento.valor_total) : "—"}</p>
                <p>Devolução: {locacao.situacao_devolucao === "devolvida" ? (locacao.devolucao_em ? dataHoraBr(locacao.devolucao_em) : "Registrada") : "Não registrada"}</p>
                <p>Conferência: {rotuloConferencia(locacao.situacao_conferencia)}</p>
                <p>Financeiro: {financeiro ? rotuloPagamento(financeiro) : "Nenhum lançamento"}</p>
              </div>
            </summary>
            <div className="border-t border-gray-100 dark:border-neutral-800 p-3 space-y-3">
            <section className="space-y-1">
              <p className="font-medium">Dados da locação</p>
              <p>Série nesta locação: {locacao.numero_serie || item.numero_serie || "—"}</p>
              {locacao.horario_encerramento ? <p>Encerramento às {locacao.horario_encerramento.slice(0, 5)}</p> : null}
              {locacao.previsao_devolucao ? <p>Retirada prevista em {dataBr(locacao.previsao_devolucao)}</p> : null}
              {locacao.prorrogacoes?.length ? (
                <ul className="text-xs text-gray-500">
                  {locacao.prorrogacoes.map((prorrogacao, indice) => (
                    <li key={indice}>Prorrogação de {prorrogacao.quantidade_anterior} para {prorrogacao.quantidade_nova}. {prorrogacao.motivo}{prorrogacao.responsavel_nome ? ` · ${prorrogacao.responsavel_nome}` : ""}</li>
                  ))}
                </ul>
              ) : null}
            </section>
            <section className="space-y-1">
              <p className="font-medium">Dados da finalização</p>
              {locacao.fechamento ? (
                <>
                  <p>Valor calculado: {textoMoeda(locacao.fechamento.valor_total)}{locacao.fechamento.total_disparos != null ? ` · ${inteiroBr(locacao.fechamento.total_disparos)} disparos` : ""}</p>
                  <p>Responsável: {locacao.fechamento.responsavel_nome || "—"}{locacao.fechamento.confirmado_em ? ` · ${dataHoraBr(locacao.fechamento.confirmado_em)}` : ""}</p>
                  {locacao.fechamento.motivo_antecipacao ? <p>Finalização antecipada: {locacao.fechamento.motivo_antecipacao}</p> : null}
                  {locacao.fechamento.revisoes?.length ? (
                    <ul className="text-xs text-gray-500 space-y-1">
                      {locacao.fechamento.revisoes.map((revisao, indice) => (
                        <li key={`${revisao.created_at || indice}`}>Correção: {revisao.motivo}. {revisao.responsavel_nome || "—"}{revisao.created_at ? ` · ${dataHoraBr(revisao.created_at)}` : ""}. De {textoMoeda(revisao.valor_anterior)} para {textoMoeda(revisao.valor_novo)}{revisao.disparos_novos != null ? ` · ${inteiroBr(revisao.disparos_anteriores)} para ${inteiroBr(revisao.disparos_novos)} disparos` : ""}.</li>
                      ))}
                    </ul>
                  ) : null}
                  <span className="inline-flex flex-wrap gap-2">
                    <button type="button" className="underline" onClick={() => void baixarComprovante(locacao.fechamento!.id)}>Comprovante</button>
                    <button type="button" className="underline" onClick={() => void conferir(locacao.fechamento!.id, "conferida", "", onMudou)}>Conferida</button>
                    <button type="button" className="underline" onClick={() => void conferir(locacao.fechamento!.id, "divergencia", window.prompt("Motivo da divergência") || "", onMudou)}>Divergência</button>
                    <button type="button" className="underline" onClick={() => void corrigir(locacao, onMudou)}>Corrigir</button>
                  </span>
                </>
              ) : <p className="text-gray-500">Locação ainda não finalizada.</p>}
            </section>
            <section className="space-y-1">
              <p className="font-medium">Dados da devolução</p>
              {locacao.situacao_devolucao === "devolvida" ? (
                <>
                  <p>{locacao.devolucao_em ? dataHoraBr(locacao.devolucao_em) : "—"}{locacao.devolucao_condicao_rotulo ? ` · ${locacao.devolucao_condicao_rotulo}` : ""}</p>
                  <p>Recebido por {locacao.devolucao_representante || "—"}{locacao.devolucao_responsavel ? ` · registrado por ${locacao.devolucao_responsavel}` : ""}</p>
                  {locacao.devolucao_observacao ? <p>{locacao.devolucao_observacao}</p> : null}
                  {locacao.devolucao_foto ? <button type="button" onClick={() => setFotoAmpliada(locacao.devolucao_foto || "")}><img src={locacao.devolucao_foto} alt="Foto da devolução" className="h-16 w-16 rounded object-cover" /></button> : null}
                </>
              ) : <p className="text-gray-500">Devolução ainda não registrada.</p>}
            </section>
            <section className="space-y-1">
              <p className="font-medium">Conferência</p>
              <p>{rotuloConferencia(locacao.situacao_conferencia)}</p>
              {locacao.fechamento?.conferencia_em ? <p>{dataHoraBr(locacao.fechamento.conferencia_em)}{locacao.fechamento.conferencia_responsavel ? ` · ${locacao.fechamento.conferencia_responsavel}` : ""}{locacao.fechamento.conferencia_representante ? ` · ${locacao.fechamento.conferencia_representante}` : ""}</p> : null}
              {locacao.fechamento?.conferencia_motivo ? <p>{locacao.fechamento.conferencia_motivo}</p> : null}
              {locacao.fechamento?.conferencia_observacao ? <p>{locacao.fechamento.conferencia_observacao}</p> : null}
            </section>
            <section className="space-y-1">
              <p className="font-medium">Lançamento financeiro</p>
              {locacao.lancamentos?.length ? locacao.lancamentos.map((lancamento) => (
                <p key={lancamento.id}>
                  {lancamento.categoria_nome || "Locação de equipamentos"} · {textoMoeda(lancamento.valor)} · {rotuloPagamento(lancamento)} · venc. {dataBr(lancamento.data_vencimento)}
                  {podeVerFinanceiro ? <a className="ml-2 underline" href={`/loja/${slug}/clinica-beleza/financeiro?aba=despesas&despesa=${lancamento.id}`}>Consultar no financeiro</a> : null}
                </p>
              )) : <p className="text-gray-500">Nenhum lançamento desta locação.</p>}
            </section>
            <section className="space-y-1">
              <p className="font-medium">Atendimentos desta locação</p>
              {(item.usos || []).some((uso) => uso.locacao_id === locacao.id) ? (
                <ul className="text-gray-600 dark:text-gray-300 space-y-1">
                  {(item.usos || []).filter((uso) => uso.locacao_id === locacao.id).map((uso) => (
                    <li key={uso.id}>{uso.inicio ? dataHoraBr(uso.inicio) : "—"} · consulta {uso.consulta_id || "—"} · {uso.observacao}</li>
                  ))}
                </ul>
              ) : <p className="text-gray-500">Nenhum atendimento vinculado a esta locação.</p>}
            </section>
            </div>
          </details>
        );
      }) : <p className="text-sm text-gray-500">Nenhuma locação registrada.</p>}
      {outros.length ? (
        <section className="space-y-1 text-sm">
          <p className="font-medium">Outros lançamentos</p>
          {outros.map((lancamento) => (
            <p key={lancamento.id}>{lancamento.descricao} · {textoMoeda(lancamento.valor)} · {rotuloPagamento(lancamento)} · venc. {dataBr(lancamento.data_vencimento)}</p>
          ))}
        </section>
      ) : null}
      <div>
        <p className="text-sm font-medium">Usos sem locação vinculada</p>
        {(item.usos || []).some((uso) => !uso.locacao_id) ? (
          <ul className="mt-1 text-sm text-gray-600 dark:text-gray-300 space-y-1">
            {(item.usos || []).filter((uso) => !uso.locacao_id).map((uso) => (
              <li key={uso.id}>{uso.inicio ? dataHoraBr(uso.inicio) : "—"} · consulta {uso.consulta_id || "—"} · {uso.observacao}</li>
            ))}
          </ul>
        ) : <p className="text-sm text-gray-500">Os atendimentos novos ficam na locação vigente. O atendimento não reduz a quantidade.</p>}
      </div>
      {fotoAmpliada ? (
        <button type="button" className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-6" onClick={() => setFotoAmpliada("")}>
          <img src={fotoAmpliada} alt="Foto da devolução" className="max-h-full max-w-full object-contain" />
        </button>
      ) : null}
    </ClinicaBelezaPanel>
  );
}

function MenuEquipamento({
  item,
  podeEditar,
  podeVerFinanceiro,
  onVisualizar,
  onEditar,
  onHistorico,
  onDevolver,
  onLocacao,
  onDuplicar,
  onExcluir,
  onNovaLocacao,
  onFinalizar,
  onConsultarFinanceiro,
  onComprovante,
}: {
  item: Equipamento;
  podeEditar: boolean;
  podeVerFinanceiro: boolean;
  onVisualizar: () => void;
  onEditar: () => void;
  onHistorico: () => void;
  onDevolver: () => void;
  onLocacao: () => void;
  onDuplicar: () => void;
  onExcluir: () => void;
  onNovaLocacao: () => void;
  onFinalizar: () => void;
  onConsultarFinanceiro: (despesaId: number) => void;
  onComprovante: () => void;
}) {
  const [aberto, setAberto] = useState(false);
  const [coords, setCoords] = useState<{ top: number; left: number; flipUp: boolean; maxHeight: number } | null>(null);
  const botao = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);

  const posicionar = () => {
    const el = botao.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    setCoords(calcularPosicaoMenuAcoes(
      { top: rect.top, bottom: rect.bottom, right: rect.right },
      { width: window.innerWidth, height: window.innerHeight },
      menu.current?.scrollHeight || 220,
    ));
  };

  useEffect(() => {
    if (!aberto) return;
    posicionar();
    const id = requestAnimationFrame(() => posicionar());
    const fechar = (evento: MouseEvent) => {
      const alvo = evento.target as Node;
      if (botao.current?.contains(alvo) || menu.current?.contains(alvo)) return;
      setAberto(false);
    };
    document.addEventListener("mousedown", fechar);
    return () => {
      cancelAnimationFrame(id);
      document.removeEventListener("mousedown", fechar);
    };
  }, [aberto]);

  const opcoes = [
    { id: "ver", label: "Visualizar", icon: Eye, run: onVisualizar },
  ];
  if (podeEditar) opcoes.push({ id: "editar", label: "Editar", icon: Pencil, run: onEditar });
  if (podeEditar) opcoes.push({ id: "duplicar", label: "Duplicar cadastro", icon: Copy, run: onDuplicar });
  opcoes.push({ id: "historico", label: "Histórico de locações", icon: History, run: onHistorico });
  if (podeEditar && item.locacao_aberta?.data_inicio) {
    opcoes.push({ id: "finalizar", label: "Finalizar locação", icon: FileCheck, run: onFinalizar });
  }
  if (podeEditar && item.de_terceiro && (item.situacao === "disponivel" || item.situacao === "devolvido") && (!item.locacao_aberta || !item.locacao_aberta.data_inicio)) {
    opcoes.push({ id: "nova", label: "Nova locação", icon: Copy, run: onNovaLocacao });
  }
  if (item.locacoes?.some((locacao) => locacao.fechamento)) {
    opcoes.push({ id: "comprovante", label: "Consultar comprovantes", icon: Receipt, run: onComprovante });
  }
  const locacaoMenu = locacaoVisivel(item);
  if (podeEditar && item.de_terceiro && item.situacao !== "devolvido" && item.situacao !== "baixado" && !item.locacao_aberta?.data_inicio && locacaoMenu?.situacao === "finalizada" && locacaoMenu.situacao_devolucao !== "devolvida") {
    opcoes.push({ id: "devolver", label: "Registrar devolução", icon: RotateCcw, run: onDevolver });
  }
  const lancamentoId = locacaoMenu && "lancamento_id" in locacaoMenu ? locacaoMenu.lancamento_id : null;
  if (lancamentoId && podeVerFinanceiro) {
    opcoes.push({ id: "consultar-financeiro", label: "Consultar lançamento financeiro", icon: Receipt, run: () => onConsultarFinanceiro(lancamentoId) });
  } else if (podeEditar && item.propriedade === "alugado" && !lancamentoId) {
    opcoes.push({ id: "locacao", label: "Lançar no financeiro", icon: Receipt, run: onLocacao });
  }
  if (podeEditar) opcoes.push({ id: "excluir", label: "Excluir", icon: Trash2, run: onExcluir, perigo: true });

  return (
    <>
      <button
        type="button"
        aria-label={`Ações de ${item.nome}`}
        className="p-1.5 rounded-lg hover:bg-gray-100 dark:hover:bg-neutral-800"
        ref={botao}
        onClick={() => {
          setAberto((valor) => !valor);
          posicionar();
        }}
      >
        <MoreVertical size={16} />
      </button>
      {aberto && coords ? createPortal(
        <div
          ref={menu}
          className="fixed z-50 rounded-lg border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 shadow-lg py-1 overflow-auto"
          style={{
            top: coords.top,
            left: coords.left,
            width: MENU_ACOES_LARGURA,
            maxHeight: coords.maxHeight,
            transform: coords.flipUp ? "translateY(-100%)" : undefined,
          }}
        >
          {opcoes.map((opcao) => (
            <button
              key={opcao.id}
              type="button"
              className={`w-full px-3 py-2 text-left text-sm hover:bg-gray-50 dark:hover:bg-neutral-800 inline-flex items-center gap-2 ${"perigo" in opcao && opcao.perigo ? "text-red-600" : ""}`}
              onClick={() => {
                setAberto(false);
                opcao.run();
              }}
            >
              <opcao.icon size={15} />
              {opcao.label}
            </button>
          ))}
        </div>,
        document.body,
      ) : null}
    </>
  );
}
