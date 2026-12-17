"use client";

import { useEffect, useState } from "react";
import { GitMerge } from "lucide-react";
import { ClinicaBelezaPageContent } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api";
import type { UnificacaoHistoricoItem } from "@/lib/clinica-beleza-api/client-entities";

export default function UnificacaoCadastrosConfigPage() {
  const [historico, setHistorico] = useState<UnificacaoHistoricoItem[]>([]);
  const [erro, setErro] = useState("");
  const [carregando, setCarregando] = useState(true);

  useEffect(() => {
    let vivo = true;
    ClinicaBelezaAPI.patients.unificacao
      .historico()
      .then((registros) => {
        if (!vivo) return;
        setHistorico(registros);
        setErro("");
      })
      .catch(() => {
        if (vivo) setErro("Somente o administrador da clínica consulta este histórico.");
      })
      .finally(() => {
        if (vivo) setCarregando(false);
      });
    return () => {
      vivo = false;
    };
  }, []);

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title="Unificar cadastros"
        subtitle="O dono da loja e quem tem perfil Administrador unificam e revertem nesta clínica."
        icon={GitMerge}
      />
      <ClinicaBelezaPageContent>
        <p className="mb-6 text-sm text-gray-600 dark:text-gray-300">
          A autorização acompanha o perfil de permissão já cadastrado em Profissionais. Não há uma
          permissão separada para a secretaria, o caixa ou o estoque.
        </p>
        {erro ? <p className="mb-3 text-sm text-red-600">{erro}</p> : null}
        <h2 className="mb-2 text-sm font-semibold">Histórico</h2>
        {carregando ? <p className="text-sm text-gray-500">Carregando...</p> : null}
        {!carregando && historico.length === 0 ? (
          <p className="text-sm text-gray-500">Nenhuma unificação registrada.</p>
        ) : null}
        <ul className="space-y-2">
          {historico.map((item) => (
            <li key={item.id} className="text-sm rounded-lg border border-gray-200 dark:border-neutral-700 px-3 py-2">
              {item.origem_codigo} → {item.principal_codigo} · {item.situacao} · {item.usuario_nome}
              <span className="block text-gray-500">{item.motivo}</span>
            </li>
          ))}
        </ul>
      </ClinicaBelezaPageContent>
    </>
  );
}
