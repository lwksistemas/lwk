package br.com.lwksistemas.saude.descoberta

/**
 * Decisão do watchdog. Sem Android: os testes JVM cobrem ausência de callback,
 * carga, fora do pulso, atraso normal do Wear OS e limite de tentativas.
 *
 * Intervalos:
 * - Ciclo de 15 min: mínimo oficial do WorkManager periódico. O Wear OS pode atrasar.
 * - 45 min sem callback: o lote passivo observado teve p95 perto de 40 min.
 * - Sensor de uso vale 20 min, o mesmo critério do painel.
 * - Tentativas 15, 30, 60 e 60 min; depois falha persistente e nova chance em 120 min.
 * - No máximo 4 recuperações completas por janela de 6 h, para poupar bateria.
 */
object RecuperacaoPolitica {
    const val CICLO_MIN = 15L
    const val SEM_CALLBACK_MIN = 45L
    const val PULSO_VALIDO_MIN = 20L
    const val MAX_TENTATIVAS = 4
    const val JANELA_TENTATIVAS_MIN = 6 * 60L
    const val FALHA_PERSISTENTE_MIN = 120L
    val BACKOFF_MIN = longArrayOf(15, 30, 60, 60)

    data class Entrada(
        val agoraMs: Long,
        val permissoes: Boolean,
        val carregando: Boolean,
        val noPulso: Boolean?,
        val pulsoLidoEmMs: Long?,
        val ultimoCallbackMs: Long?,
        val ultimoRegistroMs: Long?,
        val registroOk: Boolean,
        val emExecucao: Boolean,
        val tentativasConsecutivas: Int,
        val ultimaTentativaMs: Long?,
        val janelaInicioMs: Long?,
        val tentativasNaJanela: Int,
        val falhaPersistente: Boolean,
    )

    data class Decisao(val acao: String, val motivo: String)

    fun pulsoAtual(e: Entrada): Boolean {
        val lido = e.pulsoLidoEmMs ?: return false
        return e.agoraMs - lido <= PULSO_VALIDO_MIN * 60_000L
    }

    fun backoffMin(tentativasConsecutivas: Int): Long {
        if (tentativasConsecutivas <= 0) return 0
        val i = (tentativasConsecutivas - 1).coerceAtMost(BACKOFF_MIN.lastIndex)
        return BACKOFF_MIN[i]
    }

    fun decidir(e: Entrada): Decisao {
        if (e.emExecucao) return Decisao("nenhuma", "recuperacao_em_andamento")
        if (!e.permissoes) return Decisao("nenhuma", "sem_permissao")
        if (e.carregando) return Decisao("nenhuma", "carregando")
        if (!pulsoAtual(e)) return Decisao("nenhuma", "pulso_desconhecido")
        if (e.noPulso == null) return Decisao("nenhuma", "pulso_desconhecido")
        if (e.noPulso == false) return Decisao("nenhuma", "fora_do_pulso")
        if (!e.registroOk || e.ultimoRegistroMs == null) return Decisao("registrar", "listener_sem_registro_confirmado")
        val callback = e.ultimoCallbackMs
        if (callback != null && e.agoraMs - callback < SEM_CALLBACK_MIN * 60_000L) {
            return Decisao("nenhuma", "callback_no_intervalo_wear")
        }
        if (callback == null && e.agoraMs - e.ultimoRegistroMs < SEM_CALLBACK_MIN * 60_000L) {
            return Decisao("nenhuma", "aguardando_primeiro_lote")
        }
        if (e.falhaPersistente) {
            val ultima = e.ultimaTentativaMs ?: 0L
            if (e.agoraMs - ultima < FALHA_PERSISTENTE_MIN * 60_000L) {
                return Decisao("nenhuma", "falha_persistente")
            }
        }
        val janelaInicio = e.janelaInicioMs
        if (janelaInicio != null && e.agoraMs - janelaInicio < JANELA_TENTATIVAS_MIN * 60_000L &&
            e.tentativasNaJanela >= MAX_TENTATIVAS
        ) {
            return Decisao("nenhuma", "limite_janela")
        }
        val ultima = e.ultimaTentativaMs
        val espera = backoffMin(e.tentativasConsecutivas)
        if (ultima != null && espera > 0 && e.agoraMs - ultima < espera * 60_000L) {
            return Decisao("nenhuma", "intervalo_progressivo")
        }
        return Decisao("recuperar", if (callback == null) "sem_callback" else "callback_parado")
    }
}
