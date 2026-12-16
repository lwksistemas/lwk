package br.com.lwksistemas.saude.descoberta

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.os.SystemClock
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * Pede o Wi-Fi ao sistema (recurso oficial do Wear OS: ConnectivityManager.requestNetwork com TRANSPORT_WIFI)
 * quando há alerta prioritário guardado e nenhuma rota. Usa a rede só se a internet foi VALIDADA pelo Android,
 * envia e libera a rede logo depois (o Wi-Fi volta a desligar para poupar bateria).
 */
object RedeWifi {
    class Pedido(val rede: Network, val cm: ConnectivityManager, val callback: ConnectivityManager.NetworkCallback, val ms: Long)

    fun pedir(c: Context, esperaMs: Long = 30_000): Pedido? {
        val cm = c.getSystemService(ConnectivityManager::class.java) ?: return null
        val pronto = CountDownLatch(1)
        var obtida: Network? = null
        val inicio = SystemClock.elapsedRealtime()
        val callback = object : ConnectivityManager.NetworkCallback() {
            override fun onCapabilitiesChanged(network: Network, caps: NetworkCapabilities) {
                if (caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)) {
                    obtida = network
                    pronto.countDown()
                }
            }

            override fun onUnavailable() {
                pronto.countDown()
            }
        }
        val pedido = NetworkRequest.Builder()
            .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
            .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
            .build()
        return try {
            cm.requestNetwork(pedido, callback, esperaMs.toInt())
            pronto.await(esperaMs + 2_000, TimeUnit.MILLISECONDS)
            val rede = obtida
            if (rede == null) {
                runCatching { cm.unregisterNetworkCallback(callback) }
                null
            } else {
                Pedido(rede, cm, callback, SystemClock.elapsedRealtime() - inicio)
            }
        } catch (e: Exception) {
            runCatching { cm.unregisterNetworkCallback(callback) }
            Diario.registrar(c, "wifi_pedido_erro", detalhe = e.javaClass.simpleName + ": " + (e.message ?: ""))
            null
        }
    }

    fun liberar(p: Pedido) {
        runCatching { p.cm.bindProcessToNetwork(null) }
        runCatching { p.cm.unregisterNetworkCallback(p.callback) }
    }
}

/**
 * Só para alerta prioritário (queda, FC fora do limite) guardado sem nenhuma rota de internet.
 * Roda SEM exigir rede (o envio comum exige e não roda nessa situação). Sem Wi-Fi conhecido por perto:
 * tenta de novo algumas vezes; o envio comum continua esperando a conexão voltar.
 */
class WifiUrgenteWorker(contexto: Context, parametros: WorkerParameters) : CoroutineWorker(contexto, parametros) {
    override suspend fun doWork(): Result {
        val c = applicationContext
        val conta = Contas.ler(c) ?: return Result.success()
        val eventos = FilaRelogio(c, EventoWorker.FILA_EVENTOS).tamanho()
        val urgentes = Estado.temUrgentePendente(c)
        if (eventos == 0 && !urgentes) return Result.success()
        if (Rede.rota(c) != "sem_conexao") {
            // Já há rota: os envios normais cuidam (e já foram pedidos).
            EventoWorker.agora(c)
            if (urgentes) EnvioWorker.agora(c, urgente = true)
            return Result.success()
        }
        Diario.registrar(c, "wifi_pedido", detalhe = "tentativa ${runAttemptCount + 1}; eventos $eventos; fc ${if (urgentes) "sim" else "não"}")
        val pedido = RedeWifi.pedir(c)
        if (pedido == null) {
            Diario.registrar(c, "wifi_nao_obtido", detalhe = "tentativa ${runAttemptCount + 1}")
            return if (runAttemptCount + 1 >= MAX_TENTATIVAS) Result.success() else Result.retry()
        }
        Diario.registrar(c, "wifi_obtido", detalhe = "${pedido.ms} ms")
        return try {
            pedido.cm.bindProcessToNetwork(pedido.rede)
            EventoWorker.enviarFila(c, conta)
            if (urgentes) {
                ApiRelogio.enviar(conta, FilaRelogio(c), bateriaParaEnvio(c), null, Permissoes.localizacaoCompleta(c), redeParaEnvio(c, Estado.semConexaoDesde(c)), ConfigLocal.confirmacao(c)) {
                    Estado.guardarLimites(c, it)
                    respostaLocalizacao(c, it)
                }
                Estado.limparUrgentePendente(c)
            }
            Diario.registrar(c, "wifi_envio_ok")
            Result.success()
        } catch (e: Exception) {
            Diario.registrar(c, "wifi_envio_falhou", detalhe = e.javaClass.simpleName)
            if (runAttemptCount + 1 >= MAX_TENTATIVAS) Result.success() else Result.retry()
        } finally {
            RedeWifi.liberar(pedido)
            Diario.registrar(c, "wifi_liberado")
        }
    }

    companion object {
        private const val MAX_TENTATIVAS = 6

        fun pedir(c: Context) {
            WorkManager.getInstance(c).enqueueUniqueWork(
                "lwk-saude-relogio-wifi-urgente",
                ExistingWorkPolicy.KEEP,
                pedidoUrgente(OneTimeWorkRequestBuilder<WifiUrgenteWorker>().setBackoffCriteria(androidx.work.BackoffPolicy.LINEAR, 30, TimeUnit.SECONDS)),
            )
        }
    }
}
