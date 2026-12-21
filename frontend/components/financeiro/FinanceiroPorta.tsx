"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { RefreshCw } from "lucide-react";
import apiClient from "@/lib/api-client";
import { aplicarCookieAppLoja, isTipoFinanceiro } from "@/lib/loja-tipo";

const FinanceiroPainel = dynamic(() => import("./FinanceiroPainel"), {
  ssr: false,
  loading: () => (
    <div className="flex min-h-[40vh] items-center justify-center">
      <RefreshCw className="h-8 w-8 animate-spin text-slate-400" />
    </div>
  ),
});

function demonstracaoLiberada(param: string | null): boolean {
  return process.env.NODE_ENV === "development" && param === "1";
}

export default function FinanceiroPorta({ slug, secao }: { slug: string; secao: string }) {
  const router = useRouter();
  const params = useSearchParams();
  const demonstracao = demonstracaoLiberada(params.get("demonstracao"));
  const [nome, setNome] = useState(demonstracao ? "Demonstração" : "");
  const [perfil, setPerfil] = useState(demonstracao ? "empresarial" : "");
  const [pronto, setPronto] = useState(demonstracao);

  useEffect(() => {
    if (demonstracao) return;
    let ativo = true;
    apiClient
      .get(`/superadmin/lojas/info_publica/?slug=${encodeURIComponent(slug)}`)
      .then((resposta) => {
        if (!ativo) return;
        const tipo = String(resposta.data?.tipo_loja_nome || "");
        if (!isTipoFinanceiro(tipo)) {
          router.replace(`/loja/${slug}/assinatura`);
          return;
        }
        const atalho = String(resposta.data?.atalho || "").trim();
        if (atalho && atalho !== slug) {
          const caminho = secao === "dashboard" ? "" : `/${secao}`;
          router.replace(`/loja/${atalho}/financeiro${caminho}`);
          return;
        }
        aplicarCookieAppLoja(tipo);
        setNome(String(resposta.data?.nome || "Ambiente financeiro"));
        setPerfil(String(resposta.data?.perfil_financeiro || ""));
        setPronto(true);
      })
      .catch(() => {
        if (ativo) router.replace(`/loja/${slug}/assinatura`);
      });
    return () => {
      ativo = false;
    };
  }, [demonstracao, router, secao, slug]);

  if (!pronto) {
    return (
      <div className="flex min-h-[40vh] items-center justify-center">
        <RefreshCw className="h-8 w-8 animate-spin text-slate-400" />
      </div>
    );
  }

  return <FinanceiroPainel slug={slug} secao={secao} ambiente={nome || "Ambiente financeiro"} demonstracao={demonstracao} perfil={perfil} />;
}
