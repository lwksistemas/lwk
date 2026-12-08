"use client";

import { ClinicaBelezaPanel } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ESTOQUE_INPUT_CLASS } from "@/components/clinica-beleza/estoque/estoque-types";
import { MODALIDADES, comoFunciona, periodosDa, rotuloUnidade, usaDisparo, usaValorFixo } from "./equipamento-locacao";

const SECTION = "text-sm font-semibold text-[var(--cb-primary,#8B3D52)] mb-3";
const LABEL = "block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1";

export interface FichaEquipamento {
  nome: string;
  propriedade: "proprio" | "alugado" | "comodato" | "emprestado";
  marca: string;
  modelo: string;
  numero_serie: string;
  registro_anvisa: string;
  proprietario_nome: string;
  proprietario_documento: string;
  data_entrada: string;
  previsao_devolucao: string;
  valor: string;
  situacao: string;
  fornecedor_id: number | "";
  numero_nota: string;
  numero_remessa: string;
  numero_contrato: string;
  chave_nfe: string;
  observacoes: string;
  modalidade: string;
  periodo: string;
  valor_fixo: string;
  minimo_disparos: string;
  valor_disparo: string;
  valor_disparo_abaixo: string;
  valor_hora: string;
  valor_utilizacao: string;
  observacoes_locacao: string;
}

export interface OpcaoVinculo {
  id: number;
  nome: string;
  slug?: string;
  categoria?: string;
}

interface Anexo {
  id: number;
  nome: string;
  tipo: string;
  arquivo: string;
}

export function EquipamentoFichaForm({
  form,
  setForm,
  leitura,
  exigeAnvisa,
  setExigeAnvisa,
  fornecedores,
  foto,
  onFoto,
  onRemoverFoto,
  anexos,
  onAnexar,
  onRemoverAnexo,
  categorias,
  procedimentos,
  categoriasIds,
  setCategoriasIds,
  procedimentosIds,
  setProcedimentosIds,
  modoVinculo,
  setModoVinculo,
  gerenciando,
  setGerenciando,
}: {
  form: FichaEquipamento;
  setForm: (form: FichaEquipamento) => void;
  leitura: boolean;
  exigeAnvisa: boolean;
  setExigeAnvisa: (valor: boolean) => void;
  fornecedores: { id: number; nome: string }[];
  foto: string;
  onFoto: (arquivo: File) => void;
  onRemoverFoto: () => void;
  anexos: Anexo[];
  onAnexar: (arquivo: File, tipo: string) => void;
  onRemoverAnexo: (id: number) => void;
  categorias: OpcaoVinculo[];
  procedimentos: OpcaoVinculo[];
  categoriasIds: number[];
  setCategoriasIds: (ids: number[]) => void;
  procedimentosIds: number[];
  setProcedimentosIds: (ids: number[]) => void;
  modoVinculo: "categoria" | "individual";
  setModoVinculo: (modo: "categoria" | "individual") => void;
  gerenciando: boolean;
  setGerenciando: (valor: boolean) => void;
}) {
  const terceiro = form.propriedade !== "proprio";
  const alugado = form.propriedade === "alugado";
  const situacoes = situacoesDa(form.propriedade);
  const unidade = rotuloUnidade(form.periodo || "diario");
  const vinculados = procedimentos.filter((item) => procedimentosIds.includes(item.id) || categorias.some((categoria) => categoriasIds.includes(categoria.id) && mesmaCategoria(item.categoria, categoria)));
  const unicos = new Map(vinculados.map((item) => [item.id, item]));

  return (
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
      <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
        <p className={SECTION}>Identificação</p>
        <div className="flex gap-4">
          <div className="flex-1 space-y-3">
            <label className={LABEL}>Nome *
              <input required disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.nome} onChange={(e) => setForm({ ...form, nome: e.target.value })} />
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label className={LABEL}>Marca
                <input disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.marca} onChange={(e) => setForm({ ...form, marca: e.target.value })} />
              </label>
              <label className={LABEL}>Modelo
                <input disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.modelo} onChange={(e) => setForm({ ...form, modelo: e.target.value })} />
              </label>
            </div>
            <label className={LABEL}>Número de série
              <input disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.numero_serie} onChange={(e) => setForm({ ...form, numero_serie: e.target.value })} />
            </label>
          </div>
          <div className="w-28 shrink-0 space-y-2">
            <div className="h-28 rounded-xl border border-dashed border-gray-300 dark:border-neutral-600 bg-gray-50 dark:bg-neutral-800 overflow-hidden flex items-center justify-center">
              {foto ? <img src={foto} alt="" className="h-full w-full object-contain" /> : <span className="text-[11px] text-gray-400 text-center px-2">Foto opcional</span>}
            </div>
            {!leitura ? (
              <div className="space-y-1">
                <label className="block text-center text-xs text-[var(--cb-primary,#8B3D52)] cursor-pointer">
                  {foto ? "Alterar foto" : "Importar foto"}
                  <input type="file" accept="image/*" className="hidden" onChange={(e) => e.target.files?.[0] && onFoto(e.target.files[0])} />
                </label>
                {foto ? <button type="button" className="block w-full text-xs text-gray-500" onClick={onRemoverFoto}>Remover</button> : null}
              </div>
            ) : null}
          </div>
        </div>
        <label className="inline-flex items-center gap-2 text-sm text-gray-700 dark:text-gray-300">
          <input type="checkbox" disabled={leitura} checked={exigeAnvisa} onChange={(e) => { setExigeAnvisa(e.target.checked); if (!e.target.checked) setForm({ ...form, registro_anvisa: "" }); }} />
          Este equipamento exige registro Anvisa
        </label>
        {exigeAnvisa ? (
          <label className={LABEL}>Registro Anvisa
            <input disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.registro_anvisa} onChange={(e) => setForm({ ...form, registro_anvisa: e.target.value })} />
          </label>
        ) : null}
      </ClinicaBelezaPanel>

      <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
        <p className={SECTION}>Propriedade e situação</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label className={LABEL}>Propriedade
            <select disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.propriedade} onChange={(e) => setForm({ ...form, propriedade: e.target.value as FichaEquipamento["propriedade"], situacao: "disponivel" })}>
              <option value="proprio">Próprio da clínica</option>
              <option value="alugado">Alugado</option>
              <option value="comodato">Comodato</option>
              <option value="emprestado">Emprestado</option>
            </select>
          </label>
          <label className={LABEL}>Situação
            <select disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.situacao} onChange={(e) => setForm({ ...form, situacao: e.target.value })}>
              {situacoes.map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo}</option>)}
            </select>
          </label>
        </div>
        <label className={LABEL}>{form.propriedade === "proprio" ? "Fornecedor" : "Fornecedor / proprietário"}
          <select disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.fornecedor_id} onChange={(e) => setForm({ ...form, fornecedor_id: e.target.value ? Number(e.target.value) : "" })}>
            <option value="">Escolha o fornecedor</option>
            {fornecedores.map((fornecedor) => <option key={fornecedor.id} value={fornecedor.id}>{fornecedor.nome}</option>)}
          </select>
        </label>
        {form.propriedade === "proprio" ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className={LABEL}>Data de aquisição
              <input type="date" disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.data_entrada} onChange={(e) => setForm({ ...form, data_entrada: e.target.value })} />
            </label>
            <label className={LABEL}>Valor de aquisição
              <input inputMode="decimal" disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.valor} onChange={(e) => setForm({ ...form, valor: e.target.value })} />
            </label>
          </div>
        ) : (
          <>
            <label className={LABEL}>Nome do proprietário, se não estiver no fornecedor
              <input disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.proprietario_nome} onChange={(e) => setForm({ ...form, proprietario_nome: e.target.value })} />
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label className={LABEL}>Data de início
                <input type="date" disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.data_entrada} onChange={(e) => setForm({ ...form, data_entrada: e.target.value })} />
              </label>
              <label className={LABEL}>Previsão de devolução
                <input type="date" disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.previsao_devolucao} onChange={(e) => setForm({ ...form, previsao_devolucao: e.target.value })} />
              </label>
            </div>
          </>
        )}
      </ClinicaBelezaPanel>

      {alugado ? (
        <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
          <p className={SECTION}>Condições da locação</p>
          <label className={LABEL}>Modalidade da locação
            <select disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.modalidade} onChange={(e) => {
              const modalidade = e.target.value;
              const periodos = periodosDa(modalidade);
              setForm({ ...form, modalidade, periodo: periodos.some(([valor]) => valor === form.periodo) ? form.periodo : periodos[0][0] });
            }}>
              <option value="">Escolha a modalidade</option>
              {MODALIDADES.map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo}</option>)}
            </select>
          </label>
          {form.modalidade ? (
            <label className={LABEL}>Período de cobrança
              <select disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.periodo} onChange={(e) => setForm({ ...form, periodo: e.target.value })}>
                {periodosDa(form.modalidade).map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo}</option>)}
              </select>
            </label>
          ) : null}
          {usaValorFixo(form.modalidade) ? (
            <label className={LABEL}>Valor da {unidade}
              <input inputMode="decimal" disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.valor_fixo} onChange={(e) => setForm({ ...form, valor_fixo: e.target.value })} />
            </label>
          ) : null}
          {form.modalidade === "por_hora" ? (
            <label className={LABEL}>Valor da hora
              <input inputMode="decimal" disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.valor_hora} onChange={(e) => setForm({ ...form, valor_hora: e.target.value })} />
            </label>
          ) : null}
          {form.modalidade === "por_utilizacao" ? (
            <label className={LABEL}>Valor por utilização
              <input inputMode="decimal" disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.valor_utilizacao} onChange={(e) => setForm({ ...form, valor_utilizacao: e.target.value })} />
            </label>
          ) : null}
          {form.modalidade === "disparo_isencao" ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label className={LABEL}>Mínimo para isenção
                <input inputMode="numeric" disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.minimo_disparos} onChange={(e) => setForm({ ...form, minimo_disparos: e.target.value })} />
              </label>
              <label className={LABEL}>Valor por disparo abaixo do mínimo
                <input inputMode="decimal" disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.valor_disparo_abaixo} onChange={(e) => setForm({ ...form, valor_disparo_abaixo: e.target.value })} />
              </label>
              <label className={LABEL}>Valor por disparo a partir do mínimo
                <input inputMode="decimal" disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.valor_disparo} onChange={(e) => setForm({ ...form, valor_disparo: e.target.value })} />
              </label>
            </div>
          ) : null}
          {usaDisparo(form.modalidade) && form.modalidade !== "disparo_isencao" ? (
            <label className={LABEL}>Valor por disparo
              <input inputMode="decimal" disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.valor_disparo} onChange={(e) => setForm({ ...form, valor_disparo: e.target.value })} />
            </label>
          ) : null}
          {form.modalidade === "disparo_isencao" ? (
            <div className="rounded-xl border border-violet-200 bg-violet-50 dark:bg-violet-950/30 dark:border-violet-900 p-3 text-sm text-violet-950 dark:text-violet-100 space-y-1">
              <p className="font-medium">Como funciona</p>
              {comoFunciona(form.valor_fixo, form.minimo_disparos, form.valor_disparo_abaixo, form.valor_disparo, form.periodo).map((linha) => <p key={linha}>{linha}</p>)}
            </div>
          ) : null}
          <label className={LABEL}>Observações desta locação
            <textarea disabled={leitura} rows={2} className={ESTOQUE_INPUT_CLASS} value={form.observacoes_locacao} onChange={(e) => setForm({ ...form, observacoes_locacao: e.target.value })} />
          </label>
        </ClinicaBelezaPanel>
      ) : <div />}

      <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
        <p className={SECTION}>Vincular aos procedimentos</p>
        <p className="text-xs text-gray-500">Os atendimentos desses procedimentos poderão identificar esta máquina.</p>
        <div className="flex flex-wrap gap-4 text-sm">
          <label className="inline-flex items-center gap-2"><input type="radio" disabled={leitura} checked={modoVinculo === "categoria"} onChange={() => setModoVinculo("categoria")} />Vincular por categoria</label>
          <label className="inline-flex items-center gap-2"><input type="radio" disabled={leitura} checked={modoVinculo === "individual"} onChange={() => setModoVinculo("individual")} />Vincular procedimentos individualmente</label>
        </div>
        {modoVinculo === "categoria" ? (
          <label className={LABEL}>Categoria de procedimentos
            <select disabled={leitura} className={ESTOQUE_INPUT_CLASS} value="" onChange={(e) => {
              const id = Number(e.target.value);
              if (id && !categoriasIds.includes(id)) setCategoriasIds([...categoriasIds, id]);
            }}>
              <option value="">Escolha a categoria</option>
              {categorias.map((item) => <option key={item.id} value={item.id}>{item.nome}</option>)}
            </select>
          </label>
        ) : (
          <label className={LABEL}>Procedimento
            <select disabled={leitura} className={ESTOQUE_INPUT_CLASS} value="" onChange={(e) => {
              const id = Number(e.target.value);
              if (id && !procedimentosIds.includes(id)) setProcedimentosIds([...procedimentosIds, id]);
            }}>
              <option value="">Pesquise e escolha o procedimento</option>
              {procedimentos.map((item) => <option key={item.id} value={item.id}>{item.nome}</option>)}
            </select>
          </label>
        )}
        <div className="flex items-center justify-between rounded-lg bg-emerald-50 dark:bg-emerald-950/30 px-3 py-2 text-sm">
          <span>{unicos.size} procedimento{unicos.size === 1 ? "" : "s"} vinculado{unicos.size === 1 ? "" : "s"}</span>
          <button type="button" className="text-[var(--cb-primary,#8B3D52)]" onClick={() => setGerenciando(!gerenciando)}>Gerenciar procedimentos</button>
        </div>
        {gerenciando ? (
          <ul className="text-sm space-y-1 max-h-40 overflow-auto">
            {[...unicos.values()].map((item) => (
              <li key={item.id} className="flex justify-between gap-2">
                <span>{item.nome}</span>
                {!leitura && procedimentosIds.includes(item.id) ? (
                  <button type="button" className="text-xs text-gray-500" onClick={() => setProcedimentosIds(procedimentosIds.filter((id) => id !== item.id))}>Remover</button>
                ) : null}
              </li>
            ))}
            {categoriasIds.map((id) => {
              const categoria = categorias.find((item) => item.id === id);
              if (!categoria || leitura) return null;
              return <li key={`cat-${id}`}><button type="button" className="text-xs text-gray-500" onClick={() => setCategoriasIds(categoriasIds.filter((atual) => atual !== id))}>Remover categoria {categoria.nome}</button></li>;
            })}
          </ul>
        ) : null}
      </ClinicaBelezaPanel>

      <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
        <p className={SECTION}>Documentação</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label className={LABEL}>Número da nota fiscal
            <input disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.numero_nota} onChange={(e) => setForm({ ...form, numero_nota: e.target.value })} />
          </label>
          <label className={LABEL}>Chave da NF-e
            <input disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.chave_nfe} onChange={(e) => setForm({ ...form, chave_nfe: e.target.value })} />
          </label>
          {terceiro ? (
            <>
              <label className={LABEL}>Documento de remessa
                <input disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.numero_remessa} onChange={(e) => setForm({ ...form, numero_remessa: e.target.value })} />
              </label>
              <label className={LABEL}>Número do contrato
                <input disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.numero_contrato} onChange={(e) => setForm({ ...form, numero_contrato: e.target.value })} />
              </label>
            </>
          ) : null}
        </div>
        <div className="space-y-1 text-sm">
          {anexos.map((anexo) => (
            <div key={anexo.id} className="flex items-center justify-between gap-2">
              <a className="underline truncate" href={anexo.arquivo} target="_blank" rel="noreferrer">{anexo.nome}</a>
              {!leitura ? <button type="button" className="text-xs text-red-600" onClick={() => onRemoverAnexo(anexo.id)}>Remover</button> : null}
            </div>
          ))}
          {!leitura ? (
            <label className="inline-flex text-sm text-[var(--cb-primary,#8B3D52)] cursor-pointer">
              Adicionar anexo
              <input type="file" className="hidden" onChange={(e) => e.target.files?.[0] && onAnexar(e.target.files[0], "outro")} />
            </label>
          ) : <p className="text-xs text-gray-500">Salve o equipamento para anexar a nota e o contrato.</p>}
        </div>
      </ClinicaBelezaPanel>

      <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
        <p className={SECTION}>Observações</p>
        <textarea disabled={leitura} rows={4} className={ESTOQUE_INPUT_CLASS} value={form.observacoes} onChange={(e) => setForm({ ...form, observacoes: e.target.value })} placeholder="Informações complementares sobre o equipamento" />
      </ClinicaBelezaPanel>
    </div>
  );
}

function situacoesDa(propriedade: string): [string, string][] {
  const base: [string, string][] = [
    ["disponivel", "Disponível"],
    ["em_uso", "Em uso"],
    ["manutencao", "Em manutenção"],
    ["indisponivel", "Indisponível"],
  ];
  if (propriedade === "proprio") return [...base, ["baixado", "Baixado"]];
  return [...base, ["a_devolver", "A devolver"], ["devolvido", "Devolvido"]];
}

function mesmaCategoria(categoriaProcedimento: string | undefined, categoria: OpcaoVinculo): boolean {
  const texto = (categoriaProcedimento || "").trim().toLowerCase();
  return texto === (categoria.slug || "").toLowerCase() || texto === categoria.nome.trim().toLowerCase();
}
