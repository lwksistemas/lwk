"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { FileUp, Loader2 } from "lucide-react";
import { ClinicaBelezaAPI } from "@/lib/clinica-beleza-api";

type Marcador = {
  codigo: string;
  nome: string;
  valor: number;
  unidade: string;
  faixa_min: number | null;
  faixa_max: number | null;
  status: string;
};

type Resultado = {
  id: number;
  pdf_url: string;
  nome_arquivo: string;
  marcadores: Marcador[];
  sugestao_texto: string;
  aviso_cadastro: string;
  created_at: string | null;
};

type Serie = {
  codigo: string;
  nome: string;
  unidade: string;
  faixa_min: number | null;
  faixa_max: number | null;
  pontos: Array<{ data: string | null; valor: number; status: string }>;
};

function fmtData(iso: string | null | undefined) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("pt-BR");
}

function GraficoSerie({ serie }: { serie: Serie }) {
  const w = 280;
  const h = 88;
  const pad = 8;
  const valores = serie.pontos.map((p) => p.valor);
  const min = Math.min(...valores, serie.faixa_min ?? Infinity);
  const max = Math.max(...valores, serie.faixa_max ?? -Infinity);
  const span = max - min || 1;
  const pts = serie.pontos.map((p, i) => {
    const x = pad + (i * (w - pad * 2)) / Math.max(serie.pontos.length - 1, 1);
    const y = h - pad - ((p.valor - min) / span) * (h - pad * 2);
    return { ...p, x, y };
  });
  const d = pts.map((p, i) => `${i === 0 ? "M" : "L"}${p.x},${p.y}`).join(" ");
  return (
    <div className="rounded-xl border border-gray-200 bg-white p-3 dark:border-neutral-700 dark:bg-neutral-900">
      <p className="text-xs font-semibold text-gray-800 dark:text-gray-100">
        {serie.nome}
        {serie.unidade ? <span className="font-normal text-gray-500"> · {serie.unidade}</span> : null}
      </p>
      <svg viewBox={`0 0 ${w} ${h}`} className="mt-2 h-24 w-full" role="img" aria-label={`Evolução de ${serie.nome}`}>
        <path d={d} fill="none" stroke="var(--cb-primary, #8B3D52)" strokeWidth="2" />
        {pts.map((p, i) => (
          <circle
            key={`${serie.codigo}-${i}`}
            cx={p.x}
            cy={p.y}
            r="3.5"
            fill={p.status === "alto" || p.status === "baixo" ? "#b45309" : "var(--cb-primary, #8B3D52)"}
          />
        ))}
      </svg>
      <p className="text-[11px] text-gray-500">
        {fmtData(serie.pontos[0]?.data)} → {fmtData(serie.pontos[serie.pontos.length - 1]?.data)}
        {" · "}pontos fora da faixa em âmbar. Mesma unidade e mesma referência.
      </p>
    </div>
  );
}

export function ProntuarioLaudosSection({ patientId }: { patientId?: number }) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [loading, setLoading] = useState(true);
  const [enviando, setEnviando] = useState(false);
  const [salvandoId, setSalvandoId] = useState<number | null>(null);
  const [erro, setErro] = useState("");
  const [resultados, setResultados] = useState<Resultado[]>([]);
  const [series, setSeries] = useState<Serie[]>([]);
  const [aviso, setAviso] = useState("");
  const [edicao, setEdicao] = useState<Record<number, Marcador[]>>({});

  const carregar = useCallback(async () => {
    if (!patientId) return;
    setLoading(true);
    setErro("");
    try {
      const data = await ClinicaBelezaAPI.consultas.resultadosExame.listPaciente(patientId);
      setResultados((data.resultados || []) as Resultado[]);
      setSeries(data.series || []);
      setAviso(data.perfil?.aviso || "");
      setEdicao({});
    } catch (exc) {
      setErro(exc instanceof Error ? exc.message : "Não foi possível carregar os laudos.");
    } finally {
      setLoading(false);
    }
  }, [patientId]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  async function enviarArquivo(file: File) {
    if (!patientId) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setErro("Envie um arquivo PDF.");
      return;
    }
    setEnviando(true);
    setErro("");
    try {
      await ClinicaBelezaAPI.consultas.resultadosExame.importarPaciente(patientId, file);
      await carregar();
    } catch (exc) {
      setErro(exc instanceof Error ? exc.message : "Não foi possível importar o PDF.");
    } finally {
      setEnviando(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  async function salvar(resultado: Resultado) {
    if (!patientId) return;
    const marcadores = edicao[resultado.id] || resultado.marcadores;
    setSalvandoId(resultado.id);
    setErro("");
    try {
      await ClinicaBelezaAPI.consultas.resultadosExame.corrigirPaciente(patientId, resultado.id, marcadores);
      await carregar();
    } catch (exc) {
      setErro(exc instanceof Error ? exc.message : "Não foi possível salvar a correção.");
    } finally {
      setSalvandoId(null);
    }
  }

  if (!patientId) return null;

  return (
    <section className="space-y-3 rounded-2xl border border-gray-200 bg-white p-4 dark:border-neutral-800 dark:bg-neutral-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-gray-600 dark:text-gray-300">
          Laudos em PDF. A leitura automática é apoio e não é diagnóstico.
        </p>
        <div>
          <input
            ref={inputRef}
            type="file"
            accept="application/pdf,.pdf"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) void enviarArquivo(file);
            }}
          />
          <button
            type="button"
            disabled={enviando}
            onClick={() => inputRef.current?.click()}
            className="inline-flex items-center gap-2 rounded-xl px-3 py-2 text-sm font-semibold text-white disabled:opacity-60"
            style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
          >
            {enviando ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileUp className="h-4 w-4" />}
            Importar PDF
          </button>
        </div>
      </div>
      {aviso ? <p className="text-xs text-amber-700 dark:text-amber-300">{aviso}</p> : null}
      {erro ? <p className="text-xs text-red-600">{erro}</p> : null}
      {loading ? <p className="text-sm text-gray-500">Carregando laudos…</p> : null}

      {series.length > 0 ? (
        <div className="grid gap-3 md:grid-cols-2">
          {series.map((serie) => (
            <GraficoSerie key={`${serie.codigo}-${serie.unidade}`} serie={serie} />
          ))}
        </div>
      ) : null}

      {resultados.map((resultado) => {
        const marcadores = edicao[resultado.id] || resultado.marcadores || [];
        return (
          <article key={resultado.id} className="space-y-2 rounded-xl border border-gray-100 p-3 dark:border-neutral-800">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm font-medium text-gray-900 dark:text-gray-100">
                {resultado.nome_arquivo || "Laudo"}
                <span className="ml-2 text-xs font-normal text-gray-500">{fmtData(resultado.created_at)}</span>
              </p>
              {resultado.pdf_url ? (
                <a
                  href={resultado.pdf_url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-xs font-semibold"
                  style={{ color: "var(--cb-primary, #8B3D52)" }}
                >
                  PDF original
                </a>
              ) : null}
            </div>
            {marcadores.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-gray-500">
                    <tr>
                      <th className="py-1 pr-2 font-medium">Marcador</th>
                      <th className="py-1 pr-2 font-medium">Valor</th>
                      <th className="py-1 pr-2 font-medium">Unidade</th>
                      <th className="py-1 font-medium">Faixa</th>
                    </tr>
                  </thead>
                  <tbody>
                    {marcadores.map((m, idx) => (
                      <tr key={`${m.codigo}-${idx}`} className={m.status === "alto" || m.status === "baixo" ? "text-amber-800 dark:text-amber-200" : ""}>
                        <td className="py-1 pr-2">{m.nome}</td>
                        <td className="py-1 pr-2">
                          <input
                            value={String(m.valor ?? "")}
                            onChange={(e) => {
                              const valor = Number(e.target.value.replace(",", "."));
                              setEdicao((atual) => {
                                const base = [...(atual[resultado.id] || resultado.marcadores)];
                                base[idx] = { ...base[idx], valor: Number.isFinite(valor) ? valor : base[idx].valor };
                                return { ...atual, [resultado.id]: base };
                              });
                            }}
                            className="w-20 rounded border border-gray-200 bg-transparent px-1 py-0.5 dark:border-neutral-700"
                          />
                        </td>
                        <td className="py-1 pr-2">
                          <input
                            value={m.unidade || ""}
                            onChange={(e) => {
                              const unidade = e.target.value;
                              setEdicao((atual) => {
                                const base = [...(atual[resultado.id] || resultado.marcadores)];
                                base[idx] = { ...base[idx], unidade };
                                return { ...atual, [resultado.id]: base };
                              });
                            }}
                            className="w-20 rounded border border-gray-200 bg-transparent px-1 py-0.5 dark:border-neutral-700"
                          />
                        </td>
                        <td className="py-1 text-gray-500">
                          {m.faixa_min ?? "—"} – {m.faixa_max ?? "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-xs text-gray-500">Nenhum marcador extraído. O PDF original permanece disponível.</p>
            )}
            {resultado.sugestao_texto ? (
              <p className="text-xs text-gray-500">{resultado.sugestao_texto}</p>
            ) : null}
            {edicao[resultado.id] ? (
              <button
                type="button"
                disabled={salvandoId === resultado.id}
                onClick={() => void salvar(resultado)}
                className="rounded-lg px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-60"
                style={{ backgroundColor: "var(--cb-primary, #8B3D52)" }}
              >
                {salvandoId === resultado.id ? "Salvando…" : "Salvar correção"}
              </button>
            ) : null}
          </article>
        );
      })}
    </section>
  );
}
