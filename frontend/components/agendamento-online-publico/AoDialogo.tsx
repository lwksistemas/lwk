"use client";

import {
  useEffect,
  useId,
  useRef,
  type CSSProperties,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";
import {
  AlertTriangle,
  CheckCircle2,
  Loader2,
  X,
  type LucideIcon,
} from "lucide-react";

export type AoDialogoVariante = "confirm" | "danger" | "success" | "warning" | "error" | "info";

export type AoDialogoAcao = {
  label: string;
  onClick?: () => void;
  href?: string;
  target?: string;
  rel?: string;
  variante?: "primary" | "secondary" | "danger" | "ghost" | "whatsapp";
  loading?: boolean;
  disabled?: boolean;
  autoFocus?: boolean;
};

type Props = {
  aberto: boolean;
  onFechar: () => void;
  titulo: string;
  mensagem?: ReactNode;
  children?: ReactNode;
  variante?: AoDialogoVariante;
  icone?: LucideIcon;
  acoes?: AoDialogoAcao[];
  /** Impede fechar (ex.: durante loading). */
  bloqueado?: boolean;
  fecharNoFundo?: boolean;
};

const ESTILO_ICONE: Record<
  AoDialogoVariante,
  { wrap: CSSProperties; IconDefault: LucideIcon }
> = {
  confirm: {
    wrap: { backgroundColor: "color-mix(in srgb, var(--ao-primary) 14%, white)", color: "var(--ao-primary)" },
    IconDefault: CheckCircle2,
  },
  danger: {
    wrap: { backgroundColor: "#FEF2F2", color: "#DC2626" },
    IconDefault: AlertTriangle,
  },
  success: {
    wrap: { backgroundColor: "#ECFDF5", color: "#059669" },
    IconDefault: CheckCircle2,
  },
  warning: {
    wrap: { backgroundColor: "#FFFBEB", color: "#D97706" },
    IconDefault: AlertTriangle,
  },
  error: {
    wrap: { backgroundColor: "#FEF2F2", color: "#DC2626" },
    IconDefault: AlertTriangle,
  },
  info: {
    wrap: { backgroundColor: "color-mix(in srgb, var(--ao-primary) 12%, white)", color: "var(--ao-primary)" },
    IconDefault: CheckCircle2,
  },
};

function classeBotao(variante: AoDialogoAcao["variante"]) {
  switch (variante) {
    case "danger":
      return "bg-red-600 text-white hover:bg-red-700 disabled:bg-red-400";
    case "whatsapp":
      return "bg-[#25D366] text-white hover:opacity-95";
    case "ghost":
      return "border border-transparent bg-transparent text-gray-600 hover:bg-gray-50";
    case "secondary":
      return "border border-pink-200 bg-white hover:bg-pink-50";
    case "primary":
    default:
      return "text-white hover:opacity-95 disabled:opacity-60";
  }
}

/**
 * Modal reutilizável do Agendamento Online (confirmação, sucesso, atenção, erro).
 * Usa as CSS vars --ao-primary/--ao-secondary do wizard.
 */
export function AoDialogo({
  aberto,
  onFechar,
  titulo,
  mensagem,
  children,
  variante = "confirm",
  icone,
  acoes = [],
  bloqueado = false,
  fecharNoFundo = true,
}: Props) {
  const tituloId = useId();
  const painelRef = useRef<HTMLDivElement>(null);
  const estilo = ESTILO_ICONE[variante];
  const Icon = icone || estilo.IconDefault;

  useEffect(() => {
    if (!aberto) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !bloqueado) onFechar();
    };
    document.addEventListener("keydown", onKey);
    // Foco inicial no painel / botão autofocus
    const t = window.setTimeout(() => {
      const autofocus = painelRef.current?.querySelector<HTMLElement>("[data-ao-autofocus='1']");
      (autofocus || painelRef.current)?.focus();
    }, 10);
    return () => {
      document.body.style.overflow = prev;
      document.removeEventListener("keydown", onKey);
      window.clearTimeout(t);
    };
  }, [aberto, bloqueado, onFechar]);

  if (!aberto || typeof document === "undefined") return null;

  return createPortal(
    <div
      className="fixed inset-0 z-[80] flex items-end justify-center p-0 sm:items-center sm:p-4"
      role="presentation"
    >
      <button
        type="button"
        aria-label="Fechar"
        className="absolute inset-0 bg-black/45 backdrop-blur-[2px]"
        disabled={bloqueado}
        onClick={() => {
          if (!bloqueado && fecharNoFundo) onFechar();
        }}
      />
      <div
        ref={painelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={tituloId}
        tabIndex={-1}
        className="relative z-[81] flex max-h-[min(92dvh,40rem)] w-full max-w-md flex-col overflow-hidden rounded-t-3xl border border-pink-100 bg-white shadow-[0_24px_60px_-20px_rgba(15,23,42,0.45)] outline-none sm:max-h-[90dvh] sm:rounded-3xl"
      >
        <div className="flex shrink-0 items-start gap-3 border-b border-pink-50 px-4 pb-3 pt-4 sm:px-5">
          <span
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl"
            style={estilo.wrap}
            aria-hidden
          >
            <Icon className="h-5 w-5" strokeWidth={2.25} />
          </span>
          <div className="min-w-0 flex-1 pt-0.5">
            <h2 id={tituloId} className="text-lg font-bold tracking-tight text-gray-900">
              {titulo}
            </h2>
            {mensagem ? (
              <div className="mt-1 text-sm leading-snug text-gray-600">{mensagem}</div>
            ) : null}
          </div>
          <button
            type="button"
            onClick={onFechar}
            disabled={bloqueado}
            className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-gray-400 transition hover:bg-gray-100 hover:text-gray-700 disabled:opacity-40"
            aria-label="Fechar"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-3 sm:px-5">
          {children}
        </div>

        {acoes.length > 0 ? (
          <div className="flex shrink-0 flex-col gap-2 border-t border-pink-50 bg-[#fffafb]/90 px-4 py-3 sm:px-5">
            {acoes.map((acao) => {
              const cls = `inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-full px-4 text-sm font-semibold transition disabled:cursor-not-allowed ${classeBotao(acao.variante)}`;
              const style: CSSProperties | undefined =
                acao.variante === "primary" || !acao.variante
                  ? { backgroundColor: "var(--ao-primary)" }
                  : acao.variante === "secondary"
                    ? { color: "var(--ao-primary)" }
                    : undefined;
              const conteudo = (
                <>
                  {acao.loading ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                  {acao.label}
                </>
              );
              if (acao.href) {
                return (
                  <a
                    key={acao.label}
                    href={acao.href}
                    target={acao.target || "_blank"}
                    rel={acao.rel || "noopener noreferrer"}
                    className={cls}
                    style={style}
                    data-ao-autofocus={acao.autoFocus ? "1" : undefined}
                    onClick={() => acao.onClick?.()}
                  >
                    {conteudo}
                  </a>
                );
              }
              return (
                <button
                  key={acao.label}
                  type="button"
                  className={cls}
                  style={style}
                  disabled={acao.disabled || acao.loading || bloqueado}
                  data-ao-autofocus={acao.autoFocus ? "1" : undefined}
                  onClick={() => acao.onClick?.()}
                >
                  {conteudo}
                </button>
              );
            })}
          </div>
        ) : null}
      </div>
    </div>,
    document.body,
  );
}

/** Quadro de resumo do agendamento dentro do diálogo. */
export function AoDialogoResumo({
  itens,
}: {
  itens: { rotulo: string; valor: string }[];
}) {
  const linhas = itens.filter((i) => i.valor.trim());
  if (!linhas.length) return null;
  return (
    <div className="rounded-2xl border border-pink-100 bg-[#fffafb] p-3">
      <ul className="space-y-2">
        {linhas.map((item) => (
          <li key={item.rotulo} className="min-w-0">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-gray-400">
              {item.rotulo}
            </p>
            <p className="text-sm font-semibold text-gray-900 break-words">{item.valor}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Quadro de atenção (âmbar). */
export function AoDialogoAtencao({ children }: { children: ReactNode }) {
  return (
    <div className="mt-3 rounded-2xl border border-amber-200 bg-amber-50 px-3 py-2.5 text-sm text-amber-900">
      {children}
    </div>
  );
}
