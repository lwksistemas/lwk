"use client";

import { useCallback, useRef, useState } from "react";
import {
  Bold,
  Heading2,
  Italic,
  List,
  Maximize2,
  Minimize2,
  Variable,
} from "lucide-react";
import { FORM_INPUT_CLASS } from "@/components/clinica-beleza/procedimentos-page/procedimentos-page-types";

export const TERMO_VARIAVEIS = [
  { token: "{paciente_nome}", label: "Nome do paciente" },
  { token: "{paciente_cpf}", label: "CPF do paciente" },
  { token: "{profissional_nome}", label: "Nome do profissional" },
  { token: "{profissional_conselho}", label: "Conselho do profissional" },
  { token: "{clinica_nome}", label: "Nome da clínica" },
  { token: "{procedimentos}", label: "Procedimentos vinculados" },
  { token: "{data}", label: "Data" },
] as const;

type Props = {
  value: string;
  onChange: (value: string) => void;
  rows?: number;
  placeholder?: string;
  accentColor: string;
  labelHint?: string;
};

function wrapSelection(
  value: string,
  start: number,
  end: number,
  before: string,
  after: string,
) {
  const selected = value.slice(start, end) || "texto";
  const next = value.slice(0, start) + before + selected + after + value.slice(end);
  return {
    next,
    cursorStart: start + before.length,
    cursorEnd: start + before.length + selected.length,
  };
}

export function TermoTextoEditor({
  value,
  onChange,
  rows = 14,
  placeholder,
  accentColor,
  labelHint,
}: Props) {
  const ref = useRef<HTMLTextAreaElement>(null);
  const [fullscreen, setFullscreen] = useState(false);
  const [showVars, setShowVars] = useState(false);

  const applyWrap = useCallback(
    (before: string, after: string) => {
      const el = ref.current;
      if (!el) {
        onChange(`${before}texto${after}`);
        return;
      }
      const start = el.selectionStart;
      const end = el.selectionEnd;
      const { next, cursorStart, cursorEnd } = wrapSelection(value, start, end, before, after);
      onChange(next);
      requestAnimationFrame(() => {
        el.focus();
        el.setSelectionRange(cursorStart, cursorEnd);
      });
    },
    [onChange, value],
  );

  const applyLinePrefix = useCallback(
    (prefix: string) => {
      const el = ref.current;
      if (!el) {
        onChange(`${prefix}${value}`);
        return;
      }
      const start = el.selectionStart;
      const lineStart = value.lastIndexOf("\n", Math.max(0, start - 1)) + 1;
      const next = value.slice(0, lineStart) + prefix + value.slice(lineStart);
      onChange(next);
      requestAnimationFrame(() => {
        el.focus();
        const pos = start + prefix.length;
        el.setSelectionRange(pos, pos);
      });
    },
    [onChange, value],
  );

  const insertToken = useCallback(
    (token: string) => {
      const el = ref.current;
      if (!el) {
        onChange(value + token);
        setShowVars(false);
        return;
      }
      const start = el.selectionStart;
      const end = el.selectionEnd;
      const next = value.slice(0, start) + token + value.slice(end);
      onChange(next);
      setShowVars(false);
      requestAnimationFrame(() => {
        el.focus();
        const pos = start + token.length;
        el.setSelectionRange(pos, pos);
      });
    },
    [onChange, value],
  );

  const editor = (
    <div className={`flex flex-col ${fullscreen ? "h-full" : ""}`}>
      <div className="flex flex-wrap items-center gap-1 border border-b-0 border-gray-200 dark:border-neutral-700 rounded-t-lg bg-gray-50 dark:bg-neutral-900/60 px-2 py-1.5">
        <button
          type="button"
          title="Negrito"
          onClick={() => applyWrap("**", "**")}
          className="p-1.5 rounded hover:bg-white dark:hover:bg-neutral-800 text-gray-700 dark:text-gray-200"
        >
          <Bold size={15} />
        </button>
        <button
          type="button"
          title="Itálico"
          onClick={() => applyWrap("*", "*")}
          className="p-1.5 rounded hover:bg-white dark:hover:bg-neutral-800 text-gray-700 dark:text-gray-200"
        >
          <Italic size={15} />
        </button>
        <button
          type="button"
          title="Título"
          onClick={() => applyLinePrefix("## ")}
          className="p-1.5 rounded hover:bg-white dark:hover:bg-neutral-800 text-gray-700 dark:text-gray-200"
        >
          <Heading2 size={15} />
        </button>
        <button
          type="button"
          title="Lista"
          onClick={() => applyLinePrefix("- ")}
          className="p-1.5 rounded hover:bg-white dark:hover:bg-neutral-800 text-gray-700 dark:text-gray-200"
        >
          <List size={15} />
        </button>
        <div className="relative">
          <button
            type="button"
            title="Inserir variável"
            onClick={() => setShowVars((v) => !v)}
            className="inline-flex items-center gap-1 px-2 py-1 rounded text-xs font-medium hover:bg-white dark:hover:bg-neutral-800"
            style={{ color: accentColor }}
          >
            <Variable size={14} /> Variável
          </button>
          {showVars ? (
            <div className="absolute z-20 mt-1 w-64 rounded-lg border border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 shadow-lg py-1">
              {TERMO_VARIAVEIS.map((v) => (
                <button
                  key={v.token}
                  type="button"
                  onClick={() => insertToken(v.token)}
                  className="w-full text-left px-3 py-1.5 text-xs hover:bg-gray-50 dark:hover:bg-neutral-800"
                >
                  <span className="font-medium text-gray-900 dark:text-gray-100">{v.label}</span>
                  <span className="block text-[10px] text-gray-500">{v.token}</span>
                </button>
              ))}
            </div>
          ) : null}
        </div>
        <div className="flex-1" />
        <button
          type="button"
          title={fullscreen ? "Sair da tela cheia" : "Ampliar editor"}
          onClick={() => setFullscreen((f) => !f)}
          className="p-1.5 rounded hover:bg-white dark:hover:bg-neutral-800 text-gray-700 dark:text-gray-200"
        >
          {fullscreen ? <Minimize2 size={15} /> : <Maximize2 size={15} />}
        </button>
      </div>
      {labelHint ? (
        <p className="text-[11px] text-gray-500 px-1 py-1 border-x border-gray-200 dark:border-neutral-700 bg-white dark:bg-neutral-950">
          {labelHint}
        </p>
      ) : null}
      <textarea
        ref={ref}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        rows={fullscreen ? undefined : rows}
        placeholder={placeholder}
        className={`${FORM_INPUT_CLASS} rounded-t-none font-sans text-[14px] leading-relaxed min-h-[220px] ${
          fullscreen ? "flex-1 rounded-b-none resize-none" : ""
        }`}
      />
    </div>
  );

  if (!fullscreen) return editor;

  return (
    <div className="fixed inset-0 z-50 bg-black/50 flex items-stretch justify-center p-3 md:p-6">
      <div className="w-full max-w-5xl bg-white dark:bg-neutral-950 rounded-xl shadow-2xl flex flex-col overflow-hidden">
        <div className="px-4 py-3 border-b border-gray-200 dark:border-neutral-800 flex items-center justify-between">
          <p className="text-sm font-semibold text-gray-900 dark:text-gray-100">Editor do termo</p>
          <button
            type="button"
            onClick={() => setFullscreen(false)}
            className="text-sm text-gray-600 hover:text-gray-900 dark:text-gray-300"
          >
            Fechar
          </button>
        </div>
        <div className="flex-1 p-3 min-h-0">{editor}</div>
      </div>
    </div>
  );
}
