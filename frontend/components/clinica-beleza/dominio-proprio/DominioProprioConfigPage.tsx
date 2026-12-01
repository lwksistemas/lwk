"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Copy, Globe, Loader2, RefreshCw, XCircle } from "lucide-react";
import { ClinicaBelezaPageContent } from "@/components/clinica-beleza/ClinicaBelezaPageContent";
import { ClinicaBelezaStandardPageHeader } from "@/components/clinica-beleza/ClinicaBelezaPageHeaderContext";
import {
  dominioProprioApi,
  type DominioHostStatus,
  type DominioProprioConfig,
  type DominioProprioVerificacao,
} from "@/lib/clinica-beleza-api/client-ops";

function mensagemErro(err: unknown): string {
  if (err && typeof err === "object" && "error" in err) {
    const texto = (err as { error?: unknown }).error;
    if (typeof texto === "string" && texto.trim()) return texto;
  }
  if (err && typeof err === "object" && "response" in err) {
    const data = (err as { response?: { data?: { error?: string } } }).response?.data;
    if (data?.error) return data.error;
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

function StatusLinha({ ok, label, detalhe }: { ok: boolean; label: string; detalhe?: string }) {
  return (
    <div className="flex items-start gap-2 text-sm">
      {ok ? (
        <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
      ) : (
        <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
      )}
      <div className="min-w-0">
        <p className="font-medium text-gray-900 dark:text-gray-100">{label}</p>
        {detalhe ? <p className="text-xs text-[#8a6e74] dark:text-gray-400">{detalhe}</p> : null}
      </div>
    </div>
  );
}

function CardStatusDominio({
  titulo,
  status,
  onCopiar,
}: {
  titulo: string;
  status: DominioHostStatus | null;
  onCopiar: (url: string) => void;
}) {
  if (!status?.host) {
    return (
      <div className="rounded-xl border border-dashed border-gray-200 p-4 text-sm text-[#8a6e74] dark:border-gray-600 dark:text-gray-400">
        <p className="font-medium text-gray-800 dark:text-gray-200">{titulo}</p>
        <p className="mt-1 text-xs">Domínio ainda não configurado.</p>
      </div>
    );
  }
  return (
    <div className="space-y-3 rounded-xl border border-gray-200 bg-[#fbf6f4]/60 p-4 dark:border-gray-600 dark:bg-gray-900/40">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-sm font-semibold text-gray-900 dark:text-gray-100">{titulo}</p>
          <p className="text-xs text-[#8a6e74] dark:text-gray-400">{status.host}</p>
        </div>
        {status.url ? (
          <button
            type="button"
            onClick={() => onCopiar(status.url)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-2.5 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-50 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-200"
          >
            <Copy className="h-3.5 w-3.5" />
            Copiar endereço
          </button>
        ) : null}
      </div>
      <StatusLinha ok={status.dns.ok} label="DNS" detalhe={status.dns.mensagem} />
      <StatusLinha ok={status.validacao.ok} label="Validação do domínio" detalhe={status.validacao.mensagem} />
      <StatusLinha ok={status.ssl.ok} label="Certificado SSL" detalhe={status.ssl.mensagem} />
      <StatusLinha ok={status.funcionando} label="Funcionamento" detalhe={status.http.mensagem} />
      {status.renovacao_ssl ? (
        <p className="text-[11px] text-[#8a6e74] dark:text-gray-500">{status.renovacao_ssl}</p>
      ) : null}
    </div>
  );
}

export function DominioProprioConfigPage({ voltarHref }: { voltarHref: string }) {
  const [config, setConfig] = useState<DominioProprioConfig | null>(null);
  const [dominioApp, setDominioApp] = useState("");
  const [dominioPublico, setDominioPublico] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [verificando, setVerificando] = useState(false);
  const [status, setStatus] = useState<DominioProprioVerificacao | null>(null);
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

  async function verificar() {
    setVerificando(true);
    setErro("");
    try {
      const dados = await dominioProprioApi.verificar({
        dominio_app: limparHost(dominioApp),
        dominio_publico: limparHost(dominioPublico),
      });
      setStatus(dados);
    } catch (err) {
      setErro(mensagemErro(err));
    } finally {
      setVerificando(false);
    }
  }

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
        "Salvo. O SSL é renovado automaticamente. Os endereços em lwksistemas.com.br continuam funcionando.",
      );
      const st = await dominioProprioApi.verificar({
        dominio_app: dados.dominio_app || "",
        dominio_publico: dados.dominio_publico || "",
      });
      setStatus(st);
    } catch (err) {
      setErro(mensagemErro(err));
    } finally {
      setSaving(false);
    }
  }

  function copiar(url: string) {
    void navigator.clipboard.writeText(url).then(() => {
      setAviso(`Copiado: ${url}`);
    });
  }

  const ip = config?.ip_dns || status?.ip_dns || "201.23.81.50";

  return (
    <>
      <ClinicaBelezaStandardPageHeader
        title="Domínio próprio"
        subtitle="Login e páginas públicas com a marca da clínica"
        showOffline={false}
        icon={Globe}
        backHref={voltarHref}
      />
      <ClinicaBelezaPageContent className="max-w-3xl space-y-4">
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
              Só salve depois que o DNS estiver propagado.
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
                O certificado SSL é emitido e renovado automaticamente. Deixe em branco para usar só os links em
                lwksistemas.com.br.
              </p>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <CardStatusDominio titulo="App (login)" status={status?.app || null} onCopiar={copiar} />
              <CardStatusDominio titulo="Agenda (público)" status={status?.publico || null} onCopiar={copiar} />
            </div>

            {erro ? <p className="text-sm text-red-600 dark:text-red-400">{erro}</p> : null}
            {aviso ? <p className="text-sm text-emerald-700 dark:text-emerald-400">{aviso}</p> : null}

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => void verificar()}
                disabled={verificando}
                className="inline-flex items-center gap-2 rounded-xl border border-pink-200 bg-white px-4 py-2.5 text-sm font-medium text-pink-700 hover:bg-pink-50 disabled:opacity-60 dark:border-pink-800 dark:bg-gray-900 dark:text-pink-300"
              >
                {verificando ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
                Verificar configuração
              </button>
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
          </div>
        ) : (
          <p className="text-sm text-red-600">{erro || "Não foi possível carregar."}</p>
        )}
      </ClinicaBelezaPageContent>
    </>
  );
}
