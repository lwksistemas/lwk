"use client";

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import apiClient from "@/lib/api-client";
import { authService } from "@/lib/auth";
import { formatarDataHoraFinanceira } from "@/lib/financeiro-hora";

type Sessao = {
  id: string;
  atual: boolean;
  dispositivo: string;
  sistema: string;
  navegador: string;
  entrada: string;
  ultima_atividade: string;
};

type Lista = { limite: number; usadas: number; sessoes: Sessao[] };

function texto(valor: string) {
  return valor.trim() || "Não identificado";
}

function quando(valor: string) {
  const textoHora = formatarDataHoraFinanceira(valor);
  return textoHora === "—" ? "Não identificado" : textoHora;
}

export function DispositivosFinanceiro({
  slug,
  aberto,
  onFechar,
}: {
  slug: string;
  aberto: boolean;
  onFechar: () => void;
}) {
  const [lista, setLista] = useState<Lista | null>(null);
  const [erro, setErro] = useState("");
  const [confirma, setConfirma] = useState<{ id?: string; outras?: boolean; atual?: boolean } | null>(null);

  useEffect(() => {
    if (!aberto) return;
    let ativo = true;
    apiClient
      .get<Lista>("/financeiro/sessoes/")
      .then((resposta) => {
        if (ativo) setLista(resposta.data);
      })
      .catch(() => {
        if (ativo) setErro("Não foi possível carregar os dispositivos.");
      });
    return () => {
      ativo = false;
    };
  }, [aberto]);

  async function encerrar() {
    if (!confirma) return;
    setErro("");
    try {
      if (confirma.outras) {
        await apiClient.post("/financeiro/sessoes/encerrar-outras/");
      } else if (confirma.id) {
        await apiClient.post(`/financeiro/sessoes/${confirma.id}/encerrar/`);
        if (confirma.atual) {
          authService.logout();
          window.location.href = `/loja/${slug}/login`;
          return;
        }
      }
      const resposta = await apiClient.get<Lista>("/financeiro/sessoes/");
      setLista(resposta.data);
      setConfirma(null);
    } catch {
      setErro("Não foi possível encerrar a sessão.");
    }
  }

  if (!aberto || typeof document === "undefined") return null;

  return createPortal(
        <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-slate-900/40 p-4">
          <div className="max-h-[80vh] w-full max-w-lg overflow-auto rounded-2xl bg-white p-4 shadow-xl" role="dialog" aria-label="Dispositivos conectados">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="text-base font-semibold text-slate-900">Dispositivos conectados</h2>
                <p className="text-sm text-slate-500">
                  {lista ? "O mesmo usuário fica conectado em um aparelho por vez." : "Carregando…"}
                </p>
              </div>
              <button type="button" className="text-sm text-slate-500" onClick={() => { setConfirma(null); onFechar(); }}>
                Fechar
              </button>
            </div>
            {erro && <p className="mt-3 text-sm text-red-600">{erro}</p>}
            <ul className="mt-3 space-y-2">
              {(lista?.sessoes || []).map((sessao) => (
                <li key={sessao.id} className="rounded-xl border border-slate-200 p-3 text-sm">
                  <div className="flex items-center justify-between gap-2">
                    <p className="font-medium text-slate-900">{texto(sessao.dispositivo)}</p>
                    {sessao.atual && <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-xs text-emerald-800">Esta sessão</span>}
                  </div>
                  <p className="text-slate-600">{texto(sessao.sistema)} · {texto(sessao.navegador)}</p>
                  <p className="text-xs text-slate-500">Entrada: {quando(sessao.entrada)}</p>
                  <p className="text-xs text-slate-500">Última atividade: {quando(sessao.ultima_atividade)}</p>
                  <button
                    type="button"
                    className="mt-2 text-xs font-medium text-red-700"
                    onClick={() => setConfirma({ id: sessao.id, atual: sessao.atual })}
                  >
                    Encerrar esta sessão
                  </button>
                </li>
              ))}
            </ul>
            {lista && lista.usadas > 1 && (
              <button type="button" className="mt-3 text-sm font-medium text-red-700" onClick={() => setConfirma({ outras: true })}>
                Encerrar todas as outras sessões
              </button>
            )}
            {confirma && (
              <div className="mt-4 rounded-xl bg-slate-50 p-3">
                <p className="text-sm text-slate-700">
                  {confirma.outras
                    ? "Encerrar todas as outras sessões? Esta sessão continua."
                    : confirma.atual
                      ? "Encerrar esta sessão? Você sairá da conta neste aparelho."
                      : "Encerrar esta sessão?"}
                </p>
                <div className="mt-2 flex gap-2">
                  <button type="button" className="rounded-lg bg-red-700 px-3 py-1.5 text-sm text-white" onClick={encerrar}>
                    Confirmar
                  </button>
                  <button type="button" className="rounded-lg px-3 py-1.5 text-sm text-slate-600" onClick={() => setConfirma(null)}>
                    Cancelar
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>,
    document.body,
  );
}
