package br.com.lwksistemas.saude.descoberta

import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.google.android.gms.wearable.MessageEvent
import com.google.android.gms.wearable.WearableListenerService
import org.json.JSONObject
import java.time.Instant

/** Bateria do celular e a última recebida do relógio. Vai junto em cada envio ao LWK. */
object Bateria {
    private const val PREFS = "bateria_relogio"
    const val CAMINHO = "/lwk-saude/bateria"

    data class Leitura(val nivel: Int, val carregando: Boolean, val em: Instant?, val nome: String = "")

    fun celular(contexto: Context): Leitura? {
        val intent = contexto.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED)) ?: return null
        val nivel = intent.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
        val escala = intent.getIntExtra(BatteryManager.EXTRA_SCALE, -1)
        if (nivel < 0 || escala <= 0) return null
        val status = intent.getIntExtra(BatteryManager.EXTRA_STATUS, -1)
        val carregando = status == BatteryManager.BATTERY_STATUS_CHARGING || status == BatteryManager.BATTERY_STATUS_FULL
        return Leitura(nivel * 100 / escala, carregando, Instant.now())
    }

    fun relogio(contexto: Context): Leitura? {
        val p = contexto.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val nivel = p.getInt("nivel", -1)
        if (nivel < 0) return null
        return Leitura(nivel, p.getBoolean("carregando", false), Instant.ofEpochMilli(p.getLong("em", 0)), p.getString("nome", "") ?: "")
    }

    fun salvarRelogio(contexto: Context, leitura: Leitura) {
        contexto.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putInt("nivel", leitura.nivel)
            .putBoolean("carregando", leitura.carregando)
            .putLong("em", (leitura.em ?: Instant.now()).toEpochMilli())
            .putString("nome", leitura.nome)
            .apply()
    }

    /** Corpo "bateria" do envio: {"celular": {...}, "relogio": {...}}. */
    fun paraEnvio(contexto: Context): JSONObject {
        val saida = JSONObject()
        celular(contexto)?.let { saida.put("celular", JSONObject().put("nivel", it.nivel).put("carregando", it.carregando)) }
        relogio(contexto)?.let {
            saida.put(
                "relogio",
                JSONObject().put("nivel", it.nivel).put("carregando", it.carregando).put("em", it.em.toString()).put("nome", it.nome),
            )
        }
        return saida
    }
}

/** Recebe a bateria que o app do relógio manda pelo Bluetooth (Wearable Data Layer). */
class RelogioListenerService : WearableListenerService() {
    override fun onMessageReceived(evento: MessageEvent) {
        if (evento.path == PonteQueda.CAMINHO) {
            PonteQueda.receber(this, evento.data, evento.sourceNodeId)
            return
        }
        if (evento.path == PonteEnvio.CAMINHO) {
            PonteEnvio.receber(this, evento.data, evento.sourceNodeId)
            return
        }
        if (evento.path == BloqueioCanal.CAMINHO) {
            val json = runCatching { JSONObject(String(evento.data, Charsets.UTF_8)) }.getOrNull() ?: return
            LimitesCelular.aplicarRemoto(this, json.optInt("retry_after_s", 60))
            return
        }
        if (evento.path != Bateria.CAMINHO) return
        val json = runCatching { JSONObject(String(evento.data)) }.getOrNull() ?: return
        val nivel = json.optInt("nivel", -1)
        if (nivel !in 0..100) return
        val anterior = Bateria.relogio(this)
        val leitura = Bateria.Leitura(
            nivel = nivel,
            carregando = json.optBoolean("carregando"),
            em = runCatching { Instant.ofEpochMilli(json.getLong("em")) }.getOrNull() ?: Instant.now(),
            nome = json.optString("nome").take(80),
        )
        Bateria.salvarRelogio(this, leitura)
        // Relógio vivo no Bluetooth: o celular confere o Health Connect e entrega a frequência, sem esperar 15 min.
        if (Contas.atual(this) != null) MonitorWorker.agora(this)
        // Bateria baixa ou mudou de carregando: manda ao LWK agora, sem esperar os 15 minutos.
        val urgente = (nivel <= 15 && !leitura.carregando) || anterior?.carregando != leitura.carregando
        if (urgente && Contas.atual(this) != null) EnvioWorker.agora(this)
    }
}

/** Envio avulso ao LWK (fora do ciclo de 15 minutos). */
class EnvioWorker(contexto: Context, parametros: WorkerParameters) : CoroutineWorker(contexto, parametros) {
    override suspend fun doWork(): Result {
        val conta = Contas.atual(applicationContext) ?: return Result.success()
        if (LimitesCelular.bloqueado(applicationContext)) {
            EnvioWorker.aposLimite(applicationContext, LimitesCelular.restanteS(applicationContext))
            return Result.success()
        }
        val resultado = Sincronizacao.enviar(applicationContext, conta)
        if (resultado.startsWith("envio falhou") && LimitesCelular.bloqueado(applicationContext)) {
            return Result.success()
        }
        return if (resultado.startsWith("envio falhou")) Result.retry() else Result.success()
    }

    companion object {
        fun agora(contexto: Context) {
            WorkManager.getInstance(contexto).enqueueUniqueWork(
                "lwk-saude-envio-avulso",
                ExistingWorkPolicy.REPLACE,
                OneTimeWorkRequestBuilder<EnvioWorker>().build(),
            )
        }

        fun aposLimite(contexto: Context, retryAfterS: Int) {
            val esperaS = retryAfterS.coerceAtLeast(60).coerceAtMost(3600).toLong()
            WorkManager.getInstance(contexto).enqueueUniqueWork(
                "lwk-saude-envio-apos-limite",
                ExistingWorkPolicy.REPLACE,
                OneTimeWorkRequestBuilder<EnvioWorker>()
                    .setInitialDelay(esperaS, java.util.concurrent.TimeUnit.SECONDS)
                    .build(),
            )
        }
    }
}
