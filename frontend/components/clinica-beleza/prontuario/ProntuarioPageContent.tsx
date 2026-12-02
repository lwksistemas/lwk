"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowLeft, BookOpen } from "lucide-react";
import { ConsultaProfessionalSelectModal } from "@/components/clinica-beleza/consultas/ConsultaProfessionalSelectModal";
import { textoModalProfissional } from "@/components/clinica-beleza/consultas/consulta-acesso";
import { ModalReceberConsulta } from "@/components/clinica-beleza/consultas/ModalReceberConsulta";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api";
import { isProntuarioLocalTab } from "./prontuario-utils";
import { ProntuarioPacienteHeader } from "./ProntuarioPacienteHeader";
import { ProntuarioTabBar } from "./ProntuarioTabBar";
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
    totalAtendimentos,
    ultimoAtendimentoEm,
    proximoAtendimentoEm,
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
    voltarHub,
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
  const [headerCompacto, setHeaderCompacto] = useState(false);
  const scrollSentinelRef = useRef<HTMLDivElement | null>(null);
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
    const sentinel = scrollSentinelRef.current;
    if (!sentinel || typeof IntersectionObserver === "undefined") return;

    let scrollRoot: Element | null = sentinel.parentElement;
    while (scrollRoot) {
      const style = window.getComputedStyle(scrollRoot);
      const overflowY = style.overflowY;
      if (overflowY === "auto" || overflowY === "scroll" || overflowY === "overlay") {
        break;
      }
      scrollRoot = scrollRoot.parentElement;
    }

    const observer = new IntersectionObserver(
      ([entry]) => {
        setHeaderCompacto(!entry.isIntersecting);
      },
      {
        root: scrollRoot,
        threshold: 0,
        // Compacta cedo para o bloco sticky não empurrar as abas para fora da tela.
        rootMargin: "-48px 0px 0px 0px",
      },
    );
    observer.observe(sentinel);
    return () => observer.disconnect();
  }, []);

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
  }, [headerCompacto, activeTab]);

  const showDocsLoading = loading && !isProntuarioLocalTab(activeTab);

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title={`Prontuário — ${patientName || "Paciente"}`}
        subtitle="Identificação do paciente, histórico e documentos clínicos."
        backHref={`/loja/${slug}/clinica-beleza/pacientes`}
        icon={BookOpen}
      />

      <div className="flex min-h-full flex-col bg-[var(--cb-page-bg,#f7f2f4)] dark:bg-gray-950">
        <div ref={scrollSentinelRef} className="h-px w-full shrink-0" aria-hidden />
        <div
          ref={stickyHeaderRef}
          className="sticky top-0 z-40 space-y-2 border-b border-gray-200/90 bg-white/95 px-4 py-2.5 shadow-sm backdrop-blur supports-[backdrop-filter]:bg-white/90 dark:border-neutral-800 dark:bg-neutral-950/95 dark:supports-[backdrop-filter]:bg-neutral-950/90 md:px-6 sm:space-y-3 sm:py-3"
        >
          {!headerCompacto ? (
            <button
              type="button"
              onClick={voltarHub}
              className="inline-flex items-center gap-1.5 text-sm font-medium text-gray-600 transition hover:text-gray-900 dark:text-gray-400 dark:hover:text-gray-100"
            >
              <ArrowLeft size={16} />
              Buscar outro paciente
            </button>
          ) : null}

          <ProntuarioPacienteHeader
            slug={slug}
            paciente={paciente}
            loading={pacienteLoading}
            compact={headerCompacto}
            totalAtendimentos={totalAtendimentos}
            ultimoAtendimentoEm={ultimoAtendimentoEm}
            proximoAtendimentoEm={proximoAtendimentoEm}
            alergiasTexto={alergiasTexto}
          />

          {/* Abas sempre no fim do sticky para não ficarem atrás do cabeçalho do paciente */}
          <ProntuarioTabBar
            activeTab={activeTab}
            onTabChange={handleTabChange}
            onBaixarPdf={(secao) => void handleBaixarPdf(secao)}
            printando={printando}
            onAbrirProtocolo={() => setProtocoloAberto(true)}
            showFinanceiroTab={podeVerFinanceiro}
          />
        </div>

        <div className="w-full flex-1 space-y-4 p-4 md:p-6 lg:p-8">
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
              onAbrirConsulta={abrirConsulta}
              onIniciarConsulta={(c) => void iniciarConsulta(c)}
              onReceberConsulta={(c) => void abrirReceber(c)}
              onExcluirConsulta={(c) => void excluirConsulta(c)}
            />
          )}
        </div>
      </div>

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
