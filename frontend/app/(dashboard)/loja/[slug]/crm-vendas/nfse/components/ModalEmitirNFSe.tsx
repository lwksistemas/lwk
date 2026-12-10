'use client';

import { useState } from 'react';
import { X, AlertCircle } from 'lucide-react';
import apiClient from '@/lib/api-client';
import { logger } from '@/lib/logger';
import { formatCpfCnpj } from '@/lib/format-br';
import {
  NFSE_EMISSAO_INITIAL_FORM,
  buscarTomadorCadastroPorDocumento,
  atividadeMunicipalDaConta,
  carregarNfseDescricaoTemplates,
  defaultsServicoFromCrmConfig,
  descricaoDaEmpresaPrestadora,
  preencherFormTomador,
  somenteDigitosDocumento,
} from '@/lib/nfse-emissao-form';
import { mesclarAtividadeMunicipalPadrao } from '@/lib/nfse-atividades-municipais';
import { parseNfseEmissaoResult, type NfseEmissaoResult, type NfseEmitirResponse } from '@/lib/nfse-helpers';
import { getCrmApiErrorDetail } from '@/lib/crm-utils';
import { useCRMConfig } from '@/contexts/CRMConfigContext';
import { ServicoFields } from './ServicoFields';
import { ModalFormButtons } from './ModalFormButtons';
import { descricaoComRepasse, RepassePdfCampo, type RepasseImportado } from './RepassePdfCampo';
import { ModalEmitirNFSeStepInicio } from './ModalEmitirNFSeStepInicio';
import { ModalEmitirNFSeTomadorFields } from './ModalEmitirNFSeTomadorFields';
import { ModalEmitirNFSeEnderecoFields } from './ModalEmitirNFSeEnderecoFields';

interface ModalEmitirNFSeProps {
  onClose: () => void;
  onSuccess: (result: NfseEmissaoResult) => void;
  onRefreshList?: () => void;
}

export function ModalEmitirNFSe({ onClose, onSuccess, onRefreshList }: ModalEmitirNFSeProps) {
  const { config } = useCRMConfig();
  const [step, setStep] = useState<'inicio' | 'formulario'>('inicio');
  const [modoTomador, setModoTomador] = useState<'cadastrado' | 'manual'>('manual');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [erroInicio, setErroInicio] = useState('');
  const [buscandoTomador, setBuscandoTomador] = useState(false);
  const [fonteTomador, setFonteTomador] = useState<'conta' | 'lead' | 'nfse' | 'brasilapi' | 'paciente' | null>(null);
  const [documentoTomador, setDocumentoTomador] = useState('');
  const [contaBuscaId, setContaBuscaId] = useState('');
  const [formData, setFormData] = useState(NFSE_EMISSAO_INITIAL_FORM);
  const [repasseId, setRepasseId] = useState<number | null>(null);

  const resolverDefaultsServico = async (empresaId: number | null) => {
    const templates = await carregarNfseDescricaoTemplates();
    const desc = descricaoDaEmpresaPrestadora(templates, empresaId, config?.descricao_servico_padrao);
    return defaultsServicoFromCrmConfig(config, desc);
  };

  const handleContaBuscaChange = async (id: string) => {
    setContaBuscaId(id);
    setErroInicio('');
    if (!id) return;
    setBuscandoTomador(true);
    try {
      const res = await apiClient.get<{ cnpj?: string }>(`/crm-vendas/contas/${id}/`);
      const cnpj = (res.data.cnpj || '').trim();
      if (cnpj) {
        setDocumentoTomador(formatCpfCnpj(cnpj));
      } else {
        setErroInicio('Esta conta não possui CNPJ cadastrado. Informe o documento manualmente.');
      }
    } catch {
      setErroInicio('Erro ao carregar dados da conta. Tente novamente.');
      setContaBuscaId('');
    } finally {
      setBuscandoTomador(false);
    }
  };

  const handleFieldChange = (field: string, value: string | boolean) => {
    setFormData((prev) => ({ ...prev, [field]: value }));
  };

  const aplicarRepasse = (repasse: RepasseImportado) => {
    setRepasseId(repasse.id);
    setFormData((prev) => ({
      ...prev,
      valor_servicos: repasse.valor,
      servico_descricao: descricaoComRepasse(prev.servico_descricao, repasse.descricao),
    }));
  };

  const repasseCampo = formData.conta_id ? (
    <RepassePdfCampo prestadoraId={formData.conta_id} onImportado={aplicarRepasse} />
  ) : null;

  const handleContinuarInicio = async () => {
    setErroInicio('');
    const docDigits = somenteDigitosDocumento(documentoTomador);
    if (docDigits.length !== 11 && docDigits.length !== 14) {
      setErroInicio('Informe um CPF (11 dígitos) ou CNPJ (14 dígitos) válido.');
      return;
    }

    setBuscandoTomador(true);
    try {
      const encontrado = await buscarTomadorCadastroPorDocumento(documentoTomador);
      const empresaId =
        encontrado && encontrado._tipo === 'conta' && typeof encontrado.id === 'number'
          ? encontrado.id
          : null;
      const atividadePadrao = empresaId
        ? await atividadeMunicipalDaConta(empresaId)
        : encontrado && encontrado._tipo === 'conta'
          ? encontrado.nfse_atividade_padrao
          : '';
      const defaultsServico = mesclarAtividadeMunicipalPadrao(
        await resolverDefaultsServico(empresaId),
        atividadePadrao,
      );

      if (encontrado) {
        const temConta = encontrado._tipo === 'conta' && typeof encontrado.id === 'number';
        setFonteTomador(encontrado._fonte ?? (temConta ? 'conta' : 'lead'));
        setModoTomador(temConta ? 'cadastrado' : 'manual');
        setFormData({
          ...NFSE_EMISSAO_INITIAL_FORM,
          ...defaultsServico,
          ...preencherFormTomador(encontrado),
          empresa_prestadora_id: empresaId,
          tomador_cpf_cnpj: documentoTomador,
        });
      } else {
        setFonteTomador(null);
        setModoTomador('manual');
        setFormData({
          ...NFSE_EMISSAO_INITIAL_FORM,
          ...defaultsServico,
          tomador_cpf_cnpj: documentoTomador,
        });
      }
      setStep('formulario');
      setError('');
    } catch (err) {
      logger.warn('Erro ao buscar cliente para NFS-e:', err);
      setErroInicio('Erro ao buscar cliente no cadastro. Tente novamente.');
    } finally {
      setBuscandoTomador(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const basePayload = {
        servico_descricao: formData.servico_descricao,
        valor_servicos: formData.valor_servicos,
        enviar_email: formData.enviar_email,
        codigo_cnae: formData.codigo_cnae || undefined,
        codigo_servico: formData.codigo_servico || undefined,
        item_lista_servico: formData.item_lista_servico || undefined,
        codigo_tributacao_nacional: formData.codigo_tributacao_nacional || undefined,
        repasse_id: repasseId || undefined,
      };

      const payload =
        modoTomador === 'cadastrado' && formData.conta_id
          ? { ...basePayload, conta_id: formData.conta_id }
          : {
              ...basePayload,
              tomador_cpf_cnpj: formData.tomador_cpf_cnpj,
              tomador_nome: formData.tomador_nome,
              tomador_email: formData.tomador_email,
              tomador_logradouro: formData.tomador_logradouro,
              tomador_numero: formData.tomador_numero,
              tomador_complemento: formData.tomador_complemento,
              tomador_bairro: formData.tomador_bairro,
              tomador_cidade: formData.tomador_cidade,
              tomador_uf: formData.tomador_uf,
              tomador_cep: formData.tomador_cep,
            };

      const res = await apiClient.post<NfseEmitirResponse>('/nfse/emitir/', payload);
      if (res.data.success === false) {
        setError(res.data.error || 'Erro ao emitir NFS-e');
        onRefreshList?.();
        return;
      }
      onSuccess(parseNfseEmissaoResult(res.status, res.data));
    } catch (err: unknown) {
      logger.warn('Erro ao emitir NFS-e:', err);
      setError(getCrmApiErrorDetail(err, 'Erro ao emitir NFS-e'));
      onRefreshList?.();
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-3 sm:p-4">
      <div className="bg-white dark:bg-[#16325c] rounded-lg w-full max-w-5xl max-h-[92vh] overflow-y-auto shadow-xl">
        <div className="p-5 sm:p-6">
          <div className="flex items-center justify-between mb-4 sm:mb-5">
            <h2 className="text-xl font-bold text-gray-900 dark:text-white">Emitir NFS-e</h2>
            <button onClick={onClose} className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-300">
              <X size={24} />
            </button>
          </div>

          {error && step === 'formulario' && (
            <div className="mb-4 p-4 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg flex items-start gap-3">
              <AlertCircle size={20} className="text-red-600 dark:text-red-400 shrink-0 mt-0.5" />
              <span className="text-sm text-red-800 dark:text-red-200">{error}</span>
            </div>
          )}

          {step === 'inicio' && (
            <ModalEmitirNFSeStepInicio
              documentoTomador={documentoTomador}
              onDocumentoChange={(value) => {
                setDocumentoTomador(value);
                setContaBuscaId('');
                setErroInicio('');
              }}
              contaBuscaId={contaBuscaId}
              onContaBuscaChange={handleContaBuscaChange}
              erro={erroInicio}
              buscandoTomador={buscandoTomador}
              onContinuar={handleContinuarInicio}
              onClose={onClose}
            />
          )}

          {step === 'formulario' && (
            <form onSubmit={handleSubmit} className="space-y-4">
              {modoTomador === 'cadastrado' ? (
                <>
                  <p className="text-sm text-gray-600 dark:text-gray-400 -mt-1">
                    Para <span className="font-medium text-gray-900 dark:text-white">{formData.tomador_nome}</span>
                    {formData.tomador_cpf_cnpj ? (
                      <span className="text-gray-500 dark:text-gray-400"> · {formData.tomador_cpf_cnpj}</span>
                    ) : null}
                  </p>
                  {repasseCampo}
                  <ServicoFields
                    servico_descricao={formData.servico_descricao}
                    valor_servicos={formData.valor_servicos}
                    enviar_email={formData.enviar_email}
                    codigo_cnae={formData.codigo_cnae}
                    codigo_servico={formData.codigo_servico}
                    item_lista_servico={formData.item_lista_servico}
                    codigo_tributacao_nacional={formData.codigo_tributacao_nacional}
                    empresaId={formData.empresa_prestadora_id}
                    onChange={handleFieldChange}
                  />
                </>
              ) : (
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 lg:gap-6">
                  <div className="space-y-4 min-w-0">
                    {formData.tomador_nome ? (
                      <div className="rounded-lg border border-amber-200 dark:border-amber-800 bg-amber-50 dark:bg-amber-900/20 p-3 text-sm text-amber-900 dark:text-amber-100">
                        {fonteTomador === 'brasilapi'
                          ? 'Dados obtidos da Receita Federal. Confira e complete o e-mail se necessário.'
                          : fonteTomador === 'nfse'
                            ? 'Dados de nota anterior. Confira e complete o endereço se necessário.'
                            : 'Confira os dados do cliente e complete o endereço se necessário.'}
                      </div>
                    ) : (
                      <div className="rounded-lg border border-amber-200 dark:border-amber-800 bg-amber-50 dark:bg-amber-900/20 p-3 text-sm text-amber-900 dark:text-amber-100">
                        Cliente não encontrado no cadastro. Preencha os dados manualmente.
                      </div>
                    )}
                    <ModalEmitirNFSeTomadorFields formData={formData} onChange={handleFieldChange} />
                    <ModalEmitirNFSeEnderecoFields formData={formData} onChange={handleFieldChange} />
                  </div>
                  <div className="min-w-0 lg:border-l lg:border-gray-200 dark:lg:border-gray-700 lg:pl-6 space-y-4">
                    {repasseCampo}
                    <ServicoFields
                      servico_descricao={formData.servico_descricao}
                      valor_servicos={formData.valor_servicos}
                      enviar_email={formData.enviar_email}
                      codigo_cnae={formData.codigo_cnae}
                      codigo_servico={formData.codigo_servico}
                      item_lista_servico={formData.item_lista_servico}
                      codigo_tributacao_nacional={formData.codigo_tributacao_nacional}
                      empresaId={formData.empresa_prestadora_id}
                      onChange={handleFieldChange}
                    />
                  </div>
                </div>
              )}

              <ModalFormButtons
                loading={loading}
                onBack={() => {
                  setStep('inicio');
                  setFonteTomador(null);
                  setError('');
                  setRepasseId(null);
                }}
                onClose={onClose}
              />
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
