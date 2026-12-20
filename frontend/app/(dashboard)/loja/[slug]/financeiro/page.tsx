"use client";

import { Suspense } from "react";
import { useParams } from "next/navigation";
import { RefreshCw } from "lucide-react";
import FinanceiroPorta from "@/components/financeiro/FinanceiroPorta";

export default function FinanceiroLojaPage() {
  const slug = useParams().slug as string;
  return (
    <Suspense fallback={<div className="flex min-h-[40vh] items-center justify-center"><RefreshCw className="h-8 w-8 animate-spin text-slate-400" /></div>}>
      <FinanceiroPorta slug={slug} secao="dashboard" />
    </Suspense>
  );
}
