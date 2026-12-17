"use client";

/**
 * Cadastro de Clientes - Clínica da Beleza
 * Lista com indicadores, busca/filtros e formulário em tela cheia.
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { Filter, Users, X } from "lucide-react";
import { useClinicaBelezaEntityList } from "@/hooks/clinica-beleza";
import { ClinicaBelezaPageContent } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { CLINICA_BELEZA_PRIMARY } from "@/components/clinica-beleza/clinica-beleza-nav";
import { PacienteCadastroForm } from "./components/PacienteCadastroForm";
import { PacienteListView } from "./components/PacienteListView";
import type { PacienteListAction } from "./components/PacienteAcoesMenu";
import { useLojaTheme } from "@/hooks/useLojaTheme";
import { useClinicaBelezaFormRouting } from "@/hooks/clinica-beleza/useClinicaBelezaFormRouting";
import { usePacienteForm } from "@/hooks/clinica-beleza/usePacienteForm";
import { usePacientesColunas } from "@/hooks/clinica-beleza/usePacientesColunas";
import { entityActive, entityName, entityPhone } from "@/lib/clinica-beleza-entities";
import { formatCodigoCliente } from "@/lib/codigo-cliente";
import { buscarPacientesOffline, salvarPacientesOffline } from "@/lib/offline-db";
import {
  buildAgendaPacientePath,
  buildProntuarioFinanceiroPath,
  buildProntuarioPacientePath,
} from "@/components/clinica-beleza/prontuario/prontuario-paths";
import { useClinicaPodeVerConsulta } from "@/hooks/clinica-beleza/useClinicaPodeVerConsulta";
import { ClinicaBelezaAPI, type PacientesResumo } from "@/lib/clinica-beleza-api";
import { FORM_INPUT_CLASS } from "@/components/clinica-beleza/procedimentos-page/procedimentos-page-types";
import { telefoneParaWhatsApp } from "@/lib/agendamento-online-format";
import { useToast } from "@/components/ui/Toast";
import type { Patient } from "./lib/paciente-form-utils";
import type { ConvenioItem } from "@/lib/clinica-beleza-api";
import { conveniosAtivos, ordenarConveniosComParticularPrimeiro } from "@/lib/convenio-precos";

function destinoDoAtalho(patient: Patient): number | null {
  if (patient.situacao_cadastro === "unificado") {
    return patient.principal_id || patient.unificado_em || null;
  }
  return patient.id;
}

type SituacaoClientes = "com_consulta" | "ativos" | "inativos" | "unificados" | "todos";
type IndicadorFiltro = "total" | "novos" | "aniversariantes" | "incompletos" | null;

const DEBOUNCE_MS = 250;

const INDICADOR_LABEL: Record<Exclude<IndicadorFiltro, null>, string> = {
  total: "Total de clientes",
  novos: "Novos no mês",
  aniversariantes: "Aniversariantes do mês",
  incompletos: "Cadastros incompletos",
};

export function PacientesPageContent() {
  const params = useParams();
  const router = useRouter();
  const toast = useToast();
  const slug = params.slug as string;
  const basePath = `/loja/${slug}/clinica-beleza/pacientes`;
  const { theme } = useLojaTheme(slug);
  const accent = theme.corPrimaria || CLINICA_BELEZA_PRIMARY;

  const [situacao, setSituacao] = useState<SituacaoClientes>("ativos");
  const [busca, setBusca] = useState("");
  const [buscaDebounced, setBuscaDebounced] = useState("");
  const [filtrosAbertos, setFiltrosAbertos] = useState(false);
  const [filtroConvenio, setFiltroConvenio] = useState("");
  const [filtroAniversariantes, setFiltroAniversariantes] = useState(false);
  const [filtroIncompletos, setFiltroIncompletos] = useState(false);
  const [filtroNovosMes, setFiltroNovosMes] = useState(false);
  const [indicadorAtivo, setIndicadorAtivo] = useState<IndicadorFiltro>(null);
  const [pageSize, setPageSize] = useState(20);
  const [resumo, setResumo] = useState<PacientesResumo | null>(null);
  const [convenios, setConvenios] = useState<ConvenioItem[]>([]);
  const [podeVerFinanceiro, setPodeVerFinanceiro] = useState(false);

  const { podeVerConsulta, loaded: meLoaded } = useClinicaPodeVerConsulta();
  const { colunasKeys } = usePacientesColunas();

  useEffect(() => {
    const t = window.setTimeout(() => setBuscaDebounced(busca.trim()), DEBOUNCE_MS);
    return () => window.clearTimeout(t);
  }, [busca]);

  useEffect(() => {
    ClinicaBelezaAPI.patients
      .resumo()
      .then(setResumo)
      .catch(() => setResumo(null));
    ClinicaBelezaAPI.convenios
      .list({ all: 1 })
      .then((rows) => setConvenios(ordenarConveniosComParticularPrimeiro(conveniosAtivos(Array.isArray(rows) ? rows : []))))
      .catch(() => setConvenios([]));
    ClinicaBelezaAPI.me
      .get()
      .then((me) => {
        setPodeVerFinanceiro(Boolean(me?.pode_ver_financeiro ?? me?.is_administrador));
      })
      .catch(() => setPodeVerFinanceiro(false));
  }, []);

  const queryParams = useMemo(() => {
    const q: Record<string, string | number | undefined> = {
      situacao,
      search: buscaDebounced || undefined,
      convenio: filtroConvenio || undefined,
      aniversariantes: filtroAniversariantes ? 1 : undefined,
      incompletos: filtroIncompletos ? 1 : undefined,
      novos_mes: filtroNovosMes ? 1 : undefined,
    };
    return q;
  }, [
    situacao,
    buscaDebounced,
    filtroConvenio,
    filtroAniversariantes,
    filtroIncompletos,
    filtroNovosMes,
  ]);

  const filtrosAvancadosCount =
    (filtroConvenio ? 1 : 0) +
    (filtroAniversariantes ? 1 : 0) +
    (filtroIncompletos ? 1 : 0) +
    (filtroNovosMes ? 1 : 0);
  const filtrosAvancadosAtivos = filtrosAvancadosCount > 0;
  const temFiltroIndicador = indicadorAtivo != null || filtrosAvancadosAtivos;

  const limparFiltrosAvancados = useCallback(() => {
    setFiltroConvenio("");
    setFiltroAniversariantes(false);
    setFiltroIncompletos(false);
    setFiltroNovosMes(false);
    setIndicadorAtivo(null);
  }, []);

  const limparFiltroIndicador = useCallback(() => {
    setSituacao("ativos");
    setBusca("");
    setBuscaDebounced("");
    limparFiltrosAvancados();
  }, [limparFiltrosAvancados]);

  const { isNovo, editIdParam, isFormView, voltarLista, abrirNovo, abrirEditar } =
    useClinicaBelezaFormRouting(basePath);

  const { list, setList, loading, load, page, setPage, totalPages, totalCount } =
    useClinicaBelezaEntityList<Patient>({
      path: "/patients/",
      fetchOffline: buscarPacientesOffline,
      saveOffline: salvarPacientesOffline,
      queryParams,
      pageSize,
      reloadDeps: [
        situacao,
        buscaDebounced,
        filtroConvenio,
        filtroAniversariantes,
        filtroIncompletos,
        filtroNovosMes,
        pageSize,
      ],
    });

  const refreshResumo = useCallback(() => {
    ClinicaBelezaAPI.patients.resumo().then(setResumo).catch(() => {});
  }, []);

  const formState = usePacienteForm({
    isNovo,
    editIdParam,
    isFormView,
    list,
    setList,
    load: () => {
      load();
      refreshResumo();
    },
    voltarLista,
  });

  const patientId = formState.editing?.id ?? (editIdParam ? Number(editIdParam) : null);
  const destinoAtalho = formState.editing ? destinoDoAtalho(formState.editing) : patientId;
  const podeAbrirProntuario = Boolean(meLoaded && podeVerConsulta && patientId && patientId > 0);

  const abrirWhatsAppDoCadastro = (patient: Patient) => {
    if (patient.situacao_cadastro === "unificado") {
      if (!patient.principal_allow_whatsapp) {
        toast.warning("O cadastro principal não autorizou comunicação por WhatsApp.");
        return;
      }
      const autorizado = telefoneParaWhatsApp(patient.principal_telefone || "");
      if (!autorizado) {
        toast.warning("O cadastro principal não tem telefone para WhatsApp.");
        return;
      }
      window.open(`https://wa.me/${autorizado}`, "_blank", "noopener,noreferrer");
      return;
    }
    const wa = telefoneParaWhatsApp(entityPhone(patient));
    if (!wa) {
      toast.warning("Cliente sem telefone cadastrado.");
      return;
    }
    window.open(`https://wa.me/${wa}`, "_blank", "noopener,noreferrer");
  };

  const aplicarIndicador = (tipo: Exclude<IndicadorFiltro, null>) => {
    if (indicadorAtivo === tipo) {
      limparFiltroIndicador();
      return;
    }
    setSituacao("ativos");
    setBusca("");
    setBuscaDebounced("");
    setFiltroConvenio("");
    setFiltroAniversariantes(tipo === "aniversariantes");
    setFiltroIncompletos(tipo === "incompletos");
    setFiltroNovosMes(tipo === "novos");
    setIndicadorAtivo(tipo);
  };

  const handleAction = async (action: PacienteListAction, patient: Patient) => {
    const id = patient.id;
    if (action === "edit") {
      abrirEditar(id);
      return;
    }
    const destino = destinoDoAtalho(patient);
    if (action === "prontuario") {
      if (!destino) return;
      router.push(buildProntuarioPacientePath(slug, destino));
      return;
    }
    if (action === "agendamentos") {
      if (!destino) return;
      router.push(buildAgendaPacientePath(slug, destino));
      return;
    }
    if (action === "financeiro") {
      if (!destino) return;
      router.push(buildProntuarioFinanceiroPath(slug, destino));
      return;
    }
    if (action === "whatsapp") {
      abrirWhatsAppDoCadastro(patient);
      return;
    }
    if (action === "arquivar") {
      if (!confirm(`Arquivar ${entityName(patient)}? O histórico será preservado.`)) return;
      try {
        await ClinicaBelezaAPI.patients.delete(id);
        toast.success("Cliente arquivado.");
        load();
        refreshResumo();
      } catch {
        toast.error("Não foi possível arquivar o cliente.");
      }
      return;
    }
    if (action === "reativar") {
      try {
        await ClinicaBelezaAPI.patients.reativar(id);
        toast.success("Cliente reativado.");
        load();
        refreshResumo();
      } catch {
        toast.error("Não foi possível reativar o cliente.");
      }
    }
  };

  if (isFormView) {
    return (
      <>
        <ClinicaBelezaStandardPageHeader
          title={formState.editing ? "Editar cliente" : "Novo cliente"}
          subtitle={
            formState.editing
              ? `${formatCodigoCliente(formState.editing.id)} · ${entityName(formState.editing)}`
              : "Cadastro de cliente da clínica"
          }
          onBack={voltarLista}
          icon={Users}
        />
        <ClinicaBelezaPageContent className="flex flex-col flex-1 min-h-0 !p-0 !bg-[var(--cb-page-bg,#f7f2f4)] dark:!bg-gray-950">
          <PacienteCadastroForm
            showHeader={false}
            editing={Boolean(formState.editing)}
            form={formState.form}
            setForm={formState.setForm}
            error={formState.error}
            saving={formState.saving}
            convenios={formState.convenios}
            buscarCepLoading={formState.buscarCepLoading}
            onCepChange={formState.handleCepChange}
            onBuscarCep={formState.handleBuscarCep}
            onSave={formState.save}
            onCancel={voltarLista}
            onDelete={formState.editing ? formState.deletePaciente : undefined}
            onReativar={formState.editing && !entityActive(formState.editing) ? formState.reativarPaciente : undefined}
            patientActive={formState.editing ? entityActive(formState.editing) : true}
            deleting={formState.deleting}
            accentColor={accent}
            lojaSlug={slug}
            patientId={patientId}
            dirty={formState.dirty}
            onVerProntuario={
              podeAbrirProntuario && destinoAtalho
                ? () => router.push(buildProntuarioPacientePath(slug, destinoAtalho))
                : undefined
            }
            onVerAgendamentos={
              destinoAtalho
                ? () => router.push(buildAgendaPacientePath(slug, destinoAtalho))
                : undefined
            }
            onVerFinanceiro={
              destinoAtalho && podeVerFinanceiro
                ? () => router.push(buildProntuarioFinanceiroPath(slug, destinoAtalho))
                : undefined
            }
            onAbrirWhatsApp={
              formState.editing &&
              (formState.editing.situacao_cadastro === "unificado" || formState.form.phone.trim())
                ? () => {
                    if (formState.editing?.situacao_cadastro === "unificado") {
                      abrirWhatsAppDoCadastro(formState.editing);
                      return;
                    }
                    const wa = telefoneParaWhatsApp(formState.form.phone);
                    if (wa) window.open(`https://wa.me/${wa}`, "_blank", "noopener,noreferrer");
                  }
                : undefined
            }
            dadosCadastro={formState.editing?.dados_cadastro}
            avisoDuplicidade={formState.avisoDuplicidade}
            onAbrirCadastroExistente={formState.abrirCadastroExistente}
            onContinuarCadastro={formState.continuarAviso}
            onFecharAviso={formState.fecharAviso}
            exigirCpf={formState.exigirCpf}
            podeDispensarCpf={formState.podeDispensarCpf}
            cpfPersistido={formState.editing?.cpf}
            podeUnificar={formState.podeUnificar}
            podeReverter={formState.podeReverter}
            unificacaoId={formState.editing?.unificacao_id}
            onReversaoConcluida={patientId ? () => abrirEditar(patientId) : undefined}
            unificado={formState.editing?.situacao_cadastro === "unificado"}
            principalCodigo={formState.editing?.principal_codigo || ""}
            principalNome={formState.editing?.principal_nome || ""}
            unificadoEm={formState.editing?.unificado_em_data || ""}
            onAbrirPrincipal={
              formState.editing?.principal_id || formState.editing?.unificado_em
                ? () => abrirEditar((formState.editing?.principal_id || formState.editing?.unificado_em) as number)
                : undefined
            }
            onUnificacaoConcluida={(principalId) => abrirEditar(principalId)}
          />
        </ClinicaBelezaPageContent>
      </>
    );
  }

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title="Clientes"
        subtitle="Cadastro e gerenciamento de clientes da clínica"
        newLabel="Novo Cliente"
        onNew={abrirNovo}
        icon={Users}
      />
      <ClinicaBelezaPageContent>
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-2 mb-3">
          {[
            { key: "total" as const, label: "Total de clientes", value: resumo?.total },
            { key: "novos" as const, label: "Novos no mês", value: resumo?.novos_mes },
            {
              key: "aniversariantes" as const,
              label: "Aniversariantes do mês",
              value: resumo?.aniversariantes_mes,
            },
            { key: "incompletos" as const, label: "Cadastros incompletos", value: resumo?.incompletos },
          ].map((card) => {
            const ativo = indicadorAtivo === card.key;
            return (
              <button
                key={card.key}
                type="button"
                onClick={() => aplicarIndicador(card.key)}
                aria-pressed={ativo}
                className={`rounded-xl border bg-white dark:bg-neutral-900 px-3 py-2.5 text-left transition-colors ${
                  ativo
                    ? "border-gray-900 dark:border-gray-100 shadow-sm"
                    : "border-gray-200 dark:border-neutral-700 hover:border-gray-300 dark:hover:border-neutral-500"
                }`}
              >
                <p className="text-[11px] uppercase tracking-wide text-gray-500">{card.label}</p>
                <p className="text-xl font-semibold text-gray-900 dark:text-gray-100 tabular-nums">
                  {card.value ?? "—"}
                </p>
              </button>
            );
          })}
        </div>

        <div className="mb-3 rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 px-3 py-2.5 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <input
              value={busca}
              onChange={(e) => {
                setBusca(e.target.value);
                setIndicadorAtivo(null);
              }}
              className={`${FORM_INPUT_CLASS} flex-1 min-w-[12rem] sm:min-w-[18rem]`}
              placeholder="Pesquisar por código, nome, CPF ou telefone…"
            />
            <select
              value={situacao}
              onChange={(e) => {
                setSituacao(e.target.value as SituacaoClientes);
                setIndicadorAtivo(null);
              }}
              className={`${FORM_INPUT_CLASS} w-full sm:w-auto sm:min-w-[9.5rem]`}
            >
              <option value="ativos">Ativos</option>
              <option value="inativos">Arquivados</option>
              <option value="unificados">Unificados</option>
              <option value="todos">Todos</option>
              <option value="com_consulta">Com consulta finalizada</option>
            </select>
            <button
              type="button"
              onClick={() => setFiltrosAbertos((v) => !v)}
              className={`inline-flex items-center gap-1.5 px-3 py-2.5 rounded-lg border text-sm font-medium ${
                filtrosAvancadosAtivos || filtrosAbertos
                  ? "border-gray-400 dark:border-neutral-500 bg-gray-50 dark:bg-neutral-800 text-gray-900 dark:text-gray-100"
                  : "border-gray-300 dark:border-neutral-600 text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-neutral-800"
              }`}
              aria-expanded={filtrosAbertos}
            >
              <Filter size={15} />
              Filtros
              {filtrosAvancadosCount > 0 ? (
                <span className="ml-0.5 inline-flex min-w-[1.25rem] h-5 items-center justify-center rounded-full bg-gray-900 dark:bg-gray-100 text-white dark:text-gray-900 text-[11px] px-1.5 tabular-nums">
                  {filtrosAvancadosCount}
                </span>
              ) : null}
            </button>
            {temFiltroIndicador ? (
              <button
                type="button"
                onClick={limparFiltroIndicador}
                className="inline-flex items-center gap-1 px-2.5 py-2 text-xs font-medium text-gray-600 dark:text-gray-300 hover:text-gray-900 dark:hover:text-white"
              >
                <X size={13} />
                Limpar filtros
                {indicadorAtivo ? (
                  <span className="text-gray-400 font-normal">({INDICADOR_LABEL[indicadorAtivo]})</span>
                ) : null}
              </button>
            ) : null}
          </div>

          {filtrosAbertos ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2 pt-2 border-t border-gray-100 dark:border-neutral-800">
              <select
                value={filtroConvenio}
                onChange={(e) => {
                  setFiltroConvenio(e.target.value);
                  setIndicadorAtivo(null);
                }}
                className={FORM_INPUT_CLASS}
              >
                <option value="">Todos os convênios</option>
                <option value="particular">Particular</option>
                {convenios.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.nome}
                  </option>
                ))}
              </select>
              <label className="inline-flex items-center gap-2 text-sm text-gray-700 dark:text-gray-200 px-1">
                <input
                  type="checkbox"
                  checked={filtroNovosMes}
                  onChange={(e) => {
                    setFiltroNovosMes(e.target.checked);
                    setIndicadorAtivo(e.target.checked ? "novos" : null);
                  }}
                  style={{ accentColor: accent }}
                />
                Novos no mês
              </label>
              <label className="inline-flex items-center gap-2 text-sm text-gray-700 dark:text-gray-200 px-1">
                <input
                  type="checkbox"
                  checked={filtroAniversariantes}
                  onChange={(e) => {
                    setFiltroAniversariantes(e.target.checked);
                    setIndicadorAtivo(e.target.checked ? "aniversariantes" : null);
                  }}
                  style={{ accentColor: accent }}
                />
                Aniversariantes do mês
              </label>
              <label className="inline-flex items-center gap-2 text-sm text-gray-700 dark:text-gray-200 px-1">
                <input
                  type="checkbox"
                  checked={filtroIncompletos}
                  onChange={(e) => {
                    setFiltroIncompletos(e.target.checked);
                    setIndicadorAtivo(e.target.checked ? "incompletos" : null);
                  }}
                  style={{ accentColor: accent }}
                />
                Cadastros incompletos
              </label>
            </div>
          ) : null}
        </div>

        <PacienteListView
          list={list}
          loading={loading}
          situacao={situacao}
          page={page}
          totalPages={totalPages}
          totalCount={totalCount ?? 0}
          pageSize={pageSize}
          onPageChange={setPage}
          onPageSizeChange={(n) => {
            setPageSize(n);
          }}
          onEdit={(p) => abrirEditar(p.id)}
          onAction={handleAction}
          colunasVisiveis={colunasKeys}
          indicadorFiltro={indicadorAtivo}
          mostrarAniversario={filtroAniversariantes}
          podeVerProntuario={Boolean(meLoaded && podeVerConsulta)}
          podeVerFinanceiro={podeVerFinanceiro}
        />
      </ClinicaBelezaPageContent>
    </>
  );
}
