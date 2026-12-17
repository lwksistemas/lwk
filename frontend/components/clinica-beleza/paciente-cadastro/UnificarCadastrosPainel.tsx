"use client";

import { useMemo, useRef, useState } from "react";
import { ArrowLeftRight, Loader2, X } from "lucide-react";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api";
import type { UnificacaoPrevia } from "@/lib/clinica-beleza-api/client-entities";
import { formatCodigoCliente } from "@/lib/codigo-cliente";

type Props = {
  origemId: number;
  onFechar: () => void;
  onConcluido: (principalId: number) => void;
};

function moeda(valor: string): string {
  const numero = Number(valor);
  if (!Number.isFinite(numero)) return valor;
  return numero.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

function dataBr(valor: string): string {
  const iso = /^(\d{4})-(\d{2})-(\d{2})/.exec(valor || "");
  if (!iso) return valor || "—";
  return `${iso[3]}/${iso[2]}/${iso[1]}`;
}

function detalhe(erro: unknown): string {
  if (erro && typeof erro === "object" && "detail" in erro) {
    const detail = (erro as { detail?: unknown }).detail;
    if (typeof detail === "string") return detail;
  }
  return "Não foi possível concluir a operação.";
}

export function UnificarCadastrosPainel({ origemId, onFechar, onConcluido }: Props) {
  const [busca, setBusca] = useState("");
  const [buscando, setBuscando] = useState(false);
  const [achados, setAchados] = useState<{ id: number; nome: string; codigo: string }[]>([]);
  const [previa, setPrevia] = useState<UnificacaoPrevia | null>(null);
  const [escolhas, setEscolhas] = useState<Record<string, "origem" | "principal">>({});
  const [motivo, setMotivo] = useState("");
  const [confirmado, setConfirmado] = useState(false);
  const [erro, setErro] = useState("");
  const [enviando, setEnviando] = useState(false);
  const enviandoRef = useRef(false);
  const [origemAtual, setOrigemAtual] = useState(origemId);

  const carregar = async (origem: number, principal: number) => {
    setErro("");
    setEnviando(true);
    try {
      const dados = await ClinicaBelezaAPI.patients.unificacao.prever(origem, principal);
      const iniciais: Record<string, "origem" | "principal"> = {};
      dados.campos.forEach((campo) => {
        iniciais[campo.campo] = campo.sugestao;
      });
      setOrigemAtual(dados.origem.id);
      setPrevia(dados);
      setEscolhas(iniciais);
      setConfirmado(false);
    } catch (exc) {
      setErro(detalhe(exc));
    } finally {
      setEnviando(false);
    }
  };

  const pesquisar = async () => {
    const termo = busca.trim();
    if (termo.length < 2) {
      setErro("Informe o código, o nome, o CPF ou o telefone.");
      return;
    }
    setBuscando(true);
    setErro("");
    try {
      const lista = await ClinicaBelezaAPI.patients.list({ search: termo, situacao: "todos", page_size: 8 });
      setAchados(
        lista
          .filter((item) => item.id !== origemAtual)
          .map((item) => ({
            id: item.id,
            nome: item.nome || item.name || "Cliente",
            codigo: formatCodigoCliente(item.id),
          })),
      );
    } catch (exc) {
      setErro(detalhe(exc));
    } finally {
      setBuscando(false);
    }
  };

  const podeConfirmar = Boolean(
    previa &&
      previa.execucao_habilitada &&
      !previa.bloqueio_cpf &&
      motivo.trim().length >= 5 &&
      confirmado &&
      !enviando,
  );

  const quantidades = useMemo(() => {
    if (!previa) return [];
    const chaves = new Map<string, { rotulo: string; origem: number; principal: number }>();
    previa.quantidades_origem.itens.forEach((item) => {
      chaves.set(item.chave, { rotulo: item.rotulo, origem: item.quantidade, principal: 0 });
    });
    previa.quantidades_principal.itens.forEach((item) => {
      const atual = chaves.get(item.chave) || { rotulo: item.rotulo, origem: 0, principal: 0 };
      atual.principal = item.quantidade;
      chaves.set(item.chave, atual);
    });
    return Array.from(chaves.values());
  }, [previa]);

  const confirmar = async () => {
    if (!previa || !podeConfirmar || enviandoRef.current) return;
    enviandoRef.current = true;
    setEnviando(true);
    setErro("");
    try {
      const resultado = await ClinicaBelezaAPI.patients.unificacao.confirmar({
        origem_id: previa.origem.id,
        principal_id: previa.principal.id,
        motivo: motivo.trim(),
        confirmado: true,
        escolhas,
        revisao: previa.revisao,
      });
      onConcluido(resultado.principal_id);
    } catch (exc) {
      enviandoRef.current = false;
      setEnviando(false);
      setErro(detalhe(exc));
    }
  };

  const comparando = Boolean(previa);

  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex items-end sm:items-center justify-center p-0 sm:p-3">
      <div
        className={
          comparando
            ? "flex flex-col w-full sm:w-[calc(100vw-1.5rem)] lg:max-w-[90rem] h-[100dvh] sm:h-[calc(100dvh-1.5rem)] bg-white dark:bg-neutral-900 sm:rounded-2xl shadow-xl"
            : "flex flex-col w-full sm:max-w-xl max-h-[100dvh] sm:max-h-[calc(100dvh-1.5rem)] bg-white dark:bg-neutral-900 sm:rounded-2xl shadow-xl"
        }
      >
        <div className="shrink-0 flex items-center justify-between gap-3 px-4 py-3 border-b border-gray-200 dark:border-neutral-700">
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100">Unificar cadastros</h2>
            <p className="text-xs text-gray-500">O cadastro aberto é a origem. Informe quem permanece.</p>
            {previa ? (
              <p className="text-xs font-medium text-gray-800 dark:text-gray-100 mt-1">
                Origem {previa.origem.codigo}
                {previa.origem.nome ? ` · ${previa.origem.nome}` : ""}
                {" · "}
                Principal {previa.principal.codigo}
                {previa.principal.nome ? ` · ${previa.principal.nome}` : ""}
              </p>
            ) : null}
          </div>
          <button type="button" onClick={onFechar} className="p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-neutral-800" aria-label="Fechar">
            <X size={18} />
          </button>
        </div>

        <div className={comparando ? "flex-1 min-h-0 overflow-y-auto px-4 py-4 space-y-4" : "min-h-0 overflow-y-auto px-4 py-4 space-y-4"}>
          <div className="flex flex-col sm:flex-row gap-2">
            <input
              value={busca}
              onChange={(e) => setBusca(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") void pesquisar();
              }}
              placeholder="Código, nome, CPF ou telefone do cadastro principal"
              className="flex-1 rounded-lg border border-gray-300 dark:border-neutral-600 bg-white dark:bg-neutral-950 px-3 py-2.5 text-sm"
            />
            <button
              type="button"
              onClick={() => void pesquisar()}
              disabled={buscando}
              className="rounded-lg bg-gray-900 text-white text-sm font-medium px-4 py-2.5 disabled:opacity-60"
            >
              {buscando ? "Buscando..." : "Localizar"}
            </button>
          </div>

          {achados.length > 0 ? (
            <ul className="divide-y divide-gray-100 dark:divide-neutral-800 rounded-lg border border-gray-200 dark:border-neutral-700">
              {achados.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => void carregar(origemAtual, item.id)}
                    className="w-full text-left px-3 py-2.5 hover:bg-gray-50 dark:hover:bg-neutral-800 text-sm"
                  >
                    <span className="font-medium">{item.codigo}</span>
                    <span className="text-gray-600 dark:text-gray-300"> · {item.nome}</span>
                  </button>
                </li>
              ))}
            </ul>
          ) : null}

          {erro ? <p className="text-sm text-red-600">{erro}</p> : null}

          {previa ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm text-gray-800 dark:text-gray-100">{previa.mensagem}</p>
                <button
                  type="button"
                  onClick={() => void carregar(previa.principal.id, previa.origem.id)}
                  className="inline-flex items-center gap-1.5 text-sm font-medium text-orange-700"
                >
                  <ArrowLeftRight size={15} />
                  Inverter origem e destino
                </button>
              </div>

              {(previa.avisos || []).map((aviso) => (
                <p key={aviso} className="text-sm rounded-lg bg-amber-50 text-amber-900 px-3 py-2">{aviso}</p>
              ))}

              {previa.execucao_habilitada ? null : (
                <p className="text-sm rounded-lg bg-orange-50 text-orange-900 px-3 py-2">
                  {previa.mensagem_execucao ||
                    "A comparação está disponível. A execução permanece pausada até a aprovação da primeira unificação controlada."}
                </p>
              )}

              {previa.bloqueio_cpf ? (
                <p className="text-sm rounded-lg bg-red-50 text-red-700 px-3 py-2">
                  Os dois cadastros têm CPFs válidos diferentes. A unificação fica bloqueada até a divergência ser esclarecida.
                </p>
              ) : null}

              <div className="overflow-x-auto">
                <table className="w-full text-sm table-auto">
                  <thead>
                    <tr className="text-left text-gray-500">
                      <th className="py-2 pr-3 font-medium align-bottom min-w-[9rem]">Campo</th>
                      <th className="py-2 pr-3 font-medium align-bottom min-w-[16rem]">Origem {previa.origem.codigo}</th>
                      <th className="py-2 font-medium align-bottom min-w-[16rem]">Principal {previa.principal.codigo}</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td className="py-1.5 pr-3 text-gray-500 align-top">Cadastro</td>
                      <td className="py-1.5 pr-3 align-top">{dataBr(previa.origem.criado_em)}</td>
                      <td className="py-1.5 align-top">{dataBr(previa.principal.criado_em)}</td>
                    </tr>
                    {previa.campos.map((campo) => (
                      <tr key={campo.campo} className={campo.diferente ? "bg-amber-50 dark:bg-amber-950/30" : ""}>
                        <td className="py-1.5 pr-3 text-gray-600 dark:text-gray-300 align-top whitespace-normal">{campo.rotulo}</td>
                        <td className="py-1.5 pr-3 align-top">
                          {campo.preserva_ambos ? (
                            <span className="block whitespace-pre-wrap break-words">{campo.origem || "—"}</span>
                          ) : (
                            <label className="inline-flex items-start gap-2 max-w-full">
                              <input
                                type="radio"
                                name={campo.campo}
                                checked={escolhas[campo.campo] === "origem"}
                                onChange={() => setEscolhas((atual) => ({ ...atual, [campo.campo]: "origem" }))}
                                className="mt-1"
                              />
                              <span className="whitespace-pre-wrap break-words">{campo.origem || "—"}</span>
                            </label>
                          )}
                        </td>
                        <td className="py-1.5 align-top">
                          {campo.preserva_ambos ? (
                            <span className="block whitespace-pre-wrap break-words">{campo.principal || "—"}</span>
                          ) : (
                            <label className="inline-flex items-start gap-2 max-w-full">
                              <input
                                type="radio"
                                name={campo.campo}
                                checked={escolhas[campo.campo] !== "origem"}
                                onChange={() => setEscolhas((atual) => ({ ...atual, [campo.campo]: "principal" }))}
                                className="mt-1"
                              />
                              <span className="whitespace-pre-wrap break-words">{campo.principal || "—"}</span>
                            </label>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="mt-2 text-xs text-gray-500">
                  Observações e identificadores do sistema anterior permanecem dos dois cadastros. A cópia anterior fica no histórico da unificação.
                </p>
              </div>

              {(previa.registros && previa.registros.length > 0) || quantidades.length > 0 ? (
                <div>
                  <h3 className="text-sm font-semibold mb-2">Registros vinculados</h3>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="text-left text-gray-500 border-b border-gray-200 dark:border-neutral-700">
                          <th className="py-2 pr-3 font-medium">Registro</th>
                          <th className="py-2 pr-3 font-medium text-right">Origem {previa.origem.codigo}</th>
                          <th className="py-2 pr-3 font-medium text-right">Principal {previa.principal.codigo}</th>
                          <th className="py-2 font-medium text-right">Após unificação</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(previa.registros && previa.registros.length > 0
                          ? previa.registros
                          : quantidades.map((item) => ({
                              chave: item.rotulo,
                              rotulo: item.rotulo,
                              origem: item.origem,
                              principal: item.principal,
                              apos: item.origem + item.principal,
                            }))
                        ).map((item) => (
                          <tr key={item.chave} className="border-b border-gray-100 dark:border-neutral-800">
                            <td className="py-1.5 pr-3">{item.rotulo}</td>
                            <td className="py-1.5 pr-3 text-right tabular-nums">{item.origem}</td>
                            <td className="py-1.5 pr-3 text-right tabular-nums">{item.principal}</td>
                            <td className="py-1.5 text-right tabular-nums font-medium">{item.apos}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {(previa.registros || []).some(
                    (item) => item.chave === "retornos_isentos" || item.chave === "retornos_com_valor",
                  ) ? (
                    <p className="mt-2 text-xs text-gray-500">
                      Retorno isento é o atendimento marcado como retorno, sem taxa e sem procedimento.
                      Retorno com valor mantém essa marcação e tem taxa ou procedimento.
                      Os marcadores, valores e situações dos atendimentos não são alterados.
                    </p>
                  ) : null}
                </div>
              ) : (
                <p className="text-sm text-gray-500">Nenhum vínculo clínico ou financeiro nos dois cadastros.</p>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-sm">
                <div className="rounded-lg border border-gray-200 dark:border-neutral-700 p-3">
                  <p className="text-gray-500">Pagamentos da origem</p>
                  <p className="font-medium">{moeda(previa.financeiro_origem.valor_pagamentos)}</p>
                </div>
                <div className="rounded-lg border border-gray-200 dark:border-neutral-700 p-3">
                  <p className="text-gray-500">Pagamentos do principal</p>
                  <p className="font-medium">{moeda(previa.financeiro_principal.valor_pagamentos)}</p>
                </div>
                <div className="rounded-lg border border-orange-200 bg-orange-50 dark:bg-orange-950/20 p-3">
                  <p className="text-gray-600">Resultado previsto</p>
                  <p className="font-medium">{moeda(previa.financeiro_resultado.valor_pagamentos)}</p>
                  <p className="text-xs text-gray-500 mt-1">
                    Saldo de procedimentos anteriores: {moeda(previa.financeiro_resultado.saldo_procedimentos_anteriores)}
                  </p>
                </div>
              </div>

              <label className="block text-sm">
                Motivo da unificação
                <textarea
                  value={motivo}
                  onChange={(e) => setMotivo(e.target.value)}
                  rows={3}
                  className="mt-1 w-full rounded-lg border border-gray-300 dark:border-neutral-600 bg-white dark:bg-neutral-950 px-3 py-2"
                />
              </label>
              <label className="flex items-start gap-2 text-sm">
                <input type="checkbox" checked={confirmado} onChange={(e) => setConfirmado(e.target.checked)} className="mt-1" />
                <span>Confirmo que os dois cadastros pertencem à mesma pessoa e que conferi as informações apresentadas.</span>
              </label>
            </>
          ) : null}
        </div>

        <div className="shrink-0 border-t border-gray-200 dark:border-neutral-700 px-4 py-3 flex flex-col-reverse sm:flex-row sm:justify-end gap-2">
          <button type="button" onClick={onFechar} className="rounded-lg border border-gray-300 px-4 py-2.5 text-sm">
            Cancelar
          </button>
          <button
            type="button"
            disabled={!podeConfirmar}
            onClick={() => void confirmar()}
            className="rounded-lg bg-orange-600 text-white text-sm font-medium px-4 py-2.5 disabled:opacity-50 inline-flex items-center justify-center gap-2"
          >
            {enviando ? <Loader2 size={16} className="animate-spin" /> : null}
            Confirmar unificação
          </button>
        </div>
      </div>
    </div>
  );
}
