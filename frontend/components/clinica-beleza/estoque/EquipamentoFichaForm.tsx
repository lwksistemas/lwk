"use client";

import { useEffect, useState } from "react";
import { Cpu } from "lucide-react";
import { ClinicaBelezaPanel } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ESTOQUE_INPUT_CLASS } from "@/components/clinica-beleza/estoque/estoque-types";
import { MODALIDADES, dataFimContratada, explicacaoModalidade, mascaraMoeda, periodosDa, rotuloQuantidade, rotuloUnidade, usaDisparo, usaValorFixo } from "./equipamento-locacao";

function fotoCarregavel(src?: string): boolean {
  return Boolean(src && (src.startsWith("https://") || src.startsWith("http://") || src.startsWith("blob:") || src.startsWith("data:")));
}

export function FotoEquipamento({ src, tamanho = "lista" }: { src?: string; tamanho?: "lista" | "ficha" }) {
  const [falhou, setFalhou] = useState(false);
  useEffect(() => setFalhou(false), [src]);
  const ficha = tamanho === "ficha";
  const caixa = ficha
    ? "h-full w-full"
    : "h-10 w-10 min-h-10 min-w-10 shrink-0";
  if (fotoCarregavel(src) && !falhou) {
    return (
      <img
        src={src}
        alt=""
        style={ficha ? undefined : { width: 40, height: 40 }}
        className={`${caixa} rounded bg-gray-50 ${ficha ? "object-contain" : "object-cover"}`}
        onError={() => setFalhou(true)}
      />
    );
  }
  return (
    <span style={ficha ? undefined : { width: 40, height: 40 }} className={`${caixa} rounded bg-gray-100 dark:bg-neutral-800 inline-flex items-center justify-center text-gray-400`} aria-hidden>
      <Cpu size={ficha ? 28 : 18} />
    </span>
  );
}

const SECTION = "text-lg font-bold text-[var(--cb-primary,#8B3D52)] mb-3";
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
  quantidade: string;
  data_fim: string;
  horario_inicio: string;
  horario_encerramento: string;
  motivo_prorrogacao: string;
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
  locacao_id?: number | null;
  pendente?: boolean;
}

export function EquipamentoFichaForm({
  form,
  setForm,
  leitura,
  locacaoTravada = false,
  exigeAnvisa,
  setExigeAnvisa,
  fornecedores,
  foto,
  onFoto,
  onRemoverFoto,
  anexos,
  onAnexar,
  onRemoverAnexo,
  onAbrirDocumento,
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
  onCadastrarFornecedor,
  quantidadeOriginal,
}: {
  form: FichaEquipamento;
  setForm: (form: FichaEquipamento) => void;
  leitura: boolean;
  locacaoTravada?: boolean;
  exigeAnvisa: boolean;
  setExigeAnvisa: (valor: boolean) => void;
  fornecedores: { id: number; nome: string }[];
  foto: string;
  onFoto: (arquivo: File) => void;
  onRemoverFoto: () => void;
  anexos: Anexo[];
  onAnexar: (arquivo: File, tipo: string, locacao: boolean) => void;
  onRemoverAnexo: (id: number) => void;
  onAbrirDocumento: (anexo: Anexo) => void;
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
  onCadastrarFornecedor?: () => void;
  quantidadeOriginal: number;
}) {
  const terceiro = form.propriedade !== "proprio";
  const alugado = form.propriedade === "alugado";
  const edicaoLocacao = leitura || locacaoTravada;
  const rotuloFornecedor = form.propriedade === "proprio"
    ? "Fornecedor"
    : form.propriedade === "comodato"
      ? "Proprietário / comodante"
      : form.propriedade === "emprestado"
        ? "Proprietário"
        : "Fornecedor / proprietário";
  const rotuloInicio = form.propriedade === "comodato"
    ? "Data de início do comodato"
    : form.propriedade === "emprestado"
      ? "Data de início do empréstimo"
      : "Data de início da locação";
  const rotuloAnexo = form.propriedade === "comodato"
    ? "Anexar neste comodato"
    : form.propriedade === "emprestado"
      ? "Anexar neste empréstimo"
      : "Anexar nesta locação";
  const classeLocacao = locacaoTravada
    ? `${ESTOQUE_INPUT_CLASS} disabled:cursor-not-allowed disabled:!bg-gray-100 disabled:!text-gray-500 dark:disabled:!bg-neutral-800 dark:disabled:!text-gray-400`
    : ESTOQUE_INPUT_CLASS;
  const situacoes = situacoesDa(form.propriedade);
  const unidade = rotuloUnidade(form.periodo || "diario");
  const vinculados = procedimentos.filter((item) => procedimentosIds.includes(item.id) || categorias.some((categoria) => categoriasIds.includes(categoria.id) && mesmaCategoria(item.categoria, categoria)));
  const unicos = new Map(vinculados.map((item) => [item.id, item]));
  const fimCalculado = dataFimContratada(form.data_entrada, form.periodo, Number(form.quantidade || 1), form.horario_inicio);
  const fimManual = form.periodo === "personalizado" || form.periodo === "por_utilizacao" || form.modalidade === "por_utilizacao";
  const prorrogar = alugado && !leitura && quantidadeOriginal > 0 && Number(form.quantidade || 1) > quantidadeOriginal;
  const anexosMaquina = anexos.filter((anexo) => !anexo.locacao_id);
  const anexosLocacao = anexos.filter((anexo) => anexo.locacao_id);

  const inicioFuturo = terceiro && form.situacao === "em_uso" && form.data_entrada > new Date().toISOString().slice(0, 10);

  const documentacao = (
      <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
        <p className={SECTION}>Documentação</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label className={LABEL}>Número da nota fiscal
            <input disabled={edicaoLocacao} className={classeLocacao} value={form.numero_nota} onChange={(e) => setForm({ ...form, numero_nota: e.target.value })} />
          </label>
          <label className={LABEL}>Chave da NF-e
            <input disabled={edicaoLocacao} className={classeLocacao} value={form.chave_nfe} onChange={(e) => setForm({ ...form, chave_nfe: e.target.value })} />
          </label>
          {terceiro ? (
            <>
              <label className={LABEL}>Documento de remessa
                <input disabled={edicaoLocacao} className={classeLocacao} value={form.numero_remessa} onChange={(e) => setForm({ ...form, numero_remessa: e.target.value })} />
              </label>
              <label className={LABEL}>Número do contrato
                <input disabled={edicaoLocacao} className={classeLocacao} value={form.numero_contrato} onChange={(e) => setForm({ ...form, numero_contrato: e.target.value })} />
              </label>
            </>
          ) : null}
        </div>
        <ListaAnexos titulo={terceiro ? "Documentos desta locação" : "Documentos da máquina"} itens={terceiro ? anexosLocacao : anexosMaquina} leitura={edicaoLocacao} onRemover={onRemoverAnexo} onAbrir={onAbrirDocumento} />
        {terceiro ? <ListaAnexos titulo="Documentos permanentes da máquina" itens={anexosMaquina} leitura={leitura} onRemover={onRemoverAnexo} onAbrir={onAbrirDocumento} /> : null}
        {!leitura ? (
          <div className="flex flex-wrap gap-3 text-sm">
            {terceiro && !edicaoLocacao ? (
              <label className="inline-flex text-[var(--cb-primary,#8B3D52)] cursor-pointer">
                {rotuloAnexo}
                <input type="file" className="hidden" onChange={(e) => e.target.files?.[0] && onAnexar(e.target.files[0], "outro", true)} />
              </label>
            ) : null}
            <label className={`inline-flex cursor-pointer ${terceiro ? "text-gray-500" : "text-[var(--cb-primary,#8B3D52)]"}`}>
              {terceiro ? "Anexar na máquina" : "Adicionar anexo"}
              <input type="file" className="hidden" onChange={(e) => e.target.files?.[0] && onAnexar(e.target.files[0], "outro", false)} />
            </label>
          </div>
        ) : null}
      </ClinicaBelezaPanel>
  );

  return (
    <div className="space-y-4">
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 items-start">
    <div className="space-y-4">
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
              <FotoEquipamento src={foto} tamanho="ficha" />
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

      {alugado ? (
        <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
          <p className={SECTION}>Condições da locação</p>
          {locacaoTravada ? <p className="text-sm text-gray-500">Locação finalizada. O período, os valores e a situação permanecem no histórico.</p> : null}
          <label className={LABEL}>Modalidade da locação
            <select disabled={edicaoLocacao} className={classeLocacao} value={form.modalidade} onChange={(e) => {
              const modalidade = e.target.value;
              const periodos = periodosDa(modalidade);
              setForm({ ...form, modalidade, periodo: periodos.some(([valor]) => valor === form.periodo) ? form.periodo : periodos[0][0] });
            }}>
              <option value="">Escolha a modalidade</option>
              {MODALIDADES.map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo}</option>)}
            </select>
          </label>
          {form.modalidade ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label className={LABEL}>Período de cobrança
                <select disabled={edicaoLocacao} className={classeLocacao} value={form.periodo} onChange={(e) => setForm({ ...form, periodo: e.target.value })}>
                  {periodosDa(form.modalidade).map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo}</option>)}
                </select>
              </label>
              <label className={LABEL}>{rotuloQuantidade(form.periodo || "diario")}
                <input inputMode="numeric" disabled={edicaoLocacao} className={classeLocacao} value={form.quantidade} onChange={(e) => setForm({ ...form, quantidade: e.target.value.replace(/\D/g, "") || "1" })} />
              </label>
              <label className={LABEL}>Data final do período contratado
                <input type="date" readOnly={!fimManual} disabled={edicaoLocacao || !fimManual} className={classeLocacao} value={fimManual ? form.data_fim : fimCalculado} onChange={(e) => setForm({ ...form, data_fim: e.target.value })} />
              </label>
              {form.periodo === "por_hora" || form.modalidade === "por_hora" ? (
                <label className={LABEL}>Horário de início
                  <input type="time" disabled={edicaoLocacao} className={classeLocacao} value={form.horario_inicio} onChange={(e) => setForm({ ...form, horario_inicio: e.target.value })} />
                </label>
              ) : null}
              <label className={LABEL}>Horário previsto de encerramento
                <input type="time" disabled={edicaoLocacao} className={classeLocacao} value={form.horario_encerramento} onChange={(e) => setForm({ ...form, horario_encerramento: e.target.value })} />
              </label>
            </div>
          ) : null}
          {prorrogar ? (
            <label className={LABEL}>Motivo da prorrogação
              <input disabled={edicaoLocacao} className={classeLocacao} value={form.motivo_prorrogacao} onChange={(e) => setForm({ ...form, motivo_prorrogacao: e.target.value })} placeholder="Informe por que o período contratado aumentou" />
            </label>
          ) : null}
          {usaValorFixo(form.modalidade) ? (
            <label className={LABEL}>Valor da {unidade}
              <input inputMode="decimal" disabled={edicaoLocacao} placeholder="R$ 0,00" className={classeLocacao} value={form.valor_fixo} onChange={(e) => setForm({ ...form, valor_fixo: mascaraMoeda(e.target.value) })} />
            </label>
          ) : null}
          {form.modalidade === "por_hora" ? (
            <label className={LABEL}>Valor da hora
              <input inputMode="decimal" disabled={edicaoLocacao} placeholder="R$ 0,00" className={classeLocacao} value={form.valor_hora} onChange={(e) => setForm({ ...form, valor_hora: mascaraMoeda(e.target.value) })} />
            </label>
          ) : null}
          {form.modalidade === "por_utilizacao" ? (
            <label className={LABEL}>Valor por utilização
              <input inputMode="decimal" disabled={edicaoLocacao} placeholder="R$ 0,00" className={classeLocacao} value={form.valor_utilizacao} onChange={(e) => setForm({ ...form, valor_utilizacao: mascaraMoeda(e.target.value) })} />
            </label>
          ) : null}
          {form.modalidade === "disparo_isencao" ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label className={LABEL}>Mínimo para isenção
                <input inputMode="numeric" disabled={edicaoLocacao} className={classeLocacao} value={form.minimo_disparos} onChange={(e) => setForm({ ...form, minimo_disparos: e.target.value })} />
              </label>
              <label className={LABEL}>Valor por disparo abaixo do mínimo
                <input inputMode="decimal" disabled={edicaoLocacao} placeholder="R$ 0,00" className={classeLocacao} value={form.valor_disparo_abaixo} onChange={(e) => setForm({ ...form, valor_disparo_abaixo: mascaraMoeda(e.target.value) })} />
              </label>
              <label className={LABEL}>Valor por disparo a partir do mínimo
                <input inputMode="decimal" disabled={edicaoLocacao} placeholder="R$ 0,00" className={classeLocacao} value={form.valor_disparo} onChange={(e) => setForm({ ...form, valor_disparo: mascaraMoeda(e.target.value) })} />
              </label>
            </div>
          ) : null}
          {usaDisparo(form.modalidade) && form.modalidade !== "disparo_isencao" ? (
            <label className={LABEL}>Valor por disparo
              <input inputMode="decimal" disabled={edicaoLocacao} placeholder="R$ 0,00" className={classeLocacao} value={form.valor_disparo} onChange={(e) => setForm({ ...form, valor_disparo: mascaraMoeda(e.target.value) })} />
            </label>
          ) : null}
          {form.modalidade ? (
            <div className="rounded-xl border border-violet-200 bg-violet-50 dark:bg-violet-950/30 dark:border-violet-900 p-3 text-sm text-violet-950 dark:text-violet-100 space-y-1">
              <p className="font-medium">Como funciona</p>
              {explicacaoModalidade(form).map((linha) => <p key={linha}>{linha}</p>)}
            </div>
          ) : null}
          <label className={LABEL}>Observações desta locação
            <textarea disabled={edicaoLocacao} rows={2} className={classeLocacao} value={form.observacoes_locacao} onChange={(e) => setForm({ ...form, observacoes_locacao: e.target.value })} />
          </label>
        </ClinicaBelezaPanel>
      ) : null}

{alugado ? null : documentacao}
      </div>
      <div className="space-y-4">
      <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
        <p className={SECTION}>Propriedade e situação</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <label className={LABEL}>Propriedade
            <select disabled={edicaoLocacao} className={classeLocacao} value={form.propriedade} onChange={(e) => setForm({ ...form, propriedade: e.target.value as FichaEquipamento["propriedade"], situacao: "disponivel" })}>
              <option value="proprio">Próprio da clínica</option>
              <option value="alugado">Alugado</option>
              <option value="comodato">Comodato</option>
              <option value="emprestado">Emprestado</option>
            </select>
          </label>
          <label className={LABEL}>Situação
            <select disabled={leitura || (locacaoTravada && form.situacao === "devolvido")} className={locacaoTravada && form.situacao === "devolvido" ? classeLocacao : ESTOQUE_INPUT_CLASS} value={form.situacao} onChange={(e) => setForm({ ...form, situacao: e.target.value })}>
              {situacoes.map(([valor, rotulo]) => <option key={valor} value={valor}>{rotulo}</option>)}
            </select>
          </label>
        </div>
        <label className={LABEL}>{rotuloFornecedor}
          <select disabled={edicaoLocacao} className={classeLocacao} value={form.fornecedor_id} onChange={(e) => {
            if (e.target.value === "novo") {
              onCadastrarFornecedor?.();
              return;
            }
            setForm({ ...form, fornecedor_id: e.target.value ? Number(e.target.value) : "" });
          }}>
            <option value="">Escolha o fornecedor</option>
            {fornecedores.map((fornecedor) => <option key={fornecedor.id} value={fornecedor.id}>{fornecedor.nome}</option>)}
            {!leitura && onCadastrarFornecedor ? <option value="novo">+ Cadastrar novo fornecedor</option> : null}
          </select>
        </label>
        {!form.fornecedor_id && form.proprietario_nome ? (
          <p className="text-sm text-gray-500">Proprietário informado no cadastro anterior: {form.proprietario_nome}</p>
        ) : null}
        {form.propriedade === "proprio" ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className={LABEL}>Data de aquisição
              <input type="date" disabled={leitura} className={ESTOQUE_INPUT_CLASS} value={form.data_entrada} onChange={(e) => setForm({ ...form, data_entrada: e.target.value })} />
            </label>
            <label className={LABEL}>Valor de aquisição
              <input inputMode="decimal" disabled={leitura} placeholder="R$ 0,00" className={ESTOQUE_INPUT_CLASS} value={form.valor} onChange={(e) => setForm({ ...form, valor: mascaraMoeda(e.target.value) })} />
            </label>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className={LABEL}>{rotuloInicio}
              <input type="date" disabled={edicaoLocacao} className={classeLocacao} value={form.data_entrada} onChange={(e) => setForm({ ...form, data_entrada: e.target.value })} />
            </label>
            <label className={LABEL}>{alugado ? "Previsão de retirada pela locadora" : "Previsão de devolução"}
              <input type="date" disabled={edicaoLocacao} className={classeLocacao} value={form.previsao_devolucao} onChange={(e) => setForm({ ...form, previsao_devolucao: e.target.value })} />
            </label>
          </div>
        )}

        {inicioFuturo ? (
          <p className="rounded-lg bg-amber-50 dark:bg-amber-950/40 px-3 py-2 text-sm text-amber-800 dark:text-amber-200">A data de início ainda é futura. Em uso indica que a máquina já está na clínica. Até a entrega da locadora, mantenha a situação Disponível.</p>
        ) : null}
      </ClinicaBelezaPanel>

      <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
        <p className={SECTION}>Vincular aos procedimentos</p>
        <p className="text-xs text-gray-500">Os atendimentos desses procedimentos poderão identificar esta máquina.</p>
        <div className="flex flex-wrap gap-4 text-sm">
          <label className="inline-flex items-center gap-2"><input type="radio" disabled={leitura} checked={modoVinculo === "categoria"} onChange={() => setModoVinculo("categoria")} />Vincular por categoria</label>
          <label className="inline-flex items-center gap-2"><input type="radio" disabled={leitura} checked={modoVinculo === "individual"} onChange={() => setModoVinculo("individual")} />Vincular procedimentos individualmente</label>
        </div>
        {modoVinculo === "categoria" ? (
          <div className="space-y-2">
            {categoriasIds.map((id) => {
              const categoria = categorias.find((item) => item.id === id);
              if (!categoria) return null;
              const total = procedimentos.filter((item) => mesmaCategoria(item.categoria, categoria)).length;
              return (
                <div key={id} className="rounded-lg border border-gray-200 dark:border-neutral-700 px-3 py-2 text-sm">
                  <p className="font-medium">Categoria vinculada</p>
                  <p>{categoria.nome}</p>
                  <p className="text-gray-500">{total} procedimento{total === 1 ? "" : "s"} vinculado{total === 1 ? "" : "s"}.</p>
                  {!leitura ? <button type="button" className="text-xs text-gray-500" onClick={() => setCategoriasIds(categoriasIds.filter((atual) => atual !== id))}>Remover categoria</button> : null}
                </div>
              );
            })}
            {!leitura ? (
              <label className={LABEL}>{categoriasIds.length ? "Adicionar categoria" : "Categoria de procedimentos"}
                <select className={ESTOQUE_INPUT_CLASS} value="" onChange={(e) => {
                  const id = Number(e.target.value);
                  if (id && !categoriasIds.includes(id)) setCategoriasIds([...categoriasIds, id]);
                }}>
                  <option value="">{categoriasIds.length ? "Adicionar categoria" : "Escolha a categoria"}</option>
                  {categorias.filter((item) => !categoriasIds.includes(item.id)).map((item) => <option key={item.id} value={item.id}>{item.nome}</option>)}
                </select>
              </label>
            ) : null}
          </div>
        ) : (
          <div className="space-y-2">
            {procedimentosIds.map((id) => {
              const procedimento = procedimentos.find((item) => item.id === id);
              if (!procedimento) return null;
              return (
                <div key={id} className="flex items-center justify-between text-sm">
                  <span>{procedimento.nome}</span>
                  {!leitura ? <button type="button" className="text-xs text-gray-500" onClick={() => setProcedimentosIds(procedimentosIds.filter((atual) => atual !== id))}>Remover</button> : null}
                </div>
              );
            })}
            {!leitura ? (
              <label className={LABEL}>Procedimento
                <select className={ESTOQUE_INPUT_CLASS} value="" onChange={(e) => {
                  const id = Number(e.target.value);
                  if (id && !procedimentosIds.includes(id)) setProcedimentosIds([...procedimentosIds, id]);
                }}>
                  <option value="">{procedimentosIds.length ? "Adicionar procedimento" : "Pesquise e escolha o procedimento"}</option>
                  {procedimentos.filter((item) => !procedimentosIds.includes(item.id) && !categoriasIds.some((categoriaId) => {
                    const categoria = categorias.find((atual) => atual.id === categoriaId);
                    return categoria ? mesmaCategoria(item.categoria, categoria) : false;
                  })).map((item) => <option key={item.id} value={item.id}>{item.nome}</option>)}
                </select>
              </label>
            ) : null}
          </div>
        )}
        <div className="flex items-center justify-between rounded-lg bg-emerald-50 dark:bg-emerald-950/30 px-3 py-2 text-sm">
          <span>{unicos.size} procedimento{unicos.size === 1 ? "" : "s"} vinculado{unicos.size === 1 ? "" : "s"}</span>
          <button type="button" className="text-[var(--cb-primary,#8B3D52)]" onClick={() => setGerenciando(!gerenciando)}>{leitura ? "Visualizar procedimentos" : "Gerenciar procedimentos"}</button>
        </div>
        {gerenciando ? (
          <ul className="text-sm space-y-1 max-h-40 overflow-auto">
            {[...unicos.values()].map((item) => (
              <li key={item.id}>{item.nome}</li>
            ))}
          </ul>
        ) : null}
      </ClinicaBelezaPanel>
      {alugado ? documentacao : null}
      </div>
    </div>

      <ClinicaBelezaPanel className="p-4 sm:p-5 space-y-3 !bg-white dark:!bg-neutral-900">
        <p className={SECTION}>Observações do equipamento</p>
        <textarea disabled={leitura} rows={4} className={ESTOQUE_INPUT_CLASS} value={form.observacoes} onChange={(e) => setForm({ ...form, observacoes: e.target.value })} placeholder="Informações permanentes da máquina" />
      </ClinicaBelezaPanel>
    </div>
  );
}

function ListaAnexos({ titulo, itens, leitura, onRemover, onAbrir }: { titulo: string; itens: Anexo[]; leitura: boolean; onRemover: (id: number) => void; onAbrir: (anexo: Anexo) => void }) {
  if (!itens.length) return null;
  return (
    <div className="space-y-1 text-sm">
      <p className="text-xs font-medium text-gray-500">{titulo}</p>
      {itens.map((anexo) => (
        <div key={anexo.id} className="flex items-center justify-between gap-2">
          {anexo.pendente ? <span className="truncate">{anexo.nome}</span> : (
            <button type="button" className="underline truncate text-left" onClick={() => onAbrir(anexo)}>{anexo.nome}</button>
          )}
          {!leitura ? <button type="button" className="text-xs text-red-600" onClick={() => onRemover(anexo.id)}>Remover</button> : null}
        </div>
      ))}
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
