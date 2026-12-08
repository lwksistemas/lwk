"use client";

import { useCallback, useMemo, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Truck } from "lucide-react";
import { ClinicaBelezaPageContent } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { EstoqueFornecedoresModal } from "./EstoqueFornecedoresModal";

export function EstoqueFornecedoresPageContent() {
  const slug = useParams().slug as string;
  const router = useRouter();
  const origemEquipamento = useSearchParams().get("origem") === "equipamento";
  const [open] = useState(true);
  const [showForm, setShowForm] = useState(origemEquipamento);
  const [abrirNovo, setAbrirNovo] = useState<(() => void) | null>(null);
  const basePath = useMemo(() => `/loja/${slug}/clinica-beleza/estoque`, [slug]);
  const voltarEquipamento = useCallback(() => {
    router.push(`${basePath}/equipamentos?rascunho=1`);
  }, [basePath, router]);

  const onNovoReady = useCallback((fn: () => void) => {
    setAbrirNovo(() => fn);
  }, []);

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title={showForm ? "Cadastro de fornecedor" : "Fornecedores"}
        subtitle={
          showForm
            ? "Preencha os dados e salve para voltar à listagem"
            : "Cadastro, catálogos e vínculos de compra"
        }
        icon={Truck}
        onBack={() => {
          if (origemEquipamento) {
            voltarEquipamento();
            return;
          }
          if (showForm) {
            setShowForm(false);
            return;
          }
          router.push(basePath);
        }}
        newLabel={showForm ? undefined : "Novo fornecedor"}
        onNew={showForm ? undefined : () => abrirNovo?.()}
      />
      <ClinicaBelezaPageContent>
        <EstoqueFornecedoresModal
          open={open}
          asPage
          showForm={showForm}
          onShowFormChange={setShowForm}
          onNovoReady={onNovoReady}
          retornoEquipamento={origemEquipamento}
          onFornecedorCriado={(fornecedor) => router.push(`${basePath}/equipamentos?rascunho=1&fornecedor=${fornecedor.id}`)}
          onCancelarRetorno={origemEquipamento ? voltarEquipamento : undefined}
          onClose={() => (origemEquipamento ? voltarEquipamento() : router.push(basePath))}
        />
      </ClinicaBelezaPageContent>
    </>
  );
}
