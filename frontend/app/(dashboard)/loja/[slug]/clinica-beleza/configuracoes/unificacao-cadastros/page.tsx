"use client";

import { useEffect, useState } from "react";
import { GitMerge } from "lucide-react";
import { ClinicaBelezaPageContent } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api";
import type { PermissaoUnificacaoItem, UnificacaoHistoricoItem } from "@/lib/clinica-beleza-api/client-entities";

export default function UnificacaoCadastrosConfigPage() {
  const [equipe, setEquipe] = useState<PermissaoUnificacaoItem[]>([]);
  const [historico, setHistorico] = useState<UnificacaoHistoricoItem[]>([]);
  const [erro, setErro] = useState("");
  const [carregando, setCarregando] = useState(true);

  const carregar = () => {
    setCarregando(true);
    Promise.all([
      ClinicaBelezaAPI.patients.unificacao.permissoes(),
      ClinicaBelezaAPI.patients.unificacao.historico().catch(() => [] as UnificacaoHistoricoItem[]),
    ])
      .then(([pessoas, registros]) => {
        setEquipe(pessoas);
        setHistorico(registros);
        setErro("");
      })
      .catch(() => setErro("Somente o administrador da clínica altera estas permissões."))
      .finally(() => setCarregando(false));
  };

  useEffect(() => {
    carregar();
  }, []);

  const salvar = async (pessoa: PermissaoUnificacaoItem, patch: Partial<PermissaoUnificacaoItem>) => {
    const proxima = { ...pessoa, ...patch };
    setEquipe((atual) => atual.map((item) => (item.user_id === pessoa.user_id ? proxima : item)));
    try {
      await ClinicaBelezaAPI.patients.unificacao.salvarPermissao({
        user_id: pessoa.user_id,
        pode_unificar: proxima.pode_unificar,
        pode_reverter: proxima.pode_reverter,
      });
    } catch {
      setErro("Não foi possível salvar a permissão.");
      carregar();
    }
  };

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title="Unificar cadastros"
        subtitle="A secretária unifica manualmente. A reversão fica com o administrador autorizado."
        icon={GitMerge}
      />
      <ClinicaBelezaPageContent>
        {erro ? <p className="mb-3 text-sm text-red-600">{erro}</p> : null}
        {carregando ? <p className="text-sm text-gray-500">Carregando...</p> : null}
        <div className="space-y-3">
          {equipe.map((pessoa) => (
            <div key={pessoa.user_id} className="rounded-xl border border-gray-200 dark:border-neutral-700 p-3">
              <p className="font-medium text-sm">{pessoa.nome || pessoa.username}</p>
              <p className="text-xs text-gray-500 mb-2">{pessoa.perfil}</p>
              <label className="flex items-center gap-2 text-sm mb-1">
                <input
                  type="checkbox"
                  checked={pessoa.pode_unificar}
                  disabled={pessoa.unificar_fixo}
                  onChange={(e) => void salvar(pessoa, { pode_unificar: e.target.checked })}
                />
                Unificar cadastros de clientes
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={pessoa.pode_reverter}
                  disabled={!pessoa.pode_receber_reversao}
                  onChange={(e) => void salvar(pessoa, { pode_reverter: e.target.checked })}
                />
                Reverter unificação
              </label>
            </div>
          ))}
        </div>
        <h2 className="mt-8 mb-2 text-sm font-semibold">Histórico</h2>
        {historico.length === 0 ? <p className="text-sm text-gray-500">Nenhuma unificação registrada.</p> : null}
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
