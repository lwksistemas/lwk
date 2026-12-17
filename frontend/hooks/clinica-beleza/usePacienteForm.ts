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
import type { AvisoDuplicidade } from "@/components/clinica-beleza/paciente-cadastro/PacienteDuplicidadeAviso";
import type { PacientePrevencao } from "@/lib/clinica-beleza-api/client-entities";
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
  const [avisoDuplicidade, setAvisoDuplicidade] = useState<AvisoDuplicidade | null>(null);
  const [exigirCpf, setExigirCpf] = useState(false);
  const [podeDispensarCpf, setPodeDispensarCpf] = useState(false);
  const [podeUnificar, setPodeUnificar] = useState(false);
  const [podeReverter, setPodeReverter] = useState(false);
  const avisoResolucao = useRef<((seguir: boolean) => void) | null>(null);
  const consultaVista = useRef("");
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
    const cpfSalvo = apenasDigitos(editing?.cpf || "");
    const igualAoSalvo = Boolean(editing) && cpfDigits === cpfSalvo;
    const dispensa = !editing && form.cpf_dispensa && podeDispensarCpf && form.cpf_dispensa_motivo.trim().length > 0;
    if (cpfDigits && !dispensa && !cpfValido(form.cpf) && !igualAoSalvo) {
      return "CPF inválido. Verifique os números digitados.";
    }
    if (!editing && exigirCpf && !cpfValido(form.cpf) && !dispensa) {
      return "Informe um CPF válido. A clínica exige CPF no cadastro de novos clientes.";
    }
    if (!editing && form.cpf_dispensa && podeDispensarCpf && !form.cpf_dispensa_motivo.trim()) {
      return "Informe o motivo para cadastrar sem CPF.";
    }
    if (!telefoneValido(form.phone)) return "Telefone inválido. Informe DDD + número.";
    if (!emailValido(form.email)) return "E-mail inválido.";
    return null;
  };

  const montarAviso = (data: PacientePrevencao): AvisoDuplicidade | null => {
    if (data.cpf) {
      const principal = data.cpf.situacao === "unificado";
      const cadastro = {
        paciente_id: principal ? data.cpf.principal_id : data.cpf.paciente_id,
        codigo: principal ? data.cpf.principal_codigo : data.cpf.codigo,
        nome: principal ? data.cpf.principal_nome : data.cpf.nome,
        situacao: data.cpf.situacao,
      };
      return {
        bloqueio: true,
        titulo: "CPF já cadastrado",
        texto: data.cpf.situacao === "arquivado"
          ? "Este CPF está em um cadastro arquivado. Consulte esse cadastro antes de criar outro."
          : "Já existe um cliente com este CPF nesta clínica. Não é possível criar outro cadastro.",
        cadastro,
        semelhantes: [],
      };
    }
    if (data.semelhantes.length === 0) return null;
    return {
      bloqueio: false,
      titulo: "Possível cliente já cadastrado",
      texto: "Encontramos um cadastro com informações semelhantes. Verifique se este cliente já está cadastrado antes de continuar. Telefone, nome ou e-mail iguais não impedem o cadastro.",
      cadastro: null,
      semelhantes: data.semelhantes,
    };
  };

  const consultarPrevencao = async () => {
    return ClinicaBelezaAPI.patients.prevencao({
      nome: form.name.trim(),
      telefone: form.phone.trim(),
      email: form.email.trim(),
      nascimento: form.birth_date || undefined,
      cpf: form.cpf_dispensa ? "" : form.cpf.trim(),
      exclude: editing?.id,
    });
  };

  const pedirDecisao = (aviso: AvisoDuplicidade) =>
    new Promise<boolean>((resolve) => {
      avisoResolucao.current = resolve;
      setAvisoDuplicidade(aviso);
    });

  const responderAviso = (seguir: boolean) => {
    setAvisoDuplicidade(null);
    avisoResolucao.current?.(seguir);
    avisoResolucao.current = null;
  };

  const abrirCadastroExistente = (id: number) => {
    responderAviso(false);
    const path = window.location.pathname.split("?")[0];
    window.location.assign(`${path}?id=${id}`);
  };

  useEffect(() => {
    if (!isFormView) return;
    let vivo = true;
    ClinicaBelezaAPI.patients.cadastroConfig.get()
      .then((config) => {
        if (vivo) setExigirCpf(Boolean(config.exigir_cpf_novos_clientes));
      })
      .catch(() => {
        if (vivo) setExigirCpf(false);
      });
    ClinicaBelezaAPI.me.get()
      .then((me) => {
        if (vivo) {
          setPodeDispensarCpf(Boolean(me.is_administrador));
          setPodeUnificar(Boolean(me.pode_unificar_cadastros));
          setPodeReverter(Boolean(me.pode_reverter_unificacao));
        }
      })
      .catch(() => {
        if (vivo) setPodeDispensarCpf(false);
      });
    return () => {
      vivo = false;
    };
  }, [isFormView]);

  useEffect(() => {
    if (!isFormView || editing) return;
    const chave = [
      form.name.trim(),
      apenasDigitos(form.phone),
      form.email.trim(),
      form.birth_date,
      form.cpf_dispensa ? "" : apenasDigitos(form.cpf),
      editing?.id || "",
    ].join("|");
    const temCpf = cpfValido(form.cpf) && !form.cpf_dispensa;
    const temContato = form.name.trim().split(/\s+/).length >= 2 && (apenasDigitos(form.phone).length >= 10 || form.email.includes("@") || Boolean(form.birth_date));
    if (!temCpf && !temContato) return;
    if (consultaVista.current === chave) return;
    const timer = window.setTimeout(async () => {
      try {
        const previa = await consultarPrevencao();
        const aviso = montarAviso(previa);
        if (!aviso) {
          consultaVista.current = chave;
          return;
        }
        consultaVista.current = chave;
        setAvisoDuplicidade((atual) => atual ?? aviso);
      } catch {
        /* a conferência na hora de salvar ainda impede o CPF repetido */
      }
    }, 600);
    return () => window.clearTimeout(timer);
  }, [isFormView, form.name, form.phone, form.email, form.birth_date, form.cpf, form.cpf_dispensa, editing?.id]);

  const save = async () => {
    const erroValidacao = validarFormulario();
    if (erroValidacao) {
      setError(erroValidacao);
      return;
    }
    try {
      const previa = await consultarPrevencao();
      const aviso = montarAviso(previa);
      if (aviso?.bloqueio) {
        await pedirDecisao(aviso);
        return;
      }
      if (aviso && !editing) {
        const seguir = await pedirDecisao(aviso);
        if (!seguir) return;
      }
    } catch {
      setError("Não foi possível conferir cadastros semelhantes. Tente novamente.");
      return;
    }

    setError("");
    const ativoAtual = editing ? entityActive(editing) : true;
    const body = applyTelefoneInternacionalPayload({
      name: form.name.trim(),
      phone: form.phone.trim() || null,
      email: form.email.trim() || null,
      cpf: !editing && form.cpf_dispensa ? null : form.cpf.trim() || null,
      cpf_dispensa_motivo: !editing && form.cpf_dispensa ? form.cpf_dispensa_motivo.trim() : undefined,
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
    avisoDuplicidade,
    exigirCpf,
    podeDispensarCpf,
    podeUnificar,
    podeReverter,
    abrirCadastroExistente,
    continuarAviso: () => responderAviso(true),
    fecharAviso: () => responderAviso(false),
  };
}
