package br.com.lwksistemas.saude.descoberta

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.Build
import android.provider.Settings
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.google.android.gms.tasks.Tasks
import com.google.android.gms.wearable.Wearable
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/** Caminho da mensagem; o app do celular escuta o mesmo. */
const val CAMINHO_BATERIA = "/lwk-saude/bateria"

data class LeituraBateria(val nivel: Int, val carregando: Boolean)

fun lerBateria(contexto: Context): LeituraBateria? {
    val intent = contexto.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED)) ?: return null
    val nivel = intent.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
    val escala = intent.getIntExtra(BatteryManager.EXTRA_SCALE, -1)
    if (nivel < 0 || escala <= 0) return null
    val status = intent.getIntExtra(BatteryManager.EXTRA_STATUS, -1)
    val carregando = status == BatteryManager.BATTERY_STATUS_CHARGING || status == BatteryManager.BATTERY_STATUS_FULL
    return LeituraBateria(nivel * 100 / escala, carregando)
}

private fun nomeRelogio(contexto: Context): String =
    runCatching { Settings.Global.getString(contexto.contentResolver, Settings.Global.DEVICE_NAME) }.getOrNull()
        ?.takeIf { it.isNotBlank() } ?: Build.MODEL

/**
 * Manda a bateria para todos os celulares conectados. Bloqueia (usar fora da thread principal).
 * Devolve quantos celulares receberam.
 */
fun enviarBateria(contexto: Context): Int {
    val leitura = lerBateria(contexto) ?: return 0
    val corpo = JSONObject()
        .put("nivel", leitura.nivel)
        .put("carregando", leitura.carregando)
        .put("em", System.currentTimeMillis())
        .put("nome", nomeRelogio(contexto))
        .toString()
        .toByteArray()
    val nos = Tasks.await(Wearable.getNodeClient(contexto).connectedNodes, 20, TimeUnit.SECONDS)
    var entregues = 0
    for (no in nos) {
        runCatching {
            Tasks.await(Wearable.getMessageClient(contexto).sendMessage(no.id, CAMINHO_BATERIA, corpo), 20, TimeUnit.SECONDS)
            entregues++
        }
    }
    contexto.getSharedPreferences("envio", Context.MODE_PRIVATE).edit()
        .putLong("ultimo", System.currentTimeMillis())
        .putInt("entregues", entregues)
        .putInt("nivel", leitura.nivel)
        .apply()
    return entregues
}

class BateriaWorker(contexto: Context, parametros: WorkerParameters) : CoroutineWorker(contexto, parametros) {
    override suspend fun doWork(): Result =
        try {
            enviarBateria(applicationContext)
            if (Contas.ler(applicationContext) != null) {
                WatchdogWorker.agendar(applicationContext)
                WatchdogWorker.agora(applicationContext, "bateria")
            }
            Result.success()
        } catch (e: Exception) {
            Result.retry()
        }

    companion object {
        private const val PERIODICO = "lwk-saude-bateria"
        private const val AGORA = "lwk-saude-bateria-agora"

        /** A cada 15 minutos (o mínimo do Android). */
        fun agendar(contexto: Context) {
            WorkManager.getInstance(contexto).enqueueUniquePeriodicWork(
                PERIODICO,
                ExistingPeriodicWorkPolicy.KEEP,
                PeriodicWorkRequestBuilder<BateriaWorker>(15, TimeUnit.MINUTES).build(),
            )
        }

        fun agora(contexto: Context) {
            WorkManager.getInstance(contexto).enqueueUniqueWork(
                AGORA,
                ExistingWorkPolicy.REPLACE,
                OneTimeWorkRequestBuilder<BateriaWorker>().build(),
            )
        }
    }
}

/** Tomada ligada/desligada ou relógio reiniciado: manda na hora e garante o agendamento. */
class CarregadorReceiver : BroadcastReceiver() {
    override fun onReceive(contexto: Context, intent: Intent) {
        BateriaWorker.agendar(contexto)
        BateriaWorker.agora(contexto)
        runCatching { EnergiaRelogio.verificar(contexto) }
        // Envio direto: reagenda e religa a medição (o envio registra os sensores de novo).
        if (Contas.ler(contexto) != null) {
            EnvioWorker.agendar(contexto)
            EnvioWorker.agora(contexto)
            WatchdogWorker.agendar(contexto)
            WatchdogWorker.agora(contexto, "carregador")
            // Reinício apaga as cercas e a inscrição passiva: registra de novo.
            if (intent.action == Intent.ACTION_BOOT_COMPLETED) {
                RecuperacaoEstado.marcarRegistro(contexto, false, "boot")
                ConfigLocal.aplicarEmSegundoPlano(contexto)
            }
        }
    }
}
