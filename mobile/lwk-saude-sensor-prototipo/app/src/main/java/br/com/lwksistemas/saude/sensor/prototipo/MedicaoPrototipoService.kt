package br.com.lwksistemas.saude.sensor.prototipo

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import com.samsung.android.service.health.tracking.ConnectionListener
import com.samsung.android.service.health.tracking.HealthTracker
import com.samsung.android.service.health.tracking.HealthTrackerException
import com.samsung.android.service.health.tracking.HealthTrackingService
import com.samsung.android.service.health.tracking.data.DataPoint
import com.samsung.android.service.health.tracking.data.HealthTrackerType
import com.samsung.android.service.health.tracking.data.ValueKey
import org.json.JSONObject
import java.io.File
import java.time.Instant

/**
 * Registro local do Sensor SDK. Não chama a API LWK e não dispara alerta.
 * O app de descoberta continua no outro pacote.
 */
class MedicaoPrototipoService : Service() {
    private var servico: HealthTrackingService? = null
    private var conectado = false
    private var fc: HealthTracker? = null
    private var spo2: HealthTracker? = null
    private var flushMs = 0
    private var pendente: String? = null
    private val handler = Handler(Looper.getMainLooper())
    private val flushLoop = object : Runnable {
        override fun run() {
            if (flushMs <= 0) return
            val ok = runCatching { fc?.flush() == true }.getOrDefault(false)
            registrar("flush_pedido", JSONObject().put("ok", ok).put("flush_ms", flushMs))
            handler.postDelayed(this, flushMs.toLong())
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val acao = intent?.action ?: FC
        if (acao == PARAR) {
            pararTudo()
            stopSelf()
            return START_NOT_STICKY
        }
        subirFrente()
        registrar(
            "inicio",
            JSONObject()
                .put("acao", acao)
                .put("descoberta_instalada", pacoteInstalado("br.com.lwksistemas.saude.descoberta"))
                .put("tela_ligada", telaLigada())
                .put("bateria", bateria())
                .put("temperatura_c", temperatura()),
        )
        if (servico == null) conectar()
        when (acao) {
            FC -> {
                flushMs = intent?.getIntExtra(FLUSH_MS, 0) ?: 0
                registrar("cenario", JSONObject().put("flush_ms", flushMs).put("tela_ligada", telaLigada()))
                if (conectado) ligarFc() else pendente = FC
            }
            SPO2 -> {
                if (conectado) ligarSpo2() else pendente = SPO2
            }
        }
        return START_STICKY
    }

    private fun conectar() {
        servico = HealthTrackingService(object : ConnectionListener {
            override fun onConnectionSuccess() {
                conectado = true
                registrar("conexao", JSONObject().put("ok", true))
                when (pendente) {
                    FC -> ligarFc()
                    SPO2 -> ligarSpo2()
                }
                pendente = null
            }

            override fun onConnectionEnded() {
                conectado = false
                registrar("conexao", JSONObject().put("ok", false).put("fim", true))
            }

            override fun onConnectionFailed(e: HealthTrackerException) {
                conectado = false
                registrar(
                    "conexao",
                    JSONObject()
                        .put("ok", false)
                        .put("erro", e.errorCode)
                        .put("tem_resolucao", e.hasResolution()),
                )
            }
        }, applicationContext)
        servico?.connectService()
    }

    private fun ligarFc() {
        val tipo = HealthTrackerType.HEART_RATE_CONTINUOUS
        val suportado = runCatching {
            servico?.trackingCapability?.supportHealthTrackerTypes?.contains(tipo) == true
        }.getOrDefault(false)
        registrar("capacidade_fc", JSONObject().put("suportado", suportado))
        if (!suportado) return
        spo2?.unsetEventListener()
        fc?.unsetEventListener()
        fc = servico?.getHealthTracker(tipo)
        fc?.setEventListener(ouvinteFc)
        handler.removeCallbacks(flushLoop)
        if (flushMs > 0) handler.postDelayed(flushLoop, flushMs.toLong())
    }

    private val ouvinteFc = object : HealthTracker.TrackerEventListener {
        override fun onDataReceived(pontos: MutableList<DataPoint>) {
            val agora = Instant.now().toString()
            val agoraMs = System.currentTimeMillis()
            pontos.forEach { ponto ->
                val status = ponto.getValue(ValueKey.HeartRateSet.HEART_RATE_STATUS)
                val bpm = ponto.getValue(ValueKey.HeartRateSet.HEART_RATE)
                val ibi = ponto.getValue(ValueKey.HeartRateSet.IBI_LIST)
                val ibiStatus = ponto.getValue(ValueKey.HeartRateSet.IBI_STATUS_LIST)
                val sensorMs = ponto.timestamp
                registrar(
                    "fc",
                    JSONObject()
                        .put("recebido_app", agora)
                        .put("timestamp_sensor", sensorMs)
                        .put("atraso_ms", agoraMs - sensorMs)
                        .put("bpm", bpm)
                        .put("status", status)
                        .put("ibi", ibi?.toString() ?: "")
                        .put("ibi_status", ibiStatus?.toString() ?: "")
                        .put("valido", status == 1)
                        .put("fora_do_pulso", status == -3)
                        .put("movimento", status == -2 || status == -8 || status == -10)
                        .put("tela_ligada", telaLigada())
                        .put("bateria", bateria())
                        .put("temperatura_c", temperatura())
                        .put("flush_ms", flushMs)
                        .put("lote", pontos.size),
                )
            }
        }

        override fun onFlushCompleted() {
            registrar("flush", JSONObject().put("ok", true).put("flush_ms", flushMs))
        }

        override fun onError(erro: HealthTracker.TrackerError) {
            registrar("erro_fc", JSONObject().put("erro", erro.name))
        }
    }

    private fun ligarSpo2() {
        val tipo = HealthTrackerType.SPO2_ON_DEMAND
        handler.removeCallbacks(flushLoop)
        fc?.unsetEventListener()
        fc = null
        val suportado = runCatching {
            servico?.trackingCapability?.supportHealthTrackerTypes?.contains(tipo) == true
        }.getOrDefault(false)
        registrar(
            "capacidade_spo2",
            JSONObject()
                .put("suportado", suportado)
                .put("tela_ligada", telaLigada())
                .put("aviso", "SpO2 sob demanda. Não é monitoramento contínuo de 24 horas."),
        )
        if (!suportado) return
        spo2?.unsetEventListener()
        spo2 = servico?.getHealthTracker(tipo)
        val inicio = System.currentTimeMillis()
        spo2?.setEventListener(object : HealthTracker.TrackerEventListener {
            override fun onDataReceived(pontos: MutableList<DataPoint>) {
                pontos.forEach { ponto ->
                    val status = ponto.getValue(ValueKey.SpO2Set.STATUS)
                    registrar(
                        "spo2",
                        JSONObject()
                            .put("recebido_app", Instant.now().toString())
                            .put("timestamp_sensor", ponto.timestamp)
                            .put("spo2", ponto.getValue(ValueKey.SpO2Set.SPO2))
                            .put("status", status)
                            .put("fc", ponto.getValue(ValueKey.SpO2Set.HEART_RATE))
                            .put("ms_desde_inicio", System.currentTimeMillis() - inicio)
                            .put("tela_ligada", telaLigada())
                            .put("concluido", status == 2),
                    )
                    if (status == 2 || status == -6 || status == -5 || status == -4) {
                        spo2?.unsetEventListener()
                    }
                }
            }

            override fun onFlushCompleted() = Unit

            override fun onError(erro: HealthTracker.TrackerError) {
                registrar("erro_spo2", JSONObject().put("erro", erro.name))
            }
        })
    }

    private fun registrar(tipo: String, corpo: JSONObject) {
        val linha = JSONObject()
            .put("tipo", tipo)
            .put("em", Instant.now().toString())
            .put("dados", corpo)
        File(filesDir, "prototipo.jsonl").appendText(linha.toString() + "\n")
    }

    private fun telaLigada(): Boolean {
        val pm = getSystemService(POWER_SERVICE) as PowerManager
        return pm.isInteractive
    }

    private fun bateria(): Int {
        val bm = getSystemService(BATTERY_SERVICE) as BatteryManager
        return bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
    }

    private fun temperatura(): Double? {
        val intent = registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED)) ?: return null
        val decimos = intent.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, Int.MIN_VALUE)
        if (decimos == Int.MIN_VALUE) return null
        return decimos / 10.0
    }

    private fun pacoteInstalado(pacote: String): Boolean {
        return runCatching {
            packageManager.getPackageInfo(pacote, 0)
            true
        }.getOrDefault(false)
    }

    private fun subirFrente() {
        val canal = "lwk-sensor-teste"
        val nm = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
        nm.createNotificationChannel(NotificationChannel(canal, "Teste Sensor", NotificationManager.IMPORTANCE_LOW))
        val nota = Notification.Builder(this, canal)
            .setContentTitle("Teste Sensor SDK")
            .setContentText("Medição local. Sem alerta.")
            .setSmallIcon(android.R.drawable.ic_menu_info_details)
            .build()
        startForeground(41, nota)
    }

    private fun pararTudo() {
        handler.removeCallbacks(flushLoop)
        runCatching { fc?.unsetEventListener() }
        runCatching { spo2?.unsetEventListener() }
        runCatching { servico?.disconnectService() }
        fc = null
        spo2 = null
        servico = null
        conectado = false
        pendente = null
        stopForeground(STOP_FOREGROUND_REMOVE)
    }

    override fun onDestroy() {
        pararTudo()
        super.onDestroy()
    }

    companion object {
        const val FC = "fc"
        const val SPO2 = "spo2"
        const val PARAR = "parar"
        const val FLUSH_MS = "flush_ms"
    }
}
