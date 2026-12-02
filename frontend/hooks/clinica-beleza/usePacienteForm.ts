"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { saveClinicaBelezaEntity } from "@/lib/clinica-beleza-crud";
import { entityActive, entityName } from "@/lib/clinica-beleza-entities";
import { applyTelefoneInternacionalPayload, cpfValido, formatCep, toUpperCase, apenasDigitos } from "@/lib/format-br";
import { consultaCep } from "@/lib/consulta-cep";
import { salvarPacientesOffline } from "@/lib/offline-db";
import { ClinicaBelezaAPI, type ConvenioItem } from "@/lib/clinica-beleza-api";
import { conveniosAtivos, findConvenioParticular } from "@/lib/convenio-precos";
import { useOfflineSave } from "@/hooks/clinica-beleza/useOfflineSave";
import { useToast } from "@/components/ui/Toast";
import {
  PACIENTE_EMPTY_FORM,
  type PacienteFormState,
} from "@/components/clinica-beleza/paciente-cadastro/paciente-cadastro-types";
import {
  montarEnderecoPaciente,
  patientToForm,
  type Patient,
} from "@/components/clinica-beleza/pacientes-page/lib/paciente-form-utils";

export interface UsePacienteFormOptions {
  isNovo: boolean;
  editIdParam: string | null;
  isFormView: boolean;
  list: Patient[];
  setList: (list: Patient[]) => void;
  load: () => void;
  voltarLista: () => void;
}

function emailValido(valor: string): boolean {
  const v = valor.trim();
  if (!v) return true;
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v);
}

function telefoneValido(valor: string): boolean {
  const d = apenasDigitos(valor);
  if (!d) return true;
  return d.length >= 10 && d.length <= 13;
}

function serializeForm(form: PacienteFormState): string {
  return JSON.stringify(form);
}

export function usePacienteForm({
  isNovo,
  editIdParam,
  isFormView,
  list,
  setList,
  load,
  voltarLista,
}: UsePacienteFormOptions) {
  const toast = useToast();
  const [editing, setEditing] = useState<Patient | null>(null);
  const [form, setForm] = useState<PacienteFormState>(PACIENTE_EMPTY_FORM);
  const [error, setError] = useState("");
  const [buscarCepLoading, setBuscarCepLoading] = useState(false);
  const [convenios, setConvenios] = useState<ConvenioItem[]>([]);
  const initialSnapshot = useRef(serializeForm(PACIENTE_EMPTY_FORM));

  const dirty = useMemo(
    () => serializeForm(form) !== initialSnapshot.current,
    [form],
  );

  const { save: offlineSave, saving } = useOfflineSave<Patient>({
    entityType: "paciente",
    saveOnline: async (body, ed) => {
      if (ed) {
        await saveClinicaBelezaEntity(`/patients/${ed.id}/`, "PUT", body);
      } else {
        await saveClinicaBelezaEntity("/patients/", "POST", body);
      }
    },
    list,
    setList,
    saveOffline: salvarPacientesOffline,
    buildNewEntity: (body, tempId) => ({
      id: tempId,
      ...(body as Omit<Patient, "id">),
    }),
    duplicatePredicate: (p) =>
      entityName(p).toLowerCase() === form.name.trim().toLowerCase(),
  });

  useEffect(() => {
    if (isNovo) {
      setEditing(null);
      setForm(PACIENTE_EMPTY_FORM);
      initialSnapshot.current = serializeForm(PACIENTE_EMPTY_FORM);
      setError("");
      return;
    }
    if (!editIdParam) return;
    const found = list.find((x) => String(x.id) === editIdParam);
    if (found) {
      setEditing(found);
      const next = patientToForm(found);
      setForm(next);
      initialSnapshot.current = serializeForm(next);
      setError("");
      return;
    }
    let cancelled = false;
    ClinicaBelezaAPI.patients
      .get(Number(editIdParam))
      .then((fetched) => {
        if (!cancelled) {
          setEditing(fetched as Patient);
          const next = patientToForm(fetched as Patient);
          setForm(next);
          initialSnapshot.current = serializeForm(next);
          setError("");
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [isNovo, editIdParam, list]);

  useEffect(() => {
    if (!isFormView) return;
    ClinicaBelezaAPI.convenios
      .list({ all: 1 })
      .then((rows) => setConvenios(conveniosAtivos(Array.isArray(rows) ? rows : [])))
      .catch(() => setConvenios([]));
  }, [isFormView]);

  useEffect(() => {
    if (!isFormView) return;
    if (convenios.length === 0) return;
    const particular = findConvenioParticular(convenios);
    setForm((f) => {
      const atual = f.convenio === "" || f.convenio == null ? null : Number(f.convenio);
      if (atual && convenios.some((c) => c.id === atual)) return f;
      if (particular) return { ...f, convenio: particular.id };
      return { ...f, convenio: "" };
    });
  }, [isFormView, convenios]);

  const handleCepChange = (value: string) =>
    setForm((f) => ({ ...f, cep: formatCep(value) }));

  const handleBuscarCep = async () => {
    const cep = form.cep.replace(/\D/g, "");
    if (cep.length !== 8) {
      setError("Informe um CEP válido com 8 dígitos.");
      return;
    }
    setBuscarCepLoading(true);
    setError("");
    try {
      const endereco = await consultaCep(form.cep);
      if (endereco) {
        setForm((f) => ({
          ...f,
          logradouro: toUpperCase(endereco.logradouro),
          bairro: toUpperCase(endereco.bairro),
          cidade: toUpperCase(endereco.cidade),
          uf: endereco.uf.toUpperCase(),
        }));
      } else {
        setError("CEP não encontrado. Verifique o número ou tente novamente.");
      }
    } finally {
      setBuscarCepLoading(false);
    }
  };

  const validarFormulario = (): string | null => {
    if (!form.name.trim()) return "Nome é obrigatório.";
    const cpfDigits = apenasDigitos(form.cpf);
    if (cpfDigits && !cpfValido(form.cpf)) return "CPF inválido. Verifique os números digitados.";
    if (!telefoneValido(form.phone)) return "Telefone inválido. Informe DDD + número.";
    if (!emailValido(form.email)) return "E-mail inválido.";
    return null;
  };

  const avisarDuplicata = async (): Promise<boolean> => {
    const cpfDigits = apenasDigitos(form.cpf);
    const phoneDigits = apenasDigitos(form.phone);
    if (!cpfDigits && !phoneDigits) return true;
    try {
      const termo = cpfDigits || phoneDigits;
      const items = await ClinicaBelezaAPI.patients.list({
        search: termo,
        situacao: "ativos",
        page_size: 10,
      });
      const conflitos = items.filter((p) => {
        if (editing && p.id === editing.id) return false;
        const pCpf = apenasDigitos((p as Patient).cpf || "");
        const pPhone = apenasDigitos((p as { telefone?: string; phone?: string }).telefone || (p as { phone?: string }).phone || "");
        if (cpfDigits && pCpf && pCpf === cpfDigits) return true;
        if (phoneDigits && pPhone && pPhone === phoneDigits) return true;
        return false;
      });
      if (conflitos.length === 0) return true;
      const nomes = conflitos.map((p) => entityName(p as Patient)).filter(Boolean).join(", ");
      return confirm(
        `Possível cadastro duplicado encontrado (${nomes || "outro cliente"}). Os registros não serão mesclados. Deseja continuar mesmo assim?`,
      );
    } catch {
      return true;
    }
  };

  const save = async () => {
    const erroValidacao = validarFormulario();
    if (erroValidacao) {
      setError(erroValidacao);
      return;
    }
    const okDuplicata = await avisarDuplicata();
    if (!okDuplicata) return;

    setError("");
    const ativoAtual = editing ? entityActive(editing) : true;
    const body = applyTelefoneInternacionalPayload({
      name: form.name.trim(),
      phone: form.phone.trim() || null,
      email: form.email.trim() || null,
      cpf: form.cpf.trim() || null,
      birth_date: form.birth_date || null,
      sexo: form.sexo || "",
      address: montarEnderecoPaciente(form) || null,
      cidade: form.cidade.trim() || null,
      estado: form.uf.trim().toUpperCase() || null,
      notes: form.notes.trim() || null,
      active: ativoAtual,
      allow_whatsapp: form.allow_whatsapp,
      convenio: form.convenio ? Number(form.convenio) : null,
      foto_url: form.foto_url.trim() || null,
    });

    const result = await offlineSave(body, editing);
    if (!result.ok) {
      if (result.error) setError(result.error);
      return;
    }
    if (result.offline) toast.warning(result.message);
    initialSnapshot.current = serializeForm(form);
    voltarLista();
    load();
  };

  const [deleting, setDeleting] = useState(false);

  const deletePaciente = async () => {
    if (!editing) return;
    if (
      !confirm(
        "Arquivar este cliente? O histórico de atendimentos, prontuários e financeiro será preservado. Agendamentos futuros em aberto serão cancelados.",
      )
    ) {
      return;
    }
    setDeleting(true);
    setError("");
    try {
      const { default: apiClient } = await import("@/lib/api-client");
      const res = await apiClient.delete<{ message?: string }>(`/clinica-beleza/patients/${editing.id}/`);
      const msg = res.data?.message || "Cliente arquivado.";
      toast.success(msg);
      voltarLista();
      load();
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { error?: string } } })?.response?.data?.error;
      setError(msg || "Erro ao arquivar cliente.");
    } finally {
      setDeleting(false);
    }
  };

  const reativarPaciente = async () => {
    if (!editing) return;
    setDeleting(true);
    setError("");
    try {
      await ClinicaBelezaAPI.patients.reativar(editing.id);
      toast.success("Cliente reativado.");
      setEditing({ ...editing, is_active: true, active: true });
      load();
    } catch {
      setError("Erro ao reativar cliente.");
    } finally {
      setDeleting(false);
    }
  };

  return {
    editing,
    form,
    setForm,
    error,
    saving,
    deleting,
    dirty,
    convenios,
    buscarCepLoading,
    handleCepChange,
    handleBuscarCep,
    save,
    deletePaciente,
    reativarPaciente,
  };
}
