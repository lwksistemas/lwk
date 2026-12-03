"use client";

import { useMemo, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { Truck } from "lucide-react";
import { ClinicaBelezaPageContent } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import { EstoqueFornecedoresModal } from "./EstoqueFornecedoresModal";

export function EstoqueFornecedoresPageContent() {
  const slug = useParams().slug as string;
  const router = useRouter();
  const [open] = useState(true);
  const basePath = useMemo(() => `/loja/${slug}/clinica-beleza/estoque`, [slug]);

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title="Fornecedores"
        subtitle="Cadastro, catálogos e vínculos de compra"
        icon={Truck}
        onBack={() => router.push(basePath)}
      />
      <ClinicaBelezaPageContent>
        <EstoqueFornecedoresModal
          open={open}
          asPage
          onClose={() => router.push(basePath)}
        />
      </ClinicaBelezaPageContent>
    </>
  );
}
