package br.com.lwksistemas.saude.descoberta

import android.content.Context
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.Handler
import android.os.HandlerThread
import android.util.Log
import org.json.JSONObject
import java.io.File
import java.time.Instant
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/** Rota de internet que o relógio está usando agora (o Android escolhe sozinho; o usuário não precisa escolher). */
object Rede {
    /** "wifi", "bluetooth" (internet do celular), "celular" (rede móvel do relógio), "outra" ou "sem_conexao". */
    /**
     * O Wear OS às vezes não informa a rede padrão ao app em segundo plano (activeNetwork nulo por instantes).
     * Por isso: rede padrão primeiro; senão, qualquer rede com internet validada. "sem_conexao" só se nenhuma tiver.
     */
    @Suppress("DEPRECATION")
    fun rota(c: Context): String = runCatching {
        val cm = c.getSystemService(ConnectivityManager::class.java) ?: return "outra"
        val padrao = cm.activeNetwork?.let { cm.getNetworkCapabilities(it) }?.takeIf(::comInternet)
        val cap = padrao ?: cm.allNetworks.mapNotNull { cm.getNetworkCapabilities(it) }.firstOrNull(::comInternet)
            ?: return "sem_conexao"
        when {
            cap.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> "wifi"
            cap.hasTransport(NetworkCapabilities.TRANSPORT_BLUETOOTH) -> "bluetooth"
            cap.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) -> "celular"
            else -> "outra"
        }
    }.getOrDefault("outra")

    private fun comInternet(cap: NetworkCapabilities) =
        cap.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) && cap.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
}

/**
 * Diário curto do caminho de cada evento (gerado, guardado, envio, falha), em arquivo do app.
 * Sobrevive a app encerrado e reinício; serve para descobrir onde um evento parou. Sem dados de saúde.
 */
object Diario {
    private const val ARQUIVO = "diagnostico.jsonl"
    private const val MAXIMO = 400
    private val TRAVA = Any()

    fun registrar(c: Context, etapa: String, id: String = "", detalhe: String = "") = synchronized(TRAVA) {
        runCatching {
            val pm = c.getSystemService(android.os.PowerManager::class.java)
            val linha = JSONObject().put("em", Instant.now().toString()).put("etapa", etapa)
                .put("rota", Rede.rota(c))
                // Economia de bateria e repouso profundo (Doze) no instante: explica evento atrasado ou parado.
                .put("economia", pm?.isPowerSaveMode == true)
                .put("doze", pm?.isDeviceIdleMode == true)
                .apply { if (id.isNotBlank()) put("id", id); if (detalhe.isNotBlank()) put("detalhe", detalhe.take(120)) }
            val f = File(c.filesDir, ARQUIVO)
            f.appendText(linha.toString() + "\n")
            val linhas = f.readLines()
            if (linhas.size > MAXIMO) f.writeText(linhas.takeLast(MAXIMO).joinToString("\n", postfix = "\n"))
            Log.i("LWKDIAG", linha.toString())
        }
    }
}

/**
 * Sensor oficial de uso do Android (TYPE_LOW_LATENCY_OFFBODY_DETECT): 1 = no pulso, 0 = fora do pulso.
 * Só uma leitura rápida no envio comum (não atrasa envio urgente). null = relógio não informou.
 */
object ForaDoPulso {
    fun noPulso(c: Context, esperaMs: Long = 1500): Boolean? = leitura(c, esperaMs)?.noPulso

    /**
     * O SensorEvent.timestamp é o horário oficial do evento no relógio (nanossegundos desde o boot).
     * A leitura pontual não recupera eventos anteriores: se o sensor não entregar agora, o valor fica nulo.
     */
    fun leitura(c: Context, esperaMs: Long = 1500): LeituraPulso? = runCatching {
        val sm = c.getSystemService(SensorManager::class.java) ?: return null
        val sensor = sm.getDefaultSensor(Sensor.TYPE_LOW_LATENCY_OFFBODY_DETECT, true)
            ?: sm.getDefaultSensor(Sensor.TYPE_LOW_LATENCY_OFFBODY_DETECT) ?: return null
        val pronto = CountDownLatch(1)
        var leitura: LeituraPulso? = null
        val linha = HandlerThread("lwk-offbody").apply { start() }
        val ouvinte = object : SensorEventListener {
            override fun onSensorChanged(e: SensorEvent) {
                val noPulso = e.values.firstOrNull()?.let { it >= 0.5f } ?: return
                val boot = Instant.ofEpochMilli(System.currentTimeMillis() - android.os.SystemClock.elapsedRealtime())
                val efetivo = boot.plusNanos(e.timestamp)
                leitura = LeituraPulso(noPulso, efetivo, Instant.now())
                pronto.countDown()
            }
            override fun onAccuracyChanged(s: Sensor?, a: Int) {}
        }
        try {
            sm.registerListener(ouvinte, sensor, SensorManager.SENSOR_DELAY_NORMAL, Handler(linha.looper))
            pronto.await(esperaMs, TimeUnit.MILLISECONDS)
        } finally {
            sm.unregisterListener(ouvinte)
            linha.quitSafely()
        }
        leitura
    }.getOrNull()
}
