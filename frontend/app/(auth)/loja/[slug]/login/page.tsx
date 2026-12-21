'use client';

import { useState, useEffect, useCallback, useLayoutEffect } from 'react';
import Image from 'next/image';
import { useRouter, useParams } from 'next/navigation';
import Link from 'next/link';
import { authService, markInternalNavigation } from '@/lib/auth';
import { aplicarCookieAppLoja, homePathForTipo, isTipoFinanceiro } from '@/lib/loja-tipo';
import { LogoFinanceiro } from '@/components/financeiro/LogoFinanceiro';
import { resolveLoginBackground, getLoginBackgroundHintFromSlug, getLoginBackgroundFallbackColor, preloadLoginBackground, getLoginThemeColor, cacheLojaLoginContext, getInitialLoginBackgroundForSlug, preloadImageUrl } from '@/lib/login-default-backgrounds';
import { themeLabelForTipo } from '@/lib/loja-theme';
import { LoginBackgroundLayer } from '@/components/auth/LoginBackgroundLayer';
import { getPublicApiJson } from '@/lib/public-api';
import { isDominioCustomizadoHost } from '@/lib/dominio-customizado';
import { logger } from '@/lib/logger';
import PasswordInput from '@/components/auth/PasswordInput';
import BotaoRosto from '@/components/auth/BotaoRosto';
import ErrorAlert from '@/components/auth/ErrorAlert';
import RecuperarSenhaModal from '@/components/auth/RecuperarSenhaModal';

interface LojaInfo {
  nome: string;
  tipo_loja_nome: string;
  cor_primaria: string;
  cor_secundaria: string;
  logo?: string;
  login_background?: string;
  login_logo?: string;
  requer_cpf_cnpj?: boolean;
}

export default function LojaLoginDinamicoPage() {
  const router = useRouter();
  const params = useParams();
  const slug = params.slug as string;
  
  const [credentials, setCredentials] = useState({ username: '', password: '', cpf_cnpj: '' });
  const [lembrarCpfCnpj, setLembrarCpfCnpj] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [lojaInfo, setLojaInfo] = useState<LojaInfo | null>(null);
  const [loadingInfo, setLoadingInfo] = useState(true);
  const [redirecting, setRedirecting] = useState(false);
  const [showRecuperarSenha, setShowRecuperarSenha] = useState(false);

  const backgroundHint = getLoginBackgroundHintFromSlug(slug);
  const [backgroundUrl, setBackgroundUrl] = useState(backgroundHint);

  useLayoutEffect(() => {
    const initial = getInitialLoginBackgroundForSlug(slug);
    setBackgroundUrl(initial);
    preloadLoginBackground(initial);
  }, [slug]);

  // Preload imediato — não espera a API da loja
  useEffect(() => {
    preloadLoginBackground(backgroundHint);
  }, [backgroundHint]);

  const loadLojaInfo = useCallback(async () => {
    try {
      setLoadingInfo(true);

      const data = await getPublicApiJson<LojaInfo & { atalho?: string }>(
        `/superadmin/lojas/info_publica/?slug=${encodeURIComponent(slug)}`
      );

      // No LWK, CNPJ → atalho amigável. No domínio próprio (/login) isso gerava loop.
      const isNumericSlug = /^\d{11,14}$/.test(slug);
      const noHostProprio =
        typeof window !== 'undefined' && isDominioCustomizadoHost(window.location.hostname);
      if (isNumericSlug && data?.atalho && !noHostProprio) {
        setRedirecting(true);
        router.replace(`/loja/${data.atalho}/login`);
        return;
      }

      setLojaInfo(data);
      cacheLojaLoginContext(slug, data.tipo_loja_nome || '', data.login_background);
      if (isTipoFinanceiro(data.tipo_loja_nome || '')) {
        aplicarCookieAppLoja(data.tipo_loja_nome || '');
        const escopo = (data.atalho || slug || '').trim();
        if (escopo && 'serviceWorker' in navigator) {
          navigator.serviceWorker.register('/sw-financeiro.js', { scope: `/loja/${escopo}/` }).catch(() => {});
        }
      }
      const finalBackground = resolveLoginBackground(data.tipo_loja_nome, data.login_background);
      await preloadImageUrl(finalBackground);
      setBackgroundUrl(finalBackground);
    } catch (err: unknown) {
      logger.warn('Erro ao carregar informações da loja:', err);
      const status = err && typeof err === 'object' && 'response' in err && typeof (err as { response?: { status?: number } }).response?.status === 'number'
        ? (err as { response: { status: number } }).response.status
        : null;
      if (status === 404) {
        setError('Loja não encontrada');
      } else {
        setError(status === 429
          ? 'Muitas tentativas agora. Aguarde um pouco e tente de novo.'
          : 'Não foi possível carregar a loja. Tente novamente.');
      }
    } finally {
      setLoadingInfo(false);
    }
  }, [slug, router]);

  // Limpar sessões antigas e carregar credenciais salvas (se "Lembrar" ativo)
  // SEGURANÇA: Nunca fazer login automático — sempre exigir login explícito
  useEffect(() => {
    if (typeof window !== 'undefined') {
      // Limpar qualquer sessão/token residual (impede login automático)
      sessionStorage.removeItem('access_token');
      sessionStorage.removeItem('refresh_token');
      sessionStorage.removeItem('user_type');
      sessionStorage.removeItem('loja_slug');
      sessionStorage.removeItem('session_id');
      localStorage.removeItem('token');
      localStorage.removeItem('refresh_token');
      localStorage.removeItem('user_type');
      localStorage.removeItem('loja_slug');
      document.cookie = 'user_type=; path=/; max-age=0';
      document.cookie = 'loja_slug=; path=/; max-age=0';

      if (slug) {
        localStorage.setItem('pwa_loja_slug', slug);
        // Carregar identificadores salvos. Senha nunca deve ser persistida no navegador.
        const savedCpf = localStorage.getItem(`login_lembrar_cpf_${slug}`);
        const savedUser = localStorage.getItem(`login_lembrar_user_${slug}`);
        localStorage.removeItem(`login_lembrar_pass_${slug}`);
        if (savedCpf || savedUser) {
          setLembrarCpfCnpj(true);
          setCredentials((c) => ({
            ...c,
            ...(savedUser ? { username: savedUser } : {}),
            ...(savedCpf ? { cpf_cnpj: savedCpf } : {}),
          }));
        }
      }
    }
    loadLojaInfo();
  }, [slug, loadLojaInfo]);

  // Função para formatar CPF/CNPJ automaticamente
  const formatarCpfCnpj = (valor: string) => {
    // Remove tudo que não é número
    const numeros = valor.replace(/\D/g, '');
    
    // Limita a 14 dígitos (CNPJ)
    const limitado = numeros.slice(0, 14);
    
    // Formata CPF (11 dígitos) ou CNPJ (14 dígitos)
    if (limitado.length <= 11) {
      // CPF: 000.000.000-00
      return limitado
        .replace(/(\d{3})(\d)/, '$1.$2')
        .replace(/(\d{3})(\d)/, '$1.$2')
        .replace(/(\d{3})(\d{1,2})$/, '$1-$2');
    } else {
      // CNPJ: 00.000.000/0000-00
      return limitado
        .replace(/(\d{2})(\d)/, '$1.$2')
        .replace(/(\d{3})(\d)/, '$1.$2')
        .replace(/(\d{3})(\d)/, '$1/$2')
        .replace(/(\d{4})(\d{1,2})$/, '$1-$2');
    }
  };

  const handleCpfCnpjChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const valorFormatado = formatarCpfCnpj(e.target.value);
    setCredentials({ ...credentials, cpf_cnpj: valorFormatado });
  };

  const concluirLogin = (loginResponse: { precisa_trocar_senha?: boolean }) => {
    if (loginResponse.precisa_trocar_senha === true) {
      markInternalNavigation();
      window.location.replace(`/loja/${slug}/trocar-senha`);
      return;
    }

    if (typeof window !== 'undefined' && slug) {
      if (lembrarCpfCnpj) {
        localStorage.setItem(`login_lembrar_cpf_${slug}`, credentials.cpf_cnpj);
        localStorage.setItem(`login_lembrar_user_${slug}`, credentials.username);
        localStorage.removeItem(`login_lembrar_pass_${slug}`);
      } else {
        localStorage.removeItem(`login_lembrar_cpf_${slug}`);
        localStorage.removeItem(`login_lembrar_user_${slug}`);
        localStorage.removeItem(`login_lembrar_pass_${slug}`);
      }
    }

    const destino = lojaInfo
      ? homePathForTipo(slug, lojaInfo.tipo_loja_nome)
      : `/loja/${slug}/dashboard`;
    if (lojaInfo) aplicarCookieAppLoja(lojaInfo.tipo_loja_nome);
    markInternalNavigation();
    window.location.replace(`${destino}?_t=${Date.now()}`);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      const loginResponse = await authService.login(credentials, 'loja', slug);
      concluirLogin(loginResponse);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao fazer login. Tente novamente.');
      setLoading(false);
    }
  };

  // Loading — fundo visível desde o primeiro frame; card centralizado
  if (loadingInfo) {
    const loadingFallback = getLoginBackgroundFallbackColor(backgroundUrl);
    return (
      <div className="min-h-screen flex items-center justify-center p-4 relative overflow-hidden">
        <LoginBackgroundLayer imageUrl={backgroundUrl} fallbackColor={loadingFallback} />
        <div className="relative z-10 text-white text-lg sm:text-xl flex items-center drop-shadow-md">
          <svg className="animate-spin -ml-1 mr-3 h-6 w-6 text-white" fill="none" viewBox="0 0 24 24">
            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
          </svg>
          Carregando...
        </div>
      </div>
    );
  }

  // Loja não encontrada, ou a busca pública estourou o limite
  if (!lojaInfo && !redirecting) {
    const ausente = !error || error === 'Loja não encontrada';
    return (
      <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-red-900 to-red-700 p-4">
        <div className="max-w-md w-full space-y-6 sm:space-y-8 p-6 sm:p-8 bg-white dark:bg-gray-800 rounded-lg shadow-2xl">
          <div className="text-center">
            <div className="mx-auto h-16 w-16 bg-red-600 rounded-full flex items-center justify-center mb-4">
              <svg className="h-10 w-10 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            </div>
            <h2 className="text-xl sm:text-2xl font-bold text-gray-900 dark:text-white mb-4">
              {ausente ? 'Loja não encontrada' : 'Não foi possível abrir a loja'}
            </h2>
            <p className="text-sm sm:text-base text-gray-600 dark:text-gray-300 mb-6">
              {ausente ? `A loja "${slug}" não existe ou não está ativa.` : error}
            </p>
            <Link
              href="/"
              className="inline-block px-6 py-3 min-h-[44px] bg-red-600 text-white rounded-md hover:bg-red-700 active:scale-95 transition-transform"
            >
              Voltar para Home
            </Link>
          </div>
        </div>
      </div>
    );
  }

  // Redirecionando ou lojaInfo null — mostrar loading
  if (!lojaInfo) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-100">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-gray-600" />
      </div>
    );
  }

  // Usar cores da loja
  const corPrimaria = lojaInfo.cor_primaria;
  const corSecundaria = lojaInfo.cor_secundaria;
  const loginBackground = resolveLoginBackground(lojaInfo.tipo_loja_nome, lojaInfo.login_background);
  const loginLogo = lojaInfo.login_logo || lojaInfo.logo;
  const hasBackgroundImage = Boolean(loginBackground);
  const loginBackgroundFallback = getLoginBackgroundFallbackColor(backgroundUrl);
  // Cor temática baseada na imagem de fundo padrão (não na cor da loja)
  const financeiro = isTipoFinanceiro(lojaInfo.tipo_loja_nome);
  const corTema = getLoginThemeColor(lojaInfo.tipo_loja_nome);

  return (
    <div
      className="min-h-screen flex items-center justify-center lg:justify-end p-4 lg:pr-[10%] relative overflow-hidden"
      style={
        hasBackgroundImage
          ? undefined
          : { background: `linear-gradient(to bottom right, ${corPrimaria}, ${corSecundaria})` }
      }
    >
      {hasBackgroundImage && (
        <LoginBackgroundLayer imageUrl={backgroundUrl} fallbackColor={loginBackgroundFallback} />
      )}
      
      <div className="max-w-sm w-full space-y-4 sm:space-y-5 p-5 sm:p-6 bg-white/95 dark:bg-[#1E1D3A]/95 backdrop-blur-sm rounded-2xl shadow-2xl border-t-4 relative" style={{ zIndex: 2, borderTopColor: corTema }}>
        {/* Header */}
        <div>
          <div className="mx-auto flex items-center justify-center">
            {financeiro && !loginLogo ? (
              <LogoFinanceiro compacto />
            ) : loginLogo ? (
              <Image
                src={loginLogo}
                alt={lojaInfo.nome}
                width={100}
                height={100}
                className="h-20 w-20 sm:h-24 sm:w-24 object-contain"
                unoptimized
              />
            ) : (
              <div 
                className="h-12 w-12 sm:h-14 sm:w-14 rounded-full flex items-center justify-center"
                style={{ backgroundColor: corTema }}
              >
                <svg className="h-7 w-7 sm:h-8 sm:w-8 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M16 11V7a4 4 0 00-8 0v4M5 9h14l1 12H4L5 9z" />
                </svg>
              </div>
            )}
          </div>
          {financeiro ? (
            <>
              <p className="mt-3 text-center text-lg font-bold text-[#0B1F3A]">LWK Financeiro</p>
              <p className="text-center text-sm text-emerald-700">Controle financeiro inteligente</p>
              <h2 className="mt-2 text-center text-xl font-bold text-gray-900 dark:text-white">Bem-vindo!</h2>
              <p className="text-center text-xs text-gray-500 dark:text-gray-400">Acesse sua conta para continuar</p>
            </>
          ) : (
            <>
              <h2 className="mt-3 text-center text-xl sm:text-2xl font-bold text-gray-900 dark:text-white">
                {lojaInfo.nome}
              </h2>
              <p className="mt-1 text-center text-xs sm:text-sm text-gray-600 dark:text-gray-300">
                {themeLabelForTipo(lojaInfo.tipo_loja_nome)}
              </p>
              <p className="text-center text-xs text-gray-500 dark:text-gray-400">
                Portal da Loja
              </p>
            </>
          )}
        </div>
        
        {/* Form */}
        <form className="mt-4 space-y-4" onSubmit={handleSubmit}>
          <ErrorAlert message={error} onClose={() => setError('')} />
          
          <div className="space-y-3">
            {/* Username */}
            <div>
              <label htmlFor="username" className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                Usuário ou e-mail
              </label>
              <input
                id="username"
                type="text"
                required
                autoComplete="username"
                className="block w-full px-3 py-3 sm:py-2.5 min-h-[44px] text-base sm:text-sm text-gray-900 dark:text-gray-100 placeholder:text-gray-400 dark:placeholder:text-gray-500 border border-gray-300 dark:border-gray-600 rounded-md bg-white dark:bg-gray-700 focus:outline-none focus:ring-2 focus:ring-offset-0 dark:focus:ring-offset-gray-800 transition-colors"
                style={{ '--tw-ring-color': corTema } as React.CSSProperties}
                value={credentials.username}
                onChange={(e) => setCredentials({ ...credentials, username: e.target.value })}
                placeholder="Usuário ou e-mail cadastrado"
                disabled={loading}
              />
            </div>
            
            {/* CPF/CNPJ - só exibido se a loja exigir */}
            {lojaInfo.requer_cpf_cnpj && (
            <div>
              <label htmlFor="cpf_cnpj" className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                CPF/CNPJ
              </label>
              <input
                id="cpf_cnpj"
                type="text"
                required
                autoComplete="off"
                className="block w-full px-3 py-3 sm:py-2.5 min-h-[44px] text-base sm:text-sm text-gray-900 dark:text-gray-100 placeholder:text-gray-400 dark:placeholder:text-gray-500 border border-gray-300 dark:border-gray-600 rounded-md bg-white dark:bg-gray-700 focus:outline-none focus:ring-2 focus:ring-offset-0 dark:focus:ring-offset-gray-800 transition-colors"
                style={{ '--tw-ring-color': corTema } as React.CSSProperties}
                value={credentials.cpf_cnpj}
                onChange={handleCpfCnpjChange}
                placeholder="000.000.000-00 ou 00.000.000/0000-00"
                disabled={loading}
                maxLength={18}
              />
            </div>
            )}
              <label className="mt-2 flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={lembrarCpfCnpj}
                  onChange={(e) => setLembrarCpfCnpj(e.target.checked)}
                  className="rounded border-gray-300 dark:border-gray-600 text-gray-900 focus:ring-2 focus:ring-offset-0"
                  disabled={loading}
                />
                <span className="text-sm text-gray-600 dark:text-gray-400">Lembrar usuário neste dispositivo</span>
              </label>
            
            {/* Password */}
            <PasswordInput
              id="password"
              value={credentials.password}
              onChange={(value) => setCredentials({ ...credentials, password: value })}
              label="Senha"
              placeholder="Digite sua senha"
              autoComplete="current-password"
            />
          </div>
          
          {/* Submit Button */}
          <button
            type="submit"
            disabled={loading}
            className="w-full py-3.5 sm:py-3 px-4 min-h-[48px] text-white font-semibold rounded-md disabled:opacity-50 disabled:cursor-not-allowed transition-all active:scale-[0.98]"
            style={{
              backgroundColor: corTema
            }}
            onMouseEnter={(e) => e.currentTarget.style.opacity = '0.85'}
            onMouseLeave={(e) => e.currentTarget.style.opacity = '1'}
          >
            {loading ? (
              <span className="flex items-center justify-center">
                <svg className="animate-spin -ml-1 mr-3 h-5 w-5 text-white" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                </svg>
                Entrando...
              </span>
            ) : (
              'Entrar'
            )}
          </button>
        </form>

        <BotaoRosto
          userType="loja"
          slug={slug}
          username={credentials.username}
          senha={credentials.password}
          cor={corTema}
          rotulo={financeiro ? "Reconhecimento facial" : undefined}
          disabled={loading}
          onErro={setError}
          onAtivarComSenha={() => authService.login(credentials, 'loja', slug)}
          onSucesso={concluirLogin}
        />

        {/* Forgot Password Link */}
        <div className="text-center">
          <button
            onClick={() => setShowRecuperarSenha(true)}
            className="text-sm hover:underline min-h-[44px] py-2 px-4 transition-colors"
            style={{ color: corTema }}
            disabled={loading}
          >
            Esqueceu sua senha?
          </button>
        </div>
      </div>

      {/* Modal Recuperar Senha */}
      <RecuperarSenhaModal
        isOpen={showRecuperarSenha}
        onClose={() => setShowRecuperarSenha(false)}
        endpoint="/superadmin/lojas/recuperar_senha/"
        extraData={{ slug }}
        title="Recuperar Senha"
        description="Digite o email cadastrado no seu acesso à loja para receber um link. A senha atual continua válida até o link ser aberto."
        primaryColor={corPrimaria}
      />
    </div>
  );
}
