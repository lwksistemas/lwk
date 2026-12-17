"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { Users } from "lucide-react";
import { ClinicaBelezaPageContent } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api";

export default function CadastroClientesConfigPage() {
  const slug = (useParams()?.slug as string) ?? "";
  const base = `/loja/${slug}/clinica-beleza/configuracoes`;
  const [exigir, setExigir] = useState(false);
  const [carregando, setCarregando] = useState(true);
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState("");

  useEffect(() => {
    let vivo = true;
    ClinicaBelezaAPI.patients.cadastroConfig
      .get()
      .then((config) => {
        if (vivo) setExigir(Boolean(config.exigir_cpf_novos_clientes));
      })
      .catch(() => {
        if (vivo) setErro("Não foi possível carregar a configuração.");
      })
      .finally(() => {
        if (vivo) setCarregando(false);
      });
    return () => {
      vivo = false;
    };
  }, []);

  const alterar = async (valor: boolean) => {
    setSalvando(true);
    setErro("");
    setExigir(valor);
    try {
      const salvo = await ClinicaBelezaAPI.patients.cadastroConfig.save(valor);
      setExigir(Boolean(salvo.exigir_cpf_novos_clientes));
    } catch {
      setExigir(!valor);
      setErro("Não foi possível salvar. A alteração fica com o administrador da clínica.");
    } finally {
      setSalvando(false);
    }
  };

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title="Cadastro de clientes"
        subtitle="Prevenção de cadastros duplicados"
        showOffline={false}
        icon={Users}
        backHref={base}
      />
      <ClinicaBelezaPageContent>
        <section className="max-w-2xl rounded-xl border border-gray-200 bg-white p-5 dark:border-neutral-700 dark:bg-neutral-900">
          <label className="flex items-start gap-3">
            <input
              type="checkbox"
              className="mt-1"
              checked={exigir}
              disabled={carregando || salvando}
              onChange={(event) => void alterar(event.target.checked)}
            />
            <span>
              <span className="block text-sm font-semibold text-gray-900 dark:text-gray-100">
                Exigir CPF no cadastro de novos clientes
              </span>
              <span className="mt-1 block text-sm text-gray-500 dark:text-gray-400">
                Começa desligada. Quando ligada, um cliente novo feito na clínica precisa de CPF válido.
                O administrador pode abrir uma exceção com justificativa. Cadastros antigos sem CPF continuam podendo ser atualizados.
                O agendamento online não muda com esta opção.
              </span>
            </span>
          </label>
          {erro ? <p className="mt-3 text-sm text-red-600 dark:text-red-300">{erro}</p> : null}
        </section>
      </ClinicaBelezaPageContent>
    </>
  );
}
