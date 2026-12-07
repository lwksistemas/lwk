"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { ConsultaProfessionalSelectModal } from "@/components/clinica-beleza/consultas/ConsultaProfessionalSelectModal";
import { textoModalProfissional } from "@/components/clinica-beleza/consultas/consulta-acesso";
import { ModalReceberConsulta } from "@/components/clinica-beleza/consultas/ModalReceberConsulta";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api";
import { isProntuarioLocalTab } from "./prontuario-utils";
import { ProntuarioPacienteHeader } from "./ProntuarioPacienteHeader";
import { ProntuarioFiltrosAncora, ProntuarioFiltrosSlotProvider } from "./prontuario-filtros-slot";
import { ProntuarioCabecalhoAcoes, ProntuarioTabBar } from "./ProntuarioTabBar";
import { ProntuarioTabContent } from "./ProntuarioTabContent";
import { useProntuarioPage } from "./useProntuarioPage";
import { ProtocoloPersonalizadoModal } from "./ProtocoloPersonalizadoModal";

export function ProntuarioPageContent() {
  const {
    slug,
    patientId,
    activeTab,
    data,
    loading,
    patientName,
    paciente,
    pacienteLoading,
    alergiasTexto,
    consultas,
    consultasLoading,
    consultaParaFotosId,
    printando,
    iniciandoId,
    excluindoId,
    receberConsulta,
    abrindoReceberId,
    showProfessionalModal,
    profissionaisDisponiveis,
    consultaParaIniciar,
    handleTabChange,
    recarregarProntuario,
    abrirConsulta,
    handleBaixarPdf,
    iniciarConsulta,
    confirmarProfissional,
    fecharProfessionalModal,
    abrirReceber,
    fecharReceber,
    aposRecebimento,
    excluirConsulta,
  } = useProntuarioPage();

  const [isAdmin, setIsAdmin] = useState(false);
  const [podeVerFinanceiro, setPodeVerFinanceiro] = useState(false);
  const [financeiroPermLoaded, setFinanceiroPermLoaded] = useState(false);
  const [protocoloAberto, setProtocoloAberto] = useState(false);
  const stickyHeaderRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let ativo = true;
    ClinicaBelezaAPI.me
      .get()
      .then((me) => {
        if (!ativo) return;
        setIsAdmin(Boolean(me.is_administrador));
        setPodeVerFinanceiro(
          Boolean(me.pode_ver_financeiro ?? me.is_administrador),
        );
        setFinanceiroPermLoaded(true);
      })
      .catch(() => {
        if (!ativo) return;
        setIsAdmin(false);
        setPodeVerFinanceiro(false);
        setFinanceiroPermLoaded(true);
      });
    return () => {
      ativo = false;
    };
  }, []);

  useEffect(() => {
    // Só redireciona depois do /me: senão ?tab=financeiro cai em Resumo no carregamento.
    if (!financeiroPermLoaded) return;
    if (!podeVerFinanceiro && activeTab === "financeiro") {
      handleTabChange("resumo");
    }
    // handleTabChange muda a cada render; só reage a permissão/aba.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [financeiroPermLoaded, podeVerFinanceiro, activeTab]);

  useEffect(() => {
    const el = stickyHeaderRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const apply = () => {
      const h = Math.ceil(el.getBoundingClientRect().height);
      document.documentElement.style.setProperty("--prontuario-sticky-h", `${h}px`);
    };
    apply();
    const ro = new ResizeObserver(apply);
    ro.observe(el);
    return () => {
      ro.disconnect();
      document.documentElement.style.removeProperty("--prontuario-sticky-h");
    };
  }, [activeTab, alergiasTexto]);

  const [emissao, setEmissao] = useState<null | { tipo: "receituario" | "pedido_exame"; acao: "manual" | "template" }>(null);
  const [novoOrcamento, setNovoOrcamento] = useState(0);

  useEffect(() => {
    setEmissao(null);
  }, [activeTab]);

  const acaoCabecalho = useMemo(() => {
    if (activeTab === "receituario") {
      return {
        tipo: "documento" as const,
        label: "Nova receita",
        onManual: () => setEmissao({ tipo: "receituario", acao: "manual" }),
        onModelo: () => setEmissao({ tipo: "receituario", acao: "template" }),
      };
    }
    if (activeTab === "pedido_exame") {
      return {
        tipo: "documento" as const,
        label: "Novo exame",
        onManual: () => setEmissao({ tipo: "pedido_exame", acao: "manual" }),
        onModelo: () => setEmissao({ tipo: "pedido_exame", acao: "template" }),
      };
    }
    if (activeTab === "orcamentos") {
      return {
        tipo: "direto" as const,
        label: "Novo orçamento",
        onClick: () => setNovoOrcamento((n) => n + 1),
      };
    }
    return undefined;
  }, [activeTab]);

  const showDocsLoading = loading && !isProntuarioLocalTab(activeTab);

  return (
    <>
      <ClinicaBelezaStandardPageHeader actionsOnly title="" />

      <ProntuarioFiltrosSlotProvider>
      <div className="flex min-h-full flex-col bg-[var(--cb-page-bg,#f7f2f4)] dark:bg-gray-950">
        <div className="sticky top-0 z-40 px-4 pt-1 md:px-6">
          <div
            ref={stickyHeaderRef}
            className="space-y-2 rounded-xl border border-gray-200/90 bg-white px-3 py-2 shadow-sm dark:border-neutral-800 dark:bg-neutral-900"
          >
          <ProntuarioPacienteHeader
            slug={slug}
            paciente={paciente}
            loading={pacienteLoading}
            alergiasTexto={alergiasTexto}
            acoes={
              <ProntuarioCabecalhoAcoes
                onBaixarPdf={(secao) => void handleBaixarPdf(secao)}
                printando={printando}
                onAbrirProtocolo={() => setProtocoloAberto(true)}
              />
            }
            acaoCabecalho={acaoCabecalho}
          />

          <ProntuarioTabBar
            activeTab={activeTab}
            onTabChange={handleTabChange}
            showFinanceiroTab={podeVerFinanceiro}
            fim={activeTab === "atendimento" ? <ProntuarioFiltrosAncora /> : undefined}
          />
          </div>
        </div>

        <div className="w-full flex-1 space-y-4 px-4 pb-4 pt-3 md:px-6 md:pb-6 lg:px-8">
          {protocoloAberto && (
            <ProtocoloPersonalizadoModal
              patientId={patientId}
              onClose={() => setProtocoloAberto(false)}
            />
          )}
          {showDocsLoading || (activeTab === "financeiro" && !financeiroPermLoaded) ? (
            <div className="py-16 text-center text-sm text-gray-500 dark:text-gray-400">
              Carregando prontuário…
            </div>
          ) : (
            <ProntuarioTabContent
              data={data}
              activeTab={activeTab}
              consultas={consultas}
              consultasLoading={consultasLoading}
              consultaParaFotosId={consultaParaFotosId}
              pacienteNome={patientName}
              patientId={patientId}
              isAdmin={isAdmin}
              iniciandoId={iniciandoId}
              excluindoId={excluindoId}
              recebendoId={abrindoReceberId}
              mostrarFinanceiro={podeVerFinanceiro}
              emissao={emissao}
              onCancelarEmissao={() => setEmissao(null)}
              onDocumentoEmitido={() => {
                setEmissao(null);
                void recarregarProntuario();
              }}
              novoOrcamento={novoOrcamento}
              onAbrirConsulta={abrirConsulta}
              onIniciarConsulta={(c) => void iniciarConsulta(c)}
              onReceberConsulta={(c) => void abrirReceber(c)}
              onExcluirConsulta={(c) => void excluirConsulta(c)}
            />
          )}
        </div>
      </div>
      </ProntuarioFiltrosSlotProvider>

      {receberConsulta && (
        <ModalReceberConsulta
          open
          consulta={receberConsulta}
          origem={activeTab === "financeiro" ? "prontuario" : "consulta"}
          onClose={fecharReceber}
          onSuccess={(c) => void aposRecebimento(c)}
        />
      )}

      <ConsultaProfessionalSelectModal
        open={showProfessionalModal}
        profissionais={profissionaisDisponiveis}
        titulo={consultaParaIniciar ? textoModalProfissional(consultaParaIniciar).titulo : undefined}
        descricao={consultaParaIniciar ? textoModalProfissional(consultaParaIniciar).descricao : undefined}
        onSelect={confirmarProfissional}
        onClose={fecharProfessionalModal}
      />
    </>
  );
}
