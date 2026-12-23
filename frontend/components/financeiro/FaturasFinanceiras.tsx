"use client";

import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Info } from "lucide-react";
import apiClient from "@/lib/api-client";
import { dinheiro } from "@/lib/financeiro-tipos";
import { dataBr } from "@/lib/cartao-financeiro";
import { JanelaFinanceira } from "./JanelaFinanceira";
import { MarcaInstituicao } from "./ContaFormulario";
import { SeletorLista } from "./SeletorLista";
import { combinaFiltroResponsavel, opcoesFiltroResponsavel } from "@/lib/financeiro-visao";
import { CampoCompetenciaFinanceira } from "./CampoDataFinanceira";
import { HistoricoImportacoes } from "./HistoricoImportacoes";
import { ImportarFatura } from "./ImportarFatura";

type Fatura = {
  id: number;
  cartao_id: number;
  cartao: string;
  instituicao: string;
  instituicao_codigo: string;
  bandeira: string;
  bandeira_rotulo?: string;
  final: string;
  tipo_rotulo?: string;
  titular: string;
  responsavel?: string;
  compartilhado?: boolean;
  responsavel_usuario_id?: number | null;
  competencia: string;
  fechamento: string;
  vencimento: string;
  valor_total: string;
  valor_pago: string;
  saldo_aberto: string;
  situacao: string;
  situacao_rotulo: string;
  faixa: string;
  limite_total?: string;
  limite_utilizado?: string;
  limite_disponivel?: string;
  limite_modo_rotulo?: string;
  sublimite?: string;
  sublimite_disponivel?: string;
  consolidada?: boolean;
  obrigacao_rotulo?: string;
  limite_rotulo?: string;
  compras?: CompraFatura[];
};

type CompraFatura = {
  parcela_id: number;
  descricao: string;
  estabelecimento: string;
  data_compra: string;
  categoria: string;
  subcategoria: string;
  parcela: string;
  valor: string;
  cartao: string;
  cartao_tipo: string;
  cartao_tipo_rotulo?: string;
  cartao_final: string;
  titular: string;
  instituicao_codigo: string;
};

type Indicadores = {
  faturas_mes: string;
  faturas_abertas: string;
  faturas_fechadas: string;
  faturas_vencidas: string;
  pago_periodo: string;
  total_aberto: string;
  base_periodo: string;
  base_obrigacoes: string;
  mes_referencia?: string;
};

type Resumo = {
  faturas: Fatura[];
  cartoes: { id: number; nome: string; final: string; titular: string; titular_usuario_id: number | null }[];
  titulares: { id: number | string; nome: string }[];
  indicadores?: Indicadores;
};

const CORES: Record<string, string> = {
  aberta: "bg-sky-50 text-sky-800",
  fechada: "bg-violet-50 text-violet-800",
  parcial: "bg-orange-50 text-orange-800",
  paga: "bg-emerald-50 text-emerald-800",
  vencida: "bg-rose-50 text-rose-800",
};

const FAIXAS = [
  ["atual", "Fatura atual"],
  ["anterior", "Faturas anteriores"],
  ["futura", "Faturas futuras"],
] as const;

const VAZIO_INDICADORES: Indicadores = {
  faturas_mes: "0.00",
  faturas_abertas: "0.00",
  faturas_fechadas: "0.00",
  faturas_vencidas: "0.00",
  pago_periodo: "0.00",
  total_aberto: "0.00",
  base_periodo: "Faturas do mês e pago no período respeitam a competência ou o mês selecionado.",
  base_obrigacoes: "Abertas, fechadas, vencidas e total em aberto consideram todas as obrigações, sem repetir a mesma fatura.",
};

export function FaturasFinanceiras({ demonstracao }: { demonstracao: boolean }) {
  const consulta = useSearchParams();
  const [resumo, setResumo] = useState<Resumo>({ faturas: [], cartoes: [], titulares: [] });
  const [cartao, setCartao] = useState(consulta.get("cartao") || "");
  const [titular, setTitular] = useState("");
  const [responsavel, setResponsavel] = useState("");
  const [competencia, setCompetencia] = useState("");
  const [erro, setErro] = useState("");
  const [detalhe, setDetalhe] = useState<Fatura | null>(null);
  const [fechar, setFechar] = useState<Fatura | null>(null);
  const [eu, setEu] = useState<Record<string, boolean>>({});
  const [importar, setImportar] = useState(false);
  const [historicoImportacao, setHistoricoImportacao] = useState(false);

  function carregar() {
    if (demonstracao) return Promise.resolve();
    const params: Record<string, string> = {};
    if (cartao) params.cartao_id = cartao;
    if (titular) params.titular_usuario_id = titular;
    if (competencia) params.competencia = competencia;
    return apiClient.get<Resumo>("/financeiro/faturas/", { params }).then((resposta) => setResumo(resposta.data));
  }

  useEffect(() => {
    carregar().catch(() => setErro("Não foi possível carregar as faturas."));
  }, [cartao, titular, competencia, demonstracao]);

  useEffect(() => {
    if (demonstracao) return;
    apiClient.get<{ permissoes?: Record<string, boolean> }>("/financeiro/eu/").then((resposta) => setEu(resposta.data.permissoes || {})).catch(() => setEu({}));
  }, [demonstracao]);

  useEffect(() => {
    const id = Number(consulta.get("fatura") || 0);
    if (!id || demonstracao) return;
    void apiClient.get<Fatura>(`/financeiro/faturas/${id}/`).then((resposta) => setDetalhe(resposta.data)).catch(() => setErro("Não foi possível abrir a fatura."));
  }, [consulta, demonstracao]);

  const grupos = useMemo(() => FAIXAS.map(([id, rotulo]) => ({
    id,
    rotulo,
    itens: resumo.faturas.filter((item) => item.faixa === id && combinaFiltroResponsavel(responsavel, item)),
  })), [resumo.faturas, responsavel]);

  const indicadores = resumo.indicadores || VAZIO_INDICADORES;
  const hojeIso = new Date().toLocaleDateString("en-CA", { timeZone: "America/Sao_Paulo" });
  const antecipado = Boolean(fechar && fechar.fechamento > hojeIso);

  async function abrir(fatura: Fatura) {
    const resposta = await apiClient.get<Fatura>(`/financeiro/faturas/${fatura.id}/`);
    setDetalhe(resposta.data);
  }

  async function confirmarFechamento() {
    if (!fechar) return;
    try {
      const resposta = await apiClient.post<Fatura>(`/financeiro/faturas/${fechar.id}/fechar/`, {
        confirmar: true,
        confirmar_antecipado: antecipado,
      });
      setFechar(null);
      setDetalhe(resposta.data);
      await carregar();
    } catch (falha: unknown) {
      const detalheErro = (falha as { response?: { data?: { detail?: string } } }).response?.data;
      setErro(detalheErro?.detail || "Não foi possível fechar a fatura.");
    }
  }

  const cards = [
    [indicadores.mes_referencia ? `Faturas do mês ${indicadores.mes_referencia}` : "Faturas do mês", indicadores.faturas_mes, "Mês civil do vencimento", indicadores.base_periodo],
    ["Faturas abertas", indicadores.faturas_abertas, "Obrigações", indicadores.base_obrigacoes],
    ["Faturas fechadas", indicadores.faturas_fechadas, "Obrigações", indicadores.base_obrigacoes],
    ["Faturas vencidas", indicadores.faturas_vencidas, "Obrigações", indicadores.base_obrigacoes],
    ["Pago no período", indicadores.pago_periodo, "No período", indicadores.base_periodo],
    ["Total em aberto", indicadores.total_aberto, "Obrigações", indicadores.base_obrigacoes],
  ] as const;

  return (
    <section className="space-y-4 pb-24 lg:pb-0">
      <section className="relative min-h-[7.5rem] overflow-hidden rounded-3xl bg-[#0B1F3A] px-5 py-5 text-white">
        <h1 className="text-2xl font-bold sm:text-3xl">Faturas e limites</h1>
        <p className="mt-1 max-w-xl text-sm text-slate-200">Acompanhe faturas, vencimentos e o limite de cada cartão.</p>
        <div className="pointer-events-none absolute -right-4 top-3 hidden h-24 w-40 rotate-12 rounded-2xl bg-gradient-to-br from-sky-400/40 to-indigo-500/20 sm:block" aria-hidden />
      </section>
      {erro && <p className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-800">{erro}</p>}
      {eu.registrar_compras !== false && (
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" onClick={() => setHistoricoImportacao(true)} className="rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-800">Histórico de importações</button>
          <button type="button" onClick={() => setImportar(true)} className="rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-800">Importar fatura</button>
        </div>
      )}
      <section className="grid grid-cols-2 gap-2 lg:grid-cols-6">
        {cards.map(([titulo, valor, curto, base]) => (
          <article key={titulo} className="rounded-2xl border border-slate-200 bg-white p-3">
            <p className="flex items-center gap-1 text-xs font-semibold text-slate-500">
              {titulo}
              <span title={base} aria-label={base} className="inline-flex text-slate-400"><Info className="h-3.5 w-3.5" /></span>
            </p>
            <p className="text-lg font-bold">{dinheiro(valor)}</p>
            <p className="text-[10px] text-slate-400">{curto}</p>
          </article>
        ))}
      </section>
      <div className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-3 sm:grid-cols-2 xl:grid-cols-4">
        <SeletorLista rotulo="Cartão" valor={cartao} opcoes={[{ valor: "", rotulo: "Todos" }, ...resumo.cartoes.map((item) => ({ valor: String(item.id), rotulo: `${item.nome} · ${item.final}` }))]} onChange={setCartao} />
        <SeletorLista rotulo="Titular" valor={titular} opcoes={[{ valor: "", rotulo: "Todos" }, ...resumo.titulares.map((item) => ({ valor: String(item.id), rotulo: item.nome }))]} onChange={setTitular} />
        <SeletorLista rotulo="Responsável" valor={responsavel} opcoes={opcoesFiltroResponsavel(resumo.faturas.map((item) => ({ ...item, compartilhado: item.responsavel === "Compartilhada" })))} onChange={setResponsavel} />
        <label className="text-sm">Competência
          <CampoCompetenciaFinanceira rotulo="Competência" valor={competencia} onChange={setCompetencia} className="mt-1 w-full rounded-xl border px-3 py-2" />
        </label>
      </div>
      {grupos.map((grupo) => (
        <section key={grupo.id} className="rounded-3xl border border-slate-200 bg-white p-4">
          <h2 className="text-lg font-semibold">{grupo.rotulo}</h2>
          {grupo.itens.length === 0 ? <p className="py-6 text-center text-sm text-slate-500">Nenhuma fatura nesta faixa.</p> : (
            <div className="mt-3 grid gap-3 lg:grid-cols-2">
              {grupo.itens.map((fatura) => (
                <article key={fatura.id} className="rounded-2xl border border-slate-200 p-4">
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <MarcaInstituicao codigo={fatura.instituicao_codigo} nome={fatura.instituicao} />
                      <div>
                        <p className="font-semibold">{fatura.cartao} · {fatura.final}</p>
                        <p className="text-xs text-slate-500">{fatura.titular} · {fatura.competencia}{fatura.obrigacao_rotulo ? ` · ${fatura.obrigacao_rotulo}` : ""}</p>
                      </div>
                    </div>
                    <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${CORES[fatura.situacao] || "bg-slate-100 text-slate-700"}`}>{fatura.situacao_rotulo}</span>
                  </div>
                  <dl className="mt-3 grid grid-cols-2 gap-2 text-sm">
                    <div><dt className="text-xs text-slate-500">Fechamento</dt><dd>{dataBr(fatura.fechamento)}</dd></div>
                    <div><dt className="text-xs text-slate-500">Vencimento</dt><dd>{dataBr(fatura.vencimento)}</dd></div>
                    <div><dt className="text-xs text-slate-500">Valor total</dt><dd className="font-semibold">{dinheiro(fatura.valor_total)}</dd></div>
                    <div><dt className="text-xs text-slate-500">Valor pago</dt><dd>{dinheiro(fatura.valor_pago)}</dd></div>
                    <div><dt className="text-xs text-slate-500">Saldo em aberto</dt><dd className="font-semibold">{dinheiro(fatura.saldo_aberto)}</dd></div>
                    {fatura.limite_total && <div><dt className="text-xs text-slate-500">{fatura.limite_rotulo || `Limite ${fatura.limite_modo_rotulo?.toLowerCase()}`}</dt><dd>{dinheiro(fatura.limite_total)}</dd></div>}
                    {fatura.sublimite && <div><dt className="text-xs text-slate-500">Sublimite {dinheiro(fatura.sublimite)}</dt><dd>Disponível {dinheiro(fatura.sublimite_disponivel || fatura.sublimite)}</dd></div>}
                    {fatura.limite_utilizado && <div><dt className="text-xs text-slate-500">Limite utilizado</dt><dd>{dinheiro(fatura.limite_utilizado)}</dd></div>}
                    {fatura.limite_disponivel && <div><dt className="text-xs text-slate-500">Limite disponível</dt><dd>{dinheiro(fatura.limite_disponivel)}</dd></div>}
                  </dl>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button type="button" className="rounded-xl border border-slate-200 px-3 py-2 text-sm font-semibold" onClick={() => void abrir(fatura)}>Visualizar fatura</button>
                    {eu.fechar_faturas === true && fatura.situacao === "aberta" && (
                      <button type="button" className="rounded-xl bg-violet-700 px-3 py-2 text-sm font-semibold text-white" onClick={() => setFechar(fatura)}>Fechar fatura</button>
                    )}
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      ))}
      {detalhe && (
        <JanelaFinanceira titulo={`Fatura ${detalhe.competencia}`} onFechar={() => setDetalhe(null)} larga>
          <div className="flex items-center gap-3">
            <MarcaInstituicao codigo={detalhe.instituicao_codigo} nome={detalhe.instituicao} />
            <div>
              <p className="font-semibold">{detalhe.cartao} · {detalhe.final}</p>
              <p className="text-sm text-slate-500">{detalhe.instituicao} · {detalhe.bandeira_rotulo || detalhe.bandeira} · {detalhe.titular}{detalhe.tipo_rotulo ? ` · ${detalhe.tipo_rotulo}` : ""}{detalhe.obrigacao_rotulo ? ` · ${detalhe.obrigacao_rotulo}` : ""}</p>
            </div>
            <span className={`ml-auto rounded-full px-2.5 py-1 text-xs font-semibold ${CORES[detalhe.situacao] || ""}`}>{detalhe.situacao_rotulo}</span>
          </div>
          <dl className="mt-4 grid gap-2 text-sm sm:grid-cols-3">
            <div><dt className="text-xs text-slate-500">Competência</dt><dd>{detalhe.competencia}</dd></div>
            <div><dt className="text-xs text-slate-500">Fechamento</dt><dd>{dataBr(detalhe.fechamento)}</dd></div>
            <div><dt className="text-xs text-slate-500">Vencimento</dt><dd>{dataBr(detalhe.vencimento)}</dd></div>
            <div><dt className="text-xs text-slate-500">Total da fatura</dt><dd className="font-semibold">{dinheiro(detalhe.valor_total)}</dd></div>
            <div><dt className="text-xs text-slate-500">Valor pago</dt><dd>{dinheiro(detalhe.valor_pago)}</dd></div>
            <div><dt className="text-xs text-slate-500">Saldo em aberto</dt><dd>{dinheiro(detalhe.saldo_aberto)}</dd></div>
          </dl>
          <div className="mt-4 space-y-2">
            {(detalhe.compras || []).length === 0 ? (
              <p className="rounded-xl bg-slate-50 px-3 py-4 text-center text-sm text-slate-500">Nenhuma compra nesta fatura.</p>
            ) : (detalhe.compras || []).map((compra) => (
              <article key={compra.parcela_id} className="rounded-xl border border-slate-100 p-3 text-sm">
                <div className="flex justify-between gap-2">
                  <p className="font-semibold">{compra.descricao}</p>
                  <p className="font-semibold">{dinheiro(compra.valor)}</p>
                </div>
                <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-xs text-slate-600">
                  <div><dt className="text-slate-500">Data</dt><dd>{dataBr(compra.data_compra)}</dd></div>
                  <div><dt className="text-slate-500">Parcela</dt><dd>{compra.parcela}</dd></div>
                  <div><dt className="text-slate-500">Categoria</dt><dd>{compra.categoria || "Sem categoria"}{compra.subcategoria ? ` · ${compra.subcategoria}` : ""}</dd></div>
                  <div><dt className="text-slate-500">Cartão utilizado</dt><dd>{compra.cartao} · {compra.cartao_tipo_rotulo || compra.cartao_tipo} · {compra.cartao_final}</dd></div>
                </dl>
              </article>
            ))}
            <dl className="grid gap-2 rounded-xl bg-slate-50 p-3 text-sm sm:grid-cols-3">
              <div><dt className="text-xs text-slate-500">Total</dt><dd className="font-semibold">{dinheiro(detalhe.valor_total)}</dd></div>
              <div><dt className="text-xs text-slate-500">Valor pago</dt><dd>{dinheiro(detalhe.valor_pago)}</dd></div>
              <div><dt className="text-xs text-slate-500">Saldo em aberto</dt><dd className="font-semibold">{dinheiro(detalhe.saldo_aberto)}</dd></div>
            </dl>
          </div>
        </JanelaFinanceira>
      )}
      {fechar && (
        <JanelaFinanceira titulo="Fechar fatura" onFechar={() => setFechar(null)} rodape={(
          <div className="flex justify-end gap-2">
            <button type="button" className="rounded-xl border px-4 py-2 text-sm" onClick={() => setFechar(null)}>Cancelar</button>
            <button type="button" className="rounded-xl bg-violet-700 px-4 py-2 text-sm font-semibold text-white" onClick={() => void confirmarFechamento()}>Confirmar fechamento</button>
          </div>
        )}>
          <p className="text-sm text-slate-600">A fatura {fechar.competencia} de {fechar.cartao} será fechada. Novas compras não entram automaticamente nesta fatura.</p>
          {antecipado && <p className="mt-2 rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-900">O fechamento está sendo feito antes da data prevista ({dataBr(fechar.fechamento)}).</p>}
        </JanelaFinanceira>
      )}
      {importar && (
        <ImportarFatura
          cartoes={resumo.cartoes}
          cartaoInicial={cartao}
          onFechar={() => setImportar(false)}
          onConcluido={() => { void carregar(); }}
        />
      )}
      {historicoImportacao && (
        <HistoricoImportacoes onFechar={() => setHistoricoImportacao(false)} onAtualizado={() => { void carregar(); }} />
      )}
    </section>
  );
}
