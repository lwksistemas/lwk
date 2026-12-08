'use client';

import Link from 'next/link';
import { useParams } from 'next/navigation';
import { ChevronRight } from 'lucide-react';
import { ClinicaBelezaPageContent } from '@/components/clinica-beleza/ClinicaBelezaPageContent';
import { ClinicaBelezaStandardPageHeader } from '@/components/clinica-beleza/ClinicaBelezaPageHeaderContext';

const RELATORIOS: { titulo: string; descricao: string; href: string; grupo: string }[] = [
  {
    titulo: 'Comissão',
    descricao: 'Por profissional, por cliente, local ou convênio. O agrupamento fica na própria tela.',
    href: 'comissoes',
    grupo: 'Comissões',
  },
  {
    titulo: 'Repasse por Consulta',
    descricao: 'Documento detalhado por atendimento para repasse ao profissional.',
    href: 'repasse-consultas',
    grupo: 'Comissões',
  },
  {
    titulo: 'Faturamento',
    descricao: 'Por profissional, procedimento, local ou convênio. O agrupamento fica na própria tela.',
    href: 'faturamento',
    grupo: 'Faturamento',
  },
  {
    titulo: 'Resultado de Equipamentos',
    descricao: 'Faturamento dos procedimentos, custos de locação e resultado financeiro por equipamento.',
    href: 'resultado-equipamentos',
    grupo: 'Faturamento',
  },
  {
    titulo: 'Lançamentos por profissional',
    descricao: 'Total por profissional com o nome de cada paciente lançado no financeiro.',
    href: 'lancamentos',
    grupo: 'Faturamento',
  },
  {
    titulo: 'Descontos concedidos',
    descricao: 'Total de descontos por profissional, com o nome de cada cliente.',
    href: 'descontos',
    grupo: 'Faturamento',
  },
  {
    titulo: 'Venda a prazo',
    descricao: 'Por profissional ou por cliente, com cada consulta e o saldo em aberto.',
    href: 'venda-prazo',
    grupo: 'Faturamento',
  },
  {
    titulo: 'Inadimplentes',
    descricao: 'Pagamentos a prazo vencidos e em aberto, com valor e dias de atraso.',
    href: 'inadimplentes',
    grupo: 'Faturamento',
  },
  {
    titulo: 'Folgas, bloqueios e dias trabalhados',
    descricao: 'Escala, dias com atendimento, folgas/férias e demais bloqueios no período.',
    href: 'folgas-bloqueios',
    grupo: 'Equipe e agenda',
  },
];

export default function RelatoriosHubPage() {
  const slug = (useParams()?.slug as string) ?? '';

  return (
    <>
      <ClinicaBelezaStandardPageHeader title="Relatórios" showOffline={false} actionsOnly />
      <ClinicaBelezaPageContent>
        <h1 className="mb-1 text-2xl font-semibold text-gray-900 dark:text-gray-100 sm:text-3xl">Relatórios</h1>
        <p className="mb-4 max-w-2xl text-sm text-[#8a6e74] dark:text-gray-400">
          Comissões, faturamento, prazos e a escala da equipe desta clínica.
        </p>
        <ul className="grid gap-3 md:grid-cols-2">
          {RELATORIOS.map((rel) => (
            <li
              key={rel.href}
              className="overflow-hidden rounded-3xl border border-[#f0e4e6] bg-white dark:border-gray-700 dark:bg-gray-800"
            >
              <Link
                href={`/loja/${slug}/relatorios/${rel.href}`}
                className="flex h-full items-start justify-between gap-3 px-4 py-3 hover:bg-[#fbf6f4] dark:hover:bg-gray-700/40"
              >
                <span className="min-w-0 text-left">
                  <span className="block font-medium text-gray-900 dark:text-gray-100">{rel.titulo}</span>
                  <span className="mt-0.5 block text-sm text-[#8a6e74] dark:text-gray-400">{rel.descricao}</span>
                  <span className="mt-1 block text-xs text-[#8a6e74] dark:text-gray-500">{rel.grupo}</span>
                </span>
                <ChevronRight size={18} className="mt-1 shrink-0 text-[#8a6e74] dark:text-gray-400" />
              </Link>
            </li>
          ))}
        </ul>
      </ClinicaBelezaPageContent>
    </>
  );
}
