"use client";

import { Suspense } from "react";
import { useParams } from "next/navigation";
import { RefreshCw } from "lucide-react";
import FinanceiroPorta from "@/components/financeiro/FinanceiroPorta";

const ITENS = new Set(["categorias", "centros", "clientes", "fornecedores", "formas", "recorrencias"]);

export default function FinanceiroCadastroPage() {
  const params = useParams();
  const slug = params.slug as string;
  const item = ITENS.has(String(params.item)) ? String(params.item) : "cadastros";
  return (
    <Suspense fallback={<div className="flex min-h-[40vh] items-center justify-center"><RefreshCw className="h-8 w-8 animate-spin text-slate-400" /></div>}>
      <FinanceiroPorta slug={slug} secao={item} />
    </Suspense>
  );
}
