"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { AvisoWhatsApp, Cartao, COR_SAUDE, Titulo } from "@/components/lwk-saude/SaudeShell";
import { AlertasAPI, dataHora, mensagemErro, type Paginado, type AlertaSaude } from "@/lib/lwk-saude-api";

const CORES: Record<string, string> = {
  fc_alta: "#B91C1C",
  fc_baixa: "#2563EB",
  spo2_baixa: "#7C3AED",
  sem_sinal: "#B45309",
  bateria_relogio: "#B45309",
  bateria_celular: "#B45309",
  sem_medicao: "#B45309",
  teste: "#6B7280",
};

export default function AlertasSaudePage() {
  const { slug } = useParams<{ slug: string }>();
  const [pagina, setPagina] = useState(1);
  const [dados, setDados] = useState<Paginado<AlertaSaude> | null>(null);
  const [erro, setErro] = useState("");

  useEffect(() => {
    let ativo = true;
    const carregar = () =>
      AlertasAPI.alertas({ page: pagina })
        .then((d) => ativo && setDados(d))
        .catch((e) => ativo && setErro(mensagemErro(e, "Não foi possível carregar os alertas.")));
    carregar();
    const timer = window.setInterval(carregar, 60_000);
    return () => {
      ativo = false;
      window.clearInterval(timer);
    };
  }, [pagina]);

  return (
    <>
      <Titulo titulo="Alertas enviados" subtitulo="O sistema confere as medições a cada 5 minutos. Atualiza sozinho a cada minuto." />
      <AvisoWhatsApp />
      {erro ? <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">{erro}</p> : null}
      <Cartao className="overflow-x-auto p-0">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-white" style={{ background: COR_SAUDE }}>
            <tr>
              <th className="px-4 py-2">Quando</th>
              <th className="px-4 py-2">Pessoa</th>
              <th className="px-4 py-2">Alerta</th>
              <th className="px-4 py-2">Valor</th>
              <th className="px-4 py-2">Envios</th>
            </tr>
          </thead>
          <tbody>
            {dados === null && !erro ? <tr><td colSpan={5} className="px-4 py-3 text-gray-500">Carregando…</td></tr> : null}
            {dados?.results.length === 0 ? <tr><td colSpan={5} className="px-4 py-3 text-gray-500">Nenhum alerta até agora.</td></tr> : null}
            {dados?.results.map((a) => (
              <tr key={a.id} className="border-t border-[#E2E8EC] align-top">
                <td className="whitespace-nowrap px-4 py-2">{dataHora(a.criado_em)}</td>
                <td className="px-4 py-2">
                  <Link href={`/loja/${slug}/lwk-saude/pessoas/${a.pessoa_id}`} className="font-medium hover:underline">{a.pessoa}</Link>
                </td>
                <td className="px-4 py-2">
                  <span className="rounded-full px-2 py-0.5 text-xs font-medium" style={{ color: CORES[a.tipo] ?? "#374151", background: `${CORES[a.tipo] ?? "#374151"}1A` }}>{a.tipo_nome}</span>
                </td>
                <td className="whitespace-nowrap px-4 py-2">{a.valor || "—"}{a.medido_em ? <span className="block text-xs text-gray-500">medido {dataHora(a.medido_em)}</span> : null}</td>
                <td className="px-4 py-2">
                  {a.envios.length === 0 ? (
                    <span className="text-xs text-amber-700">Ninguém configurado para receber</span>
                  ) : (
                    <span className="flex flex-wrap gap-1">
                      {a.envios.map((e, i) => (
                        <span key={i} title={e.erro} className={`rounded-full px-2 py-0.5 text-xs ${e.ok ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"}`}>
                          {e.contato} · {e.canal === "whatsapp" ? "WhatsApp" : "e-mail"} {e.ok ? "✓" : "✗"}
                        </span>
                      ))}
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Cartao>
      {dados && dados.total_pages > 1 ? (
        <div className="mt-3 flex items-center justify-end gap-2 text-sm">
          <button type="button" disabled={pagina <= 1} onClick={() => setPagina((p) => p - 1)} className="rounded-lg border border-[#E2E8EC] bg-white px-3 py-1.5 disabled:opacity-40">Anterior</button>
          <span>Página {dados.page} de {dados.total_pages}</span>
          <button type="button" disabled={pagina >= dados.total_pages} onClick={() => setPagina((p) => p + 1)} className="rounded-lg border border-[#E2E8EC] bg-white px-3 py-1.5 disabled:opacity-40">Próxima</button>
        </div>
      ) : null}
    </>
  );
}
