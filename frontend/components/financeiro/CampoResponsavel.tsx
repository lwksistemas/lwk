"use client";

import { useEffect, useState } from "react";
import apiClient from "@/lib/api-client";
import type { EuVisao } from "@/lib/financeiro-visao";

export function CampoResponsavel({
  valor,
  compartilhado,
  onChange,
}: {
  valor: string;
  compartilhado: boolean;
  onChange: (proximo: { responsavel_usuario_id: string; compartilhado: boolean }) => void;
}) {
  const [eu, setEu] = useState<EuVisao | null>(null);
  useEffect(() => {
    apiClient.get<{ visao?: EuVisao }>("/financeiro/eu/").then((resposta) => setEu(resposta.data.visao || null)).catch(() => setEu(null));
  }, []);
  const escolha = compartilhado ? "compartilhada" : (valor || "eu");
  return (
    <label className="block text-sm">
      Responsável financeiro
      <select
        aria-label="Responsável financeiro"
        className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2"
        value={escolha}
        onChange={(evento) => {
          const proximo = evento.target.value;
          if (proximo === "compartilhada") onChange({ responsavel_usuario_id: "", compartilhado: true });
          else if (proximo === "eu") onChange({ responsavel_usuario_id: "", compartilhado: false });
          else onChange({ responsavel_usuario_id: proximo, compartilhado: false });
        }}
      >
        <option value="eu">Eu</option>
        {(eu?.responsaveis || []).map((pessoa) => (
          <option key={pessoa.id} value={String(pessoa.id)}>{pessoa.nome}{pessoa.ativo ? "" : " (inativo)"}</option>
        ))}
        <option value="compartilhada">Compartilhada — Família</option>
      </select>
    </label>
  );
}
