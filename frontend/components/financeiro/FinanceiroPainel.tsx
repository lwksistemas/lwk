"use client";

import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import apiClient from "@/lib/api-client";
import { painelDemonstracao } from "@/lib/financeiro-demo";
import { painelVazio, type PainelFinanceiro, type PeriodoFinanceiro, type PeriodoFluxo } from "@/lib/financeiro-tipos";
import { tituloSecao } from "@/lib/financeiro-menu";
import { CategoriasFinanceiras } from "./CategoriasFinanceiras";
import { LancamentosFinanceiros } from "./LancamentosFinanceiros";
import { RecorrenciasFinanceiras } from "./RecorrenciasFinanceiras";
import { ContasFinanceiras } from "./ContasFinanceiras";
import { CartoesFinanceiros } from "./CartoesFinanceiros";
import { FaturasFinanceiras } from "./FaturasFinanceiras";
import { UsuariosFinanceiros } from "./UsuariosFinanceiros";
import { AdequacaoFinanceira } from "./AdequacaoFinanceira";
import { DashboardFinanceiro } from "./DashboardFinanceiro";
import { RelatoriosFinanceiros } from "./RelatoriosFinanceiros";
import { FinanceiroShell } from "./FinanceiroShell";

function hojeIso(): string {
  const agora = new Date();
  const mes = String(agora.getMonth() + 1).padStart(2, "0");
  const dia = String(agora.getDate()).padStart(2, "0");
  return `${agora.getFullYear()}-${mes}-${dia}`;
}

export default function FinanceiroPainel({
  slug,
  secao,
  ambiente,
  demonstracao,
  perfil = "",
}: {
  slug: string;
  secao: string;
  ambiente: string;
  demonstracao: boolean;
  perfil?: string;
}) {
  const router = useRouter();
  const params = useSearchParams();
  const categoria = params.get("categoria") || "";
  const cenario = params.get("cenario") || "";
  const [periodo, setPeriodo] = useState<PeriodoFinanceiro>("mes_atual");
  const [inicioPeriodo, setInicioPeriodo] = useState("");
  const [fimPeriodo, setFimPeriodo] = useState("");
  const [fluxoPeriodo, setFluxoPeriodo] = useState<PeriodoFluxo>("30");
  const [fluxoInicio, setFluxoInicio] = useState("");
  const [fluxoFim, setFluxoFim] = useState("");
  const [painel, setPainel] = useState<PainelFinanceiro>(() =>
    demonstracao ? painelDemonstracao("mes_atual", cenario) : painelVazio(hojeIso()),
  );
  const [aviso, setAviso] = useState("");
  const [revisao, setRevisao] = useState(0);

  useEffect(() => {
    const aoPeriodo = (evento: Event) => {
      const proximo = (evento as CustomEvent<PeriodoFinanceiro>).detail;
      if (proximo) setPeriodo(proximo);
    };
    const aoVisao = () => setRevisao((valor) => valor + 1);
    window.addEventListener("lwk-financeiro-periodo", aoPeriodo);
    window.addEventListener("lwk-financeiro-visao", aoVisao);
    return () => {
      window.removeEventListener("lwk-financeiro-periodo", aoPeriodo);
      window.removeEventListener("lwk-financeiro-visao", aoVisao);
    };
  }, []);

  useEffect(() => {
    if (demonstracao) {
      setPainel(painelDemonstracao(periodo, cenario));
      setAviso("");
      return;
    }
    let ativo = true;
    apiClient
      .get("/financeiro/painel/", {
        params: {
          periodo,
          inicio: periodo === "personalizado" ? inicioPeriodo : undefined,
          fim: periodo === "personalizado" ? fimPeriodo : undefined,
          fluxo_dias: fluxoPeriodo === "personalizado" ? undefined : fluxoPeriodo,
          fluxo_inicio: fluxoPeriodo === "personalizado" ? fluxoInicio : undefined,
          fluxo_fim: fluxoPeriodo === "personalizado" ? fluxoFim : undefined,
        },
      })
      .then((resposta) => {
        if (ativo) setPainel(resposta.data as PainelFinanceiro);
      })
      .catch((erro: { response?: { status?: number; data?: { detail?: string } } }) => {
        if (!ativo) return;
        const status = erro.response?.status;
        if (status === 401) {
          router.replace(`/loja/${slug}/login`);
          return;
        }
        if (status === 403) setAviso("Seu usuário não tem permissão para ver o painel desta loja.");
        else setAviso("Não foi possível carregar o painel. Os valores abaixo estão zerados.");
        setPainel(painelVazio(hojeIso()));
      });
    const aoVoltar = () => {
      if (document.visibilityState === "visible") setRevisao((valor) => valor + 1);
    };
    document.addEventListener("visibilitychange", aoVoltar);
    window.addEventListener("focus", aoVoltar);
    return () => {
      ativo = false;
      document.removeEventListener("visibilitychange", aoVoltar);
      window.removeEventListener("focus", aoVoltar);
    };
  }, [cenario, demonstracao, periodo, inicioPeriodo, fimPeriodo, fluxoPeriodo, fluxoInicio, fluxoFim, revisao, router, secao, slug]);

  const semMovimento = Number(painel.receitas) === 0 && Number(painel.despesas) === 0 && painel.saldos.length === 0;

  return (
    <FinanceiroShell slug={slug} secao={secao} ambiente={ambiente} demonstracao={demonstracao}>
      {aviso && <p className="mb-3 rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-900">{aviso}</p>}
      {secao === "dashboard" ? (
        <DashboardFinanceiro
          slug={slug}
          painel={painel}
          periodo={periodo}
          onPeriodo={(proximo, inicio, fim) => {
            setPeriodo(proximo);
            if (proximo === "personalizado") {
              setInicioPeriodo(inicio || painel.inicio);
              setFimPeriodo(fim || painel.fim);
            }
          }}
          vazio={semMovimento && !demonstracao}
          perfil={perfil}
          fluxoPeriodo={fluxoPeriodo}
          onFluxoPeriodo={(proximo, inicio, fim) => {
            setFluxoPeriodo(proximo);
            if (proximo === "personalizado") {
              setFluxoInicio(inicio || painel.referencia);
              setFluxoFim(fim || painel.referencia);
            }
          }}
        />
      ) : secao === "contas" ? (
        <ContasFinanceiras perfil={perfil} demonstracao={demonstracao} />
      ) : secao === "cartoes" ? (
        <CartoesFinanceiros slug={slug} demonstracao={demonstracao} />
      ) : secao === "faturas" ? (
        <FaturasFinanceiras demonstracao={demonstracao} />
      ) : secao === "categorias" ? (
        <CategoriasFinanceiras perfil={perfil} demonstracao={demonstracao} />
      ) : secao === "lancamentos" ? (
        <LancamentosFinanceiros perfil={perfil} demonstracao={demonstracao} onAtualizado={() => setRevisao((valor) => valor + 1)} />
      ) : secao === "relatorios" ? (
        <RelatoriosFinanceiros />
      ) : secao === "pagar" ? (
        <LancamentosFinanceiros perfil={perfil} demonstracao={demonstracao} recorte="pagar" onAtualizado={() => setRevisao((valor) => valor + 1)} />
      ) : secao === "receber" ? (
        <LancamentosFinanceiros perfil={perfil} demonstracao={demonstracao} recorte="receber" onAtualizado={() => setRevisao((valor) => valor + 1)} />
      ) : secao === "transferencias" ? (
        <LancamentosFinanceiros perfil={perfil} demonstracao={demonstracao} recorte="transferencias" onAtualizado={() => setRevisao((valor) => valor + 1)} />
      ) : secao === "recorrencias" ? (
        <RecorrenciasFinanceiras onAtualizado={() => setRevisao((valor) => valor + 1)} />
      ) : secao === "configuracoes" ? (
        <UsuariosFinanceiros />
      ) : secao === "adequacao" ? (
        <AdequacaoFinanceira />
      ) : (
        <section className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm">
          <h1 className="text-xl font-bold">{tituloSecao(secao)}</h1>
          {categoria && <p className="mt-2 text-sm text-slate-600">Categoria selecionada: {categoria}</p>}
          <p className="mt-3 max-w-2xl text-sm text-slate-600">
            Esta área entra na próxima etapa. A loja, as permissões e as tabelas financeiras já ficam separadas dos outros aplicativos.
          </p>
        </section>
      )}
    </FinanceiroShell>
  );
}
