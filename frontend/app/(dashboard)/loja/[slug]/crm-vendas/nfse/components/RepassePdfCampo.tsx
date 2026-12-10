'use client';

import { useState } from 'react';
import { FileUp } from 'lucide-react';
import apiClient from '@/lib/api-client';
import { formatCrmBrl, getCrmApiErrorDetail } from '@/lib/crm-utils';
import { NFSE_EMISSAO_INPUT_CLASS } from '@/lib/nfse-emissao-form';

export interface RepasseImportado {
  id: number;
  numero: string;
  competencia: string;
  valor: string;
  quantidade: number;
  descricao: string;
  aviso: string;
  beneficiarios: Array<{ nome: string; comissao: string; competencia: string }>;
}

export function descricaoComRepasse(atual: string, texto: string) {
  const linhas = (atual || '').split('\n').filter((linha) => !linha.trim().startsWith('Repasse '));
  linhas.push(texto);
  return linhas.join('\n').replace(/^\n+/, '').trim();
}

export function RepassePdfCampo({
  prestadoraId,
  onImportado,
}: {
  prestadoraId: number;
  onImportado: (repasse: RepasseImportado) => void;
}) {
  const [carregando, setCarregando] = useState(false);
  const [erro, setErro] = useState('');
  const [repasse, setRepasse] = useState<RepasseImportado | null>(null);

  const lerPdf = async (arquivo: File | undefined) => {
    if (!arquivo) return;
    setErro('');
    setCarregando(true);
    try {
      const body = new FormData();
      body.append('arquivo', arquivo);
      body.append('prestadora_id', String(prestadoraId));
      const { data } = await apiClient.post<RepasseImportado>('/crm-vendas/repasses/importar/', body);
      setRepasse(data);
      onImportado(data);
    } catch (err) {
      setRepasse(null);
      setErro(getCrmApiErrorDetail(err, 'Não foi possível ler o PDF do repasse.'));
    } finally {
      setCarregando(false);
    }
  };

  const amostra = (repasse?.beneficiarios || []).slice(0, 6);

  return (
    <div className="rounded-lg border border-gray-200 dark:border-gray-700 p-3 space-y-2">
      <label className="flex items-center gap-2 text-sm font-medium text-gray-800 dark:text-gray-100">
        <FileUp size={16} />
        Importar repasse (PDF)
      </label>
      <p className="text-xs text-gray-500 dark:text-gray-400">
        O valor total entra na nota. Os beneficiários ficam salvos neste repasse e não viram clientes.
      </p>
      <input
        type="file"
        accept="application/pdf,.pdf"
        disabled={carregando}
        onChange={(event) => {
          const arquivo = event.target.files?.[0];
          event.target.value = '';
          void lerPdf(arquivo);
        }}
        className={`${NFSE_EMISSAO_INPUT_CLASS} text-sm file:mr-3 file:rounded file:border-0 file:bg-gray-100 file:px-2 file:py-1 dark:file:bg-gray-800`}
      />
      {carregando ? <p className="text-xs text-gray-500">Lendo o PDF…</p> : null}
      {erro ? <p className="text-xs text-red-600 dark:text-red-400">{erro}</p> : null}
      {repasse ? (
        <div className="text-xs text-gray-700 dark:text-gray-200 space-y-1">
          <p>
            Repasse {repasse.numero} · competência {repasse.competencia} · {formatCrmBrl(Number(repasse.valor))} · {repasse.quantidade} beneficiários salvos
          </p>
          {repasse.aviso ? <p className="text-amber-700 dark:text-amber-300">{repasse.aviso}</p> : null}
          {amostra.length > 0 ? (
            <ul className="max-h-28 overflow-y-auto space-y-0.5 text-gray-500 dark:text-gray-400">
              {amostra.map((item, indice) => (
                <li key={`${indice}-${item.nome}-${item.competencia}`}>
                  {item.nome} · {formatCrmBrl(Number(item.comissao))} · {item.competencia}
                </li>
              ))}
              {repasse.quantidade > amostra.length ? <li>e mais {repasse.quantidade - amostra.length}</li> : null}
            </ul>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
