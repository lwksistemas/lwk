"use client";

import { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Check, Landmark, PiggyBank, TrendingUp, Wallet, X } from "lucide-react";
import {
  CORES_CONTA,
  ICONES_CONTA,
  TIPOS_CONTA,
  type FormularioConta,
  type IconeConta,
  type TipoConta,
  aoMudarTipo,
  hojeLocal,
} from "@/lib/conta-financeira";
import { CampoDataFinanceira } from "./CampoDataFinanceira";
import { CampoResponsavel } from "./CampoResponsavel";
import { CODIGOS_COM_LOGO, buscarInstituicao, filtrarInstituicoes } from "@/lib/instituicoes-financeiras";
import { sugerirTitular } from "@/lib/financeiro-visao";
import { useTravarFundo } from "./JanelaFinanceira";
import apiClient from "@/lib/api-client";

const NOMES_COR: Record<string, string> = {
  "#0B1F3A": "Marinho",
  "#16A34A": "Verde",
  "#0E7490": "Azul",
  "#7C3AED": "Roxo",
};

function Marca({ codigo, nome }: { codigo: string; nome?: string }) {
  const marca = buscarInstituicao(codigo);
  const [falhou, setFalhou] = useState(false);
  useEffect(() => {
    setFalhou(false);
  }, [codigo]);
  if (codigo && CODIGOS_COM_LOGO.has(codigo) && !falhou) {
    return (
      <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-white ring-1 ring-slate-200" aria-hidden>
        <img
          src={`/fe-financeiro/instituicoes/${codigo}.png`}
          alt=""
          className="h-8 w-8 object-contain"
          onError={() => setFalhou(true)}
        />
      </span>
    );
  }
  return (
    <span
      className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-[10px] font-bold"
      style={{ background: marca?.cor || "#E2E8F0", color: marca?.texto || "#0F172A" }}
      aria-hidden
    >
      {marca?.sigla || (nome || "?").slice(0, 2).toUpperCase()}
    </span>
  );
}

function Icone({ id, className = "h-4 w-4" }: { id: string; className?: string }) {
  if (id === "carteira") return <Wallet className={className} />;
  if (id === "poupanca") return <PiggyBank className={className} />;
  if (id === "investimento") return <TrendingUp className={className} />;
  return <Landmark className={className} />;
}

export function ContaFormulario({
  titulo,
  formulario,
  erros,
  perfil,
  salvando,
  confirmarAjuste,
  onChange,
  onFechar,
  onSalvar,
}: {
  titulo: string;
  formulario: FormularioConta;
  erros: Record<string, string>;
  perfil: string;
  salvando: boolean;
  confirmarAjuste: boolean;
  onChange: (formulario: FormularioConta) => void;
  onFechar: () => void;
  onSalvar: (confirmar: boolean) => void;
}) {
  useTravarFundo();
  const tituloId = useId();
  const buscaId = useId();
  const [aberto, setAberto] = useState(false);
  const [busca, setBusca] = useState("");
  const [painel, setPainel] = useState<{ top: number; left: number; width: number; maxHeight: number } | null>(null);
  const caixa = useRef<HTMLDivElement>(null);
  const lista = useRef<HTMLDivElement>(null);
  const carteira = formulario.tipo === "carteira";
  const investimento = formulario.tipo === "investimento";
  const marca = buscarInstituicao(formulario.instituicao_codigo);
  const [titularManual, setTitularManual] = useState(Boolean(formulario.titular.trim()) || titulo.startsWith("Editar"));
  const edicao = titulo.startsWith("Editar");

  useEffect(() => {
    if (edicao || titularManual || formulario.titular.trim() || formulario.compartilhada) return;
    let ativo = true;
    apiClient.get<{ id?: number; nome?: string; visao?: { usuario_id?: number; responsaveis?: { id: number; nome: string }[] } }>("/financeiro/eu/")
      .then((resposta) => {
        if (!ativo) return;
        const usuarioId = resposta.data.id || resposta.data.visao?.usuario_id;
        const pessoa = resposta.data.visao?.responsaveis?.find((item) => item.id === usuarioId);
        const nome = pessoa?.nome || resposta.data.nome || "";
        const titular = sugerirTitular("", false, false, nome);
        if (titular) onChange({ ...formulario, titular });
      })
      .catch(() => undefined);
    return () => { ativo = false; };
    // A sugestão inicial vale só na abertura do cadastro novo.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [edicao]);
  const dicaTitular = perfil === "familiar"
    ? "Pessoa da família responsável por esta conta."
    : perfil === "empresarial"
      ? "Pessoa ou empresa responsável por esta conta."
      : "Quem responde por esta conta.";

  useEffect(() => {
    function fechar(evento: MouseEvent) {
      const alvo = evento.target as Node;
      if (caixa.current?.contains(alvo) || lista.current?.contains(alvo)) return;
      setAberto(false);
    }
    document.addEventListener("mousedown", fechar);
    return () => document.removeEventListener("mousedown", fechar);
  }, []);

  useEffect(() => {
    if (!aberto) return;
    function posicionar() {
      const rect = caixa.current?.getBoundingClientRect();
      if (!rect) return;
      const espaco = window.innerHeight - rect.bottom - 16;
      setPainel({
        top: rect.bottom + 4,
        left: rect.left,
        width: rect.width,
        maxHeight: Math.max(220, Math.min(360, espaco)),
      });
    }
    posicionar();
    window.addEventListener("resize", posicionar);
    window.addEventListener("scroll", posicionar, true);
    return () => {
      window.removeEventListener("resize", posicionar);
      window.removeEventListener("scroll", posicionar, true);
    };
  }, [aberto]);

  function campo(nome: keyof FormularioConta, valor: string | boolean) {
    onChange({ ...formulario, [nome]: valor });
  }

  return (
    <div className="fixed inset-0 z-[70] flex items-end justify-center bg-slate-900/50 p-0 sm:items-center sm:p-4" role="presentation">
      <div role="dialog" aria-modal="true" aria-labelledby={tituloId} className="flex max-h-[94vh] w-full flex-col overflow-hidden rounded-t-3xl bg-white shadow-2xl sm:max-w-[640px] sm:rounded-3xl">
        <header className="flex items-center justify-between border-b border-slate-200 px-4 py-3 sm:px-5">
          <h2 id={tituloId} className="text-lg font-bold">{titulo}</h2>
          <button type="button" className="rounded-full p-2 hover:bg-slate-100" aria-label="Fechar" onClick={onFechar}><X className="h-5 w-5" /></button>
        </header>
        <form
          className="flex min-h-0 flex-1 flex-col"
          onSubmit={(evento) => {
            evento.preventDefault();
            onSalvar(confirmarAjuste);
          }}
        >
          <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-4 sm:px-5">
            <section>
              <h3 className="mb-2 text-sm font-semibold text-slate-700">Identificação</h3>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block text-sm sm:col-span-1">
                  Nome da conta
                  <input value={formulario.nome} onChange={(e) => campo("nome", e.target.value)} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" maxLength={120} required />
                  {erros.nome && <span className="text-xs text-rose-600">{erros.nome}</span>}
                </label>
                <label className="block text-sm">
                  Tipo de conta
                  <select
                    value={formulario.tipo}
                    onChange={(e) => onChange(aoMudarTipo(formulario, e.target.value as TipoConta))}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2"
                  >
                    {TIPOS_CONTA.map((tipo) => <option key={tipo.id} value={tipo.id}>{tipo.rotulo}</option>)}
                  </select>
                </label>
              </div>
              {!carteira && <div className="relative mt-3" ref={caixa}>
                <label className="block text-sm" htmlFor={buscaId}>Instituição financeira</label>
                <button
                  type="button"
                  className="mt-1 flex w-full items-center gap-2 rounded-xl border border-slate-300 px-3 py-2 text-left"
                  aria-expanded={aberto}
                  onClick={() => setAberto((v) => !v)}
                >
                  <Marca codigo={formulario.instituicao_codigo} nome={formulario.instituicao} />
                  <span className="min-w-0 flex-1 truncate">{marca && marca.codigo !== "outros" ? marca.nome : formulario.instituicao || "Selecione ou informe a instituição"}</span>
                </button>
                {aberto && painel && createPortal(
                  <div
                    ref={lista}
                    className="fixed z-[80] flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white p-2 shadow-xl"
                    style={{ top: painel.top, left: painel.left, width: painel.width, maxHeight: painel.maxHeight }}
                  >
                    <input
                      id={buscaId}
                      value={busca}
                      onChange={(e) => setBusca(e.target.value)}
                      placeholder="Buscar instituição..."
                      className="mb-2 w-full shrink-0 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
                      autoFocus
                    />
                    <ul className="min-h-0 flex-1 overflow-y-auto" role="listbox">
                      {filtrarInstituicoes(busca).map((item) => (
                        <li key={item.codigo}>
                          <button
                            type="button"
                            className="flex w-full items-center gap-2 rounded-xl px-2 py-1.5 text-left text-sm hover:bg-slate-50"
                            onClick={() => {
                              onChange({
                                ...formulario,
                                instituicao_codigo: item.codigo,
                                instituicao: item.codigo === "outros" ? "" : item.nome,
                              });
                              setAberto(false);
                              setBusca("");
                            }}
                          >
                            <Marca codigo={item.codigo} />
                            {item.nome}
                          </button>
                        </li>
                      ))}
                      {filtrarInstituicoes(busca).length === 0 && <li className="px-2 py-2 text-sm text-slate-500">Nenhuma instituição encontrada. Use Outros.</li>}
                    </ul>
                  </div>,
                  document.body,
                )}
                {formulario.instituicao_codigo === "outros" && (
                  <input
                    value={formulario.instituicao}
                    onChange={(e) => campo("instituicao", e.target.value)}
                    placeholder="Nome da instituição"
                    className="mt-2 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    maxLength={120}
                  />
                )}
                {erros.instituicao && <p className="text-xs text-rose-600">{erros.instituicao}</p>}
              </div>}
              <label className="mt-3 block text-sm">
                Titular da conta <span className="text-slate-400">(opcional)</span>
                <input value={formulario.titular} onChange={(e) => { setTitularManual(true); campo("titular", e.target.value); }} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" maxLength={120} />
                <span className="text-xs text-slate-500">{dicaTitular}</span>
              </label>
              <div className="mt-3">
                <CampoResponsavel
                  valor={formulario.responsavel_usuario_id}
                  compartilhado={formulario.compartilhada}
                  preservarVazio={edicao && !formulario.responsavel_usuario_id && !formulario.compartilhada}
                  onChange={(proximo) => onChange({
                    ...formulario,
                    responsavel_usuario_id: proximo.responsavel_usuario_id,
                    compartilhada: proximo.compartilhado,
                    titular: sugerirTitular(formulario.titular, titularManual, proximo.compartilhado, proximo.nome || ""),
                  })}
                />
              </div>
            </section>

            {!carteira && (
              <section>
                <h3 className="mb-2 text-sm font-semibold text-slate-700">Dados da conta</h3>
                <div className="grid gap-3 sm:grid-cols-2">
                  <label className="block text-sm">
                    Agência <span className="text-slate-400">(opcional)</span>
                    <input value={formulario.agencia} onChange={(e) => campo("agencia", e.target.value)} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" maxLength={15} />
                  </label>
                  <label className="block text-sm">
                    Número da conta <span className="text-slate-400">(opcional)</span>
                    <input value={formulario.numero} onChange={(e) => campo("numero", e.target.value)} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" maxLength={20} />
                  </label>
                </div>
              </section>
            )}

            <section>
              <h3 className="mb-2 text-sm font-semibold text-slate-700">Saldo inicial</h3>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block text-sm">
                  Valor
                  <input value={formulario.saldo_inicial} onChange={(e) => campo("saldo_inicial", e.target.value)} inputMode="decimal" className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" aria-describedby="dica-saldo" />
                  {erros.saldo_inicial && <span className="text-xs text-rose-600">{erros.saldo_inicial}</span>}
                </label>
                <label className="block text-sm">
                  Data de referência
                  <CampoDataFinanceira rotulo="Data de referência" valor={formulario.data_saldo} onChange={(valor) => campo("data_saldo", valor)} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" />
                  {erros.data_saldo && <span className="text-xs text-rose-600">{erros.data_saldo}</span>}
                </label>
              </div>
              <p id="dica-saldo" className="mt-2 text-xs text-slate-500">O saldo inicial compõe o saldo da conta. Ele não é contabilizado como receita. Valores positivos, negativos e zerados são aceitos.</p>
            </section>

            <section>
              <h3 className="mb-2 text-sm font-semibold text-slate-700">Aparência</h3>
              <div className="flex flex-wrap gap-3" role="radiogroup" aria-label="Cor de identificação">
                {CORES_CONTA.map((cor) => {
                  const selecionada = formulario.cor === cor;
                  const nome = NOMES_COR[cor] || cor;
                  return (
                    <button
                      key={cor}
                      type="button"
                      role="radio"
                      aria-checked={selecionada}
                      aria-label={nome}
                      onClick={() => campo("cor", cor)}
                      className={`flex items-center gap-2 rounded-full border px-1 py-1 pr-3 text-xs font-semibold ${selecionada ? "border-slate-900 bg-slate-900 text-white" : "border-slate-200 text-slate-600"}`}
                    >
                      <span className="relative inline-flex h-7 w-7 items-center justify-center rounded-full ring-2 ring-white" style={{ background: cor }}>
                        {selecionada && <Check className="h-4 w-4 text-white drop-shadow" />}
                      </span>
                      {nome}
                    </button>
                  );
                })}
              </div>
              <p className="mt-2 text-xs text-slate-500">Cor selecionada: {NOMES_COR[formulario.cor] || formulario.cor}</p>
              <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                {ICONES_CONTA.map((icone) => (
                  <button key={icone.id} type="button" aria-pressed={formulario.icone === icone.id} onClick={() => campo("icone", icone.id as IconeConta)} className={`flex items-center justify-center gap-1 rounded-xl border px-2 py-2 text-xs ${formulario.icone === icone.id ? "border-emerald-600 bg-emerald-50 font-semibold" : "border-slate-200"}`}>
                    <Icone id={icone.id} /> {icone.rotulo}
                  </button>
                ))}
              </div>
            </section>

            <section className="space-y-2">
              <h3 className="text-sm font-semibold text-slate-700">Uso no painel</h3>
              <label className="flex items-start gap-2 text-sm">
                <input
                  type="checkbox"
                  className="mt-1"
                  checked={formulario.considerar_disponivel}
                  disabled={investimento}
                  onChange={(e) => campo("considerar_disponivel", e.target.checked)}
                />
                <span>Considerar no saldo disponível do dashboard. {investimento && "Conta de investimentos fica no indicador próprio e no patrimônio, sem repetir o valor no saldo disponível."}</span>
              </label>
              <fieldset className="flex gap-4 text-sm">
                <legend className="mb-1 text-sm font-medium">Situação</legend>
                <label className="inline-flex items-center gap-2"><input type="radio" name="situacao" checked={formulario.ativa} onChange={() => campo("ativa", true)} /> Ativa</label>
                <label className="inline-flex items-center gap-2"><input type="radio" name="situacao" checked={!formulario.ativa} onChange={() => campo("ativa", false)} /> Inativa</label>
              </fieldset>
              <label className="block text-sm">
                Observações
                <textarea value={formulario.observacoes} onChange={(e) => campo("observacoes", e.target.value)} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2" rows={3} maxLength={500} />
              </label>
            </section>
            {confirmarAjuste && (
              <p className="rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-950">
                Esta conta já tem movimentações. O ajuste do saldo inicial, da data, do tipo ou da participação no saldo disponível será registrado na auditoria. Salve novamente para confirmar.
              </p>
            )}
            {erros.detail && <p className="text-sm text-rose-600">{erros.detail}</p>}
          </div>
          <footer className="flex flex-col-reverse gap-2 border-t border-slate-200 bg-white px-4 py-3 sm:flex-row sm:justify-end sm:px-5">
            <button type="button" className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold" onClick={onFechar}>Cancelar</button>
            <button type="submit" disabled={salvando} className="rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60">
              {salvando ? "Salvando..." : confirmarAjuste ? "Confirmar ajuste" : "Salvar conta"}
            </button>
          </footer>
        </form>
      </div>
    </div>
  );
}

export function IconeContaVisual({ id, className }: { id: string; className?: string }) {
  return <Icone id={id} className={className} />;
}

export function MarcaInstituicao({ codigo, nome }: { codigo: string; nome?: string }) {
  return <Marca codigo={codigo} nome={nome} />;
}
