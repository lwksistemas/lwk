package br.com.lwksistemas.saude.descoberta

import android.Manifest
import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.os.Looper
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import androidx.work.workDataOf
import com.google.android.gms.location.Geofence
import com.google.android.gms.location.GeofencingEvent
import com.google.android.gms.location.GeofencingRequest
import com.google.android.gms.location.LocationCallback
import com.google.android.gms.location.LocationRequest
import com.google.android.gms.location.LocationResult
import com.google.android.gms.location.LocationServices
import com.google.android.gms.location.Priority
import com.google.android.gms.tasks.Tasks
import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import java.time.LocalTime
import java.time.ZoneId
import java.time.ZonedDateTime
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import kotlin.math.asin
import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * Localização configurada no painel (frequência, áreas, acompanhamento reforçado), aplicada no relógio.
 * PROTÓTIPOS (comparar antes de escolher a tecnologia definitiva):
 *  A) GeofencingClient: cerca por área; a saída chega mesmo com o app em segundo plano.
 *  B) Serviço de localização em primeiro plano (notificação visível): posição a cada 15 s a 1 min no modo
 *     segurança reforçada e no acompanhamento depois da saída; confere as áreas no próprio relógio.
 * O servidor continua decidindo e avisando (sem duplicar: a decisão dele é atômica).
 */
object ConfigLocal {
    private const val PREFS = "config_local"
    private fun p(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun json(c: Context): JSONObject? = p(c).getString("config", null)?.let { runCatching { JSONObject(it) }.getOrNull() }
    fun versao(c: Context) = json(c)?.optString("versao").orEmpty()
    fun intervaloS(c: Context) = json(c)?.optInt("intervalo_s", 900) ?: 900
    fun modo(c: Context) = json(c)?.optString("modo", "economico") ?: "economico"
    fun estadoGeofence(c: Context) = p(c).getString("geofence", "").orEmpty()
    fun marcarGeofence(c: Context, estado: String) = p(c).edit().putString("geofence", estado.take(60)).apply()

    /** Fora da cerca: o envio periódico vira prioritário até a entrada, para o visor apagado não adiar a posição. */
    fun foraDaCerca(c: Context) = p(c).getBoolean("fora_da_cerca", false)
    fun marcarFora(c: Context, fora: Boolean) = p(c).edit().putBoolean("fora_da_cerca", fora).apply()

    /** Fim do reforço local (relógio começou sozinho na saída) ou do servidor, o que for maior. */
    fun reforcoAte(c: Context): Long {
        val doServidor = json(c)?.optJSONObject("reforco")?.optString("ate")?.let { runCatching { Instant.parse(it).toEpochMilli() }.getOrNull() } ?: 0L
        return maxOf(doServidor, p(c).getLong("reforco_local_ate", 0L))
    }

    fun reforcoIntervaloS(c: Context): Int =
        json(c)?.optJSONObject("reforco")?.optInt("intervalo_s", 0)?.takeIf { it > 0 }
            ?: json(c)?.optJSONObject("reforco_padrao")?.optInt("intervalo_s", 30) ?: 30

    fun iniciarReforcoLocal(c: Context, areaId: Int): Boolean {
        val padrao = json(c)?.optJSONObject("reforco_padrao") ?: return false
        if (!padrao.optBoolean("ligado")) return false
        val areas = padrao.optJSONArray("areas") ?: JSONArray()
        if ((0 until areas.length()).none { areas.optInt(it) == areaId }) return false
        val ate = System.currentTimeMillis() + padrao.optInt("duracao_min", 30) * 60_000L
        p(c).edit().putLong("reforco_local_ate", ate).apply()
        return true
    }

    /** Guarda a configuração recebida e aplica se mudou (em segundo plano: não segura a trava do envio). */
    fun receber(c: Context, nova: JSONObject?) {
        if (nova == null) return
        val mudou = nova.optString("versao") != versao(c)
        p(c).edit().putString("config", nova.toString()).commit()
        if (mudou) {
            Diario.registrar(c, "config_local_recebida", detalhe = "${nova.optString("modo")} ${nova.optInt("intervalo_s")}s áreas ${nova.optJSONArray("areas")?.length() ?: 0}")
            aplicarEmSegundoPlano(c) {
                // Confirma a versão aplicada logo (o painel mostra "aplicada no relógio" sem esperar o próximo ciclo).
                PosicaoWorker.agora(c, "config_aplicada")
            }
        } else {
            garantirServico(c)
        }
    }

    /** Localização desligada no painel: tira as cercas e para o serviço. */
    fun limpar(c: Context) {
        if (json(c) == null) return
        p(c).edit().remove("config").remove("reforco_local_ate").putBoolean("fora_da_cerca", false).commit()
        Diario.registrar(c, "config_local_removida")
        aplicarEmSegundoPlano(c)
    }

    private val fila = Executors.newSingleThreadExecutor()

    /** Reaplica tudo (cercas somem quando o relógio reinicia ou o Google Play Services limpa os dados). */
    fun aplicarEmSegundoPlano(c: Context, depois: () -> Unit = {}) {
        val app = c.applicationContext
        fila.execute {
            runCatching { aplicar(app) }.onFailure { Diario.registrar(app, "config_local_falhou", detalhe = it.javaClass.simpleName) }
            depois()
        }
    }

    private fun aplicar(c: Context) {
        Cercas.atualizar(c)
        PosicaoWorker.agendarProxima(c)
        garantirServico(c)
    }

    /** Serviço em primeiro plano: modo segurança reforçada ou acompanhamento ativo. */
    fun precisaServico(c: Context) = Estado.localizacaoLigada(c) && (modo(c) == "reforcado" || reforcoAte(c) > System.currentTimeMillis())

    fun garantirServico(c: Context) {
        if (precisaServico(c)) LocalizacaoService.iniciar(c) else LocalizacaoService.parar(c)
        // Se o Android impedir o serviço em segundo plano, o trabalho periódico continua mandando a posição.
        PosicaoWorker.agendarProxima(c)
    }

    /** O que vai de volta ao servidor para o painel mostrar "aplicada no relógio". */
    fun confirmacao(c: Context): JSONObject? {
        val cfg = json(c) ?: return null
        return JSONObject()
            .put("versao", cfg.optString("versao"))
            .put("intervalo_s", if (precisaServico(c)) (if (reforcoAte(c) > System.currentTimeMillis()) reforcoIntervaloS(c) else cfg.optInt("intervalo_s")) else cfg.optInt("intervalo_s"))
            .put("areas", cfg.optJSONArray("areas")?.length() ?: 0)
            .put("geofence", estadoGeofence(c))
    }

    // --- Áreas (conferência local, mesma regra do servidor) ---------------------------------

    data class Area(val id: Int, val lat: Double, val lon: Double, val raio: Double, val dias: List<Int>, val ini: LocalTime?, val fim: LocalTime?)

    fun areas(c: Context): List<Area> {
        val a = json(c)?.optJSONArray("areas") ?: return emptyList()
        return (0 until a.length()).mapNotNull { i ->
            val o = a.optJSONObject(i) ?: return@mapNotNull null
            val dias = o.optJSONArray("dias")?.let { d -> (0 until d.length()).map { d.optInt(it) } } ?: emptyList()
            fun hora(t: String) = t.takeIf { it.isNotBlank() }?.let { runCatching { LocalTime.parse(it) }.getOrNull() }
            Area(o.optInt("id"), o.optDouble("latitude"), o.optDouble("longitude"), o.optDouble("raio_m"), dias, hora(o.optString("hora_inicio")), hora(o.optString("hora_fim")))
        }
    }

    fun vigente(a: Area, agora: ZonedDateTime = ZonedDateTime.now(ZoneId.systemDefault())): Boolean {
        val dia = agora.dayOfWeek.value - 1 // 0 = segunda
        val t = agora.toLocalTime()
        if (a.dias.isNotEmpty() && dia !in a.dias) {
            val ontem = (dia + 6) % 7
            if (!(a.ini != null && a.fim != null && a.fim < a.ini && ontem in a.dias && t < a.fim)) return false
        }
        if (a.ini != null && a.fim != null) return if (a.ini <= a.fim) t >= a.ini && t < a.fim else t >= a.ini || t < a.fim
        return true
    }

    fun distanciaM(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
        val r = 6371000.0
        val p1 = Math.toRadians(lat1)
        val p2 = Math.toRadians(lat2)
        val dp = Math.toRadians(lat2 - lat1)
        val dl = Math.toRadians(lon2 - lon1)
        val h = sin(dp / 2) * sin(dp / 2) + cos(p1) * cos(p2) * sin(dl / 2) * sin(dl / 2)
        return 2 * r * asin(sqrt(h))
    }

    /** "fora" (com certeza, de todas as vigentes), "dentro" ou "" (dúvida / sem área). */
    fun situacao(c: Context, lat: Double, lon: Double, precisao: Double): String {
        val vig = areas(c).filter { vigente(it) }
        if (vig.isEmpty()) return ""
        val med = vig.map { distanciaM(lat, lon, it.lat, it.lon) to it }
        if (med.all { (d, a) -> d - precisao > a.raio }) return "fora"
        if (med.any { (d, a) -> d <= a.raio && precisao <= a.raio / 2 }) return "dentro"
        return ""
    }
}

/** Protótipo A: cercas (GeofencingClient), uma por área ativa. */
object Cercas {
    @SuppressLint("MissingPermission")
    fun atualizar(c: Context) {
        val cliente = LocationServices.getGeofencingClient(c)
        val pi = pendingIntent(c)
        runCatching { Tasks.await(cliente.removeGeofences(pi), 10, TimeUnit.SECONDS) }
        val areas = ConfigLocal.areas(c)
        if (!Estado.localizacaoLigada(c) || areas.isEmpty()) return ConfigLocal.marcarGeofence(c, "sem_areas")
        if (!Permissoes.localizacaoCompleta(c)) return ConfigLocal.marcarGeofence(c, "sem_permissao")
        val cercas = areas.map { a ->
            Geofence.Builder()
                .setRequestId("area-${a.id}")
                .setCircularRegion(a.lat, a.lon, a.raio.toFloat())
                .setExpirationDuration(Geofence.NEVER_EXPIRE)
                .setTransitionTypes(Geofence.GEOFENCE_TRANSITION_EXIT or Geofence.GEOFENCE_TRANSITION_ENTER)
                // Responsividade de 30 s: a doc oficial recomenda valores maiores para poupar bateria; medir no protótipo.
                .setNotificationResponsiveness(30_000)
                .build()
        }
        val pedido = GeofencingRequest.Builder().setInitialTrigger(0).addGeofences(cercas).build()
        val estado = runCatching { Tasks.await(cliente.addGeofences(pedido, pi), 20, TimeUnit.SECONDS); "ok" }
            .getOrElse { "erro: ${it.message ?: it.javaClass.simpleName}" }
        ConfigLocal.marcarGeofence(c, estado)
        Diario.registrar(c, "cercas_atualizadas", detalhe = "${areas.size} área(s): $estado")
    }

    private fun pendingIntent(c: Context): PendingIntent = PendingIntent.getBroadcast(
        c, 77, Intent(c, CercaReceiver::class.java),
        // Geofencing exige PendingIntent mutável (o sistema preenche o evento).
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE,
    )
}

/** Evento da cerca (o Android permite iniciar o serviço de localização a partir dele). */
class CercaReceiver : BroadcastReceiver() {
    override fun onReceive(c: Context, intent: Intent) {
        val evento = GeofencingEvent.fromIntent(intent) ?: return
        if (evento.hasError()) {
            Diario.registrar(c, "cerca_erro", detalhe = "codigo ${evento.errorCode}")
            return
        }
        val tipo = if (evento.geofenceTransition == Geofence.GEOFENCE_TRANSITION_EXIT) "saida" else "entrada"
        val ids = evento.triggeringGeofences?.joinToString(",") { it.requestId }.orEmpty()
        val local = evento.triggeringLocation
        Diario.registrar(c, "cerca_$tipo", detalhe = "$ids precisao ${local?.accuracy?.toInt() ?: -1}m em ${local?.time?.let { Instant.ofEpochMilli(it) } ?: "-"}")
        ConfigLocal.marcarFora(c, tipo == "saida")
        if (tipo == "saida") {
            // Acompanhamento reforçado já na saída (sem esperar o servidor), se configurado para esta área.
            val area = ids.split(",").firstOrNull()?.removePrefix("area-")?.toIntOrNull()
            if (area != null && ConfigLocal.iniciarReforcoLocal(c, area)) Diario.registrar(c, "reforco_local_iniciado", detalhe = "área $area")
            ConfigLocal.garantirServico(c)
        }
        // Posição nova de alta precisão e envio prioritário (o servidor decide e avisa).
        PosicaoWorker.agora(c, "cerca_$tipo", local?.let {
            JSONObject().put("latitude", it.latitude).put("longitude", it.longitude)
                .put("precisao_m", if (it.hasAccuracy()) it.accuracy.toDouble() else JSONObject.NULL).put("em", Instant.ofEpochMilli(it.time).toString())
        })
        // Saída e permanência dentro: o envio periódico continua prioritário.
        // Dentro, o intervalo volta ao configurado (5 min no padrão).
        PosicaoWorker.agendarProxima(c)
    }
}

/** Captura e envia uma posição. Também agenda a próxima no modo padrão (5 min). */
class PosicaoWorker(contexto: Context, parametros: WorkerParameters) : CoroutineWorker(contexto, parametros) {
    override suspend fun doWork(): Result {
        val c = applicationContext
        val conta = Contas.ler(c) ?: return Result.success()
        val motivo = inputData.getString(MOTIVO) ?: "periodico"
        val capturadas = JSONArray()
        inputData.getString(POSICAO_EVENTO)?.let { runCatching { capturadas.put(JSONObject(it)) } }
        lerPosicao(c)?.let { capturadas.put(it) }
        val posicoes = ApiRelogio.posicoesNovas(c, capturadas)
        Diario.registrar(c, "posicao_capturada", detalhe = "$motivo: ${posicoes.length()} posição(ões)")
        if (capturadas.length() == 0 && ConfigLocal.foraDaCerca(c)) {
            // Sem GPS novo: não manda a última posição guardada. Tenta de novo em 1 min, ainda prioritário.
            Diario.registrar(c, "posicao_sem_gps_fresco", detalhe = motivo)
            agendarProxima(c, 60)
            return Result.success()
        }
        if (Rede.rota(c) == "sem_conexao") {
            PonteEnvio.pedir(c, posicoes)
            Diario.registrar(c, "posicao_pelo_celular", detalhe = motivo)
            if (motivo == "periodico" || motivo == "reforco") agendarProxima(c)
            return Result.success()
        }
        return try {
            if (posicoes.length() > 0) {
                ApiRelogio.reservarPosicoes(c, posicoes)
                try {
                    val eventoLocal = motivo.startsWith("cerca") || motivo == "reforco" || motivo == "pedido_servidor"
                    if (eventoLocal) {
                        ApiRelogio.enviarPrioridade(
                            conta, FilaRelogio(c, FilaRelogio.FILA_PRIORIDADE), bateriaParaEnvio(c),
                            redeParaEnvio(c, Estado.semConexaoDesde(c)), posicoes,
                        )
                    } else {
                        ApiRelogio.enviar(conta, FilaRelogio(c), bateriaParaEnvio(c), posicoes, Permissoes.localizacaoCompleta(c), redeParaEnvio(c, Estado.semConexaoDesde(c)), ConfigLocal.confirmacao(c)) {
                            Estado.guardarLimites(c, it)
                            respostaLocalizacao(c, it)
                        }
                    }
                    Diario.registrar(c, "posicao_enviada", detalhe = motivo)
                } finally {
                    ApiRelogio.liberarPosicoes(posicoes)
                }
            }
            if (motivo == "periodico" || motivo == "reforco") agendarProxima(c)
            Result.success()
        } catch (e: Exception) {
            Diario.registrar(c, "posicao_falhou", detalhe = e.javaClass.simpleName)
            if (e !is ErroApi) PonteEnvio.pedir(c, posicoes)
            if (motivo == "periodico" || motivo == "reforco") agendarProxima(c)
            val limite = e is ErroApi && e.limite
            if (motivo.startsWith("cerca") && runAttemptCount < 5 && !limite) Result.retry() else Result.success()
        }
    }

    companion object {
        const val MOTIVO = "motivo"
        const val POSICAO_EVENTO = "posicao_evento"
        private const val PERIODICO = "lwk-saude-posicao-periodica"

        /**
         * Modo padrão (5 min): encadeia trabalhos. Econômico usa o envio de 15 min.
         * Reforço e segurança reforçada usam o serviço. Se ele não subiu (o Android barra
         * serviço em segundo plano na saída da cerca), o trabalho segue no intervalo curto.
         */
        fun agendarProxima(c: Context, atrasoForcado: Long? = null) {
            val wm = WorkManager.getInstance(c)
            if (!Estado.localizacaoLigada(c)) {
                wm.cancelUniqueWork(PERIODICO)
                return
            }
            val reforcoSemServico = ConfigLocal.precisaServico(c) && !LocalizacaoService.rodando()
            if (ConfigLocal.precisaServico(c) && LocalizacaoService.rodando()) {
                wm.cancelUniqueWork(PERIODICO)
                return
            }
            val fora = ConfigLocal.foraDaCerca(c)
            if (!reforcoSemServico && !fora && ConfigLocal.modo(c) != "padrao") {
                wm.cancelUniqueWork(PERIODICO)
                return
            }
            val atraso = atrasoForcado
                ?: if (reforcoSemServico) ConfigLocal.reforcoIntervaloS(c).toLong() else ConfigLocal.intervaloS(c).toLong()
            val pedido = OneTimeWorkRequestBuilder<PosicaoWorker>()
                .setInitialDelay(atraso.coerceAtLeast(15), TimeUnit.SECONDS)
                .setInputData(workDataOf(MOTIVO to if (reforcoSemServico) "reforco" else "periodico"))
            // Trabalho com atraso não pode ser prioritário: o Android recusa e o app fecha ao abrir.
            wm.enqueueUniqueWork(PERIODICO, ExistingWorkPolicy.REPLACE, pedido.build())
        }

        /** Envio prioritário (saída da cerca, pedido do servidor). */
        fun agora(c: Context, motivo: String, posicaoEvento: JSONObject? = null) {
            WorkManager.getInstance(c).enqueueUniqueWork(
                "lwk-saude-posicao-$motivo", ExistingWorkPolicy.REPLACE,
                pedidoUrgente(
                    OneTimeWorkRequestBuilder<PosicaoWorker>().tentativaRapida()
                        .setInputData(workDataOf(MOTIVO to motivo, POSICAO_EVENTO to posicaoEvento?.toString())),
                ),
            )
        }
    }
}

/** Resposta do servidor a qualquer envio: configuração de localização e pedido de posição nova. */
fun respostaLocalizacao(c: Context, resposta: JSONObject) {
    if (resposta.has("localizacao") && !resposta.optBoolean("localizacao")) ConfigLocal.limpar(c)
    else ConfigLocal.receber(c, resposta.optJSONObject("localizacao_config"))
    if (resposta.optBoolean("pedir_posicao")) {
        Diario.registrar(c, "servidor_pediu_posicao")
        PosicaoWorker.agora(c, "pedido_servidor")
    }
}

/** Protótipo B: serviço de localização em primeiro plano (notificação visível). */
class LocalizacaoService : Service() {
    private val cliente by lazy { LocationServices.getFusedLocationProviderClient(this) }
    private val envio = Executors.newSingleThreadExecutor()
    private var intervaloAtual = 0L
    private var ultimaSituacao = ""

    private val callback = object : LocationCallback() {
        override fun onLocationResult(r: LocationResult) {
            val local = r.lastLocation ?: return
            val c = this@LocalizacaoService
            if (!ConfigLocal.precisaServico(c)) {
                stopSelf()
                return
            }
            val precisao = if (local.hasAccuracy()) local.accuracy.toDouble() else 0.0
            val situacao = ConfigLocal.situacao(c, local.latitude, local.longitude, precisao)
            if (situacao == "fora" && ultimaSituacao == "dentro") {
                Diario.registrar(c, "saida_detectada_servico", detalhe = "precisao ${local.accuracy.toInt()}m")
                ConfigLocal.areas(c).firstOrNull { a ->
                    ConfigLocal.distanciaM(local.latitude, local.longitude, a.lat, a.lon) - precisao > a.raio
                }?.let { ConfigLocal.iniciarReforcoLocal(c, it.id) }
            }
            if (situacao.isNotEmpty()) ultimaSituacao = situacao
            val pos = JSONObject().put("latitude", local.latitude).put("longitude", local.longitude)
                .put("precisao_m", if (local.hasAccuracy()) local.accuracy.toDouble() else JSONObject.NULL)
                .put("em", Instant.ofEpochMilli(local.time).toString())
            envio.execute {
                val conta = Contas.ler(c) ?: return@execute
                val lote = JSONArray().put(pos)
                if (Rede.rota(c) == "sem_conexao") {
                    PonteEnvio.pedir(c, lote)
                    return@execute
                }
                runCatching {
                    ApiRelogio.enviar(conta, FilaRelogio(c), bateriaParaEnvio(c), lote, Permissoes.localizacaoCompleta(c), redeParaEnvio(c, Estado.semConexaoDesde(c)), ConfigLocal.confirmacao(c)) {
                        Estado.guardarLimites(c, it)
                        respostaLocalizacao(c, it)
                    }
                }.onFailure {
                    Diario.registrar(c, "servico_envio_falhou", detalhe = it.javaClass.simpleName)
                    if (it !is ErroApi) PonteEnvio.pedir(c, lote)
                }
            }
            ajustarIntervalo()
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (!ConfigLocal.precisaServico(this) || !Permissoes.localizacaoCompleta(this)) {
            stopSelf()
            return START_NOT_STICKY
        }
        val n = notificacao()
        try {
            ServiceCompat.startForeground(this, ID, n, if (Build.VERSION.SDK_INT >= 29) ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION else 0)
        } catch (e: Exception) {
            Diario.registrar(this, "servico_nao_iniciou", detalhe = e.javaClass.simpleName)
            stopSelf()
            return START_NOT_STICKY
        }
        emExecucao = true
        ajustarIntervalo(forcar = true)
        PosicaoWorker.agendarProxima(this)
        Diario.registrar(this, "servico_localizacao_ativo", detalhe = "a cada ${intervaloAtual / 1000}s")
        return START_STICKY
    }

    @SuppressLint("MissingPermission")
    private fun ajustarIntervalo(forcar: Boolean = false) {
        val reforco = ConfigLocal.reforcoAte(this) > System.currentTimeMillis()
        val ms = (if (reforco) ConfigLocal.reforcoIntervaloS(this) else ConfigLocal.intervaloS(this)).coerceIn(15, 900) * 1000L
        if (!forcar && ms == intervaloAtual) return
        intervaloAtual = ms
        cliente.removeLocationUpdates(callback)
        val pedido = LocationRequest.Builder(Priority.PRIORITY_HIGH_ACCURACY, ms).setMinUpdateIntervalMillis(ms / 2).setMaxUpdateDelayMillis(0).build()
        cliente.requestLocationUpdates(pedido, callback, Looper.getMainLooper())
    }

    override fun onDestroy() {
        emExecucao = false
        cliente.removeLocationUpdates(callback)
        envio.shutdown()
        Diario.registrar(this, "servico_localizacao_parado")
        PosicaoWorker.agendarProxima(this)
        super.onDestroy()
    }

    private fun notificacao(): Notification {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CANAL, "Localização do LWK Saúde", NotificationManager.IMPORTANCE_LOW))
        val reforco = ConfigLocal.reforcoAte(this) > System.currentTimeMillis()
        val abrir = PendingIntent.getActivity(this, 0, Intent(this, RelogioActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        return NotificationCompat.Builder(this, CANAL)
            .setSmallIcon(R.drawable.ic_launcher_foreground)
            .setContentTitle("LWK Saúde")
            .setContentText(if (reforco) "Acompanhamento reforçado: localização enviada com mais frequência." else "Segurança reforçada: localização ativa.")
            .setOngoing(true)
            .setContentIntent(abrir)
            .build()
    }

    companion object {
        private const val CANAL = "lwk-saude-localizacao"
        private const val ID = 3001

        @Volatile
        private var emExecucao = false

        fun rodando() = emExecucao

        fun iniciar(c: Context) {
            if (ContextCompat.checkSelfPermission(c, Manifest.permission.ACCESS_FINE_LOCATION) != android.content.pm.PackageManager.PERMISSION_GRANTED) return
            try {
                ContextCompat.startForegroundService(c, Intent(c, LocalizacaoService::class.java))
            } catch (e: Exception) {
                // Android 12+ restringe iniciar serviço em primeiro plano a partir do segundo plano: registra (resultado do protótipo).
                Diario.registrar(c, "servico_bloqueado_segundo_plano", detalhe = e.javaClass.simpleName)
            }
        }

        fun parar(c: Context) {
            runCatching { c.stopService(Intent(c, LocalizacaoService::class.java)) }
        }
    }
}
