"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { Package } from "lucide-react";
import { ClinicaBelezaPageContent } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { clinicaBelezaFetch } from "@/lib/clinica-beleza-api";

type Propriedade = "proprio" | "alugado" | "comodato" | "emprestado";

interface Equipamento {
  id: number;
  nome: string;
  propriedade: Propriedade;
  marca: string;
  modelo: string;
  numero_serie: string;
  proprietario_nome: string;
  proprietario_documento: string;
  data_entrada: string | null;
  previsao_devolucao: string | null;
  data_devolucao: string | null;
  valor: string;
  modalidade_locacao: string;
  situacao: string;
  numero_nota: string;
  observacoes: string;
  de_terceiro: boolean;
  usos: { id: number; consulta_id: number | null; inicio: string | null; observacao: string }[];
}

const VAZIO = {
  nome: "",
  propriedade: "proprio" as Propriedade,
  marca: "",
  modelo: "",
  numero_serie: "",
  proprietario_nome: "",
  proprietario_documento: "",
  data_entrada: "",
  previsao_devolucao: "",
  valor: "",
  modalidade_locacao: "",
  situacao: "em_uso",
  numero_nota: "",
  observacoes: "",
};

const campo = "w-full px-2.5 py-1.5 rounded-lg border border-gray-300 dark:border-neutral-600 bg-white dark:bg-neutral-800 text-sm";

export function EstoqueEquipamentosPageContent() {
  const slug = useParams().slug as string;
  const router = useRouter();
  const basePath = useMemo(() => `/loja/${slug}/clinica-beleza/estoque`, [slug]);
  const [lista, setLista] = useState<Equipamento[]>([]);
  const [form, setForm] = useState(VAZIO);
  const [editando, setEditando] = useState<Equipamento | null>(null);
  const [erro, setErro] = useState("");
  const [aviso, setAviso] = useState("");
  const terceiro = form.propriedade !== "proprio";

  const carregar = useCallback(async () => {
    const res = await clinicaBelezaFetch("/estoque/equipamentos/");
    const data = await res.json();
    if (res.ok && Array.isArray(data)) setLista(data);
  }, []);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  const abrir = (item: Equipamento) => {
    setEditando(item);
    setForm({
      nome: item.nome,
      propriedade: item.propriedade,
      marca: item.marca,
      modelo: item.modelo,
      numero_serie: item.numero_serie,
      proprietario_nome: item.proprietario_nome,
      proprietario_documento: item.proprietario_documento,
      data_entrada: item.data_entrada || "",
      previsao_devolucao: item.previsao_devolucao || "",
      valor: item.valor,
      modalidade_locacao: item.modalidade_locacao,
      situacao: item.situacao,
      numero_nota: item.numero_nota,
      observacoes: item.observacoes,
    });
    setErro("");
    setAviso("");
  };

  const salvar = async () => {
    setErro("");
    const res = await clinicaBelezaFetch(editando ? `/estoque/equipamentos/${editando.id}/` : "/estoque/equipamentos/", {
      method: editando ? "PUT" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(form),
    });
    const data = await res.json();
    if (!res.ok) {
      setErro(data.error || "Não foi possível salvar.");
      return;
    }
    setEditando(data);
    setAviso("Ficha salva. O estoque de consumo não foi alterado.");
    void carregar();
  };

  const devolver = async () => {
    if (!editando) return;
    const res = await clinicaBelezaFetch(`/estoque/equipamentos/${editando.id}/devolver/`, { method: "POST" });
    const data = await res.json();
    if (!res.ok) {
      setErro(data.error || "Não foi possível registrar a devolução.");
      return;
    }
    abrir(data);
    setAviso("Devolução registrada, sem baixa de estoque.");
    void carregar();
  };

  const lancarLocacao = async () => {
    if (!editando) return;
    const competencia = (form.data_entrada || new Date().toISOString().slice(0, 10)).slice(0, 7);
    const res = await clinicaBelezaFetch(`/estoque/equipamentos/${editando.id}/locacao/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ competencia, vencimento: form.data_entrada || new Date().toISOString().slice(0, 10) }),
    });
    const data = await res.json();
    if (!res.ok) {
      setErro(data.error || "Não foi possível lançar a locação.");
      return;
    }
    setAviso(data.ja_existia ? "Essa locação já estava nas contas a pagar." : "Locação lançada nas contas a pagar.");
  };

  const anexar = async (arquivo: File) => {
    if (!editando) return;
    const body = new FormData();
    body.append("arquivo", arquivo);
    body.append("tipo", "contrato");
    const res = await clinicaBelezaFetch(`/estoque/equipamentos/${editando.id}/anexos/`, { method: "POST", body });
    if (!res.ok) {
      const data = await res.json();
      setErro(data.error || "Não foi possível anexar.");
      return;
    }
    setAviso("Anexo guardado na ficha.");
    void carregar();
  };

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title="Equipamentos"
        subtitle="Próprio, alugado, comodato e emprestado"
        icon={Package}
        onBack={() => router.push(basePath)}
        newLabel="Nova ficha"
        onNew={() => {
          setEditando(null);
          setForm(VAZIO);
          setErro("");
          setAviso("");
        }}
      />
      <ClinicaBelezaPageContent>
        <div className="grid grid-cols-1 lg:grid-cols-[18rem_minmax(0,1fr)] gap-4">
          <ul className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 divide-y divide-gray-100 dark:divide-neutral-800">
            {lista.length === 0 ? <li className="p-4 text-sm text-gray-500">Nenhuma ficha ainda.</li> : null}
            {lista.map((item) => (
              <li key={item.id}>
                <button type="button" className="w-full text-left px-3 py-2 text-sm hover:bg-gray-50 dark:hover:bg-neutral-800" onClick={() => abrir(item)}>
                  <span className="block font-medium text-gray-900 dark:text-gray-100">{item.nome}</span>
                  <span className="text-xs text-gray-500">{item.propriedade} · {item.situacao}</span>
                </button>
              </li>
            ))}
          </ul>
          <form
            className="rounded-xl border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 p-4 space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              void salvar();
            }}
          >
            <label className="block text-sm">Nome
              <input className={campo} value={form.nome} onChange={(e) => setForm({ ...form, nome: e.target.value })} required />
            </label>
            <label className="block text-sm">Propriedade
              <select className={campo} value={form.propriedade} onChange={(e) => setForm({ ...form, propriedade: e.target.value as Propriedade })}>
                <option value="proprio">Próprio da clínica</option>
                <option value="alugado">Alugado / locado</option>
                <option value="comodato">Comodato</option>
                <option value="emprestado">Emprestado</option>
              </select>
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label className="block text-sm">Marca<input className={campo} value={form.marca} onChange={(e) => setForm({ ...form, marca: e.target.value })} /></label>
              <label className="block text-sm">Modelo<input className={campo} value={form.modelo} onChange={(e) => setForm({ ...form, modelo: e.target.value })} /></label>
              <label className="block text-sm">Número de série<input className={campo} value={form.numero_serie} onChange={(e) => setForm({ ...form, numero_serie: e.target.value })} /></label>
              <label className="block text-sm">Proprietário ou fornecedor<input className={campo} value={form.proprietario_nome} onChange={(e) => setForm({ ...form, proprietario_nome: e.target.value })} /></label>
              <label className="block text-sm">Documento<input className={campo} value={form.proprietario_documento} onChange={(e) => setForm({ ...form, proprietario_documento: e.target.value })} /></label>
              <label className="block text-sm">Aquisição ou entrada<input type="date" className={campo} value={form.data_entrada} onChange={(e) => setForm({ ...form, data_entrada: e.target.value })} /></label>
            </div>
            {terceiro ? (
              <label className="block text-sm">Previsão de devolução
                <input type="date" className={campo} value={form.previsao_devolucao} onChange={(e) => setForm({ ...form, previsao_devolucao: e.target.value })} />
              </label>
            ) : null}
            {form.propriedade === "proprio" || form.propriedade === "alugado" ? (
              <label className="block text-sm">{form.propriedade === "alugado" ? "Valor da locação" : "Valor de aquisição"}
                <input className={campo} inputMode="decimal" value={form.valor} onChange={(e) => setForm({ ...form, valor: e.target.value })} />
              </label>
            ) : null}
            {form.propriedade === "alugado" ? (
              <label className="block text-sm">Modalidade da locação
                <select className={campo} value={form.modalidade_locacao} onChange={(e) => setForm({ ...form, modalidade_locacao: e.target.value })}>
                  <option value="">Escolha</option>
                  <option value="mensal">Mensal</option>
                  <option value="periodo">Por período</option>
                  <option value="por_uso">Por uso</option>
                </select>
              </label>
            ) : null}
            <label className="block text-sm">Situação
              <select className={campo} value={form.situacao} onChange={(e) => setForm({ ...form, situacao: e.target.value })}>
                <option value="em_uso">Em uso</option>
                <option value="manutencao">Em manutenção</option>
                <option value="a_devolver">A devolver</option>
                <option value="devolvido">Devolvido</option>
                <option value="baixado">Baixado</option>
              </select>
            </label>
            <label className="block text-sm">Nota<input className={campo} value={form.numero_nota} onChange={(e) => setForm({ ...form, numero_nota: e.target.value })} /></label>
            <label className="block text-sm">Observações
              <textarea className={campo} rows={3} value={form.observacoes} onChange={(e) => setForm({ ...form, observacoes: e.target.value })} />
            </label>
            {editando ? (
              <label className="block text-sm">Contrato ou anexo
                <input className="block mt-1 text-sm" type="file" onChange={(e) => e.target.files?.[0] && void anexar(e.target.files[0])} />
              </label>
            ) : null}
            {erro ? <p className="text-sm text-red-600">{erro}</p> : null}
            {aviso ? <p className="text-sm text-gray-600 dark:text-gray-300">{aviso}</p> : null}
            <div className="flex flex-wrap gap-2">
              <button type="submit" className="px-3 py-1.5 rounded-lg text-sm text-white" style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}>Salvar</button>
              {editando && terceiro ? <button type="button" className="px-3 py-1.5 rounded-lg text-sm border" onClick={() => void devolver()}>Registrar devolução</button> : null}
              {editando && form.propriedade === "alugado" ? <button type="button" className="px-3 py-1.5 rounded-lg text-sm border" onClick={() => void lancarLocacao()}>Lançar locação</button> : null}
            </div>
            {editando?.usos?.length ? (
              <div className="text-sm">
                <p className="font-medium">Usos no atendimento</p>
                <ul className="mt-1 space-y-1 text-gray-600 dark:text-gray-300">
                  {editando.usos.map((uso) => (
                    <li key={uso.id}>{uso.inicio?.slice(0, 16).replace("T", " ")} · consulta {uso.consulta_id || "—"}</li>
                  ))}
                </ul>
              </div>
            ) : null}
          </form>
        </div>
      </ClinicaBelezaPageContent>
    </>
  );
}
