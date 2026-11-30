"use client";

import { useEffect, useState } from "react";
import { Globe, Loader2 } from "lucide-react";
import { ClinicaBelezaPageContent } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import {
  dominioProprioApi,
  type DominioProprioConfig,
} from "@/lib/clinica-beleza-api/client-ops";

function mensagemErro(err: unknown): string {
  if (err && typeof err === "object" && "error" in err) {
    const texto = (err as { error?: unknown }).error;
    if (typeof texto === "string" && texto.trim()) return texto;
  }
  return "Não foi possível salvar a configuração.";
}

function limparHost(valor: string): string {
  return valor
    .trim()
    .toLowerCase()
    .replace(/^https?:\/\//, "")
    .replace(/\/.*$/, "")
    .replace(/\.$/, "");
}

export function DominioProprioConfigPage({ voltarHref }: { voltarHref: string }) {
  const [config, setConfig] = useState<DominioProprioConfig | null>(null);
  const [dominioApp, setDominioApp] = useState("");
  const [dominioPublico, setDominioPublico] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [erro, setErro] = useState("");
  const [aviso, setAviso] = useState("");

  useEffect(() => {
    let vivo = true;
    dominioProprioApi
      .config()
      .then((dados) => {
        if (!vivo) return;
        setConfig(dados);
        setDominioApp(dados.dominio_app || "");
        setDominioPublico(dados.dominio_publico || "");
      })
      .catch((err) => {
        if (vivo) setErro(mensagemErro(err));
      })
      .finally(() => {
        if (vivo) setLoading(false);
      });
    return () => {
      vivo = false;
    };
  }, []);

  async function salvar() {
    setSaving(true);
    setErro("");
    setAviso("");
    try {
      const dados = await dominioProprioApi.salvar({
        dominio_app: limparHost(dominioApp),
        dominio_publico: limparHost(dominioPublico),
      });
      setConfig(dados);
      setDominioApp(dados.dominio_app || "");
      setDominioPublico(dados.dominio_publico || "");
      setAviso(
        "Salvo. Só ative depois que o DNS (registros A) apontar para o IP indicado — senão os links do WhatsApp quebram.",
      );
    } catch (err) {
      setErro(mensagemErro(err));
    } finally {
      setSaving(false);
    }
  }

  const ip = config?.ip_dns || "201.23.81.50";

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title="Domínio próprio"
        subtitle="Login e páginas públicas com a marca da clínica"
        showOffline={false}
        icon={Globe}
        backHref={voltarHref}
      />
      <ClinicaBelezaPageContent className="max-w-2xl space-y-4">
        {loading ? (
          <p className="text-sm text-gray-500">Carregando…</p>
        ) : config && !config.disponivel ? (
          <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100">
            {config.mensagem || "Domínio próprio disponível apenas no plano Completo."}
          </div>
        ) : config ? (
          <div className="space-y-4 rounded-xl border border-gray-200 bg-white p-6 dark:border-gray-700 dark:bg-gray-800">
            <p className="text-sm text-[#8a6e74] dark:text-gray-400">
              Use dois subdomínios no DNS da clínica (não altere o site <code className="text-xs">www</code>).
              Cada um aponta com registro <strong>A</strong> para <code className="text-xs">{ip}</code>.
            </p>

            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-gray-900 dark:text-gray-100">
                Domínio do app (login e painel)
              </span>
              <input
                type="text"
                value={dominioApp}
                onChange={(e) => setDominioApp(e.target.value)}
                placeholder="app.sua-clinica.com.br"
                className="w-full rounded-xl border border-gray-200 bg-white px-3 py-2.5 text-sm text-gray-900 outline-none focus:border-pink-300 dark:border-gray-600 dark:bg-gray-900 dark:text-gray-100"
                autoComplete="off"
                spellCheck={false}
              />
              <span className="block text-xs text-[#8a6e74] dark:text-gray-500">
                Ex.: login em https://app.sua-clinica.com.br/login
                {config.url_login ? (
                  <>
                    {" "}
                    · Atual:{" "}
                    <a href={config.url_login} className="text-pink-600 underline" target="_blank" rel="noreferrer">
                      {config.url_login}
                    </a>
                  </>
                ) : null}
              </span>
            </label>

            <label className="block space-y-1.5">
              <span className="text-sm font-medium text-gray-900 dark:text-gray-100">
                Domínio da agenda (páginas públicas)
              </span>
              <input
                type="text"
                value={dominioPublico}
                onChange={(e) => setDominioPublico(e.target.value)}
                placeholder="agenda.sua-clinica.com.br"
                className="w-full rounded-xl border border-gray-200 bg-white px-3 py-2.5 text-sm text-gray-900 outline-none focus:border-pink-300 dark:border-gray-600 dark:bg-gray-900 dark:text-gray-100"
                autoComplete="off"
                spellCheck={false}
              />
              <span className="block text-xs text-[#8a6e74] dark:text-gray-500">
                Agendamento, termo, comprovante e confirmação
                {config.url_agendamento ? (
                  <>
                    {" "}
                    · Atual:{" "}
                    <a
                      href={config.url_agendamento}
                      className="text-pink-600 underline"
                      target="_blank"
                      rel="noreferrer"
                    >
                      {config.url_agendamento}
                    </a>
                  </>
                ) : null}
              </span>
            </label>

            <div className="rounded-xl border border-[#f0e4e6] bg-[#fbf6f4] px-3 py-3 text-xs text-[#8a6e74] dark:border-gray-600 dark:bg-gray-900/50 dark:text-gray-400">
              <p className="font-medium text-gray-800 dark:text-gray-200">DNS (pedir ao provedor do domínio)</p>
              <ul className="mt-1 list-disc space-y-0.5 pl-4">
                <li>
                  A · <code>app</code> → {ip}
                </li>
                <li>
                  A · <code>agenda</code> → {ip}
                </li>
              </ul>
              <p className="mt-2">
                Depois do DNS, a LWK emite o SSL. Deixe em branco para voltar aos links em lwksistemas.com.br.
              </p>
            </div>

            {erro ? (
              <p className="text-sm text-red-600 dark:text-red-400">{erro}</p>
            ) : null}
            {aviso ? (
              <p className="text-sm text-emerald-700 dark:text-emerald-400">{aviso}</p>
            ) : null}

            <button
              type="button"
              onClick={() => void salvar()}
              disabled={saving}
              className="inline-flex items-center gap-2 rounded-xl bg-pink-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-pink-700 disabled:opacity-60"
            >
              {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              Salvar
            </button>
          </div>
        ) : (
          <p className="text-sm text-red-600">{erro || "Não foi possível carregar."}</p>
        )}
      </ClinicaBelezaPageContent>
    </>
  );
}
