'use client';

import { useCallback, useEffect, useState } from 'react';
import apiClient from '@/lib/api-client';

type Percentis = { quantidade: number; media_s: number | null; p95_s: number | null; p99_s: number | null; max_s: number | null };

type ServicoEvolution = {
  id: string;
  nome: string;
  situacao: 'disponivel' | 'indisponivel' | 'verificacao_vencida';
  versao: string | null;
  resposta_ms: number | null;
  cpu_pct: number | null;
  memoria: string | null;
  instancias_conectadas: number | null;
  instancias_desconectadas: number | null;
  postgres_ok: boolean | null;
  postgres_mb: number | null;
  conversas_gravadas: number | null;
  redis_nivel: string | null;
  redis_memoria_pct: number | null;
  redis_gravacao_ok: boolean | null;
  redis_descartes: number | null;
  redis_oom: number | null;
  log_mb: number | null;
  log_limite_mb: number;
};

type Fila = {
  fila: string;
  prioritaria: boolean;
  aguardando: number | null;
  processos_esperados: number | null;
  processos_ativos: number | null;
  batimento_ha_s: number | null;
  situacao: 'ativa' | 'parada' | 'sem_dados';
  servidor: string | null;
};

type Contingencia = {
  erro?: string;
  situacao?: 'disponivel' | 'indisponivel' | 'contingencia' | 'recuperado' | 'desatualizado';
  redis_cotas?: string;
  redis_filas?: string;
  contingencia_ativa?: boolean;
  desatualizado?: boolean;
  atualizado_em?: number | null;
  memoria_garantia_absoluta?: boolean;
  inicio?: number | null;
  duracao_s?: number | null;
  controle?: string;
  recebidas?: number;
  aceitas?: number;
  limitadas?: number;
  prioritarias?: number;
  alertas_prioritarios_pendentes?: number | null;
  alerta_pendente_mais_antigo_s?: number | null;
  falhas_alternativo?: number;
  recuperado_em?: number | null;
  espera_trava_ms_max?: number;
  processos?: number;
  processos_origem?: string;
  processos_determinado?: boolean;
  processos_em_execucao?: number | null;
  divisor_conservador?: number;
  cotas_memoria?: {
    normal?: number;
    cardiaca?: number;
    localizacao?: number;
    bateria?: number;
    queda?: number;
    limites_ausentes?: number;
  };
};

type Saude = {
  erro?: string;
  servidor?: string;
  nivel?: 'normal' | 'atencao' | 'critico';
  limites_s?: { atencao: number; critico: number };
  prioritarios_aguardando_inicio?: number;
  prioritarios_atencao?: number;
  prioritarios_criticos?: number;
  prioritario_mais_antigo_s?: number | null;
  em_nova_tentativa?: number;
  aguardando_provedor?: number;
  aceitos_sem_recibo?: number;
  falhas_definitivas?: number;
  incertos?: number;
  recuperadas_aceitas?: number;
  recuperadas_entregues?: number;
  tempos?: Record<string, Percentis>;
  filas?: Fila[];
  contingencia?: Contingencia;
};

type Resposta = {
  evolution: { status: string; verificado_ha_s: number | null; servicos: ServicoEvolution[]; erro?: string };
  lwk_saude: Saude;
};

const NOMES_FILA: Record<string, string> = {
  saude_alertas: 'WhatsApp prioritário',
  saude_alertas_email: 'E-mail prioritário',
  saude_whatsapp: 'WhatsApp comum',
  saude_email: 'E-mail comum',
  saude_tecnico: 'Avisos técnicos',
  saude_relatorios: 'Relatórios',
};

const cartao = 'rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 p-4';

function n(v: number | null | undefined, sufixo = ''): string {
  return v == null ? 'Não informado' : `${v.toLocaleString('pt-BR')}${sufixo}`;
}

function seg(v: number | null | undefined): string {
  return v == null ? '—' : `${v.toLocaleString('pt-BR', { maximumFractionDigits: 1 })} s`;
}

function Selo({ situacao }: { situacao: ServicoEvolution['situacao'] }) {
  const mapa = {
    disponivel: ['Disponível', 'bg-emerald-50 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300'],
    indisponivel: ['Indisponível', 'bg-red-50 text-red-700 dark:bg-red-900/30 dark:text-red-300'],
    verificacao_vencida: ['Sem verificação recente', 'bg-amber-50 text-amber-700 dark:bg-amber-900/30 dark:text-amber-300'],
  } as const;
  const [texto, cor] = mapa[situacao] ?? mapa.verificacao_vencida;
  return <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${cor}`}>{texto}</span>;
}

function Linha({ rotulo, valor, alerta }: { rotulo: string; valor: string; alerta?: boolean }) {
  return (
    <div className="flex justify-between gap-3 text-sm py-0.5">
      <span className="text-gray-500">{rotulo}</span>
      <span className={`font-medium text-right ${alerta ? 'text-red-600' : 'text-gray-900 dark:text-gray-100'}`}>{valor}</span>
    </div>
  );
}

function CartaoEvolution({ s, verificadoHa }: { s: ServicoEvolution; verificadoHa: number | null }) {
  const redis =
    s.redis_memoria_pct == null
      ? 'Não informado'
      : `${s.redis_memoria_pct}% da memória · gravação ${s.redis_gravacao_ok ? 'OK' : 'com falha'} · ${n(s.redis_descartes)} descartes`;
  return (
    <div className={cartao}>
      <div className="flex items-start justify-between gap-2 mb-2">
        <p className="text-sm font-semibold text-gray-900 dark:text-white">{s.nome}</p>
        <Selo situacao={s.situacao} />
      </div>
      <Linha rotulo="Versão" valor={s.versao || 'Não informado'} />
      <Linha rotulo="Tempo de resposta" valor={n(s.resposta_ms, ' ms')} />
      <Linha rotulo="CPU / memória" valor={`${n(s.cpu_pct, '%')} · ${s.memoria || 'Não informado'}`} />
      <Linha
        rotulo="Instâncias"
        valor={`${n(s.instancias_conectadas)} conectadas · ${n(s.instancias_desconectadas)} desconectadas`}
      />
      <Linha
        rotulo="PostgreSQL"
        valor={s.postgres_ok == null ? 'Não informado' : s.postgres_ok ? `OK · ${n(s.postgres_mb, ' MB')}` : 'Sem resposta'}
        alerta={s.postgres_ok === false}
      />
      <Linha
        rotulo="Conversas gravadas"
        valor={n(s.conversas_gravadas)}
        alerta={(s.conversas_gravadas ?? 0) > 0}
      />
      <Linha rotulo="Redis" valor={redis} alerta={s.redis_gravacao_ok === false || (s.redis_memoria_pct ?? 0) >= 80} />
      <Linha rotulo="Falhas de persistência" valor={n(s.redis_oom)} alerta={(s.redis_oom ?? 0) > 0} />
      <Linha rotulo="Log" valor={`${n(s.log_mb, ' MB')} de ${s.log_limite_mb} MB`} />
      <p className="text-xs text-gray-500 mt-2">Última verificação: {verificadoHa == null ? '—' : `há ${verificadoHa} s`}</p>
    </div>
  );
}

function corNivel(nivel?: string) {
  if (nivel === 'critico') return 'text-red-600';
  if (nivel === 'atencao') return 'text-amber-600';
  return 'text-gray-900 dark:text-white';
}

/** Evolution (whatsappnova) ou filas do LWK Saúde (servidor da API), conforme o servidor escolhido. */
export default function ServicosCriticos({ servidorId }: { servidorId: string }) {
  const [dados, setDados] = useState<Resposta | null>(null);
  const [erro, setErro] = useState(false);
  const [carregando, setCarregando] = useState(true);

  const carregar = useCallback(async () => {
    try {
      const r = await apiClient.get('/superadmin/capacidade/servicos/');
      setDados(r.data);
      setErro(false);
    } catch {
      setErro(true);
    } finally {
      setCarregando(false);
    }
  }, []);

  useEffect(() => {
    void carregar();
    const id = window.setInterval(() => void carregar(), 15000);
    return () => window.clearInterval(id);
  }, [carregar]);

  if (carregando) return <div className={`${cartao} text-sm text-gray-500`}>Carregando serviços…</div>;
  if (erro || !dados) return <div className={`${cartao} text-sm text-red-600`}>Não foi possível consultar os serviços.</div>;

  if (servidorId === 'whatsappnova') {
    const evo = dados.evolution;
    return (
      <section className="space-y-3">
        <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Serviços Evolution nesta VM</h2>
        {evo.status === 'indisponivel' ? (
          <div className={`${cartao} text-sm text-red-600`}>{evo.erro || 'Servidor sem resposta.'}</div>
        ) : evo.servicos.length === 0 ? (
          <div className={`${cartao} text-sm text-gray-500`}>Sem dados dos serviços.</div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            {evo.servicos.map((s) => (
              <CartaoEvolution key={s.id} s={s} verificadoHa={evo.verificado_ha_s} />
            ))}
          </div>
        )}
      </section>
    );
  }

  const sd = dados.lwk_saude;
  if (!sd || sd.erro || !sd.filas || (sd.servidor && sd.servidor !== servidorId)) {
    return sd?.erro ? <div className={`${cartao} text-sm text-red-600`}>{sd.erro}</div> : null;
  }
  const t = sd.tempos || {};
  const lim = sd.limites_s;
  const cg = sd.contingencia;
  const hora = (v?: number | null) => (v ? new Date(v * 1000).toLocaleString('pt-BR') : '—');
  const origemProcessos: Record<string, string> = {
    'gunicorn --workers': 'Linha de comando do Gunicorn (--workers)',
    GUNICORN_CMD_ARGS: 'GUNICORN_CMD_ARGS',
    GUNICORN_WORKERS: 'GUNICORN_WORKERS',
    LWK_GUNICORN_WORKERS: 'LWK_GUNICORN_WORKERS',
    WEB_CONCURRENCY: 'WEB_CONCURRENCY',
    'processos em execução': 'Processos em execução',
    indeterminado: 'Indeterminada',
  };
  const cotas = cg?.cotas_memoria;
  const textoCotas = cotas
    ? `Normal ${n(cotas.normal)}/h · Cardíaca ${n(cotas.cardiaca)}/h · Localização ${n(cotas.localizacao)}/h · Bateria ${n(cotas.bateria)}/h · Queda ${n(cotas.queda)}/h · Limites ausentes ${n(cotas.limites_ausentes)}/h`
    : 'Não informado';
  const situacaoContingencia = {
    disponivel: 'Disponível',
    indisponivel: 'Indisponibilidade real',
    contingencia: 'Contingência ativa',
    recuperado: 'Recuperado',
    desatualizado: 'Informação desatualizada',
  } as const;
  return (
    <section className="space-y-3">
      <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Filas e processos do LWK Saúde</h2>
      {cg && !cg.erro ? (
        <div className={cartao}>
          <p className="text-sm font-semibold text-gray-900 dark:text-white mb-2">Contingência das cotas e das filas</p>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-x-6">
            <Linha
              rotulo="Situação"
              valor={situacaoContingencia[cg.situacao || 'disponivel']}
              alerta={cg.situacao === 'indisponivel' || cg.situacao === 'contingencia' || cg.situacao === 'desatualizado'}
            />
            <Linha rotulo="Redis das cotas" valor={cg.redis_cotas === 'disponivel' ? 'Disponível' : 'Indisponível'} alerta={cg.redis_cotas !== 'disponivel'} />
            <Linha rotulo="Redis das filas" valor={cg.redis_filas === 'disponivel' ? 'Disponível' : 'Indisponível'} alerta={cg.redis_filas !== 'disponivel'} />
            <Linha rotulo="Contingência" valor={cg.contingencia_ativa ? 'Ativa' : 'Inativa'} alerta={!!cg.contingencia_ativa} />
            <Linha rotulo="Atualizado" valor={hora(cg.atualizado_em)} alerta={!!cg.desatualizado} />
            <Linha rotulo="Início" valor={hora(cg.inicio)} />
            <Linha rotulo="Duração" valor={cg.duracao_s == null ? '—' : `${cg.duracao_s} s`} />
            <Linha rotulo="Controle" valor={cg.controle || 'redis'} />
            <Linha rotulo="Recebidas / aceitas / limitadas" valor={`${n(cg.recebidas)} / ${n(cg.aceitas)} / ${n(cg.limitadas)}`} />
            <Linha rotulo="Prioritários processados" valor={n(cg.prioritarias)} />
            <Linha rotulo="Alertas prioritários pendentes" valor={n(cg.alertas_prioritarios_pendentes)} />
            <Linha rotulo="Pendente mais antigo" valor={seg(cg.alerta_pendente_mais_antigo_s)} />
            <Linha rotulo="Falhas do mecanismo alternativo" valor={n(cg.falhas_alternativo)} alerta={(cg.falhas_alternativo ?? 0) > 0} />
            <Linha rotulo="Recuperação" valor={hora(cg.recuperado_em)} />
            <Linha rotulo="Espera máxima da trava" valor={cg.espera_trava_ms_max == null ? '—' : `${cg.espera_trava_ms_max} ms`} />
            <Linha
              rotulo="Processos considerados"
              valor={cg.processos_determinado === false ? `${n(cg.processos)} (indeterminado)` : n(cg.processos)}
              alerta={cg.processos_determinado === false}
            />
            <Linha
              rotulo="Origem da quantidade"
              valor={origemProcessos[cg.processos_origem || ''] || cg.processos_origem || 'Não informado'}
              alerta={cg.processos_determinado === false}
            />
            <Linha rotulo="Processos em execução" valor={n(cg.processos_em_execucao)} />
            <Linha rotulo="Cotas da memória por processo" valor={textoCotas} />
            <Linha
              rotulo="Memória após falha do arquivo"
              valor={
                cg.processos_determinado === false
                  ? `Quantidade indeterminada: a memória divide pelo conservador ${n(cg.divisor_conservador)}. Proteção de emergência, sem garantia absoluta do teto global após reinicializações.`
                  : 'Proteção de emergência; o contador se perde se o processo reinicia e o teto global não fica garantido após reinicializações'
              }
            />
          </div>
        </div>
      ) : null}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div className={cartao}>
          <p className="text-xs uppercase tracking-wide text-gray-500">Prioritários aguardando início</p>
          <p className={`text-xl font-semibold mt-1 ${corNivel(sd.nivel)}`}>{n(sd.prioritarios_aguardando_inicio)}</p>
          <p className="text-xs text-gray-500 mt-1">
            mais antigo {seg(sd.prioritario_mais_antigo_s)} · &gt;{lim?.atencao} s: {n(sd.prioritarios_atencao)} · &gt;{lim?.critico} s:{' '}
            {n(sd.prioritarios_criticos)}
          </p>
        </div>
        <div className={cartao}>
          <p className="text-xs uppercase tracking-wide text-gray-500">Recebimento → início do envio</p>
          <p className="text-xl font-semibold mt-1">p95 {seg(t.recebimento_ao_inicio?.p95_s)}</p>
          <p className="text-xs text-gray-500 mt-1">
            média {seg(t.recebimento_ao_inicio?.media_s)} · máx {seg(t.recebimento_ao_inicio?.max_s)} · 24 h
          </p>
        </div>
        <div className={cartao}>
          <p className="text-xs uppercase tracking-wide text-gray-500">Até a aceitação pelo provedor</p>
          <p className="text-xl font-semibold mt-1">p95 {seg(t.recebimento_ao_aceite?.p95_s)}</p>
          <p className="text-xs text-gray-500 mt-1">
            aguardando provedor {n(sd.aguardando_provedor)} · aceitas sem recibo {n(sd.aceitos_sem_recibo)}
          </p>
        </div>
        <div className={cartao}>
          <p className="text-xs uppercase tracking-wide text-gray-500">Até a entrega comprovada</p>
          <p className="text-xl font-semibold mt-1">
            {t.recebimento_a_entrega?.quantidade ? `p95 ${seg(t.recebimento_a_entrega.p95_s)}` : 'Sem confirmação'}
          </p>
          <p className="text-xs text-gray-500 mt-1">
            falhas {n(sd.falhas_definitivas)} · incertas {n(sd.incertos)} · recuperadas {n(sd.recuperadas_aceitas)} aceitas /{' '}
            {n(sd.recuperadas_entregues)} entregues
          </p>
        </div>
      </div>
      <div className={`${cartao} overflow-x-auto`}>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-gray-500">
              <th className="py-1 pr-3 font-medium">Fila</th>
              <th className="py-1 pr-3 font-medium">Processos (ativos / esperados)</th>
              <th className="py-1 pr-3 font-medium">Aguardando</th>
              <th className="py-1 pr-3 font-medium">Último batimento</th>
              <th className="py-1 font-medium">Situação</th>
            </tr>
          </thead>
          <tbody>
            {sd.filas.map((f) => (
              <tr key={f.fila} className="border-t border-gray-100 dark:border-gray-800">
                <td className="py-1.5 pr-3">{NOMES_FILA[f.fila] || f.fila}</td>
                <td className="py-1.5 pr-3">
                  {n(f.processos_ativos)} / {n(f.processos_esperados)}
                </td>
                <td className="py-1.5 pr-3">{n(f.aguardando)}</td>
                <td className="py-1.5 pr-3">{f.batimento_ha_s == null ? '—' : `há ${f.batimento_ha_s} s`}</td>
                <td className={`py-1.5 ${f.situacao === 'ativa' ? 'text-emerald-700' : 'text-red-600'}`}>
                  {f.situacao === 'ativa' ? 'Ativa' : f.situacao === 'parada' ? 'Parada' : 'Sem dados'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
