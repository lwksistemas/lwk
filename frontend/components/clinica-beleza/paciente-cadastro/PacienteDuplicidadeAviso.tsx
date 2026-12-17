"use client";

import { formatCodigoCliente } from "@/lib/codigo-cliente";

export type CadastroSemelhante = {
  paciente_id: number;
  codigo: string;
  nome: string;
  situacao: "ativo" | "arquivado" | "unificado" | string;
  motivos?: string[];
};

export type AvisoDuplicidade = {
  bloqueio: boolean;
  titulo: string;
  texto: string;
  cadastro: CadastroSemelhante | null;
  semelhantes: CadastroSemelhante[];
};

const MOTIVO: Record<string, string> = {
  telefone: "telefone igual",
  email: "e-mail igual",
  nome: "nome igual",
  "nome semelhante": "nome semelhante",
  nascimento: "mesma data de nascimento",
};

function rotuloSituacao(situacao: string) {
  if (situacao === "arquivado") return "Arquivado";
  if (situacao === "unificado") return "Unificado";
  return "Ativo";
}

export function PacienteDuplicidadeAviso({
  aviso,
  onAbrir,
  onContinuar,
  onFechar,
}: {
  aviso: AvisoDuplicidade;
  onAbrir: (id: number) => void;
  onContinuar: () => void;
  onFechar: () => void;
}) {
  const lista = aviso.cadastro ? [aviso.cadastro, ...aviso.semelhantes] : aviso.semelhantes;
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-3 sm:items-center">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="aviso-duplicidade-titulo"
        className="w-full max-w-lg rounded-2xl border border-gray-200 bg-white p-4 shadow-xl dark:border-neutral-700 dark:bg-neutral-900 sm:p-5"
      >
        <h2 id="aviso-duplicidade-titulo" className="text-base font-semibold text-gray-900 dark:text-gray-100">
          {aviso.titulo}
        </h2>
        <p className="mt-2 text-sm text-gray-600 dark:text-gray-300">{aviso.texto}</p>
        <ul className="mt-3 max-h-64 space-y-2 overflow-y-auto">
          {lista.map((item) => (
            <li
              key={item.paciente_id}
              className="rounded-xl border border-gray-200 px-3 py-2 dark:border-neutral-700"
            >
              <p className="text-sm font-medium text-gray-900 dark:text-gray-100">
                {item.codigo || formatCodigoCliente(item.paciente_id)} — {item.nome}
              </p>
              <p className="text-xs text-gray-500 dark:text-gray-400">
                {rotuloSituacao(item.situacao)}
                {item.motivos && item.motivos.length > 0
                  ? ` · ${item.motivos.map((motivo) => MOTIVO[motivo] || motivo).join(", ")}`
                  : ""}
              </p>
              <button
                type="button"
                onClick={() => onAbrir(item.paciente_id)}
                className="mt-1 text-sm font-medium"
                style={{ color: "var(--cb-primary, #8B3D52)" }}
              >
                Abrir cadastro
              </button>
            </li>
          ))}
        </ul>
        <div className="mt-4 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <button
            type="button"
            onClick={onFechar}
            className="rounded-lg border border-gray-300 px-3 py-2 text-sm font-medium text-gray-700 dark:border-neutral-600 dark:text-gray-200"
          >
            Fechar
          </button>
          {aviso.bloqueio ? null : (
            <button
              type="button"
              onClick={onContinuar}
              className="rounded-lg px-3 py-2 text-sm font-medium text-white"
              style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
            >
              Continuar cadastro
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
