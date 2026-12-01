import type {
  DocumentoClinicoItem,
  PacienteFotoItem,
  PrescricaoMemedItem,
  ProntuarioDocItem,
} from "@/lib/clinica-beleza-api";
import { classificarSecaoPrescricaoMemed } from "@/components/clinica-beleza/consultas/historico/historico-utils";
import type { Consulta } from "@/components/clinica-beleza/consultas/consultas-types";

export type AtendimentoIndicadores = {
  fotos: number;
  evolucoes: number;
  receitas: number;
  exames: number;
  atestados: number;
  documentos: number;
  notas: boolean;
};

export function indicadoresVazios(c: Consulta): AtendimentoIndicadores {
  return {
    fotos: 0,
    evolucoes: Number(c.total_evolucoes || 0),
    receitas: 0,
    exames: 0,
    atestados: 0,
    documentos: 0,
    notas: Boolean((c.observacoes_gerais || c.protocolo_notas || "").trim()),
  };
}

/** Agrupa contagens por consulta_id — só vínculos explícitos, sem proximidade de data. */
export function buildIndicadoresPorConsulta(args: {
  consultas: Consulta[];
  fotos: PacienteFotoItem[];
  prescricoes: PrescricaoMemedItem[];
  documentosPorConsulta: Record<string, DocumentoClinicoItem[]>;
  resultadosExame?: Array<Pick<ProntuarioDocItem, "consulta_id" | "source" | "tipo">>;
}): Record<number, AtendimentoIndicadores> {
  const out: Record<number, AtendimentoIndicadores> = {};
  for (const c of args.consultas) {
    out[c.id] = indicadoresVazios(c);
  }

  for (const f of args.fotos) {
    const id = f.consulta_id;
    if (id == null || !out[id]) continue;
    out[id].fotos += 1;
  }

  for (const p of args.prescricoes) {
    const id = p.consulta;
    if (id == null || !out[id]) continue;
    const secao = classificarSecaoPrescricaoMemed(p);
    if (secao === "receituario") out[id].receitas += 1;
    else if (secao === "pedido_exame") out[id].exames += 1;
    else if (secao === "atestado") out[id].atestados += 1;
  }

  for (const [cid, docs] of Object.entries(args.documentosPorConsulta || {})) {
    const id = Number(cid);
    if (!out[id] || !Array.isArray(docs)) continue;
    for (const d of docs) {
      const tipo = (d.tipo || "").trim();
      if (tipo === "pedido_exame") out[id].exames += 1;
      else if (tipo === "receituario") out[id].receitas += 1;
      else if (tipo === "atestado") out[id].atestados += 1;
      else out[id].documentos += 1;
    }
  }

  for (const r of args.resultadosExame || []) {
    const id = r.consulta_id;
    if (id == null || !out[id]) continue;
    out[id].exames += 1;
  }

  return out;
}

export function filtrarFotosDaConsulta(
  fotos: PacienteFotoItem[],
  consultaId: number,
): PacienteFotoItem[] {
  // Mantém a ordem da API (-created_at): mais recente primeiro — igual ao PDF.
  return fotos
    .filter((f) => f.consulta_id === consultaId)
    .slice()
    .sort((a, b) => {
      const ta = a.created_at ? Date.parse(a.created_at) : 0;
      const tb = b.created_at ? Date.parse(b.created_at) : 0;
      if (tb !== ta) return tb - ta;
      return (b.id || 0) - (a.id || 0);
    });
}
