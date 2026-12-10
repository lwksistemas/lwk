'use client';

import type { ReactNode } from 'react';
import Link from 'next/link';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { formatCrmBrl } from '@/lib/crm-utils';
import { corDaEtapa, corDaPrestadora } from '@/lib/crm-relatorios';
import type { IndicadorRelatorio, PainelRelatorio, TabelaRelatorio } from '@/hooks/crm-vendas/useCrmRelatoriosPainel';
import { RelatoriosVisaoGeral } from './RelatoriosVisaoGeral';

const ROTULOS: Record<string, string> = {
  total_vendas: 'Total de vendas',
  quantidade_vendas: 'Vendas realizadas',
  total_comissoes: 'Total de comissões',
  media_mensal_vendas: 'Média mensal de vendas',
  media_mensal_quantidade: 'Média mensal da quantidade',
  media_mensal_comissoes: 'Média mensal de comissões',
  ticket_medio: 'Ticket médio',
  leads: 'Leads',
  vendedores_ativos: 'Vendedores ativos',
  taxa_conversao: 'Taxa de conversão',
  crescimento_vendas: 'Crescimento',
  total_vendido: 'Total vendido',
  melhor_mes: 'Melhor mês',
  crescimento: 'Crescimento',
  total: 'Total de comissões',
  media_mensal: 'Média mensal',
  calculadas: 'Comissões calculadas',
  aguardando_relatorio: 'Aguardando geração de relatório',
  aguardando_aprovacao: 'Aguardando aprovação',
  aguardando_pagamento: 'Aguardando pagamento',
  recebidas: 'Comissões recebidas',
  previstas: 'Comissões previstas',
  aprovadas: 'Comissões aprovadas',
  pendentes: 'Pendentes de recebimento',
  percentual: 'Percentual médio',
  quantidade: 'Quantidade',
  valor_total: 'Valor das notas',
  canceladas: 'Notas canceladas',
  pendencias: 'Pendências de emissão',
  carteira: 'Clientes na carteira',
  oportunidades: 'Oportunidades',
  negociacao: 'Em negociação',
  propostas: 'Propostas em aberto',
  contratados: 'Serviços contratados',
  acompanhamento: 'Em acompanhamento',
  sem_retorno: 'Sem retorno',
  acoes_atrasadas: 'Ações atrasadas',
  satisfacao: 'Satisfação',
  tempo_resposta: 'Tempo de resposta',
  cumprimento_acoes: 'Cumprimento das ações',
  prestadoras: 'Prestadoras',
  adesao: 'Adesão das vendas ganhas',
  valor_mensal: 'Valor mensal das vendas ganhas',
  valor_trimestral: 'Valor trimestral das vendas ganhas',
  valor_semestral: 'Valor semestral das vendas ganhas',
  valor_anual: 'Valor anual das vendas ganhas',
  meta: 'Meta',
};

function textoIndicador(item: IndicadorRelatorio | undefined): string {
  if (!item || !item.disponivel || item.valor == null) return 'Não disponível';
  if (item.tipo === 'dinheiro') return formatCrmBrl(item.valor);
  if (item.tipo === 'percentual') return `${item.valor.toLocaleString('pt-BR')}%`;
  if (item.tipo === 'numero') return item.valor.toLocaleString('pt-BR');
  return item.valor.toLocaleString('pt-BR');
}

function textoPercentual(valor: unknown): string {
  if (valor == null || valor === '') return 'Sem dados';
  const numero = typeof valor === 'number' ? valor : Number(String(valor).replace(',', '.'));
  if (!Number.isFinite(numero)) return 'Sem dados';
  return `${numero.toLocaleString('pt-BR', { maximumFractionDigits: 1 })}%`;
}

function moedaTooltip(valor: unknown): string {
  const numero = typeof valor === 'number' ? valor : Number(valor);
  if (Number.isNaN(numero)) return '';
  return formatCrmBrl(numero);
}

export function RelatoriosPainel({
  dados,
  carregando,
  erro,
  cor,
  slug,
  onPagina,
  recorte = '',
  onRecorte,
}: {
  dados: PainelRelatorio | null;
  carregando: boolean;
  erro: string;
  cor: string;
  slug: string;
  onPagina: (pagina: number) => void;
  recorte?: string;
  onRecorte?: (chave: string) => void;
}) {
  if (carregando && !dados) {
    return <p className="py-16 text-center text-sm text-gray-500">Carregando relatório…</p>;
  }
  if (erro) {
    return <p className="py-10 text-center text-sm text-red-600">{erro}</p>;
  }
  if (!dados) {
    return <p className="py-10 text-center text-sm text-gray-500">Sem dados</p>;
  }

  if (dados.aba === 'visao_geral') {
    return <RelatoriosVisaoGeral dados={dados} cor={cor} />;
  }

  const indicadores = Object.entries(dados.indicadores || {});

  return (
    <div className="space-y-4">
      {dados.aba === 'prestadoras' ? (
        <p className="text-xs text-gray-500 dark:text-gray-400">
          Adesão é a comissão, o repasse ou a cobrança única da empresa. Valor mensal, trimestral, semestral e anual são da prestadora.
        </p>
      ) : null}
      {dados.aba === 'notas_fiscais' ? (
        <p className="text-xs text-gray-500 dark:text-gray-400">
          NFS-e emitidas da loja no período. O valor e a média usam só as notas emitidas. As canceladas aparecem na tabela para consulta e não entram na soma. O PDF lista as emitidas e informa as canceladas à parte. O filtro de vendedor não se aplica a esta aba.
        </p>
      ) : null}

      {dados.periodo?.comparacao && (dados.aba === 'vendas' || dados.aba === 'comissoes' || dados.aba === 'graficos') ? (
        <p className="text-xs text-gray-500 dark:text-gray-400">Crescimento: {dados.periodo.comparacao}</p>
      ) : null}
      {dados.periodo?.incompleto ? (
        <p className="text-xs text-gray-500 dark:text-gray-400">
          Período incompleto: a média reparte o total pelos meses do intervalo, inclusive os que não tiveram movimento.
        </p>
      ) : null}

      {indicadores.length > 0 ? (
        <div className={`grid grid-cols-2 gap-2 md:grid-cols-3 ${dados.aba === 'vendas' ? 'xl:grid-cols-6' : 'xl:grid-cols-4'}`}>
          {indicadores.map(([chave, item]) => {
            const clicavel = dados.aba === 'qualidade' && Boolean(onRecorte) && chave !== 'satisfacao' && chave !== 'tempo_resposta' && chave !== 'cumprimento_acoes';
            const ativo = recorte === chave;
            const titulo = chave === 'melhor_mes'
              ? (dados.agrupamento === 'dia' ? 'Melhor dia' : 'Melhor mês')
              : chave === 'quantidade' && dados.aba === 'notas_fiscais'
                ? 'Notas emitidas'
                : (ROTULOS[chave] || chave);
            const apoio = item.disponivel && item.rotulo && item.rotulo !== 'Não disponível' && item.rotulo.length <= 42 ? item.rotulo : '';
            const corpo = (
              <>
                <p className="truncate text-xs text-gray-500 dark:text-gray-400" title={titulo}>{titulo}</p>
                <p className={`truncate text-lg font-bold leading-tight ${!item.disponivel ? 'text-gray-400' : 'text-gray-900 dark:text-white'}`}>{textoIndicador(item)}</p>
                <p className="h-4 truncate text-[11px] leading-4 text-gray-500 dark:text-gray-400" title={item.rotulo || ''}>{apoio}</p>
              </>
            );
            const quantidade = typeof item.valor === 'number' ? item.valor : 0;
            const destaque = chave === 'sem_retorno' && quantidade > 0
              ? 'border-amber-300 bg-amber-50 dark:bg-amber-950/20'
              : chave === 'acoes_atrasadas' && quantidade > 0
                ? 'border-red-300 bg-red-50 dark:bg-red-950/20'
                : 'bg-white';
            const classe = `flex h-[4.75rem] flex-col justify-center rounded-xl border px-3 text-left dark:bg-[#16325c] ${ativo ? 'border-[#0176d3] ring-1 ring-[#0176d3]' : 'border-gray-200 dark:border-[#0d1f3c]'} ${destaque}`;
            if (!clicavel) {
              return <article key={chave} className={classe}>{corpo}</article>;
            }
            return (
              <button key={chave} type="button" className={classe} onClick={() => onRecorte?.(chave)}>
                {corpo}
              </button>
            );
          })}
        </div>
      ) : null}

      {dados.aba === 'comissoes' ? (
        <p className="text-xs text-gray-500 dark:text-gray-400">
          As quatro etapas somam as comissões calculadas e cada venda entra em uma só. Relatório reprovado ou cancelado não cobre a venda. A NFS-e sem pagamento registrado não conta como recebida. A tabela abaixo preserva os relatórios já gerados.
        </p>
      ) : null}
      {dados.aba === 'vendedores' ? (
        <p className="text-xs text-gray-500 dark:text-gray-400">
          Conversão = leads criados no período que já têm alguma venda ganha, dividido pelos leads criados no período. A coluna Vendas conta oportunidades fechadas no período e pode incluir leads mais antigos. Quem só teve leads também aparece. Sem meta cadastrada, a coluna fica Não disponível.
        </p>
      ) : null}
      {dados.aba === 'qualidade' ? (
        <p className="flex flex-wrap gap-3 text-xs text-gray-500 dark:text-gray-400">
          <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-sm bg-amber-200" /> Sem retorno: aberta, sem próxima atividade e mais de 30 dias sem contato. Sem atividade, a conta começa na criação</span>
          <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-sm bg-red-200" /> Ação atrasada: atividade pendente com data vencida</span>
          <span>Clientes conta pessoas. Oportunidades conta as criadas no período. A tabela também inclui as ganhas no período que foram criadas antes, por isso pode ter mais linhas.</span>
        </p>
      ) : null}

      <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
        {dados.aba === 'notas_fiscais' && (dados.indicadores.quantidade?.valor === 0) ? (
          <p className="text-sm text-gray-500 xl:col-span-2">Nenhuma nota fiscal emitida neste período.</p>
        ) : null}

        {mostrarSerieVendas(dados) ? (
          <Grafico titulo={dados.aba === 'notas_fiscais' ? 'Evolução das notas fiscais emitidas' : 'Evolução de vendas'}>
            <SerieBarras dados={dados.serie || []} cor={cor} chave="vendas" nome={dados.aba === 'notas_fiscais' ? 'Notas (R$)' : 'Vendas (R$)'} />
          </Grafico>
        ) : null}

        {mostrarSerieComissao(dados) ? (
          <Grafico titulo="Evolução de comissões">
            <SerieLinha dados={dados.serie_comissao || []} chave="comissao" nome="Comissões (R$)" cor="#7c3aed" />
          </Grafico>
        ) : null}

        {dados.aba === 'vendas' ? (
          <Grafico titulo="Vendas por prestadora">
            <Rosca itens={dados.por_prestadora || []} cor={cor} />
          </Grafico>
        ) : null}

        {dados.aba === 'graficos' ? (
          <>
            <Grafico titulo="Vendas por prestadora"><Rosca itens={dados.por_prestadora || []} cor={cor} /></Grafico>
            <Grafico titulo="Vendas por vendedor"><Barras itens={dados.por_vendedor || []} chave="valor" nome="Vendas" cor={cor} /></Grafico>
            <Grafico titulo="Ticket médio"><SerieLinha dados={dados.tickets || []} chave="ticket" nome="Ticket médio" cor={cor} /></Grafico>
            <Grafico titulo="Evolução da conversão">
              <SerieLinha dados={dados.serie_conversao || []} chave="conversao" nome="Conversão" cor={cor} percentual />
            </Grafico>
            {dados.comparacao ? (
              <Grafico titulo="Comparação com o período anterior">
                <ResponsiveContainer width="100%" height={240}>
                  <BarChart data={[
                    { nome: 'Vendas', atual: dados.comparacao.vendas_atual, anterior: dados.comparacao.vendas_anterior },
                    { nome: 'Comissões', atual: dados.comparacao.comissao_atual, anterior: dados.comparacao.comissao_anterior },
                  ]}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                    <XAxis dataKey="nome" tick={{ fontSize: 12 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 12 }} tickFormatter={eixoReais} width={84} />
                    <Tooltip formatter={(valor) => moedaTooltip(valor)} />
                    <Legend />
                    <Bar dataKey="anterior" name="Período anterior" fill="#94a3b8" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="atual" name="Período atual" fill={cor} radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </Grafico>
            ) : null}
          </>
        ) : null}

        {dados.aba === 'comissoes' ? (
          <>
            <Grafico titulo="Comissões por prestadora"><Barras itens={dados.por_prestadora || []} chave="comissao" nome="Comissões" cor="#7c3aed" /></Grafico>
            <Grafico titulo="Comissões por vendedor"><Barras itens={dados.por_vendedor || []} chave="comissao" nome="Comissões" cor="#7c3aed" /></Grafico>
            <Grafico titulo="Distribuição por situação"><Barras itens={dados.distribuicao || []} chave="valor" nome="Comissões" cor="#7c3aed" rotulo /></Grafico>
          </>
        ) : null}

        {dados.aba === 'vendedores' ? (
          <>
            <Grafico titulo="Vendas por vendedor"><Barras itens={dados.ranking || []} chave="valor" nome="Vendas" cor={cor} rotulo /></Grafico>
            <Grafico titulo="Comissões por vendedor"><Barras itens={dados.ranking || []} chave="comissao" nome="Comissões" cor="#7c3aed" rotulo /></Grafico>
          </>
        ) : null}

        {dados.aba === 'prestadoras' ? (
          <>
            <Grafico titulo="Vendas por prestadora"><Rosca itens={dados.por_prestadora || []} cor={cor} /></Grafico>
            <Grafico titulo="Comissões por prestadora"><Barras itens={dados.por_prestadora || []} chave="comissao" nome="Comissões" cor="#7c3aed" rotulo /></Grafico>
          </>
        ) : null}

        {dados.aba === 'notas_fiscais' && dados.indicadores.quantidade?.valor !== 0 && (dados.por_prestadora || []).length > 0 ? (
          <Grafico titulo="Notas por prestadora"><Rosca itens={dados.por_prestadora || []} cor={cor} /></Grafico>
        ) : null}

        {(dados.aba === 'graficos' || dados.aba === 'qualidade') && dados.funil && dados.funil.length > 0 ? (
          <Grafico titulo="Conversão das oportunidades">
            <p className="mb-2 text-[11px] text-gray-500">
              Percentual sobre as oportunidades criadas no período. Cada uma está em uma etapa só; não é uma sequência de avanço.
            </p>
            <ul className="space-y-2">
              {dados.funil.map((faixa) => (
                <li key={faixa.nome}>
                  <div className="mb-1 flex justify-between gap-2 text-xs text-gray-600 dark:text-gray-300">
                    <span className="min-w-0" title={faixa.criterio || faixa.nome}>{faixa.nome}</span>
                    <span className="shrink-0">{faixa.quantidade}{faixa.percentual != null ? ` (${faixa.percentual.toLocaleString('pt-BR')}%)` : ''}</span>
                  </div>
                  <div className="h-3 overflow-hidden rounded-full bg-gray-100 dark:bg-[#0d1f3c]">
                    <div className="h-full rounded-full" style={{ width: `${Math.min(faixa.percentual || 0, 100)}%`, backgroundColor: corDaEtapa(faixa.nome, cor) }} />
                  </div>
                </li>
              ))}
            </ul>
          </Grafico>
        ) : null}
        {(dados.aba === 'graficos' || dados.aba === 'qualidade') && dados.movimentacao && dados.movimentacao.length > 0 ? (
          <Grafico titulo="Movimentação no período">
            <p className="mb-2 text-[11px] text-gray-500">
              Cada linha usa a própria data. Estes números não compõem o percentual da coorte.
            </p>
            <ul className="space-y-2">
              {dados.movimentacao.map((faixa) => (
                <li key={faixa.nome} className="flex items-start justify-between gap-3 text-xs text-gray-700 dark:text-gray-200">
                  <span>
                    <span className="block">{faixa.nome}</span>
                    <span className="text-[11px] text-gray-500">{faixa.criterio}</span>
                  </span>
                  <span className="shrink-0 font-semibold">{faixa.quantidade}</span>
                </li>
              ))}
            </ul>
          </Grafico>
        ) : null}

        {dados.aba === 'qualidade' && dados.serie_conversao ? (
          <Grafico titulo="Evolução da conversão" largo>
            <SerieLinha dados={dados.serie_conversao} chave="conversao" nome="Conversão" cor={cor} percentual />
          </Grafico>
        ) : null}
      </div>

      {dados.tabela ? (
        <TabelaRelatorio
          tabela={dados.tabela}
          slug={slug}
          onPagina={onPagina}
          aviso={dados.aba === 'comissoes' && dados.tabela.linhas.length === 0
            ? 'Há comissão calculada nas vendas ganhas, mas nenhum relatório de aprovação cobre este período. A tabela só lista relatórios gerados.'
            : ''}
        />
      ) : null}
    </div>
  );
}

function eixoReais(valor: unknown): string {
  const numero = typeof valor === 'number' ? valor : Number(valor);
  if (!Number.isFinite(numero)) return '';
  return numero.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 });
}

function mostrarSerieVendas(dados: PainelRelatorio): boolean {
  if (!dados.serie || dados.serie.length === 0) return false;
  if (dados.aba === 'notas_fiscais' && dados.indicadores.quantidade?.valor === 0) return false;
  return dados.aba === 'graficos' || dados.aba === 'vendas' || dados.aba === 'notas_fiscais';
}

function mostrarSerieComissao(dados: PainelRelatorio): boolean {
  if (dados.aba !== 'graficos' && dados.aba !== 'comissoes') return false;
  return Boolean(dados.serie_comissao && dados.serie_comissao.length > 0);
}

function Grafico({ titulo, children, largo = false }: { titulo: string; children: ReactNode; largo?: boolean }) {
  return (
    <section className={`rounded-xl border border-gray-200 bg-white p-4 dark:border-[#0d1f3c] dark:bg-[#16325c] ${largo ? 'xl:col-span-2' : ''}`}>
      <h3 className="mb-3 text-sm font-semibold text-gray-800 dark:text-gray-100">{titulo}</h3>
      {children}
    </section>
  );
}

function SerieBarras({ dados, cor, chave, nome }: { dados: Array<Record<string, string | number | null>>; cor: string; chave: string; nome: string }) {
  if (dados.length === 0) return <p className="py-8 text-center text-sm text-gray-500">Sem dados</p>;
  const tem = dados.some((ponto) => Number(ponto[chave] || 0) !== 0);
  return (
    <div>
      {tem ? null : <p className="mb-2 text-center text-xs text-gray-500">Nenhum valor no período</p>}
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={dados}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
        <XAxis dataKey="rotulo" tick={{ fontSize: 12 }} />
        <YAxis allowDecimals={false} tick={{ fontSize: 12 }} tickFormatter={eixoReais} width={84} />
        <Tooltip formatter={(valor) => moedaTooltip(valor)} />
        <Bar dataKey={chave} name={nome} fill={cor} radius={[3, 3, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
    </div>
  );
}

function SerieLinha({ dados, chave, nome, cor, percentual = false }: { dados: Array<Record<string, string | number | null>>; chave: string; nome: string; cor: string; percentual?: boolean }) {
  const tem = dados.some((ponto) => ponto[chave] != null && ponto[chave] !== '');
  if (!tem) return <p className="py-8 text-center text-sm text-gray-500">Sem dados</p>;
  return (
    <ResponsiveContainer width="100%" height={240}>
      <LineChart data={dados}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
        <XAxis dataKey="rotulo" tick={{ fontSize: 12 }} />
        <YAxis allowDecimals={false} tick={{ fontSize: 12 }} tickFormatter={percentual ? textoPercentual : eixoReais} width={percentual ? 48 : 84} />
        <Tooltip formatter={(valor) => (percentual ? textoPercentual(valor) : moedaTooltip(valor))} />
        <Line type="monotone" dataKey={chave} name={nome} stroke={cor} strokeWidth={2} dot={{ r: 3 }} connectNulls={false} />
      </LineChart>
    </ResponsiveContainer>
  );
}

function Barras({ itens, chave, nome, cor, rotulo = false }: { itens: Array<Record<string, string | number | null>>; chave: string; nome: string; cor: string; rotulo?: boolean }) {
  const visiveis = itens.filter((item) => item[chave] != null);
  if (visiveis.length === 0) return <p className="py-8 text-center text-sm text-gray-500">Sem dados</p>;
  const zerados = visiveis.every((item) => Number(item[chave] || 0) === 0);
  return (
    <div>
      {zerados ? <p className="mb-2 text-center text-xs text-gray-500">Nenhum valor no período</p> : null}
      <ResponsiveContainer width="100%" height={Math.max(180, visiveis.length * 36)}>
        <BarChart data={visiveis} layout="vertical" margin={{ left: 8, right: rotulo ? 72 : 8 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
          <XAxis type="number" allowDecimals={false} tick={{ fontSize: 12 }} tickFormatter={eixoReais} />
          <YAxis type="category" dataKey="nome" width={120} tick={{ fontSize: 12 }} />
          <Tooltip formatter={(valor) => moedaTooltip(valor)} />
          <Bar dataKey={chave} name={nome} fill={cor} radius={[0, 3, 3, 0]}>
            {rotulo ? <LabelList dataKey={chave} position="right" formatter={(valor: unknown) => moedaTooltip(valor)} style={{ fontSize: 11 }} /> : null}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

function Rosca({ itens, cor }: { itens: Array<Record<string, string | number | null>>; cor: string }) {
  const fatias = itens.filter((item) => Number(item.valor || 0) > 0);
  if (fatias.length === 0) return <p className="py-8 text-center text-sm text-gray-500">{itens.length ? 'Nenhum valor no período' : 'Sem dados'}</p>;
  const total = fatias.reduce((soma, item) => soma + Number(item.valor || 0), 0);
  return (
    <div className="flex h-[220px] items-center gap-3">
      <div className="relative aspect-square h-full max-w-[58%]">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={fatias} dataKey="valor" nameKey="nome" innerRadius="58%" outerRadius="88%" paddingAngle={2}>
              {fatias.map((item) => (
                <Cell key={String(item.nome)} fill={corDaPrestadora(String(item.nome), cor)} />
              ))}
            </Pie>
            <Tooltip formatter={(valor) => {
              const numero = Number(valor);
              const pct = total > 0 ? ` (${((numero / total) * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 })}%)` : '';
              return `${moedaTooltip(valor)}${pct}`;
            }} />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center px-6 text-center">
          <span className="text-xs font-bold leading-tight text-gray-900 dark:text-white">{moedaTooltip(total)}</span>
          <span className="text-[11px] text-gray-500">Total</span>
        </div>
      </div>
      <ul className="min-w-0 flex-1 space-y-1.5">
        {fatias.map((item) => {
          const valor = Number(item.valor || 0);
          const parte = total > 0 ? Math.round((valor / total) * 1000) / 10 : 0;
          const tinta = corDaPrestadora(String(item.nome), cor);
          return (
            <li key={String(item.nome)} className="min-w-0 text-xs leading-tight">
              <span className="flex items-center gap-1.5 text-gray-700 dark:text-gray-200">
                <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: tinta }} />
                <span className="truncate" title={String(item.nome)}>{item.nome}</span>
              </span>
              <span className="block pl-4 font-medium text-gray-900 dark:text-white">
                {moedaTooltip(valor)} ({parte.toLocaleString('pt-BR')}%)
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function TabelaRelatorio({ tabela, slug, onPagina, aviso = '' }: { tabela: TabelaRelatorio; slug: string; onPagina: (pagina: number) => void; aviso?: string }) {
  if (!tabela.colunas.length) return null;
  return (
    <section className="overflow-hidden rounded-xl border border-gray-200 bg-white dark:border-[#0d1f3c] dark:bg-[#16325c]">
      <div className="overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead className="bg-gray-50 text-xs text-gray-500 dark:bg-[#0d1f3c] dark:text-gray-400">
            <tr>
              {tabela.colunas.map((coluna) => (
                <th key={coluna.chave} className="whitespace-nowrap px-3 py-2 font-medium normal-case" title={coluna.titulo}>{coluna.titulo}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {tabela.linhas.length === 0 ? (
              <tr>
                <td colSpan={tabela.colunas.length} className="px-3 py-8 text-center text-gray-500">{aviso || 'Sem dados'}</td>
              </tr>
            ) : tabela.linhas.map((linha, indice) => (
              <tr
                key={String(linha.id ?? indice)}
                className={`border-t border-gray-100 dark:border-[#0d1f3c] ${linha.alerta === 'sem_retorno' ? 'bg-amber-50 dark:bg-amber-950/30' : ''} ${linha.alerta === 'atrasada' ? 'bg-red-50 dark:bg-red-950/30' : ''}`}
              >
                {tabela.colunas.map((coluna) => {
                  const texto = formatarCelula(coluna.titulo, linha[coluna.chave]);
                  const origem = coluna.chave === 'cliente' && linha.id
                    ? `/loja/${slug}/crm-vendas/pipeline`
                    : '';
                  return (
                    <td key={coluna.chave} className="max-w-sm whitespace-normal break-words px-3 py-2 align-top text-gray-800 dark:text-gray-100" title={texto}>
                      {origem ? (
                        <Link href={origem} className="text-[#0176d3] hover:underline">{texto}</Link>
                      ) : texto}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {tabela.paginas > 1 ? (
        <div className="flex items-center justify-between border-t border-gray-100 px-3 py-2 text-xs dark:border-[#0d1f3c]">
          <span className="text-gray-500">{tabela.total} registros</span>
          <div className="flex gap-2">
            <button type="button" disabled={tabela.pagina <= 1} onClick={() => onPagina(tabela.pagina - 1)} className="rounded border px-2 py-1 disabled:opacity-40">Anterior</button>
            <span className="py-1">{tabela.pagina} / {tabela.paginas}</span>
            <button type="button" disabled={tabela.pagina >= tabela.paginas} onClick={() => onPagina(tabela.pagina + 1)} className="rounded border px-2 py-1 disabled:opacity-40">Próxima</button>
          </div>
        </div>
      ) : null}
    </section>
  );
}

function formatarCelula(titulo: string, valor: string | number | null | undefined): string {
  if (valor == null || valor === '') {
    const nome = titulo.toLowerCase();
    if (nome.includes('comiss') || nome === 'meta' || nome.includes('atingimento')) return 'Não disponível';
    return '—';
  }
  if (typeof valor === 'string' && /^\d{4}-\d{2}-\d{2}/.test(valor)) {
    const [ano, mes, dia] = valor.slice(0, 10).split('-');
    return `${dia}/${mes}/${ano}`;
  }
  if (typeof valor === 'number' && titulo.includes('(R$)')) return formatCrmBrl(valor);
  if (typeof valor === 'number' && titulo.includes('(%)')) return `${valor.toLocaleString('pt-BR')}%`;
  return String(valor);
}
