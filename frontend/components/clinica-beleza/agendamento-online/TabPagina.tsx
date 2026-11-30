"use client";

import { useEffect, useMemo, useState } from "react";
import { Copy, ExternalLink, Loader2, MessageCircle, QrCode } from "lucide-react";
import { ImageUploadMedia } from "@/components/ImageUploadMedia";
import { useToast } from "@/components/ui/Toast";
import {
  agendamentoOnlineAdminApi,
  mensagemErroAgendamentoOnline,
  type AgendamentoOnlineConfig,
} from "@/lib/clinica-beleza-api/agendamento-online";
import {
  Field,
  SaveBar,
  SectionCard,
  SecondaryButton,
  TextArea,
  TextInput,
  ToggleRow,
  useConfigDraft,
} from "./ui";

const CAMPOS = [
  "nome_publico",
  "texto_apresentacao",
  "logo_url",
  "banner_url",
  "cor_primaria",
  "cor_secundaria",
  "endereco_publico",
  "telefone_publico",
  "whatsapp_secretaria",
  "botao_whatsapp_ativo",
  "politica_privacidade",
] as const;

function ColorInput({
  label,
  value,
  onChange,
  fallback,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  fallback: string;
}) {
  const valido = /^#[0-9a-fA-F]{6}$/.test(value);
  return (
    <Field label={label}>
      <div className="flex items-center gap-2">
        <input
          type="color"
          aria-label={label}
          value={valido ? value : fallback}
          onChange={(e) => onChange(e.target.value)}
          className="h-10 w-12 cursor-pointer rounded-lg border border-[#e8d9dc] bg-white p-1"
        />
        <input
          value={value}
          placeholder={fallback}
          onChange={(e) => onChange(e.target.value)}
          className="w-full rounded-xl border border-[#e8d9dc] bg-white px-3 py-2 text-sm dark:border-gray-600 dark:bg-gray-900 dark:text-gray-100"
        />
      </div>
    </Field>
  );
}

export function TabPagina({
  cfg,
  slug,
  primary,
  onSaved,
}: {
  cfg: AgendamentoOnlineConfig;
  slug: string;
  primary: string;
  onSaved: (c: AgendamentoOnlineConfig) => void;
}) {
  const toast = useToast();
  const { draft, set, save, saving, dirty } = useConfigDraft(cfg, CAMPOS, onSaved);
  const [mostrarQr, setMostrarQr] = useState(false);
  const [qrDataUrl, setQrDataUrl] = useState("");
  const [qrLink, setQrLink] = useState("");
  const [qrLoading, setQrLoading] = useState(false);
  const [qrErro, setQrErro] = useState("");

  const linkCompleto = useMemo(() => {
    const path = cfg.link_publico || `/loja/${slug}/agendamento-online`;
    if (path.startsWith("http://") || path.startsWith("https://")) return path;
    if (typeof window === "undefined") return path;
    return `${window.location.origin}${path}`;
  }, [cfg.link_publico, slug]);

  const nomeClinica = draft.nome_publico || "nossa clínica";
  const mensagemWa = `Agende seu horário online em ${nomeClinica}: ${linkCompleto}`;

  useEffect(() => {
    if (!mostrarQr) return;
    let vivo = true;
    setQrLoading(true);
    setQrErro("");
    void (async () => {
      try {
        const data = await agendamentoOnlineAdminApi.getQr();
        if (!vivo) return;
        setQrDataUrl(data.qr_data_url || (data.qr_base64 ? `data:image/png;base64,${data.qr_base64}` : ""));
        setQrLink(data.link || linkCompleto);
      } catch (err) {
        if (!vivo) return;
        setQrDataUrl("");
        setQrErro(mensagemErroAgendamentoOnline(err, "Não foi possível gerar o QR Code."));
      } finally {
        if (vivo) setQrLoading(false);
      }
    })();
    return () => {
      vivo = false;
    };
  }, [mostrarQr, linkCompleto]);

  const copiar = async () => {
    try {
      await navigator.clipboard.writeText(linkCompleto);
      toast.success("Link copiado.");
    } catch {
      toast.error("Não foi possível copiar. Selecione o link manualmente.");
    }
  };

  return (
    <div className="space-y-4">
      <SectionCard title="Link da página pública" description="Compartilhe com seus clientes em redes sociais, bio e WhatsApp.">
        <div className="rounded-2xl border border-pink-200 bg-pink-50 px-3 py-2.5 text-sm break-all text-gray-900 dark:bg-pink-950/20 dark:text-gray-100">
          {linkCompleto}
        </div>
        {!cfg.ativo ? (
          <p className="text-xs text-amber-700">
            O agendamento online está desativado. Ative na aba Geral para a página aceitar pedidos.
          </p>
        ) : null}
        <div className="flex flex-wrap gap-2">
          <SecondaryButton href={linkCompleto} target="_blank">
            <ExternalLink className="h-4 w-4" /> Visualizar
          </SecondaryButton>
          <SecondaryButton onClick={copiar}>
            <Copy className="h-4 w-4" /> Copiar link
          </SecondaryButton>
          <SecondaryButton href={`https://wa.me/?text=${encodeURIComponent(mensagemWa)}`} target="_blank">
            <MessageCircle className="h-4 w-4" /> Compartilhar no WhatsApp
          </SecondaryButton>
          <SecondaryButton onClick={() => setMostrarQr((v) => !v)}>
            <QrCode className="h-4 w-4" /> {mostrarQr ? "Ocultar QR Code" : "QR Code"}
          </SecondaryButton>
        </div>
        {mostrarQr ? (
          <div className="flex flex-col items-start gap-2">
            {qrLoading ? (
              <div className="flex h-[200px] w-[200px] items-center justify-center rounded-2xl border border-[#f0e4e6] bg-white text-sm text-[#8a6e74]">
                <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Gerando…
              </div>
            ) : qrDataUrl ? (
              <>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={qrDataUrl}
                  alt="QR Code do link de agendamento online"
                  width={200}
                  height={200}
                  className="rounded-2xl border border-[#f0e4e6] bg-white p-2"
                />
                <a
                  href={qrDataUrl}
                  download="agendamento-online-qr.png"
                  className="text-xs underline"
                  style={{ color: primary }}
                >
                  Baixar PNG
                </a>
                {qrLink ? (
                  <p className="max-w-md break-all text-[11px] text-[#8a6e74]">{qrLink}</p>
                ) : null}
              </>
            ) : (
              <p className="text-sm text-amber-700">{qrErro || "QR Code indisponível."}</p>
            )}
          </div>
        ) : null}
      </SectionCard>

      <SectionCard title="Identidade da página" description="Deixe em branco para usar os dados da clínica.">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          <TextInput
            label="Nome comercial / fantasia"
            value={draft.nome_publico}
            onChange={(v) => set("nome_publico", v)}
            hint="Preferencialmente o nome fantasia exibido ao público."
          />
          <TextInput
            label="Telefone / WhatsApp público"
            value={draft.telefone_publico}
            onChange={(v) => set("telefone_publico", v)}
          />
          <ColorInput label="Cor primária" value={draft.cor_primaria} onChange={(v) => set("cor_primaria", v)} fallback="#ec4899" />
          <ColorInput label="Cor secundária" value={draft.cor_secundaria} onChange={(v) => set("cor_secundaria", v)} fallback="#db2777" />
        </div>
        <div className="grid gap-4 lg:grid-cols-2">
          <Field label="Logomarca completa">
            <ImageUploadMedia
              value={draft.logo_url}
              onChange={(url) => set("logo_url", url)}
              folder="logos"
              description="Sem recorte circular. Use a marca completa da clínica."
            />
            <TextInput
              label="Ou cole a URL do logo"
              value={draft.logo_url}
              onChange={(v) => set("logo_url", v)}
              placeholder="https://"
            />
          </Field>
          <Field label="Imagem da modelo (lado esquerdo)">
            <ImageUploadMedia
              value={draft.banner_url}
              onChange={(url) => set("banner_url", url)}
              folder="fotos"
              description="Foto de estética exibida no fundo da apresentação do agendamento."
            />
            <TextInput
              label="Ou cole a URL da imagem"
              value={draft.banner_url}
              onChange={(v) => set("banner_url", v)}
              placeholder="https://"
            />
          </Field>
        </div>
        <TextInput label="Endereço" value={draft.endereco_publico} onChange={(v) => set("endereco_publico", v)} />
        <TextArea
          label="Texto de apresentação"
          value={draft.texto_apresentacao}
          onChange={(v) => set("texto_apresentacao", v)}
          hint='Padrão: "Agende seu atendimento de forma prática, rápida e segura."'
        />
        <div className="rounded-2xl border border-[#f0e4e6] bg-[#fffafb] p-4 dark:border-gray-700 dark:bg-gray-900/40">
          <p className="mb-3 text-sm font-semibold text-gray-900 dark:text-gray-100">
            Contato da secretária (WhatsApp)
          </p>
          <p className="mb-3 text-xs text-[#8a6e74]">
            Número usado no cabeçalho e no botão da página pública.
          </p>
          <div className="space-y-3">
            <ToggleRow
              label="Exibir botões de WhatsApp"
              checked={Boolean(draft.botao_whatsapp_ativo)}
              onChange={(v) => set("botao_whatsapp_ativo", v)}
              primary={primary}
            />
            <TextInput
              label="WhatsApp da secretária"
              value={draft.whatsapp_secretaria}
              onChange={(v) => set("whatsapp_secretaria", v)}
              hint="Se vazio, usa o telefone público acima. Formato: DDD + número."
              placeholder="11999999999"
            />
          </div>
        </div>
        <TextArea
          label="Política de privacidade"
          hint="Exibida no formulário de dados pessoais."
          rows={4}
          value={draft.politica_privacidade}
          onChange={(v) => set("politica_privacidade", v)}
        />
      </SectionCard>

      <SaveBar dirty={dirty} saving={saving} onSave={save} primary={primary} />
    </div>
  );
}
