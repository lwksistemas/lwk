"use client";

import { Suspense } from "react";
import { useParams } from "next/navigation";
import { RefreshCw } from "lucide-react";
import FinanceiroPorta from "@/components/financeiro/FinanceiroPorta";

const SECOES = new Set(["lancamentos", "pagar", "receber", "contas", "cartoes", "faturas", "fluxo", "orcamento", "relatorios", "cadastros", "configuracoes", "adequacao"]);

export default function FinanceiroSecaoPage() {
  const params = useParams();
  const slug = params.slug as string;
  const secao = SECOES.has(String(params.secao)) ? String(params.secao) : "dashboard";
  return (
    <Suspense fallback={<div className="flex min-h-[40vh] items-center justify-center"><RefreshCw className="h-8 w-8 animate-spin text-slate-400" /></div>}>
      <FinanceiroPorta slug={slug} secao={secao} />
    </Suspense>
  );
}
