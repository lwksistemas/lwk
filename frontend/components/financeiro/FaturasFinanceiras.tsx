"use client";

import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import apiClient from "@/lib/api-client";
import { dinheiro } from "@/lib/financeiro-tipos";
import { dataBr } from "@/lib/cartao-financeiro";
import { JanelaFinanceira } from "./JanelaFinanceira";
import { MarcaInstituicao } from "./ContaFormulario";
import { SeletorLista } from "./SeletorLista";
import { CampoCompetenciaFinanceira } from "./CampoDataFinanceira";

type Fatura = {
  id: number;
  cartao_id: number;
  cartao: string;
  instituicao: string;
  instituicao_codigo: string;
  bandeira: string;
  bandeira_rotulo?: string;
  final: string;
  titular: string;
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

type Resumo = {
  faturas: Fatura[];
  cartoes: { id: number; nome: string; final: string; titular: string; titular_usuario_id: number | null }[];
  titulares: { id: number | string; nome: string }[];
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

export function FaturasFinanceiras({ demonstracao }: { demonstracao: boolean }) {
  const consulta = useSearchParams();
  const [resumo, setResumo] = useState<Resumo>({ faturas: [], cartoes: [], titulares: [] });
  const [cartao, setCartao] = useState(consulta.get("cartao") || "");
  const [titular, setTitular] = useState("");
  const [competencia, setCompetencia] = useState("");
  const [erro, setErro] = useState("");
  const [detalhe, setDetalhe] = useState<Fatura | null>(null);
  const [fechar, setFechar] = useState<Fatura | null>(null);
  const [eu, setEu] = useState<Record<string, boolean>>({});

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

  const grupos = useMemo(() => FAIXAS.map(([id, rotulo]) => ({
    id,
    rotulo,
    itens: resumo.faturas.filter((item) => item.faixa === id),
  })), [resumo.faturas]);

  async function abrir(fatura: Fatura) {
    const resposta = await apiClient.get<Fatura>(`/financeiro/faturas/${fatura.id}/`);
    setDetalhe(resposta.data);
  }

  async function confirmarFechamento() {
    if (!fechar) return;
    try {
      const resposta = await apiClient.post<Fatura>(`/financeiro/faturas/${fechar.id}/fechar/`, { confirmar: true });
      setFechar(null);
      setDetalhe(resposta.data);
      await carregar();
    } catch (falha: unknown) {
      const detalheErro = (falha as { response?: { data?: { detail?: string } } }).response?.data;
      setErro(detalheErro?.detail || "Não foi possível fechar a fatura.");
    }
  }

  return (
    <section className="space-y-4">
      <section className="relative overflow-hidden rounded-3xl bg-[#0B1F3A] px-5 py-5 text-white">
        <h1 className="text-2xl font-bold">Faturas e limites</h1>
        <p className="mt-1 max-w-xl text-sm text-slate-200">Acompanhe faturas, vencimentos e o limite de cada cartão.</p>
        <div className="pointer-events-none absolute -right-4 top-3 hidden h-24 w-40 rotate-12 rounded-2xl bg-gradient-to-br from-sky-400/40 to-indigo-500/20 sm:block" aria-hidden />
      </section>
      {erro && <p className="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-800">{erro}</p>}
      <div className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-3 sm:grid-cols-3">
        <SeletorLista rotulo="Cartão" valor={cartao} opcoes={[{ valor: "", rotulo: "Todos" }, ...resumo.cartoes.map((item) => ({ valor: String(item.id), rotulo: `${item.nome} · ${item.final}` }))]} onChange={setCartao} />
        <SeletorLista rotulo="Titular" valor={titular} opcoes={[{ valor: "", rotulo: "Todos" }, ...resumo.titulares.map((item) => ({ valor: String(item.id), rotulo: item.nome }))]} onChange={setTitular} />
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
                        <p className="text-xs text-slate-500">{fatura.titular} · {fatura.competencia}</p>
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
                    {fatura.limite_total && <div><dt className="text-xs text-slate-500">Limite {fatura.limite_modo_rotulo?.toLowerCase()}</dt><dd>{dinheiro(fatura.limite_total)}</dd></div>}
                    {fatura.limite_utilizado && <div><dt className="text-xs text-slate-500">Limite utilizado</dt><dd>{dinheiro(fatura.limite_utilizado)}</dd></div>}
                    {fatura.limite_disponivel && <div><dt className="text-xs text-slate-500">Limite disponível</dt><dd>{dinheiro(fatura.limite_disponivel)}</dd></div>}
                  </dl>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button type="button" className="rounded-xl border border-slate-200 px-3 py-2 text-sm font-semibold" onClick={() => void abrir(fatura)}>Abrir fatura</button>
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
              <p className="text-sm text-slate-500">{detalhe.bandeira_rotulo || detalhe.bandeira} · {detalhe.titular}</p>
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
            {(detalhe.compras || []).map((compra) => (
              <article key={compra.parcela_id} className="rounded-xl border border-slate-100 p-3 text-sm">
                <div className="flex justify-between gap-2">
                  <p className="font-semibold">{compra.descricao}</p>
                  <p className="font-semibold">{dinheiro(compra.valor)}</p>
                </div>
                <p className="text-xs text-slate-500">{compra.cartao} · {compra.cartao_tipo_rotulo || compra.cartao_tipo} · {compra.cartao_final} · {compra.titular}</p>
                <p className="text-xs text-slate-500">{dataBr(compra.data_compra)} · {compra.categoria || "Sem categoria"}{compra.subcategoria ? ` · ${compra.subcategoria}` : ""} · Parcela {compra.parcela}</p>
              </article>
            ))}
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
        </JanelaFinanceira>
      )}
    </section>
  );
}
