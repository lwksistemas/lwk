"use client";

import { useEffect, useState } from "react";
import {
  Archive,
  ArrowLeft,
  BookOpen,
  CalendarDays,
  GitMerge,
  Loader2,
  MessageCircle,
  RotateCcw,
  Save,
  Wallet,
} from "lucide-react";
import { ClinicaBelezaPanel } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { PacienteAvatar } from "@/components/clinica-beleza/PacienteAvatar";
import { calcularIdadeAnos } from "@/components/clinica-beleza/prontuario/prontuario-utils";
import { formatCodigoCliente } from "@/lib/codigo-cliente";
import { formatTelefone } from "@/lib/format-br";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api";
import { DadosCadastroSection } from "./DadosCadastroSection";
import { PacienteDadosPessoaisSection } from "./PacienteDadosPessoaisSection";
import { PacienteDuplicidadeAviso } from "./PacienteDuplicidadeAviso";
import { PacienteEnderecoSection } from "./PacienteEnderecoSection";
import { UnificarCadastrosPainel } from "./UnificarCadastrosPainel";
import type { PacienteCadastroFormProps } from "./paciente-cadastro-types";

export type { PacienteFormState, PacienteCadastroFormProps } from "./paciente-cadastro-types";
export { PACIENTE_EMPTY_FORM } from "./paciente-cadastro-types";

function dataUnificacao(iso?: string): string {
  if (!iso) return "";
  const data = new Date(iso);
  if (Number.isNaN(data.getTime())) return "";
  return data.toLocaleDateString("pt-BR");
}

export function PacienteCadastroForm({
  editing,
  form,
  setForm,
  error,
  saving,
  convenios,
  buscarCepLoading,
  onCepChange,
  onBuscarCep,
  onSave,
  onCancel,
  onDelete,
  onReativar,
  patientActive = true,
  deleting = false,
  accentColor = "var(--cb-primary, #8B3D52)",
  lojaSlug,
  showHeader = true,
  hideConvenio = false,
  patientId,
  dirty = false,
  onVerProntuario,
  onVerAgendamentos,
  onVerFinanceiro,
  onAbrirWhatsApp,
  dadosCadastro = null,
  avisoDuplicidade = null,
  onAbrirCadastroExistente,
  onContinuarCadastro,
  onFecharAviso,
  exigirCpf = false,
  podeDispensarCpf = false,
  cpfPersistido = "",
  podeUnificar = false,
  podeReverter = false,
  unificacaoId = null,
  onReversaoConcluida,
  unificado = false,
  principalCodigo = "",
  principalNome = "",
  unificadoEm = "",
  onAbrirPrincipal,
  onUnificacaoConcluida,
}: PacienteCadastroFormProps) {
  const [unificando, setUnificando] = useState(false);
  const [revertendo, setRevertendo] = useState(false);
  const [motivoReversao, setMotivoReversao] = useState("");
  const [erroReversao, setErroReversao] = useState("");
  const [enviandoReversao, setEnviandoReversao] = useState(false);
  const onChange = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }));
  const idade = calcularIdadeAnos(form.birth_date || null);
  const mostrarAtalhos = editing && Boolean(patientId && patientId > 0);

  useEffect(() => {
    if (!dirty) return;
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [dirty]);

  const handleCancel = () => {
    if (dirty && !confirm("Há alterações não salvas. Deseja sair sem salvar?")) return;
    onCancel();
  };

  const atalhoClass =
    "inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-gray-300 dark:border-neutral-600 text-xs font-medium text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-neutral-800 disabled:opacity-50";

  return (
    <div className="flex flex-col flex-1 min-h-0 w-full">
      {showHeader && (
        <div className="flex items-center justify-between gap-3 px-4 md:px-6 py-2.5 border-b border-gray-200 dark:border-neutral-800 shrink-0">
          <button
            type="button"
            onClick={handleCancel}
            className="inline-flex items-center gap-1.5 text-sm text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-gray-100"
          >
            <ArrowLeft size={16} />
            Voltar à lista
          </button>
          <span className="text-sm font-semibold text-gray-800 dark:text-gray-200">
            {editing ? "Editar cliente" : "Novo cliente"}
          </span>
          <div className="w-[100px]" aria-hidden />
        </div>
      )}

      <div className="flex-1 min-h-0 overflow-y-auto flex flex-col p-3 md:p-4 lg:p-5 pb-6 bg-[var(--cb-page-bg,#f7f2f4)] dark:bg-gray-950">
        {error && (
          <div className="mb-3 shrink-0 p-2.5 rounded-lg bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-300 text-sm">
            {error}
          </div>
        )}

        {mostrarAtalhos ? (
          <ClinicaBelezaPanel className="p-3 md:p-4 mb-3 shrink-0">
            <div className="flex flex-col lg:flex-row lg:items-center gap-3 lg:gap-4">
              <div className="flex items-center gap-3 min-w-0 flex-1">
                <PacienteAvatar fotoUrl={form.foto_url} name={form.name} size="md" />
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-base md:text-lg font-semibold text-gray-900 dark:text-gray-100 truncate uppercase">
                      {form.name || "Cliente"}
                    </h2>
                    {patientId && patientId > 0 ? (
                      <span className="text-xs font-medium tabular-nums text-gray-500 dark:text-gray-400">
                        {formatCodigoCliente(patientId)}
                      </span>
                    ) : null}
                    <span
                      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium ${
                        unificado
                          ? "bg-orange-50 text-orange-700 dark:bg-orange-900/30 dark:text-orange-300"
                          : patientActive
                            ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300"
                            : "bg-gray-100 text-gray-600 dark:bg-neutral-800 dark:text-gray-300"
                      }`}
                    >
                      <span
                        className={`w-1.5 h-1.5 rounded-full ${
                          unificado ? "bg-orange-500" : patientActive ? "bg-emerald-500" : "bg-gray-400"
                        }`}
                      />
                      {unificado ? "Unificado" : patientActive ? "Cliente ativo" : "Arquivado"}
                    </span>
                  </div>
                  <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5 flex flex-wrap gap-x-3 gap-y-0.5">
                    {idade != null ? <span>{idade} anos</span> : null}
                    {form.birth_date ? (
                      <span>
                        {form.birth_date.includes("-")
                          ? form.birth_date.split("-").reverse().join("/")
                          : form.birth_date}
                      </span>
                    ) : null}
                    {form.phone ? <span>{formatTelefone(form.phone)}</span> : null}
                    {form.email ? <span className="truncate max-w-[14rem]">{form.email}</span> : null}
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap gap-2 shrink-0 lg:justify-end">
                {onVerProntuario ? (
                  <button type="button" onClick={onVerProntuario} className={atalhoClass}>
                    <BookOpen size={14} />
                    Prontuário
                  </button>
                ) : null}
                {onVerAgendamentos ? (
                  <button type="button" onClick={onVerAgendamentos} className={atalhoClass}>
                    <CalendarDays size={14} />
                    Agendamentos
                  </button>
                ) : null}
                {onVerFinanceiro ? (
                  <button type="button" onClick={onVerFinanceiro} className={atalhoClass}>
                    <Wallet size={14} />
                    Financeiro
                  </button>
                ) : null}
                {onAbrirWhatsApp ? (
                  <button
                    type="button"
                    onClick={onAbrirWhatsApp}
                    className={`${atalhoClass} border-emerald-300 text-emerald-700 dark:text-emerald-300`}
                  >
                    <MessageCircle size={14} />
                    WhatsApp
                  </button>
                ) : null}
              </div>
            </div>
          </ClinicaBelezaPanel>
        ) : null}

        <ClinicaBelezaPanel className="p-4 md:p-5 lg:p-6 shrink-0">
          {unificado ? (
            <div className="mb-4 rounded-lg border border-orange-200 bg-orange-50 px-3 py-2.5 text-sm text-orange-900 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
              <div>
                <p>Este cadastro foi unificado ao {principalCodigo}.</p>
                {principalNome ? <p className="font-medium">{principalNome}</p> : null}
                {dataUnificacao(unificadoEm) ? <p>Unificado em {dataUnificacao(unificadoEm)}</p> : null}
              </div>
              <div className="flex flex-col items-start gap-2">
                {onAbrirPrincipal ? (
                  <button type="button" onClick={onAbrirPrincipal} className="font-medium underline text-left">
                    Abrir cadastro principal
                  </button>
                ) : null}
                {podeReverter && unificacaoId ? (
                  revertendo ? (
                    <form
                      className="flex flex-col gap-1.5"
                      onSubmit={(e) => {
                        e.preventDefault();
                        if (enviandoReversao || !unificacaoId) return;
                        setEnviandoReversao(true);
                        setErroReversao("");
                        ClinicaBelezaAPI.patients.unificacao
                          .reverter(unificacaoId, motivoReversao.trim())
                          .then(() => onReversaoConcluida?.())
                          .catch((exc: { detail?: string }) => {
                            setErroReversao(
                              typeof exc?.detail === "string"
                                ? exc.detail
                                : "Não foi possível reverter a unificação.",
                            );
                          })
                          .finally(() => setEnviandoReversao(false));
                      }}
                    >
                      <input
                        value={motivoReversao}
                        onChange={(e) => setMotivoReversao(e.target.value)}
                        placeholder="Motivo da reversão"
                        className="rounded-md border border-orange-300 bg-white px-2 py-1 text-sm text-gray-900"
                      />
                      {erroReversao ? <p className="text-xs text-red-700">{erroReversao}</p> : null}
                      <span className="flex gap-2">
                        <button type="submit" disabled={enviandoReversao} className="text-sm font-medium underline">
                          {enviandoReversao ? "Revertendo..." : "Confirmar reversão"}
                        </button>
                        <button
                          type="button"
                          className="text-sm underline"
                          onClick={() => {
                            setRevertendo(false);
                            setErroReversao("");
                          }}
                        >
                          Cancelar
                        </button>
                      </span>
                    </form>
                  ) : (
                    <button type="button" onClick={() => setRevertendo(true)} className="font-medium underline text-left">
                      Reverter unificação
                    </button>
                  )
                ) : null}
              </div>
            </div>
          ) : null}
          <fieldset disabled={unificado} className="min-w-0 border-0 p-0 m-0">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 lg:gap-8 w-full max-w-none">
            <PacienteDadosPessoaisSection
              form={form}
              convenios={convenios}
              saving={saving}
              accentColor={accentColor}
              lojaSlug={lojaSlug}
              onChange={onChange}
              hideConvenio={hideConvenio}
              patientId={patientId}
              compactHeader={mostrarAtalhos}
              exigirCpf={exigirCpf}
              podeDispensarCpf={podeDispensarCpf}
              editing={editing}
              cpfPersistido={cpfPersistido}
            />
            <PacienteEnderecoSection
              form={form}
              buscarCepLoading={buscarCepLoading}
              accentColor={accentColor}
              onChange={onChange}
              onCepChange={onCepChange}
              onBuscarCep={onBuscarCep}
            />
          </div>
          {editing ? (
            <DadosCadastroSection dados={dadosCadastro} form={form} onChange={onChange} />
          ) : null}
          </fieldset>
        </ClinicaBelezaPanel>
      </div>

      <div className="shrink-0 border-t border-gray-200 dark:border-neutral-700 bg-white/90 dark:bg-neutral-800/90 px-3 md:px-5 lg:px-6 py-3">
        <div className="flex flex-col-reverse sm:flex-row sm:justify-between gap-2 w-full">
          <div className="flex flex-wrap gap-2">
            {editing && patientActive && !unificado && onDelete ? (
              <button
                type="button"
                onClick={onDelete}
                disabled={deleting || saving}
                className="inline-flex items-center gap-1.5 py-2.5 px-4 rounded-lg border border-red-300 dark:border-red-700 text-sm font-medium text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20 disabled:opacity-50"
              >
                <Archive size={15} />
                {deleting ? "Arquivando..." : "Arquivar cliente"}
              </button>
            ) : null}
            {editing && patientId && podeUnificar && !unificado ? (
              <button
                type="button"
                onClick={() => {
                  if (dirty) {
                    window.alert("Há alterações não salvas. Salve ou descarte essas alterações antes de unificar.");
                    return;
                  }
                  setUnificando(true);
                }}
                disabled={deleting || saving}
                className="inline-flex items-center gap-1.5 py-2.5 px-4 rounded-lg bg-orange-600 text-sm font-medium text-white hover:bg-orange-700 disabled:opacity-50"
              >
                <GitMerge size={15} />
                Unificar cadastros
              </button>
            ) : null}
            {editing && !patientActive && !unificado && onReativar ? (
              <button
                type="button"
                onClick={onReativar}
                disabled={deleting || saving}
                className="inline-flex items-center gap-1.5 py-2.5 px-4 rounded-lg border border-gray-300 dark:border-neutral-600 text-sm font-medium text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-neutral-800 disabled:opacity-50"
              >
                <RotateCcw size={15} />
                {deleting ? "Reativando..." : "Reativar cliente"}
              </button>
            ) : null}
          </div>
          <div className="flex gap-2 sm:ml-auto">
            <button
              type="button"
              onClick={handleCancel}
              className="sm:min-w-[110px] py-2.5 px-4 rounded-lg border border-gray-300 dark:border-neutral-600 text-sm font-medium text-gray-700 dark:text-gray-300 hover:bg-white dark:hover:bg-neutral-800"
            >
              Cancelar
            </button>
            {unificado ? null : (
            <button
              type="button"
              onClick={onSave}
              disabled={saving}
              className="sm:min-w-[160px] flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg text-white text-sm font-medium disabled:opacity-60"
              style={{ backgroundColor: accentColor }}
            >
              {saving ? <Loader2 size={16} className="animate-spin" /> : <Save size={16} />}
              {saving ? "Salvando..." : editing ? "Salvar alterações" : "Salvar cliente"}
            </button>
            )}
          </div>
        </div>
      </div>
      {unificando && patientId ? (
        <UnificarCadastrosPainel
          origemId={patientId}
          onFechar={() => setUnificando(false)}
          onConcluido={(principalId) => {
            setUnificando(false);
            onUnificacaoConcluida?.(principalId);
          }}
        />
      ) : null}
      {avisoDuplicidade && onFecharAviso && onAbrirCadastroExistente && onContinuarCadastro ? (
        <PacienteDuplicidadeAviso
          aviso={avisoDuplicidade}
          onAbrir={onAbrirCadastroExistente}
          onContinuar={onContinuarCadastro}
          onFechar={onFecharAviso}
        />
      ) : null}
    </div>
  );
}
