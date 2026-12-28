package br.com.lwksistemas.saude.descoberta

import android.content.Context
import androidx.concurrent.futures.await
import androidx.health.services.client.HealthServices
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withTimeout
import org.json.JSONObject
import java.time.Instant
import java.util.concurrent.TimeUnit

/**
 * Recuperação do monitoramento passivo com as APIs oficiais do Health Services 1.1.0.
 * O watchdog não depende de callback: o WorkManager periódico acorda mesmo sem lote.
 * O sistema pode atrasar o ciclo; o intervalo de 15 min não é garantia de horário exato.
 */
object RecuperacaoEstado {
    private const val PREFS = "recuperacao_passiva"
    private val TRAVA = Mutex()

    private fun p(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun marcarCallback(c: Context, origem: String) {
        val agora = Instant.now().toString()
        p(c).edit()
            .putString("ultimo_callback_em", agora)
            .putString("ultimo_callback_origem", origem.take(40))
            .putInt("tentativas_consecutivas", 0)
            .putBoolean("falha_persistente", false)
            .apply()
        if (origem == "medicoes") {
            p(c).edit().putString("ultima_medicao_callback_em", agora).apply()
        }
    }

    fun marcarErro(c: Context, erro: String) {
        p(c).edit()
            .putString("ultimo_erro", erro.take(160))
            .putString("ultimo_erro_em", Instant.now().toString())
            .apply()
    }

    fun marcarRegistro(c: Context, ok: Boolean, detalhe: String = "") {
        val e = p(c).edit()
            .putBoolean("registro_ok", ok)
            .putString("ultimo_registro_em", Instant.now().toString())
        if (ok) e.putBoolean("queda_disponivel", Sensores.quedaLigada(c))
        if (detalhe.isNotBlank()) e.putString("ultimo_registro_detalhe", detalhe.take(160))
        e.apply()
        if (!ok) marcarErro(c, detalhe.ifBlank { "falha_registro" })
    }

    fun marcarQueda(c: Context, disponivel: Boolean) {
        p(c).edit().putBoolean("queda_disponivel", disponivel).apply()
    }

    fun marcarPulso(c: Context, leitura: LeituraPulso?) {
        val e = p(c).edit().putString("pulso_lido_em", Instant.now().toString())
        if (leitura == null) {
            e.remove("no_pulso")
            e.remove("pulso_efetivo_em")
        } else {
            e.putBoolean("no_pulso", leitura.noPulso)
            e.putString("pulso_efetivo_em", leitura.efetivoEm.toString())
            e.putString("pulso_identificado_em", leitura.identificadoEm.toString())
        }
        e.apply()
    }

    fun ultimoCallbackMs(c: Context) = instanteMs(p(c).getString("ultimo_callback_em", null))
    fun ultimoRegistroMs(c: Context) = instanteMs(p(c).getString("ultimo_registro_em", null))
    fun registroOk(c: Context) = p(c).getBoolean("registro_ok", false)
    fun emExecucao(c: Context): Boolean {
        val inicio = p(c).getLong("execucao_inicio_ms", 0L)
        if (inicio <= 0L) return false
        // Trava órfã depois de 3 min: o worker pode ter sido morto no meio.
        return System.currentTimeMillis() - inicio < 3 * 60_000L
    }

    fun paraEnvio(c: Context): JSONObject {
        val prefs = p(c)
        return JSONObject()
            .put("watchdog_ciclo_min", RecuperacaoPolitica.CICLO_MIN)
            .put("watchdog_sem_callback_min", RecuperacaoPolitica.SEM_CALLBACK_MIN)
            .put("ultimo_callback_em", prefs.getString("ultimo_callback_em", null) ?: JSONObject.NULL)
            .put("ultimo_callback_origem", prefs.getString("ultimo_callback_origem", "") ?: "")
            .put("ultimo_registro_em", prefs.getString("ultimo_registro_em", null) ?: JSONObject.NULL)
            .put("registro_ok", prefs.getBoolean("registro_ok", false))
            .put("ultimo_erro", prefs.getString("ultimo_erro", "") ?: "")
            .put("ultimo_erro_em", prefs.getString("ultimo_erro_em", null) ?: JSONObject.NULL)
            .put("ultima_tentativa_em", prefs.getString("ultima_tentativa_em", null) ?: JSONObject.NULL)
            .put("ultima_tentativa_resultado", prefs.getString("ultima_tentativa_resultado", "") ?: "")
            .put("tentativas_consecutivas", prefs.getInt("tentativas_consecutivas", 0))
            .put("falha_persistente", prefs.getBoolean("falha_persistente", false))
            .put("queda_disponivel", prefs.getBoolean("queda_disponivel", Sensores.quedaLigada(c)))
            .put("queda_interrupcao_inicio", prefs.getString("queda_interrupcao_inicio", null) ?: JSONObject.NULL)
            .put("queda_interrupcao_fim", prefs.getString("queda_interrupcao_fim", null) ?: JSONObject.NULL)
            .put("no_pulso", if (prefs.contains("no_pulso")) prefs.getBoolean("no_pulso", false) else JSONObject.NULL)
            .put("pulso_lido_em", prefs.getString("pulso_lido_em", null) ?: JSONObject.NULL)
            .put("pulso_efetivo_em", prefs.getString("pulso_efetivo_em", null) ?: JSONObject.NULL)
            .put("recuperacao_em_andamento", emExecucao(c))
    }

    suspend fun <T> exclusivo(c: Context, bloco: suspend () -> T): T? {
        if (!TRAVA.tryLock()) return null
        return try {
            if (emExecucao(c)) return null
            p(c).edit().putLong("execucao_inicio_ms", System.currentTimeMillis()).commit()
            bloco()
        } finally {
            p(c).edit().remove("execucao_inicio_ms").commit()
            TRAVA.unlock()
        }
    }

    fun registrarTentativa(c: Context, resultado: String) {
        val prefs = p(c)
        val agora = Instant.now()
        val janela = instanteMs(prefs.getString("janela_inicio_em", null))
        val naJanela = if (janela == null || agora.toEpochMilli() - janela >= RecuperacaoPolitica.JANELA_TENTATIVAS_MIN * 60_000L) 1
        else prefs.getInt("tentativas_na_janela", 0) + 1
        val consecutivas = prefs.getInt("tentativas_consecutivas", 0) + 1
        prefs.edit()
            .putString("ultima_tentativa_em", agora.toString())
            .putString("ultima_tentativa_resultado", resultado.take(80))
            .putInt("tentativas_consecutivas", consecutivas)
            .putInt("tentativas_na_janela", naJanela)
            .putString(
                "janela_inicio_em",
                if (naJanela == 1) agora.toString() else prefs.getString("janela_inicio_em", agora.toString()),
            )
            .putBoolean("falha_persistente", consecutivas >= RecuperacaoPolitica.MAX_TENTATIVAS && resultado != "callback_apos_recuperacao")
            .apply()
    }

    fun entrada(c: Context): RecuperacaoPolitica.Entrada {
        val bateria = lerBateria(c)
        val leitura = ForaDoPulso.leitura(c)
        marcarPulso(c, leitura)
        val prefs = p(c)
        return RecuperacaoPolitica.Entrada(
            agoraMs = System.currentTimeMillis(),
            permissoes = Permissoes.sensores(c),
            carregando = bateria?.carregando == true,
            noPulso = leitura?.noPulso,
            pulsoLidoEmMs = leitura?.identificadoEm?.toEpochMilli(),
            ultimoCallbackMs = ultimoCallbackMs(c),
            ultimoRegistroMs = ultimoRegistroMs(c),
            registroOk = registroOk(c),
            emExecucao = emExecucao(c),
            tentativasConsecutivas = prefs.getInt("tentativas_consecutivas", 0),
            ultimaTentativaMs = instanteMs(prefs.getString("ultima_tentativa_em", null)),
            janelaInicioMs = instanteMs(prefs.getString("janela_inicio_em", null)),
            tentativasNaJanela = prefs.getInt("tentativas_na_janela", 0),
            falhaPersistente = prefs.getBoolean("falha_persistente", false),
        )
    }

    private fun instanteMs(iso: String?): Long? =
        iso?.let { runCatching { Instant.parse(it).toEpochMilli() }.getOrNull() }
}

data class LeituraPulso(val noPulso: Boolean, val efetivoEm: Instant, val identificadoEm: Instant)

object RecuperacaoPassiva {
    private const val FLUSH_MS = 20_000L
    private const val CANCEL_MS = 15_000L
    private const val REGISTRO_MS = 20_000L
    private const val ESPERA_CALLBACK_MS = 8_000L

    suspend fun avaliar(c: Context, origem: String, forcado: String? = null): String {
        WatchdogWorker.agendar(c)
        val resultado = RecuperacaoEstado.exclusivo(c) {
            executar(c, origem, forcado)
        }
        return resultado ?: "recuperacao_em_andamento"
    }

    private suspend fun executar(c: Context, origem: String, forcado: String?): String {
        val antes = diagnostico(c)
        Diario.registrar(c, "watchdog_inicio", detalhe = "$origem ${antes.optString("hr_recebidos")}")
        if (forcado == null) {
            val decisao = RecuperacaoPolitica.decidir(RecuperacaoEstado.entrada(c))
            Diario.registrar(c, "watchdog_decisao", detalhe = "${decisao.acao} ${decisao.motivo}")
            return when (decisao.acao) {
                "registrar" -> registrar(c, origem, contarTentativa = false)
                "recuperar" -> recuperar(c, origem)
                else -> decisao.motivo
            }
        }
        return when (forcado) {
            "flush" -> flush(c, origem)
            "cancelar" -> cancelar(c, origem)
            "registrar" -> registrar(c, origem, contarTentativa = false)
            "recuperar" -> recuperar(c, origem)
            else -> "acao_invalida"
        }
    }

    suspend fun flush(c: Context, origem: String): String {
        val callbackAntes = RecuperacaoEstado.ultimoCallbackMs(c)
        val hrAntes = hrRecebidos(c)
        Diario.registrar(c, "flush_inicio", detalhe = origem)
        val cliente = HealthServices.getClient(c).passiveMonitoringClient
        return try {
            withTimeout(FLUSH_MS) { cliente.flushAsync().await() }
            esperarCallback(c, callbackAntes)
            val chegou = callbackNovo(c, callbackAntes) || hrRecebidos(c) > hrAntes
            val resultado = if (chegou) "flush_com_medicoes" else "flush_sem_medicoes"
            Diario.registrar(c, "flush_ok", detalhe = resultado)
            resultado
        } catch (e: TimeoutCancellationException) {
            RecuperacaoEstado.marcarErro(c, "flush_timeout")
            Diario.registrar(c, "flush_falhou", detalhe = "timeout")
            "flush_timeout"
        } catch (e: Exception) {
            RecuperacaoEstado.marcarErro(c, "flush_${e.javaClass.simpleName}")
            Diario.registrar(c, "flush_falhou", detalhe = e.javaClass.simpleName)
            "flush_falhou"
        }
    }

    suspend fun cancelar(c: Context, origem: String): String {
        Diario.registrar(c, "cancelar_inicio", detalhe = origem)
        val inicio = Instant.now().toString()
        c.getSharedPreferences("recuperacao_passiva", Context.MODE_PRIVATE).edit()
            .putString("queda_interrupcao_inicio", inicio)
            .putBoolean("queda_disponivel", false)
            .apply()
        val cliente = HealthServices.getClient(c).passiveMonitoringClient
        return try {
            withTimeout(CANCEL_MS) { cliente.clearPassiveListenerServiceAsync().await() }
            RecuperacaoEstado.marcarRegistro(c, false, "cancelado")
            Diario.registrar(c, "cancelar_ok", detalhe = origem)
            "cancelar_ok"
        } catch (e: TimeoutCancellationException) {
            RecuperacaoEstado.marcarErro(c, "cancelar_timeout")
            Diario.registrar(c, "cancelar_falhou", detalhe = "timeout")
            "cancelar_timeout"
        } catch (e: Exception) {
            RecuperacaoEstado.marcarErro(c, "cancelar_${e.javaClass.simpleName}")
            Diario.registrar(c, "cancelar_falhou", detalhe = e.javaClass.simpleName)
            "cancelar_falhou"
        }
    }

    suspend fun registrar(c: Context, origem: String, contarTentativa: Boolean): String {
        Diario.registrar(c, "registrar_inicio", detalhe = origem)
        return try {
            val erro = withTimeout(REGISTRO_MS) { Sensores.registrar(c) }
            if (erro.isNotBlank()) {
                RecuperacaoEstado.marcarRegistro(c, false, erro)
                Diario.registrar(c, "registrar_falhou", detalhe = erro)
                if (contarTentativa) RecuperacaoEstado.registrarTentativa(c, "registrar_falhou")
                "registrar_falhou"
            } else {
                RecuperacaoEstado.marcarRegistro(c, true)
                RecuperacaoEstado.marcarQueda(c, Sensores.quedaLigada(c))
                c.getSharedPreferences("recuperacao_passiva", Context.MODE_PRIVATE).edit()
                    .putString("queda_interrupcao_fim", Instant.now().toString())
                    .apply()
                Diario.registrar(c, "registrar_ok", detalhe = origem)
                "registrar_ok"
            }
        } catch (e: TimeoutCancellationException) {
            RecuperacaoEstado.marcarRegistro(c, false, "registro_timeout")
            Diario.registrar(c, "registrar_falhou", detalhe = "timeout")
            if (contarTentativa) RecuperacaoEstado.registrarTentativa(c, "registro_timeout")
            "registro_timeout"
        } catch (e: Exception) {
            RecuperacaoEstado.marcarRegistro(c, false, e.javaClass.simpleName)
            Diario.registrar(c, "registrar_falhou", detalhe = e.javaClass.simpleName)
            if (contarTentativa) RecuperacaoEstado.registrarTentativa(c, "registrar_falhou")
            "registrar_falhou"
        }
    }

    suspend fun recuperar(c: Context, origem: String): String {
        val callbackAntes = RecuperacaoEstado.ultimoCallbackMs(c)
        val hrAntes = hrRecebidos(c)
        Diario.registrar(c, "recuperacao_inicio", detalhe = origem)
        val flush = flush(c, origem)
        if (callbackNovo(c, callbackAntes) || hrRecebidos(c) > hrAntes) {
            RecuperacaoEstado.registrarTentativa(c, "callback_apos_flush")
            Diario.registrar(c, "recuperacao_ok", detalhe = "flush $flush")
            return "callback_apos_flush"
        }
        val cancel = cancelar(c, origem)
        if (cancel != "cancelar_ok") {
            // Sem cancelamento, ainda tenta reinscrever a configuração completa, inclusive queda.
            val registro = registrar(c, origem, contarTentativa = false)
            RecuperacaoEstado.registrarTentativa(c, cancel)
            Diario.registrar(c, "recuperacao_falhou", detalhe = "$cancel $registro")
            return cancel
        }
        val registro = registrar(c, origem, contarTentativa = false)
        if (registro != "registrar_ok") {
            // Nova tentativa imediata de restabelecer a inscrição completa, inclusive queda.
            val retry = registrar(c, "$origem-retry", contarTentativa = false)
            RecuperacaoEstado.registrarTentativa(c, registro)
            Diario.registrar(c, "recuperacao_falhou", detalhe = "$registro $retry")
            return if (retry == "registrar_ok") "registro_na_segunda" else registro
        }
        esperarCallback(c, callbackAntes)
        val chegou = callbackNovo(c, callbackAntes) || hrRecebidos(c) > hrAntes
        val resultado = if (chegou) "callback_apos_recuperacao" else "registro_sem_medicoes"
        RecuperacaoEstado.registrarTentativa(c, resultado)
        Diario.registrar(c, if (chegou) "recuperacao_ok" else "recuperacao_sem_medicoes", detalhe = resultado)
        return resultado
    }

    private suspend fun esperarCallback(c: Context, anterior: Long?) {
        val limite = System.currentTimeMillis() + ESPERA_CALLBACK_MS
        while (System.currentTimeMillis() < limite) {
            if (callbackNovo(c, anterior)) return
            kotlinx.coroutines.delay(400)
        }
    }

    private fun callbackNovo(c: Context, anterior: Long?): Boolean {
        val atual = RecuperacaoEstado.ultimoCallbackMs(c) ?: return false
        return anterior == null || atual > anterior
    }

    private fun hrRecebidos(c: Context) =
        c.getSharedPreferences("diagnostico_fc", Context.MODE_PRIVATE).getInt("hr_recebidos", 0)

    private fun diagnostico(c: Context) = DiagnosticoFc.paraEnvio(c)
}

class WatchdogWorker(contexto: Context, parametros: WorkerParameters) : CoroutineWorker(contexto, parametros) {
    override suspend fun doWork(): Result {
        val c = applicationContext
        if (Contas.ler(c) == null) return Result.success()
        return try {
            RecuperacaoPassiva.avaliar(c, inputData.getString(ORIGEM) ?: "periodico", inputData.getString(ACAO))
            Result.success()
        } catch (e: Exception) {
            RecuperacaoEstado.marcarErro(c, e.javaClass.simpleName)
            Result.retry()
        }
    }

    companion object {
        private const val PERIODICO = "lwk-saude-watchdog"
        private const val AGORA = "lwk-saude-watchdog-agora"
        const val ORIGEM = "origem"
        const val ACAO = "acao"

        fun agendar(c: Context) {
            WorkManager.getInstance(c).enqueueUniquePeriodicWork(
                PERIODICO,
                ExistingPeriodicWorkPolicy.KEEP,
                PeriodicWorkRequestBuilder<WatchdogWorker>(RecuperacaoPolitica.CICLO_MIN, TimeUnit.MINUTES).build(),
            )
        }

        fun agora(c: Context, origem: String, acao: String? = null) {
            val dados = androidx.work.workDataOf(ORIGEM to origem, ACAO to acao)
            val nome = if (acao.isNullOrBlank()) AGORA else "$AGORA-$acao"
            WorkManager.getInstance(c).enqueueUniqueWork(
                nome,
                if (acao.isNullOrBlank()) ExistingWorkPolicy.KEEP else ExistingWorkPolicy.REPLACE,
                OneTimeWorkRequestBuilder<WatchdogWorker>().setInputData(dados).build(),
            )
        }
    }
}
