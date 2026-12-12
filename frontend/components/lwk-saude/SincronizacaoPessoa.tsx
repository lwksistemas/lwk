"use client";

import { useEffect, useState } from "react";
import { ChevronDown, Timer } from "lucide-react";
import { Cartao, COR_SAUDE } from "@/components/lwk-saude/SaudeShell";
import { duracao, SaudeAPI, type Sincronizacao } from "@/lib/lwk-saude-api";

/** Diagnóstico: quanto cada etapa do caminho relógio → servidor demora (sem a importação do pareamento). */
export function SincronizacaoPessoa({ pessoaId, dias }: { pessoaId: number; dias: number }) {
  const [aberto, setAberto] = useState(false);
  const [dados, setDados] = useState<Sincronizacao | null>(null);
  const [erro, setErro] = useState(false);

  useEffect(() => {
    if (!aberto) return;
    setErro(false);
    SaudeAPI.sincronizacao(pessoaId, Math.max(dias, 7)).then(setDados).catch(() => setErro(true));
  }, [aberto, pessoaId, dias]);

  return (
    <Cartao>
      <button type="button" onClick={() => setAberto((v) => !v)} className="flex w-full items-center justify-between text-left">
        <span className="flex items-center gap-2 font-semibold"><Timer size={18} /> Diagnóstico da sincronização</span>
        <ChevronDown size={18} className={`transition ${aberto ? "rotate-180" : ""}`} />
      </button>
      {aberto ? (
        <div className="mt-3 space-y-3">
          <p className="text-xs text-gray-500">
            Mediana (e 90% dos casos) do tempo de cada etapa, só com medições novas. O histórico importado no pareamento fica de fora.
          </p>
          {erro ? <p className="text-sm text-red-700">Não foi possível carregar.</p> : null}
          {!dados && !erro ? <p className="text-sm text-gray-500">Carregando…</p> : null}
          {dados ? (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="text-left text-white" style={{ background: COR_SAUDE }}>
                  <tr>
                    <th className="px-3 py-2">Indicador</th>
                    <th className="px-3 py-2">Novas / importadas</th>
                    {dados.etapas.map((e) => <th key={e.chave} className="px-3 py-2">{e.nome}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {dados.tipos.map((t) => (
                    <tr key={t.tipo} className="border-t border-[#E2E8EC] align-top">
                      <td className="px-3 py-2 font-medium">{t.nome}<span className="block font-normal text-gray-500">{t.origens.join(", ")}</span></td>
                      <td className="px-3 py-2">{t.ao_vivo} / {t.importadas}</td>
                      {dados.etapas.map((e) => {
                        const v = t.etapas[e.chave];
                        return (
                          <td key={e.chave} className={`px-3 py-2 ${e.chave === "total" ? "font-semibold" : ""}`}>
                            {v ? <>{duracao(v.mediana_min)}<span className="block text-gray-500">90%: {duracao(v.p90_min)}</span></> : "—"}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
              {dados.sem_dados.length ? <p className="mt-2 text-xs text-gray-500">Sem nenhum dado: {dados.sem_dados.join(", ")}.</p> : null}
            </div>
          ) : null}
        </div>
      ) : null}
    </Cartao>
  );
}
