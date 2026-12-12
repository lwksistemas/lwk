"use client";

import { useEffect, useState } from "react";
import { History, X } from "lucide-react";
import { BotaoPrimario } from "@/components/lwk-saude/SaudeShell";
import { mensagemErro, SaudeAPI, type MedicaoDetalhe } from "@/lib/lwk-saude-api";

const ENTRADA = "w-full rounded-xl border border-[#E2E8EC] px-3 py-2 text-sm outline-none focus:border-[#0F766E]";

function paraLocal(d: Date) {
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function agoraLocal() {
  const d = new Date();
  d.setSeconds(0, 0);
  return paraLocal(d);
}

type Auditoria = Awaited<ReturnType<typeof SaudeAPI.auditoria>>;

const ACAO: Record<string, string> = { criado: "Registrado", editado: "Corrigido", excluido: "Excluído" };

function resumoFoto(f: Record<string, unknown>) {
  if (!f || !("sistolica" in f)) return "—";
  const fc = f.frequencia_cardiaca ? ` · FC ${f.frequencia_cardiaca}` : "";
  return `${f.sistolica}/${f.diastolica}${fc}`;
}

/** Lança (ou corrige, com histórico) a pressão de um aparelho de braço comum. */
export function RegistrarPressao({
  pessoaId,
  pessoa,
  aoFechar,
  aoSalvar,
  editar,
}: {
  pessoaId: number;
  pessoa: string;
  aoFechar: () => void;
  aoSalvar: () => void;
  editar?: MedicaoDetalhe;
}) {
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState("");
  const [auditoria, setAuditoria] = useState<Auditoria | null>(null);
  const fcInicial = editar?.detalhe.match(/FC (\d+)/)?.[1] ?? "";

  useEffect(() => {
    if (editar) SaudeAPI.auditoria(editar.id).then(setAuditoria).catch(() => setAuditoria([]));
  }, [editar]);

  async function enviar(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const campo = (n: string) => String(f.get(n) ?? "").trim();
    setSalvando(true);
    setErro("");
    try {
      const local = campo("medido_em");
      const dados = {
        sistolica: campo("sistolica"),
        diastolica: campo("diastolica"),
        frequencia_cardiaca: campo("frequencia_cardiaca"),
        // Envia com o fuso do navegador para o servidor não interpretar errado.
        medido_em: local ? new Date(local).toISOString() : "",
        observacao: campo("observacao"),
      };
      if (editar) await SaudeAPI.editarPressao(editar.id, dados);
      else await SaudeAPI.registrarPressao(pessoaId, dados);
      aoSalvar();
    } catch (falha) {
      setErro(mensagemErro(falha));
      setSalvando(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/40 p-3" role="dialog" aria-modal="true">
      <form onSubmit={enviar} className="max-h-[92dvh] w-full max-w-lg space-y-4 overflow-y-auto rounded-2xl bg-white p-5 shadow-xl">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg font-semibold">{editar ? "Corrigir pressão arterial" : "Registrar pressão arterial"}</h2>
            <p className="text-xs text-gray-500">{pessoa} · aparelho de pressão comum</p>
          </div>
          <button type="button" onClick={aoFechar} className="grid h-11 w-11 place-items-center rounded-xl hover:bg-gray-100" aria-label="Fechar"><X size={18} /></button>
        </div>
        <div className="grid grid-cols-2 gap-3 max-[379px]:grid-cols-1">
          <label className="block text-sm">
            <span className="font-medium text-gray-700">Sistólica (máxima)</span>
            <input name="sistolica" type="number" inputMode="numeric" min={50} max={260} required placeholder="120" defaultValue={editar?.valor_numero ?? undefined} className={`${ENTRADA} mt-1 text-lg font-semibold`} autoFocus />
          </label>
          <label className="block text-sm">
            <span className="font-medium text-gray-700">Diastólica (mínima)</span>
            <input name="diastolica" type="number" inputMode="numeric" min={30} max={160} required placeholder="80" defaultValue={editar?.valor2_numero ?? undefined} className={`${ENTRADA} mt-1 text-lg font-semibold`} />
          </label>
          <label className="block text-sm">
            <span className="font-medium text-gray-700">Frequência cardíaca (bpm)</span>
            <input name="frequencia_cardiaca" type="number" inputMode="numeric" min={25} max={250} placeholder="Opcional" defaultValue={fcInicial} className={`${ENTRADA} mt-1`} />
          </label>
          <label className="block text-sm">
            <span className="font-medium text-gray-700">Data e horário</span>
            <input name="medido_em" type="datetime-local" defaultValue={editar ? paraLocal(new Date(editar.em)) : agoraLocal()} max={agoraLocal()} required className={`${ENTRADA} mt-1`} />
          </label>
        </div>
        <label className="block text-sm">
          <span className="font-medium text-gray-700">Observações</span>
          <input name="observacao" maxLength={300} placeholder="Ex.: braço esquerdo, sentado, depois do remédio" defaultValue={editar?.observacao ?? ""} className={`${ENTRADA} mt-1`} />
        </label>
        {erro ? <p className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
        {editar ? (
          <div className="rounded-xl bg-[#F3F6F8] p-3 text-xs">
            <p className="mb-1 flex items-center gap-1 font-semibold text-gray-700"><History size={14} /> Histórico deste registro</p>
            {auditoria === null ? "Carregando…" : auditoria.length === 0 ? <span className="text-gray-500">Sem alterações registradas.</span> : (
              <ul className="space-y-1">
                {auditoria.map((a, i) => (
                  <li key={i}>
                    <b>{ACAO[a.acao] ?? a.acao}</b> em {new Date(a.em).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" })} por {a.usuario || "—"}
                    {a.acao === "editado" ? <span className="text-gray-600"> · {resumoFoto(a.antes)} → {resumoFoto(a.depois)}</span> : null}
                  </li>
                ))}
              </ul>
            )}
          </div>
        ) : null}
        <div className="flex justify-end gap-2">
          <button type="button" onClick={aoFechar} className="min-h-[44px] rounded-xl px-4 text-sm text-gray-600 hover:bg-gray-100">Cancelar</button>
          <BotaoPrimario type="submit" disabled={salvando}>{salvando ? "Salvando…" : "Salvar"}</BotaoPrimario>
        </div>
      </form>
    </div>
  );
}
