import { describe, expect, it } from 'vitest';
import { themeLabelForTipo } from '@/lib/loja-theme';
import {
  configuracoesPathForTipo,
  frasePerfilFinanceiro,
  homePathForTipo,
  isTipoClinicaBeleza,
  isTipoCRMVendas,
  isTipoFinanceiro,
  isTipoSalaoCabeleireiro,
  tituloFinanceiro,
} from '@/lib/loja-tipo';

describe('tipos em produção', () => {
  it('reconhece Clínica da Beleza e a estética unificada', () => {
    expect(isTipoClinicaBeleza('Clínica da Beleza')).toBe(true);
    expect(isTipoClinicaBeleza('Clínica de Estética')).toBe(true);
    expect(themeLabelForTipo('Clínica da Beleza')).toBe('Clínica da Beleza');
  });

  it('abre a clínica no dashboard e o CRM na home de vendas', () => {
    expect(homePathForTipo('clinicaharmonis', 'Clínica da Beleza')).toBe(
      '/loja/clinicaharmonis/dashboard',
    );
    expect(isTipoCRMVendas('CRM Vendas')).toBe(true);
    expect(homePathForTipo('felix', 'CRM Vendas')).toBe('/loja/felix/crm-vendas');
    expect(homePathForTipo('bella', 'Salão de Cabeleireiro')).toBe('/loja/bella/salao-cabeleireiro');
  });

  it('abre o salão no segmento isolado', () => {
    expect(isTipoSalaoCabeleireiro('Salão Cabeleireiro')).toBe(true);
    expect(homePathForTipo('beleza', 'Salão Cabeleireiro')).toBe(
      '/loja/beleza/salao-cabeleireiro',
    );
  });

  it('abre o LWK Financeiro na rota própria e não mistura com a clínica', () => {
    expect(isTipoFinanceiro('LWK Financeiro')).toBe(true);
    expect(isTipoFinanceiro('Clínica da Beleza')).toBe(false);
    expect(homePathForTipo('ln', 'LWK Financeiro')).toBe('/loja/ln/financeiro');
    expect(homePathForTipo('minha-empresa', 'LWK Financeiro')).toBe('/loja/minha-empresa/financeiro');
    expect(themeLabelForTipo('LWK Financeiro')).toBe('LWK Financeiro');
    expect(configuracoesPathForTipo('minha-empresa', 'LWK Financeiro')).toBe(
      '/loja/minha-empresa/financeiro/configuracoes',
    );
    expect(homePathForTipo('clinicaharmonis', 'Clínica da Beleza')).toBe(
      '/loja/clinicaharmonis/dashboard',
    );
    expect(frasePerfilFinanceiro('familiar')).toBe('Acompanhe a saúde financeira da sua família.');
    expect(frasePerfilFinanceiro('pessoal')).toBe('Acompanhe sua saúde financeira.');
    expect(frasePerfilFinanceiro('')).toBe('Acompanhe a saúde financeira da sua empresa.');
    expect(tituloFinanceiro('CONTROLE LN')).toBe('LWK Financeiro — CONTROLE LN');
    expect(tituloFinanceiro('LWK Financeiro')).toBe('LWK Financeiro');
  });

  it('manda as configurações para o app dono', () => {
    expect(configuracoesPathForTipo('clinicaharmonis', 'Clínica da Beleza')).toBe(
      '/loja/clinicaharmonis/clinica-beleza/configuracoes',
    );
    expect(configuracoesPathForTipo('felix', 'CRM Vendas')).toBe(
      '/loja/felix/crm-vendas/configuracoes',
    );
    expect(configuracoesPathForTipo('bella', 'Salão de Cabeleireiro')).toBe(
      '/loja/bella/salao-cabeleireiro/configuracoes',
    );
  });
});
