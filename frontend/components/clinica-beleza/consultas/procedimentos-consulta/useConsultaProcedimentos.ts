import { useCallback, useEffect, useMemo, useState } from "react";
import { clinicaBelezaFetch } from "@/lib/clinica-beleza-api";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api";
import type { Consulta, ConsultaProcedimento } from "../consultas-types";
import type { AppointmentProcedureItem, ProcedureOption } from "./procedimentos-consulta-types";
import {
  avisoTermoProcedimentoAdicionado,
  extractProcedimentosConsultaError,
  mapProcedimentosFromConsulta,
  normalizarCatalogoProcedimentos,
} from "./procedimentos-consulta-utils";

export function useConsultaProcedimentos({
  consultaId,
  procedimentosIniciais = [],
  onChanged,
}: {
  consultaId: number;
  procedimentosIniciais?: ConsultaProcedimento[];
  onChanged?: (consulta?: Partial<Consulta>) => void;
}) {
  const [itens, setItens] = useState<AppointmentProcedureItem[]>([]);
  const [catalogo, setCatalogo] = useState<ProcedureOption[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [showAddForm, setShowAddForm] = useState(false);
  const [showManageList, setShowManageList] = useState(false);
  const [procedureId, setProcedureId] = useState<number | "">("");
  const [equipamentoId, setEquipamentoId] = useState<number | "">("");
  const [maquinas, setMaquinas] = useState<{ id: number; nome: string; numero_serie: string }[]>([]);
  const [erro, setErro] = useState("");
  const [avisoTermo, setAvisoTermo] = useState("");

  const carregar = useCallback(async () => {
    setLoading(true);
    setErro("");
    try {
      const [lista, procs] = await Promise.all([
        ClinicaBelezaAPI.consultas.procedimentos.list(consultaId),
        ClinicaBelezaAPI.procedures.list({ active: true, all: 1 }),
      ]);
      setItens(Array.isArray(lista) ? lista : mapProcedimentosFromConsulta(procedimentosIniciais));
      setCatalogo(normalizarCatalogoProcedimentos(procs as { id: number; nome?: string; name?: string; categoria?: string; category?: string }[]));
    } catch {
      setItens(mapProcedimentosFromConsulta(procedimentosIniciais));
      setErro("Erro ao carregar procedimentos.");
    } finally {
      setLoading(false);
    }
  }, [consultaId, procedimentosIniciais]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  const idsJaAdicionados = useMemo(() => new Set(itens.map((i) => i.procedure)), [itens]);
  const opcoesDisponiveis = useMemo(
    () => catalogo.filter((p) => !idsJaAdicionados.has(p.id)),
    [catalogo, idsJaAdicionados],
  );

  const podeAdicionar = !loading && opcoesDisponiveis.length > 0;

  const toggleManageList = () => {
    setShowManageList((v) => !v);
    setShowAddForm(false);
  };

  const abrirAddForm = () => {
    setShowAddForm((v) => !v);
    setShowManageList(false);
    setErro("");
    setAvisoTermo("");
  };

  const fecharAddForm = () => {
    setShowAddForm(false);
    setProcedureId("");
    setEquipamentoId("");
    setMaquinas([]);
    setErro("");
  };

  const escolherProcedimento = (id: number | "") => {
    setProcedureId(id);
    setEquipamentoId("");
    if (!id) {
      setMaquinas([]);
      return;
    }
    void clinicaBelezaFetch(`/estoque/equipamentos/compativeis/?procedimento=${id}`)
      .then((res) => res.json())
      .then((data) => setMaquinas(Array.isArray(data) ? data : []))
      .catch(() => setMaquinas([]));
  };

  const adicionar = async () => {
    if (!procedureId) {
      setErro("Selecione um procedimento.");
      return;
    }
    setSaving(true);
    setErro("");
    setAvisoTermo("");
    const procId = Number(procedureId);
    try {
      if (maquinas.length > 1 && !equipamentoId) {
        setErro("Há mais de uma máquina disponível. Selecione qual foi utilizada.");
        setSaving(false);
        return;
      }
      const res = await ClinicaBelezaAPI.consultas.procedimentos.add(consultaId, procId, equipamentoId ? Number(equipamentoId) : undefined);
      const lista = await ClinicaBelezaAPI.consultas.procedimentos.list(consultaId);
      setItens(Array.isArray(lista) ? lista : []);
      setProcedureId("");
      setShowAddForm(false);
      setShowManageList(false);
      onChanged?.(res.consulta);
      setAvisoTermo(avisoTermoProcedimentoAdicionado(res.consulta, procId));
    } catch (e: unknown) {
      setErro(extractProcedimentosConsultaError(e, "Erro ao adicionar procedimento."));
    } finally {
      setSaving(false);
    }
  };

  const remover = async (item: AppointmentProcedureItem) => {
    if (!confirm(`Remover "${item.procedure_name}" deste atendimento?`)) return;
    setSaving(true);
    setErro("");
    try {
      await ClinicaBelezaAPI.consultas.procedimentos.remove(consultaId, item.id);
      const lista = await ClinicaBelezaAPI.consultas.procedimentos.list(consultaId);
      const fresh = await ClinicaBelezaAPI.consultas.get(consultaId);
      setItens(Array.isArray(lista) ? lista : []);
      onChanged?.(fresh);
      if ((Array.isArray(lista) ? lista : []).length === 0) setShowManageList(false);
    } catch (e: unknown) {
      setErro(extractProcedimentosConsultaError(e, "Erro ao remover procedimento."));
    } finally {
      setSaving(false);
    }
  };

  return {
    itens,
    loading,
    saving,
    showAddForm,
    showManageList,
    procedureId,
    equipamentoId,
    maquinas,
    erro,
    avisoTermo,
    opcoesDisponiveis,
    podeAdicionar,
    setProcedureId: escolherProcedimento,
    setEquipamentoId,
    toggleManageList,
    abrirAddForm,
    fecharAddForm,
    adicionar,
    remover,
  };
}
