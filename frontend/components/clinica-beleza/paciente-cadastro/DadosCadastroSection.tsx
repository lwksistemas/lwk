"use client";

import { useState } from "react";
import { ChevronDown } from "lucide-react";
import { formatCep, toUpperCase } from "@/lib/format-br";
import type { PacienteFormState } from "./paciente-cadastro-types";

export type EnderecoImportado = {
  cep_importado?: string;
  bairro_importado?: string;
  sugestao_cep?: boolean;
  sugestao_bairro?: boolean;
  divergencias?: string[];
};

export type HistoricoCadastro = {
  codigo?: string;
  id_sistema_anterior?: string;
  data_cadastro_original?: string;
  tipo_registro_original?: string;
  situacao?: string;
};

export type DadosCadastro = {
  codigo?: string;
  origem?: string;
  importado?: boolean;
  criado_em?: string;
  id_sistema_anterior?: string;
  tipo_registro_original?: string;
  data_cadastro_original?: string;
  data_importacao?: string;
  ultima_compra_em?: string;
  ultima_compra_valor?: string;
  ticket_medio?: string;
  cpf_dispensa_motivo?: string;
  cpf_dispensa_em?: string;
  cpf_dispensa_usuario?: string;
  endereco_importado?: EnderecoImportado;
  historico_cadastros?: HistoricoCadastro[];
  primeiro_cadastro?: string;
};

function Linha({ rotulo, valor }: { rotulo: string; valor?: string }) {
  if (!valor) return null;
  return (
    <div className="min-w-0">
      <p className="text-[11px] uppercase tracking-wide text-gray-500 dark:text-gray-400">{rotulo}</p>
      <p className="text-sm text-gray-900 dark:text-gray-100 break-words">{valor}</p>
    </div>
  );
}

export function DadosCadastroSection({
  dados,
  form,
  onChange,
}: {
  dados: DadosCadastro | null | undefined;
  form: PacienteFormState;
  onChange: (patch: Partial<PacienteFormState>) => void;
}) {
  const [aberto, setAberto] = useState(false);
  if (!dados?.codigo && !dados?.origem) return null;
  const endereco = dados.endereco_importado;
  const podeCep = Boolean(endereco?.sugestao_cep && endereco.cep_importado && !form.cep.trim());
  const podeBairro = Boolean(endereco?.sugestao_bairro && endereco.bairro_importado && !form.bairro.trim());
  const divergencia = (endereco?.divergencias || []).length > 0;

  return (
    <section className="mt-8 w-full border-t border-gray-200 pt-5 dark:border-neutral-700">
      <button
        type="button"
        onClick={() => setAberto((valor) => !valor)}
        className="flex w-full items-center justify-between gap-3 text-left"
        aria-expanded={aberto}
      >
        <span className="text-[15px] font-semibold text-gray-800 dark:text-gray-200">Dados do cadastro</span>
        <ChevronDown
          size={18}
          className={`shrink-0 text-gray-400 transition ${aberto ? "rotate-180" : ""}`}
        />
      </button>
      {aberto ? (
        <div className="mt-3 space-y-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <Linha rotulo="Código do cliente na LWK" valor={dados.codigo} />
            <Linha rotulo="Origem do cadastro" valor={dados.origem} />
            <Linha rotulo="Data de criação na LWK" valor={dados.criado_em} />
            <Linha rotulo="ID no sistema anterior" valor={dados.id_sistema_anterior} />
            <Linha rotulo="Tipo original do cadastro" valor={dados.tipo_registro_original} />
            <Linha rotulo="Data do cadastro original" valor={dados.data_cadastro_original} />
            <Linha rotulo="Data da importação" valor={dados.data_importacao} />
            <Linha rotulo="Última compra importada" valor={dados.ultima_compra_em} />
            <Linha rotulo="Valor da última compra" valor={dados.ultima_compra_valor} />
            <Linha rotulo="Ticket médio importado" valor={dados.ticket_medio} />
            <Linha rotulo="CEP importado" valor={endereco?.cep_importado} />
            <Linha rotulo="Bairro importado" valor={endereco?.bairro_importado} />
            <Linha rotulo="Cadastro sem CPF" valor={dados.cpf_dispensa_motivo} />
            <Linha rotulo="Dispensa registrada por" valor={dados.cpf_dispensa_usuario} />
            <Linha rotulo="Dispensa em" valor={dados.cpf_dispensa_em} />
          </div>
          {dados.historico_cadastros && dados.historico_cadastros.length > 0 ? (
            <div className="space-y-2">
              <p className="text-sm font-semibold text-gray-800 dark:text-gray-100">
                Histórico de cadastros anteriores
              </p>
              {dados.primeiro_cadastro ? (
                <p className="text-sm text-gray-700 dark:text-gray-200">
                  Primeiro cadastro conhecido: {dados.primeiro_cadastro}
                </p>
              ) : null}
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-left text-[11px] uppercase tracking-wide text-gray-500">
                      <th className="py-1 pr-3 font-medium">Código na LWK</th>
                      <th className="py-1 pr-3 font-medium">Sistema anterior</th>
                      <th className="py-1 pr-3 font-medium">Cadastro original</th>
                      <th className="py-1 pr-3 font-medium">Tipo original</th>
                      <th className="py-1 font-medium">Situação</th>
                    </tr>
                  </thead>
                  <tbody>
                    {dados.historico_cadastros.map((linha) => (
                      <tr key={`${linha.codigo}-${linha.situacao}`} className="border-t border-gray-100 dark:border-neutral-800">
                        <td className="py-1.5 pr-3">{linha.codigo || "—"}</td>
                        <td className="py-1.5 pr-3">{linha.id_sistema_anterior || "—"}</td>
                        <td className="py-1.5 pr-3">{linha.data_cadastro_original || "—"}</td>
                        <td className="py-1.5 pr-3">{linha.tipo_registro_original || "—"}</td>
                        <td className="py-1.5">
                          <span
                            className={
                              linha.situacao === "Unificado"
                                ? "font-medium text-orange-700 dark:text-orange-300"
                                : "font-medium text-gray-800 dark:text-gray-100"
                            }
                          >
                            {linha.situacao || "—"}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : null}
          {dados.importado && (dados.ultima_compra_valor || dados.ticket_medio) ? (
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Valores históricos da importação. Não entram no financeiro da LWK.
            </p>
          ) : null}
          {podeCep || podeBairro ? (
            <button
              type="button"
              onClick={() =>
                onChange({
                  ...(podeCep ? { cep: formatCep(endereco?.cep_importado || "") } : {}),
                  ...(podeBairro ? { bairro: toUpperCase(endereco?.bairro_importado || "") } : {}),
                })
              }
              className="rounded-lg border border-amber-300 px-3 py-2 text-sm font-medium text-amber-800 hover:bg-amber-50 dark:border-amber-700 dark:text-amber-200 dark:hover:bg-amber-950/40"
            >
              Preencher CEP e bairro vazios com os dados importados
            </button>
          ) : null}
          {divergencia ? (
            <p className="text-sm text-amber-800 dark:text-amber-200">
              O endereço atual já tem informação diferente da importação. Nada foi substituído.
            </p>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
