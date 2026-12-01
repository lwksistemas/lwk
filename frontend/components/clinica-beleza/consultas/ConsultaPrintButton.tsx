"use client";

import { useState } from "react";
import { Download, Eye } from "lucide-react";
import { useToast } from "@/components/ui/Toast";
import { abrirJanelaPdf, fecharJanelaPdf, type ConsultaPdfModo } from "@/lib/consulta-print";

function mensagemErro(e: unknown, fallback: string): string {
  if (e instanceof Error) return e.message;
  if (e && typeof e === "object") {
    const api = e as { error?: string; detail?: string };
    if (api.error) return api.error;
    if (typeof api.detail === "string") return api.detail;
  }
  return fallback;
}

type Props = {
  onAction: (modo: ConsultaPdfModo, janela?: Window | null) => void | Promise<unknown>;
  labelVisualizar?: string;
  labelBaixar?: string;
  className?: string;
};

export function ConsultaPrintButton({
  onAction,
  labelVisualizar = "Visualizar",
  labelBaixar = "Baixar",
  className = "",
}: Props) {
  const toast = useToast();
  const [loading, setLoading] = useState<ConsultaPdfModo | null>(null);

  const run = async (modo: ConsultaPdfModo) => {
    if (loading) return;
    setLoading(modo);
    // Visualizar: abre a aba no gesto do usuário (evita bloqueio de pop-up).
    // Baixar: não precisa de aba — só <a download> com o nome do Content-Disposition.
    const janela = modo === "baixar" ? null : abrirJanelaPdf();
    try {
      await onAction(modo, janela);
    } catch (e) {
      fecharJanelaPdf(janela);
      toast.error(
        mensagemErro(
          e,
          modo === "baixar" ? "Não foi possível baixar." : "Não foi possível visualizar.",
        ),
      );
    } finally {
      setLoading(null);
    }
  };

  return (
    <div className={`inline-flex flex-wrap items-center gap-1.5 ${className}`}>
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          void run("visualizar");
        }}
        disabled={Boolean(loading)}
        title="Visualizar PDF — use Baixar na barra para gravar com o nome correto"
        className="inline-flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg border border-gray-300 dark:border-neutral-600 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-neutral-700 disabled:opacity-50 transition-colors"
      >
        <Eye size={13} />
        {loading === "visualizar" ? "Abrindo..." : labelVisualizar}
      </button>
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          void run("baixar");
        }}
        disabled={Boolean(loading)}
        title="Baixar PDF com o nome correto (Chrome/PWA)"
        className="inline-flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg border border-gray-300 dark:border-neutral-600 text-gray-700 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-neutral-700 disabled:opacity-50 transition-colors"
      >
        <Download size={13} />
        {loading === "baixar" ? "Baixando..." : labelBaixar}
      </button>
    </div>
  );
}
