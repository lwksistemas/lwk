import { ClinicaBelezaPanel } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import type { ProntuarioData } from "@/lib/clinica-beleza-api";
import type { Consulta } from "@/components/clinica-beleza/consultas/consultas-types";
import { ProntuarioAnamneseSection } from "./ProntuarioAnamneseSection";
import { ProntuarioAtendimentoSection } from "./ProntuarioAtendimentoSection";
import { ProntuarioDocumentosSection } from "./ProntuarioDocumentosSection";
import { ProntuarioEvolucaoSection } from "./ProntuarioEvolucaoSection";
import { ProntuarioFinanceiroSection } from "./ProntuarioFinanceiroSection";
import { ProntuarioFotosSection } from "./ProntuarioFotosSection";
import { ProntuarioLaudosSection } from "./ProntuarioLaudosSection";
import { ProntuarioOrcamentosSection } from "./ProntuarioOrcamentosSection";
import { ProntuarioResumoSection } from "./ProntuarioResumoSection";
import { DocumentoEmissaoPanel } from "@/components/clinica-beleza/consultas/documentos/DocumentoEmissaoPanel";
import { getProntuarioDocsForTab, isProntuarioDocTab } from "./prontuario-utils";
import type { ProntuarioTabId } from "./prontuario-types";

interface ProntuarioTabContentProps {
  data: ProntuarioData | null;
  activeTab: ProntuarioTabId;
  consultas: Consulta[];
  consultasLoading: boolean;
  consultaParaFotosId: number | null;
  pacienteNome?: string;
  patientId?: number;
  isAdmin?: boolean;
  iniciandoId: number | null;
  excluindoId: number | null;
  recebendoId: number | null;
  onAbrirConsulta: (consultaId: number) => void;
  onIniciarConsulta: (consulta: Consulta) => void;
  onReceberConsulta: (consulta: Consulta) => void;
  onExcluirConsulta: (consulta: Consulta) => void;
  mostrarFinanceiro?: boolean;
  emissao?: { tipo: "receituario" | "pedido_exame"; acao: "manual" | "template" } | null;
  onCancelarEmissao?: () => void;
  onDocumentoEmitido?: () => void;
  novoOrcamento?: number;
}

export function ProntuarioTabContent({
  data,
  activeTab,
  consultas,
  consultasLoading,
  consultaParaFotosId,
  pacienteNome = "",
  patientId,
  isAdmin = false,
  iniciandoId,
  excluindoId,
  recebendoId,
  onAbrirConsulta,
  onIniciarConsulta,
  onReceberConsulta,
  onExcluirConsulta,
  mostrarFinanceiro = false,
  emissao = null,
  onCancelarEmissao,
  onDocumentoEmitido,
  novoOrcamento = 0,
}: ProntuarioTabContentProps) {
  if (activeTab === "resumo") {
    return (
      <ProntuarioResumoSection
        consultas={consultas}
        loading={consultasLoading}
        iniciandoId={iniciandoId}
        excluindoId={excluindoId}
        recebendoId={recebendoId}
        mostrarFinanceiro={mostrarFinanceiro}
        onAbrirConsulta={onAbrirConsulta}
        onIniciarConsulta={onIniciarConsulta}
        onReceberConsulta={onReceberConsulta}
        onExcluirConsulta={onExcluirConsulta}
      />
    );
  }

  if (activeTab === "fotos") {
    return <ProntuarioFotosSection consultaId={consultaParaFotosId} />;
  }

  if (activeTab === "atendimento") {
    return (
      <ProntuarioAtendimentoSection
        consultas={consultas}
        loading={consultasLoading}
        pacienteNome={pacienteNome}
        onAbrirConsulta={onAbrirConsulta}
      />
    );
  }

  if (activeTab === "financeiro" && patientId && mostrarFinanceiro) {
    return (
      <ProntuarioFinanceiroSection
        patientId={patientId}
        isAdmin={isAdmin}
        onAbrirConsulta={onAbrirConsulta}
      />
    );
  }

  if (activeTab === "orcamentos" && patientId) {
    return (
      <ProntuarioOrcamentosSection
        patientId={patientId}
        pacienteNome={pacienteNome}
        novoOrcamento={novoOrcamento}
      />
    );
  }

  if (!data) {
    return (
      <ClinicaBelezaPanel className="p-12 text-center text-gray-500 dark:text-gray-400 text-sm">
        Não foi possível carregar esta seção. Tente novamente.
      </ClinicaBelezaPanel>
    );
  }

  if (activeTab === "anamnese") {
    const fichas = data.anamneses?.length
      ? data.anamneses
      : data.anamnese
        ? [data.anamnese]
        : [];
    return <ProntuarioAnamneseSection anamneses={fichas} />;
  }

  if (activeTab === "evolucao") {
    return (
      <ProntuarioEvolucaoSection
        evolucoes={data.evolucao}
        onAbrirConsulta={onAbrirConsulta}
      />
    );
  }

  if (!isProntuarioDocTab(activeTab)) {
    return null;
  }

  const docs = getProntuarioDocsForTab(data, activeTab);
  const painel =
    emissao && emissao.tipo === activeTab && patientId ? (
      <DocumentoEmissaoPanel
        tipo={emissao.tipo}
        acao={emissao.acao}
        patientId={patientId}
        onCancelar={() => onCancelarEmissao?.()}
        onEmitido={() => onDocumentoEmitido?.()}
      />
    ) : null;

  if (activeTab === "pedido_exame") {
    return (
      <div className="space-y-4">
        {painel}
        <ProntuarioDocumentosSection
          docs={docs.filter((doc) => doc.source !== "resultado_exame")}
          semFiltros
          ocultarAtendimento
          emptyMessage="Nenhum pedido de exame neste prontuário."
        />
        <ProntuarioLaudosSection patientId={patientId} />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {painel}
      <ProntuarioDocumentosSection docs={docs} />
    </div>
  );
}
