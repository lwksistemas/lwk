"use client";

import { useEffect, useRef, useState } from "react";
import { CalendarDays } from "lucide-react";

function soDigitos(texto: string, limite: number) {
  return texto.replace(/\D/g, "").slice(0, limite);
}

export function isoParaDataBr(iso: string) {
  const [ano, mes, dia] = (iso || "").slice(0, 10).split("-");
  return dia && mes && ano ? `${dia}/${mes}/${ano}` : "";
}

export function dataBrParaIso(texto: string) {
  const digitos = soDigitos(texto, 8);
  if (digitos.length !== 8) return "";
  return `${digitos.slice(4, 8)}-${digitos.slice(2, 4)}-${digitos.slice(0, 2)}`;
}

export function mascaraDataBr(texto: string) {
  const digitos = soDigitos(texto, 8);
  if (digitos.length <= 2) return digitos;
  if (digitos.length <= 4) return `${digitos.slice(0, 2)}/${digitos.slice(2)}`;
  return `${digitos.slice(0, 2)}/${digitos.slice(2, 4)}/${digitos.slice(4)}`;
}

export function isoParaMesBr(iso: string) {
  const [ano, mes] = (iso || "").slice(0, 7).split("-");
  return mes && ano ? `${mes}/${ano}` : "";
}

export function mesBrParaIso(texto: string) {
  const digitos = soDigitos(texto, 6);
  if (digitos.length !== 6) return "";
  return `${digitos.slice(2, 6)}-${digitos.slice(0, 2)}`;
}

export function mascaraMesBr(texto: string) {
  const digitos = soDigitos(texto, 6);
  if (digitos.length <= 2) return digitos;
  return `${digitos.slice(0, 2)}/${digitos.slice(2)}`;
}

function abrirSeletor(campo: HTMLInputElement | null) {
  if (!campo) return;
  if (typeof campo.showPicker === "function") campo.showPicker();
  else campo.click();
}

export function CampoDataFinanceira({
  rotulo,
  valor,
  onChange,
  desabilitado = false,
  className = "mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-slate-900",
}: {
  rotulo: string;
  valor: string;
  onChange: (iso: string) => void;
  desabilitado?: boolean;
  className?: string;
}) {
  const [texto, setTexto] = useState(isoParaDataBr(valor));
  const seletor = useRef<HTMLInputElement>(null);
  useEffect(() => { if (valor) setTexto(isoParaDataBr(valor)); }, [valor]);
  return (
    <div className={`relative ${className} ${desabilitado ? "bg-slate-100" : ""}`}>
      <input
        inputMode="numeric"
        aria-label={rotulo}
        placeholder="DD/MM/AAAA"
        disabled={desabilitado}
        value={texto}
        onChange={(evento) => {
          const proximo = mascaraDataBr(evento.target.value);
          setTexto(proximo);
          if (proximo.length === 10) onChange(dataBrParaIso(proximo));
          else if (proximo.length === 0) onChange("");
        }}
        className="w-full bg-transparent pr-8 outline-none disabled:bg-transparent"
      />
      <button type="button" aria-label={`Calendário de ${rotulo}`} disabled={desabilitado} onClick={() => abrirSeletor(seletor.current)} className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-500 disabled:opacity-50">
        <CalendarDays className="h-4 w-4" />
      </button>
      <input
        ref={seletor}
        type="date"
        tabIndex={-1}
        aria-hidden
        disabled={desabilitado}
        value={(valor || "").slice(0, 10)}
        onChange={(evento) => {
          onChange(evento.target.value);
          setTexto(isoParaDataBr(evento.target.value));
        }}
        className="pointer-events-none absolute h-0 w-0 opacity-0"
      />
    </div>
  );
}

export function CampoCompetenciaFinanceira({
  rotulo,
  valor,
  onChange,
  desabilitado = false,
  className = "w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-normal text-slate-900",
}: {
  rotulo: string;
  valor: string;
  onChange: (iso: string) => void;
  desabilitado?: boolean;
  className?: string;
}) {
  const [texto, setTexto] = useState(isoParaMesBr(valor));
  const seletor = useRef<HTMLInputElement>(null);
  useEffect(() => { if (valor) setTexto(isoParaMesBr(valor)); }, [valor]);
  return (
    <div className={`relative ${className} ${desabilitado ? "bg-slate-100" : ""}`}>
      <input
        inputMode="numeric"
        aria-label={rotulo}
        placeholder="MM/AAAA"
        disabled={desabilitado}
        value={texto}
        onChange={(evento) => {
          const proximo = mascaraMesBr(evento.target.value);
          setTexto(proximo);
          if (proximo.length === 7) onChange(mesBrParaIso(proximo));
          else if (proximo.length === 0) onChange("");
        }}
        className="w-full bg-transparent pr-8 outline-none disabled:bg-transparent"
      />
      <button type="button" aria-label={`Mês e ano de ${rotulo}`} disabled={desabilitado} onClick={() => abrirSeletor(seletor.current)} className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-500 disabled:opacity-50">
        <CalendarDays className="h-4 w-4" />
      </button>
      <input
        ref={seletor}
        type="month"
        tabIndex={-1}
        aria-hidden
        disabled={desabilitado}
        value={(valor || "").slice(0, 7)}
        onChange={(evento) => {
          onChange(evento.target.value);
          setTexto(isoParaMesBr(evento.target.value));
        }}
        className="pointer-events-none absolute h-0 w-0 opacity-0"
      />
    </div>
  );
}
