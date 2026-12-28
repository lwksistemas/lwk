package br.com.lwksistemas.saude.descoberta

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.SystemClock
import androidx.concurrent.futures.await
import androidx.core.content.ContextCompat
import androidx.health.services.client.HealthServices
import androidx.health.services.client.PassiveListenerService
import androidx.health.services.client.data.DataPointContainer
import androidx.health.services.client.data.DataType
import androidx.health.services.client.data.DeltaDataType
import androidx.health.services.client.data.HealthEvent
import androidx.health.services.client.data.IntervalDataPoint
import androidx.health.services.client.data.HeartRateAccuracy
import androidx.health.services.client.data.PassiveListenerConfig
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequest
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.OutOfQuotaPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import androidx.work.workDataOf
import com.google.android.gms.location.CurrentLocationRequest
import com.google.android.gms.location.LocationServices
import com.google.android.gms.location.Priority
import com.google.android.gms.tasks.Tasks
import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.util.UUID
import java.util.concurrent.TimeUnit

const val ORIGEM_RELOGIO = "LWK Saúde (relógio)"

/** Permissões de sensor mudaram no Wear OS 6 (API 36). */
object Permissoes {
    private val sensor get() = if (Build.VERSION.SDK_INT >= 36) "android.permission.health.READ_HEART_RATE" else Manifest.permission.BODY_SENSORS
    private val sensorFundo get() = if (Build.VERSION.SDK_INT >= 36) "android.permission.health.READ_HEALTH_DATA_IN_BACKGROUND" else "android.permission.BODY_SENSORS_BACKGROUND"

    fun tem(c: Context, p: String) = ContextCompat.checkSelfPermission(c, p) == PackageManager.PERMISSION_GRANTED

    /** Totais do dia que o Health Services entrega além da frequência (Wear OS 6+). */
    val atividade = listOf(
        "android.permission.health.READ_STEPS",
        "android.permission.health.READ_TOTAL_CALORIES_BURNED",
        "android.permission.health.READ_DISTANCE",
        "android.permission.health.READ_FLOORS_CLIMBED",
        "android.permission.health.READ_ELEVATION_GAINED",
    )

    /** Pedido 1: sensores, passos/queda e localização (em primeiro plano). */
    fun primeiras(c: Context, comLocalizacao: Boolean): Array<String> = buildList {
        add(sensor)
        add(Manifest.permission.ACTIVITY_RECOGNITION)
        if (Build.VERSION.SDK_INT >= 36) addAll(atividade)
        if (Build.VERSION.SDK_INT >= 33) add(Manifest.permission.POST_NOTIFICATIONS)
        if (comLocalizacao) {
            add(Manifest.permission.ACCESS_FINE_LOCATION)
            add(Manifest.permission.ACCESS_COARSE_LOCATION)
        }
    }.filterNot { tem(c, it) }.toTypedArray()

    /** Pedido 2 (o Android exige separado): medir e localizar com o app fechado. */
    fun fundo(c: Context, comLocalizacao: Boolean): Array<String> = buildList {
        if (Build.VERSION.SDK_INT >= 33) add(sensorFundo)
        if (comLocalizacao && tem(c, Manifest.permission.ACCESS_FINE_LOCATION)) add(Manifest.permission.ACCESS_BACKGROUND_LOCATION)
    }.filterNot { tem(c, it) }.toTypedArray()

    fun sensores(c: Context) = tem(c, sensor)
    fun localizacao(c: Context) = tem(c, Manifest.permission.ACCESS_FINE_LOCATION) || tem(c, Manifest.permission.ACCESS_COARSE_LOCATION)

    /** Localização que funciona com o app fechado (o que a área segura precisa). */
    fun localizacaoCompleta(c: Context) = localizacao(c) && tem(c, Manifest.permission.ACCESS_BACKGROUND_LOCATION)
}

/** Liga a medição passiva do Health Services (funciona com o app fechado). */
object Sensores {
    suspend fun registrar(c: Context): String {
        if (!Permissoes.sensores(c)) return "Sem permissão dos sensores."
        val cliente = HealthServices.getClient(c).passiveMonitoringClient
        val capacidades = cliente.getCapabilitiesAsync().await()
        val suportados = capacidades.supportedDataTypesPassiveMonitoring
        val passosLiberado = Permissoes.tem(c, "android.permission.health.READ_STEPS") ||
            Permissoes.tem(c, Manifest.permission.ACTIVITY_RECOGNITION)
        val base = buildSet {
            if (DataType.HEART_RATE_BPM in suportados) add(DataType.HEART_RATE_BPM)
            if (passosLiberado && DataType.STEPS_DAILY in suportados) add(DataType.STEPS_DAILY)
        }
        val extras = listOf(
            DataType.CALORIES_DAILY to "android.permission.health.READ_TOTAL_CALORIES_BURNED",
            DataType.DISTANCE_DAILY to "android.permission.health.READ_DISTANCE",
            DataType.FLOORS_DAILY to "android.permission.health.READ_FLOORS_CLIMBED",
            DataType.ELEVATION_GAIN_DAILY to "android.permission.health.READ_ELEVATION_GAINED",
        ).mapNotNull { (tipo, permissao) -> tipo.takeIf { Permissoes.tem(c, permissao) && tipo in suportados } }.toSet()
        // Queda só com a permissão de atividade (e se o relógio suporta).
        val eventos = if (Permissoes.tem(c, Manifest.permission.ACTIVITY_RECOGNITION)) {
            setOf(HealthEvent.Type.FALL_DETECTED).filter { it in capacidades.supportedHealthEventTypes }.toSet()
        } else emptySet()
        if (base.isEmpty() && extras.isEmpty() && eventos.isEmpty()) return "Este relógio não oferece medição em segundo plano."
        // Tipo extra recusado pelo relógio não pode derrubar frequência e passos.
        val ligou = runCatching { ligar(cliente, base + extras, eventos) }.isSuccess ||
            (extras.isNotEmpty() && runCatching { ligar(cliente, base, eventos) }.isSuccess)
        if (!ligou) {
            RecuperacaoEstado.marcarRegistro(c, false, "Não foi possível ligar a medição.")
            return "Não foi possível ligar a medição."
        }
        c.getSharedPreferences("estado_relogio", Context.MODE_PRIVATE).edit()
            .putBoolean("queda_ligada", eventos.isNotEmpty())
            .apply()
        RecuperacaoEstado.marcarRegistro(c, true)
        RecuperacaoEstado.marcarQueda(c, eventos.isNotEmpty())
        return ""
    }

    suspend fun cancelar(c: Context): String {
        return try {
            HealthServices.getClient(c).passiveMonitoringClient.clearPassiveListenerServiceAsync().await()
            RecuperacaoEstado.marcarRegistro(c, false, "cancelado")
            RecuperacaoEstado.marcarQueda(c, false)
            ""
        } catch (e: Exception) {
            RecuperacaoEstado.marcarErro(c, "cancelar_${e.javaClass.simpleName}")
            e.message ?: "Falha ao cancelar a inscrição."
        }
    }

    suspend fun flush(c: Context): String {
        return try {
            HealthServices.getClient(c).passiveMonitoringClient.flushAsync().await()
            ""
        } catch (e: Exception) {
            RecuperacaoEstado.marcarErro(c, "flush_${e.javaClass.simpleName}")
            e.message ?: "Falha ao pedir o flush."
        }
    }

    fun quedaLigada(c: Context) = c.getSharedPreferences("estado_relogio", Context.MODE_PRIVATE).getBoolean("queda_ligada", false)

    private suspend fun ligar(
        cliente: androidx.health.services.client.PassiveMonitoringClient,
        tipos: Set<DataType<*, *>>,
        eventos: Set<HealthEvent.Type>,
    ) {
        val config = PassiveListenerConfig.builder()
            .setDataTypes(tipos)
            .setHealthEventTypes(eventos)
            .build()
        cliente.setPassiveListenerServiceAsync(MedicoesService::class.java, config).await()
    }
}

/**
 * Envio prioritário (expedited): o Android roda mesmo com o relógio em economia profunda (Doze).
 * Sem isso, queda e valor fora do limite podiam esperar quase 1 h. Acabou a cota do sistema: vira envio comum.
 * Abaixo do Android 12 (API 31) o prioritário exige notificação fixa; lá fica o envio comum.
 */
fun pedidoUrgente(builder: OneTimeWorkRequest.Builder): OneTimeWorkRequest {
    if (Build.VERSION.SDK_INT >= 31) builder.setExpedited(OutOfQuotaPolicy.RUN_AS_NON_EXPEDITED_WORK_REQUEST)
    return builder.build()
}

/**
 * O Health Services entrega cada batida. Fica uma por minuto: a que saiu do limite, se houve;
 * senão a mais nova. A mínima e a máxima do minuto seguem na mesma linha.
 * A chave estável faz o servidor atualizar a mesma linha.
 */
internal fun resumirFrequencia(c: Context, itens: List<JSONObject>): List<JSONObject> {
    if (itens.none { it.optString("tipo") == "frequencia_cardiaca" }) return itens
    val outras = mutableListOf<JSONObject>()
    val porMinuto = linkedMapOf<Long, JSONObject>()
    val minPorMinuto = mutableMapOf<Long, Double>()
    val maxPorMinuto = mutableMapOf<Long, Double>()
    val minEmPorMinuto = mutableMapOf<Long, String>()
    val maxEmPorMinuto = mutableMapOf<Long, String>()
    val minQualPorMinuto = mutableMapOf<Long, String>()
    val maxQualPorMinuto = mutableMapOf<Long, String>()
    val invalidasPorMinuto = mutableMapOf<Long, Int>()
    for (item in itens) {
        if (item.optString("tipo") != "frequencia_cardiaca") {
            outras += item
            continue
        }
        val em = runCatching { Instant.parse(item.optString("inicio")) }.getOrNull() ?: continue
        val minuto = em.epochSecond / 60
        if (item.optBoolean("invalida")) {
            invalidasPorMinuto[minuto] = (invalidasPorMinuto[minuto] ?: 0) + 1
            continue
        }
        val bpm = item.optDouble("valor")
        val minimo = minOf(bpm, item.optDouble("valor_min", bpm))
        val maximo = maxOf(bpm, item.optDouble("valor_max", bpm))
        val qualidade = item.optString("qualidade").ifBlank { item.optString("detalhe") }
        if (minPorMinuto[minuto] == null || minimo < minPorMinuto[minuto]!!) {
            minPorMinuto[minuto] = minimo
            minEmPorMinuto[minuto] = item.optString("inicio_min").ifBlank { item.optString("inicio") }
            if (qualidade.isNotBlank()) minQualPorMinuto[minuto] = qualidade
        }
        if (maxPorMinuto[minuto] == null || maximo > maxPorMinuto[minuto]!!) {
            maxPorMinuto[minuto] = maximo
            maxEmPorMinuto[minuto] = item.optString("inicio_max").ifBlank { item.optString("inicio") }
            if (qualidade.isNotBlank()) maxQualPorMinuto[minuto] = qualidade
        }
        val atual = porMinuto[minuto]
        porMinuto[minuto] = if (atual == null) item else preferirFrequencia(c, atual, item)
    }
    porMinuto.forEach { (minuto, item) ->
        item.put("chave", "relogio-fc-m-$minuto")
        item.put("valor_min", minPorMinuto[minuto])
        item.put("valor_max", maxPorMinuto[minuto])
        minEmPorMinuto[minuto]?.let { item.put("inicio_min", it) }
        maxEmPorMinuto[minuto]?.let { item.put("inicio_max", it) }
        minQualPorMinuto[minuto]?.let { item.put("qualidade_min", it) }
        maxQualPorMinuto[minuto]?.let { item.put("qualidade_max", it) }
        item.put("amostras_validas", itens.count { it.optString("tipo") == "frequencia_cardiaca" && !it.optBoolean("invalida") && runCatching { Instant.parse(it.optString("inicio")).epochSecond / 60 }.getOrNull() == minuto })
        item.put("amostras_invalidas", invalidasPorMinuto[minuto] ?: 0)
        item.put("origem", ORIGEM_RELOGIO)
        if (Estado.fcForaDoLimite(c, item.optDouble("valor")) ||
            Estado.fcForaDoLimite(c, item.optDouble("valor_min")) ||
            Estado.fcForaDoLimite(c, item.optDouble("valor_max"))
        ) {
            item.put("prioritario", true)
        }
    }
    return outras + porMinuto.values
}

internal fun preferirFrequencia(c: Context, atual: JSONObject, nova: JSONObject): JSONObject {
    fun gravidade(bpm: Double): Double {
        val prefs = c.getSharedPreferences("estado_relogio", Context.MODE_PRIVATE)
        val maxima = prefs.getInt("fc_maxima", 0)
        val minima = prefs.getInt("fc_minima", 0)
        return when {
            maxima > 0 && bpm > maxima -> bpm - maxima
            minima > 0 && bpm < minima -> minima - bpm
            else -> 0.0
        }
    }
    val ga = gravidade(atual.optDouble("valor"))
    val gn = gravidade(nova.optDouble("valor"))
    if (gn != ga) return if (gn > ga) nova else atual
    return if (nova.optString("inicio") >= atual.optString("inicio")) nova else atual
}

internal fun qualidadeOficial(ponto: androidx.health.services.client.data.SampleDataPoint<Double>): String? {
    val acc = ponto.accuracy as? HeartRateAccuracy ?: return null
    return acc.sensorStatus.toString()
}

/** Contadores locais da frequência. Comunicação do relógio não entra aqui. */
object DiagnosticoFc {
    private const val PREFS = "diagnostico_fc"

    fun registrarFc(c: Context, em: Instant, bpm: Double, qualidade: String) {
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putString("ultima_fc_em", em.toString())
            .putString("ultima_fc_bpm", bpm.toString())
            .putString("qualidade_oficial", qualidade)
            .apply()
    }

    fun somarLeituras(c: Context, recebidos: Int, descartados: Int) {
        val p = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        p.edit()
            .putInt("hr_recebidos", p.getInt("hr_recebidos", 0) + recebidos)
            .putInt("hr_descartados_zero", p.getInt("hr_descartados_zero", 0) + descartados)
            .apply()
    }

    fun religarSeFcParada(c: Context) {
        // A recuperação deixou de depender deste callback. O watchdog periódico decide.
        WatchdogWorker.agora(c, "callback_sem_fc")
    }

    fun paraEnvio(c: Context): JSONObject {
        val p = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        return JSONObject()
            .put("fila_pendente", FilaRelogio(c).pendentes(FilaRelogio.MAXIMO).size)
            .put("fila_linhas", FilaRelogio(c).tamanho())
            .put("fila_bytes", FilaRelogio(c).bytes())
            .put("fila_descartados", FilaRelogio(c).descartados())
            .put("fila_por_tipo", JSONObject(FilaRelogio(c).porTipoPendentes()))
            .put("fila_linhas_por_tipo", JSONObject(FilaRelogio(c).porTipo()))
            .put("fila_prioridade_pendente", FilaRelogio(c, FilaRelogio.FILA_PRIORIDADE).pendentes(FilaRelogio.MAXIMO).size)
            .put("fila_confirmadas_no_arquivo", FilaRelogio(c).confirmadasNoArquivo())
            .put("fila_migracao", FilaMigracao.relato(c))
            .put("ultima_confirmacao_em", c.getSharedPreferences("fila_relogio", Context.MODE_PRIVATE).getString("ultima_confirmacao_em", null) ?: JSONObject.NULL)
            .put("ultima_remocao_em", c.getSharedPreferences("fila_relogio", Context.MODE_PRIVATE).getString("ultima_remocao_em", null) ?: JSONObject.NULL)
            .put("ultima_fc_em", p.getString("ultima_fc_em", null) ?: JSONObject.NULL)
            .put("ultima_fc_bpm", p.getString("ultima_fc_bpm", null)?.toDoubleOrNull() ?: JSONObject.NULL)
            .put("hr_recebidos", p.getInt("hr_recebidos", 0))
            .put("hr_descartados_zero", p.getInt("hr_descartados_zero", 0))
            .put("permissao_fc", Permissoes.sensores(c))
            .put("permissao_fundo", Permissoes.tem(c, if (Build.VERSION.SDK_INT >= 36) "android.permission.health.READ_HEALTH_DATA_IN_BACKGROUND" else "android.permission.BODY_SENSORS_BACKGROUND"))
            .put("qualidade_oficial", p.getString("qualidade_oficial", "") ?: "")
            .put("situacao_fc", situacaoFc(c, p))
            .put("limites_conhecidos", LimitesRelogio.conhecidos(c))
            .put("limites_versao", LimitesRelogio.versao(c))
            .put("limites_min", LimitesRelogio.minima(c))
            .put("limites_max", LimitesRelogio.maxima(c))
            .put("limites_alterado_em", LimitesRelogio.alteradoEm(c))
            .put("limites_recebido_em", LimitesRelogio.recebidoEm(c))
            .put("limites_aplicado_em", LimitesRelogio.aplicadoEm(c))
            .put("ultimo_429_em", LimitesRelogio.ultimo429Em(c))
            .put("bloqueios_recentes", LimitesRelogio.bloqueiosRecentes(c))
            .put("retry_after_s", LimitesRelogio.retryAfterS(c))
            .put("fila_mais_antiga_em", FilaRelogio(c).maisAntigaEm() ?: JSONObject.NULL)
            .put("situacao_limites", LimitesRelogio.situacao(c))
            .put("watchdog", RecuperacaoEstado.paraEnvio(c))
            .put("ultimo_callback_em", RecuperacaoEstado.paraEnvio(c).opt("ultimo_callback_em"))
            .put("registro_ok", RecuperacaoEstado.registroOk(c))
            .put("queda_disponivel", RecuperacaoEstado.paraEnvio(c).opt("queda_disponivel"))
    }

    fun situacaoFc(c: Context, p: android.content.SharedPreferences = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)): String {
        if (!Permissoes.sensores(c)) return "aplicativo_sem_permissao"
        val ultima = p.getString("ultima_fc_em", null)
        val zeros = p.getInt("hr_descartados_zero", 0)
        val recebidos = p.getInt("hr_recebidos", 0)
        if (ultima.isNullOrBlank()) {
            return if (recebidos > 0 && zeros >= recebidos) "sensor_so_leitura_invalida" else "aplicativo_sem_dados_do_sensor"
        }
        val em = runCatching { Instant.parse(ultima) }.getOrNull() ?: return "aplicativo_sem_dados_do_sensor"
        if (Instant.now().epochSecond - em.epochSecond > 10 * 60) return "relogio_conectado_sem_fc"
        if (FilaRelogio(c).pendentes(1).isNotEmpty()) return "medicoes_aguardando_transmissao"
        return "fc_valida_recente"
    }
}

/** Recebe as medições do Health Services e põe na fila de envio. */
class MedicoesService : PassiveListenerService() {

    private fun inicioDoBoot(): Instant = Instant.ofEpochMilli(System.currentTimeMillis() - SystemClock.elapsedRealtime())

    private fun item(tipo: String, chave: String, inicio: Instant, fim: Instant, valor: Double, gravado: Instant) = JSONObject()
        .put("tipo", tipo)
        .put("chave", chave)
        .put("inicio", inicio.toString())
        .put("fim", fim.toString())
        .put("valor", valor)
        .put("origem", ORIGEM_RELOGIO)
        .put("aparelho", "${modeloRelogio()} (relógio)")
        .put("gravado_no_hc", gravado.toString())
        .put("lido_em", Instant.now().toString())
        .put("importacao", false)

    override fun onNewDataPointsReceived(dataPoints: DataPointContainer) {
        RecuperacaoEstado.marcarCallback(this, "medicoes")
        if (Contas.ler(this) == null) return
        val boot = inicioDoBoot()
        val agora = Instant.now()
        val rota = Rede.rota(this)
        val itens = mutableListOf<JSONObject>()
        var urgente = false
        var recebidos = 0
        var descartados = 0
        var qualidade = ""
        for (ponto in dataPoints.getData(DataType.HEART_RATE_BPM)) {
            val em = ponto.getTimeInstant(boot)
            recebidos += 1
            qualidade = qualidadeOficial(ponto) ?: qualidade
            // 0 = sensor sem leitura válida. Não entra como frequência baixa.
            if (ponto.value > 0) {
                itens += item("frequencia_cardiaca", "relogio-fc-${em.toEpochMilli()}", em, em, ponto.value, agora)
                    .put("rede_na_leitura", rota)
                    .put("detalhe", qualidade)
                    .put("qualidade", qualidade)
                DiagnosticoFc.registrarFc(this, em, ponto.value, qualidade)
                if (Estado.fcForaDoLimite(this, ponto.value)) urgente = true
            } else {
                descartados += 1
                itens += item("frequencia_cardiaca", "relogio-fc-invalida-${em.toEpochMilli()}", em, em, 0.0, agora)
                    .put("invalida", true)
                    .put("qualidade", qualidade)
            }
        }
        if (recebidos > 0 || descartados > 0) DiagnosticoFc.somarLeituras(this, recebidos, descartados)
        fun <T : Number> totalDoDia(tipo: DeltaDataType<T, IntervalDataPoint<T>>, chaveTipo: String) {
            for (ponto in dataPoints.getData(tipo)) {
                if (ponto.value.toDouble() <= 0.0) continue
                // Total do dia até agora: um registro por dia, atualizado a cada leitura.
                val fim = ponto.getEndInstant(boot)
                val dia = LocalDate.ofInstant(fim, ZoneId.systemDefault())
                val inicio = dia.atStartOfDay(ZoneId.systemDefault()).toInstant()
                itens += item(chaveTipo, "relogio-$chaveTipo-$dia", inicio, fim, ponto.value.toDouble(), agora)
            }
        }
        totalDoDia(DataType.STEPS_DAILY, "passos")
        totalDoDia(DataType.CALORIES_DAILY, "calorias")
        totalDoDia(DataType.DISTANCE_DAILY, "distancia")
        totalDoDia(DataType.FLOORS_DAILY, "andares")
        totalDoDia(DataType.ELEVATION_GAIN_DAILY, "elevacao")
        // O sensor manda cada batida (cerca de 1 por segundo). A fila e o banco guardam uma por minuto.
        val paraFila = resumirFrequencia(this, itens).filterNot { it.optBoolean("invalida") }
        FilaMigracao.aplicar(this)
        FilaRelogio(this).adicionar(paraFila)
        val prioridade = paraFila.filter { it.optBoolean("prioritario") }
        if (prioridade.isNotEmpty()) FilaRelogio(this, FilaRelogio.FILA_PRIORIDADE).adicionar(prioridade)
        FilaRelogio(this).enxugar()
        // Sem Wi-Fi do relógio: frequência e demais medições seguem pelo app do celular, como a queda.
        if (rota != "wifi" && paraFila.isNotEmpty()) {
            if (rota == "sem_conexao") Estado.marcarSemConexao(this)
            PonteEnvio.pedir(this, null)
        }
        // A cada lote de medições (alguns minutos): faixa de bateria e economia, sem esperar os 15 min.
        // Economia e faixa de bateria pedem envio rápido no canal técnico. A reserva cardíaca fica para FC fora do limite.
        if (runCatching { EnergiaRelogio.verificar(this) }.getOrDefault(false) && !urgente) {
            val critica = lerBateria(this)?.let { it.nivel <= 10 && !it.carregando } == true
            EnvioWorker.agora(this, urgente = critica)
        }
        // Sem limites válidos: não classifica como normal. Encaminha com intervalo controlado.
        if (!LimitesRelogio.conhecidos(this) && paraFila.isNotEmpty()) {
            val espera = LimitesRelogio.esperaSemLimites(this)
            if (espera <= 0L) {
                LimitesRelogio.marcarEnvioSemLimites(this)
                EnvioWorker.agora(this)
            }
        }
        // Fora do limite: manda já para o servidor avisar os contatos (não espera os 15 min).
        // Dentro do intervalo mínimo: agenda para quando a janela abrir (não espera o ciclo de 15 min).
        if (urgente) {
            Estado.marcarUrgentePendente(this)
            Diario.registrar(this, "fc_fora_limite_guardada")
            EnvioWorker.urgente(this, Estado.esperaEnvioUrgente(this))
            if (rota == "sem_conexao") {
                Estado.marcarSemConexao(this)
                WifiUrgenteWorker.pedir(this)
                PonteEnvio.pedir(this, null)
            }
        }
    }

    override fun onHealthEventReceived(event: HealthEvent) {
        RecuperacaoEstado.marcarCallback(this, "evento")
        if (event.type != HealthEvent.Type.FALL_DETECTED || Contas.ler(this) == null) return
        // Id único da ocorrência: o servidor não duplica o alerta e liga a localização que vem depois.
        val rota = Rede.rota(this)
        val evento = JSONObject().put("tipo", "queda").put("id", UUID.randomUUID().toString()).put("em", event.eventTime.toString())
            .put("rede_no_evento", rota)
        EventoWorker.guardar(this, evento, rota)
    }

    override fun onPermissionLost() {
        RecuperacaoEstado.marcarErro(this, "permissao_retirada")
        RecuperacaoEstado.marcarRegistro(this, false, "permissao_retirada")
        Estado.envioFalhou(this, "Permissão dos sensores retirada. Abra o app e libere de novo.")
    }
}

/** Posição atual (só com localização ligada no painel e permitida no relógio). */
@SuppressLint("MissingPermission")
fun lerPosicao(c: Context): JSONObject? {
    if (!Estado.localizacaoLigada(c) || !Permissoes.localizacao(c)) return null
    val cliente = LocationServices.getFusedLocationProviderClient(c)
    val pedido = CurrentLocationRequest.Builder()
        .setPriority(Priority.PRIORITY_HIGH_ACCURACY)
        .setMaxUpdateAgeMillis(2 * 60 * 1000)
        .setDurationMillis(30_000)
        .build()
    val agoraMs = System.currentTimeMillis()
    val atual = runCatching { Tasks.await(cliente.getCurrentLocation(pedido, null), 40, TimeUnit.SECONDS) }.getOrNull()
    val guardada = runCatching { Tasks.await(cliente.lastLocation, 10, TimeUnit.SECONDS) }.getOrNull()
    // A última guardada, sem limite de idade, gerou aviso de saída depois que a pessoa já tinha voltado.
    val local = listOfNotNull(atual, guardada).firstOrNull { agoraMs - it.time <= 2 * 60 * 1000 } ?: return null
    return JSONObject()
        .put("latitude", local.latitude)
        .put("longitude", local.longitude)
        .put("precisao_m", if (local.hasAccuracy()) local.accuracy.toDouble() else JSONObject.NULL)
        .put("em", Instant.ofEpochMilli(local.time).toString())
}

/** comPulso: lê o sensor oficial de uso (até 1,5 s). Envio urgente não lê (não atrasa o alerta). */
fun bateriaParaEnvio(c: Context, comPulso: Boolean = false): JSONObject? {
    val leitura = lerBateria(c) ?: return null
    return JSONObject()
        .put("nivel", leitura.nivel)
        .put("carregando", leitura.carregando)
        .put("em", Instant.now().toString())
        .put("nome", Build.MODEL)
        .apply {
            if (comPulso) {
                ForaDoPulso.leitura(c)?.let { leitura ->
                    RecuperacaoEstado.marcarPulso(c, leitura)
                    put("no_pulso", leitura.noPulso)
                    put("no_pulso_efetivo_em", leitura.efetivoEm.toString())
                    put("no_pulso_identificado_em", leitura.identificadoEm.toString())
                }
            }
        }
        // Economia de energia do sistema (PowerManager.isPowerSaveMode): informação complementar no painel.
        .put("economia", c.getSystemService(android.os.PowerManager::class.java)?.isPowerSaveMode == true)
        .apply { EnergiaRelogio.economiaDesde(c)?.let { put("economia_desde", it) } }
        // Aviso oficial de bateria baixa do sistema (BatteryManager.EXTRA_BATTERY_LOW): registra o percentual.
        .apply { EnergiaRelogio.ler(c)?.let { put("baixa_sistema", it.baixaSistema) } }
}

/** Rota do envio e, se houve, desde quando o relógio estava sem internet (o servidor usa no motivo do atraso). */
fun redeParaEnvio(c: Context, semConexaoDesde: Long): JSONObject = JSONObject().put("rota", Rede.rota(c))
    .apply { if (semConexaoDesde > 0) put("sem_conexao_desde", Instant.ofEpochMilli(semConexaoDesde).toString()) }

/** Nova tentativa a cada 10 s (mínimo do Android) para queda e FC fora do limite, em vez de 30 s dobrando. */
fun OneTimeWorkRequest.Builder.tentativaRapida(): OneTimeWorkRequest.Builder =
    setBackoffCriteria(BackoffPolicy.LINEAR, 10, TimeUnit.SECONDS)

/** Envio direto ao LWK a cada 15 min (mínimo do Android) e quando o app abre. */
class EnvioWorker(contexto: Context, parametros: WorkerParameters) : CoroutineWorker(contexto, parametros) {
    override suspend fun doWork(): Result {
        val c = applicationContext
        val conta = Contas.ler(c) ?: return Result.success()
        FilaMigracao.aplicar(c)
        FilaRelogio(c).enxugar()
        WatchdogWorker.agendar(c)
        // Não reinscreve a cada ciclo. Só registra se ainda não houver confirmação, ou avalia o watchdog.
        if (!RecuperacaoEstado.registroOk(c)) {
            runCatching { Sensores.registrar(c) }
        }
        WatchdogWorker.agora(c, "envio")
        runCatching { EnergiaRelogio.verificar(c) }
        // Urgente (FC fora do limite) não espera o GPS (até 50 s): a posição vai no próximo envio normal.
        val urgente = inputData.getBoolean(URGENTE, false)
        if (!urgente && LimitesRelogio.bloqueado(c)) {
            EnvioWorker.aposLimite(c, LimitesRelogio.restanteBloqueioS(c))
            return Result.success()
        }
        // Dentro do intervalo mínimo: o trabalho já começou (prioritário) e espera aqui só o que falta,
        // em vez de pedir ao Android um atraso (que ele cumpre com folga de segundos ou minutos).
        val esperaMs = inputData.getLong(ESPERA_MS, 0L)
        if (urgente && esperaMs > 0) {
            kotlinx.coroutines.delay(esperaMs.coerceAtMost(INTERVALO_MAXIMO_MS))
            Estado.marcarEnvioUrgente(c)
        }
        val posicoes = ApiRelogio.posicoesNovas(
            c,
            JSONArray().apply {
                if (!urgente) lerPosicao(c)?.let { put(it) }
            },
        )
        ApiRelogio.reservarPosicoes(c, posicoes)
        val desde = Estado.semConexaoDesde(c)
        if (urgente) Diario.registrar(c, "envio_urgente_inicio", detalhe = "tentativa ${runAttemptCount + 1}")
        return try {
            if (urgente) {
                val filaP = FilaRelogio(c, FilaRelogio.FILA_PRIORIDADE)
                val enviadoP = runCatching {
                    ApiRelogio.enviarPrioridade(conta, filaP, bateriaParaEnvio(c), redeParaEnvio(c, desde), posicoes)
                }.getOrDefault(false)
                if (enviadoP) {
                    Diario.registrar(c, "envio_prioridade_ok")
                    if (LimitesRelogio.bloqueado(c)) {
                        ApiRelogio.liberarPosicoes(posicoes)
                        EnvioWorker.aposLimite(c, LimitesRelogio.restanteBloqueioS(c))
                        return Result.success()
                    }
                }
            }
            val localizacao = ApiRelogio.enviar(
                conta, FilaRelogio(c), bateriaParaEnvio(c, comPulso = !urgente), posicoes, Permissoes.localizacaoCompleta(c),
                redeParaEnvio(c, desde), ConfigLocal.confirmacao(c),
            ) {
                Estado.guardarLimites(c, it)
                respostaLocalizacao(c, it)
            }
            ApiRelogio.liberarPosicoes(posicoes)
            Estado.envioOk(c, localizacao)
            Estado.limparSemConexao(c, desde)
            Estado.limparUrgentePendente(c)
            if (urgente || desde > 0) Diario.registrar(c, "envio_ok")
            // Ligaram a localização no painel e o relógio ainda não tem permissão: avisa na tela do relógio.
            if (localizacao && !Permissoes.localizacaoCompleta(c)) Aviso.faltaLocalizacao(c) else Aviso.limpar(c)
            Result.success()
        } catch (e: ErroApi) {
            if (e.desconectado) {
                ApiRelogio.liberarPosicoes(posicoes)
                Contas.apagar(c)
                return Result.success()
            }
            Estado.envioFalhou(c, e.message ?: "Falha ao enviar.")
            Diario.registrar(c, "envio_falhou", detalhe = e.message ?: "")
            ApiRelogio.liberarPosicoes(posicoes)
            if (e.limite) {
                LimitesRelogio.registrar429(c, e.retryAfterS)
                EnvioWorker.aposLimite(c, e.retryAfterS)
                return Result.success()
            }
            Result.retry()
        } catch (e: Exception) {
            ApiRelogio.liberarPosicoes(posicoes)
            // Não chegou ao servidor: só marca "sem conexão" se o Android também não vê internet.
            if (Rede.rota(c) == "sem_conexao") Estado.marcarSemConexao(c)
            Estado.envioFalhou(c, "Sem internet no relógio.")
            Diario.registrar(c, "envio_sem_rede", detalhe = e.javaClass.simpleName)
            // Sem Wi-Fi do relógio a frequência também segue pelo celular, não só a queda.
            PonteEnvio.pedir(c, posicoes)
            Result.retry()
        }
    }

    companion object {
        private const val PERIODICO = "lwk-saude-relogio-envio"
        private const val AGORA = "lwk-saude-relogio-envio-agora"
        private const val URGENTE_ADIADO = "lwk-saude-relogio-envio-urgente-adiado"
        private const val APOS_LIMITE = "lwk-saude-relogio-envio-apos-429"
        const val URGENTE = "urgente"
        const val ESPERA_MS = "espera_ms"
        // Nunca espera mais que o intervalo configurado, mesmo com relógio do aparelho alterado.
        private const val INTERVALO_MAXIMO_MS = 35_000L
        private val rede = Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()

        fun agendar(c: Context) {
            WorkManager.getInstance(c).enqueueUniquePeriodicWork(
                PERIODICO,
                ExistingPeriodicWorkPolicy.KEEP,
                PeriodicWorkRequestBuilder<EnvioWorker>(15, TimeUnit.MINUTES).setConstraints(rede).build(),
            )
        }

        /** urgente = valor fora do limite (prioritário, roda em Doze). App aberto e carregador: envio comum. */
        /**
         * Envio urgente: já (espera 0) ou assim que o intervalo mínimo terminar.
         * Sempre trabalho prioritário (expedited) que começa na hora; a espera é do próprio worker.
         * KEEP: se já há um aguardando a janela, ele leva esta medição junto (a fila do relógio guarda tudo).
         */
        fun urgente(c: Context, esperaMs: Long) {
            if (esperaMs <= 0) return agora(c, urgente = true)
            val pedido = OneTimeWorkRequestBuilder<EnvioWorker>().setConstraints(rede).tentativaRapida()
                .setInputData(workDataOf(URGENTE to true, ESPERA_MS to esperaMs))
            WorkManager.getInstance(c).enqueueUniqueWork(URGENTE_ADIADO, ExistingWorkPolicy.KEEP, pedidoUrgente(pedido))
        }

        /** Depois de 429: espera o Retry-After (mínimo 60 s) e reenvia a fila, sem ciclo de 10 s. */
        fun aposLimite(c: Context, retryAfterS: Int) {
            val esperaS = retryAfterS.coerceAtLeast(60).coerceAtMost(3600).toLong()
            val pedido = OneTimeWorkRequestBuilder<EnvioWorker>()
                .setConstraints(rede)
                .setInitialDelay(esperaS, TimeUnit.SECONDS)
                .build()
            WorkManager.getInstance(c).enqueueUniqueWork(APOS_LIMITE, ExistingWorkPolicy.REPLACE, pedido)
        }

        fun agora(c: Context, urgente: Boolean = false) {
            val pedido = OneTimeWorkRequestBuilder<EnvioWorker>().setConstraints(rede)
                .apply { if (urgente) tentativaRapida() }
                .setInputData(workDataOf(URGENTE to urgente))
            WorkManager.getInstance(c).enqueueUniqueWork(
                AGORA,
                ExistingWorkPolicy.REPLACE,
                if (urgente) pedidoUrgente(pedido) else pedido.build(),
            )
        }
    }
}

/**
 * Queda: manda o evento assim que houver internet, SEM esperar o GPS.
 * Depois busca a posição e manda de novo o mesmo evento (mesmo id) com a localização:
 * o servidor envia a mensagem complementar "Localização da possível queda".
 * Os eventos ficam no arquivo até o servidor responder (sem internet, tenta de novo quando voltar).
 */
class EventoWorker(contexto: Context, parametros: WorkerParameters) : CoroutineWorker(contexto, parametros) {
    override suspend fun doWork(): Result {
        val c = applicationContext
        val conta = Contas.ler(c) ?: return Result.success()
        return try {
            // 1) Alerta primeiro.
            enviarFila(c, conta, runAttemptCount + 1)
            // 2) Localização depois (não atrasa o alerta).
            enviarLocalizacao(c, conta, FilaRelogio(c, FILA_LOCAL))
            Result.success()
        } catch (e: ErroApi) {
            Diario.registrar(c, "evento_falhou", detalhe = e.message ?: "")
            if (e.desconectado) Contas.apagar(c)
            if (e.desconectado) Result.success() else Result.retry()
        } catch (e: Exception) {
            if (Rede.rota(c) == "sem_conexao") Estado.marcarSemConexao(c)
            Diario.registrar(c, "evento_sem_rede", detalhe = e.javaClass.simpleName)
            Result.retry()
        }
    }

    private fun enviarLocalizacao(c: Context, conta: ContaRelogio, pendentes: FilaRelogio) {
        val linhas = pendentes.primeiras(20)
        if (linhas.isEmpty()) return
        val posicao = lerPosicao(c)
        val restantes = mutableListOf<JSONObject>()
        for (linha in linhas) {
            val evento = runCatching { JSONObject(linha) }.getOrNull() ?: continue
            if (posicao != null) {
                val ok = runCatching {
                    ApiRelogio.evento(conta, JSONObject(evento.toString()).apply { remove("tentativas_local") }.put("localizacao", posicao))
                }.isSuccess
                if (ok) continue
            }
            val tentativas = evento.optInt("tentativas_local", 0) + 1
            if (tentativas < MAX_TENTATIVAS_LOCAL) restantes += evento.put("tentativas_local", tentativas)
        }
        pendentes.remover(linhas.size)
        if (restantes.isNotEmpty()) {
            pendentes.adicionar(restantes)
            // Sem GPS agora: tenta de novo em 1 min (envio comum; o alerta já saiu).
            WorkManager.getInstance(c).enqueueUniqueWork(
                "lwk-saude-relogio-local-queda",
                ExistingWorkPolicy.REPLACE,
                OneTimeWorkRequestBuilder<EventoWorker>()
                    .setInitialDelay(1, TimeUnit.MINUTES)
                    .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                    .build(),
            )
        }
    }

    companion object {
        const val FILA_EVENTOS = "fila_eventos.jsonl"
        const val FILA_LOCAL = "fila_local_queda.jsonl"
        private const val MAX_TENTATIVAS_LOCAL = 5
        private val TRAVA_EVENTOS = Any()

        /**
         * Envia os eventos guardados (um envio por vez: o pedido de Wi-Fi e o envio comum podem rodar juntos).
         * Id e horário original ("em") nunca mudam: o servidor não duplica. Erro: lança (quem chamou tenta de novo).
         */
        fun enviarFila(c: Context, conta: ContaRelogio, tentativa: Int = 1) = synchronized(TRAVA_EVENTOS) {
            val fila = FilaRelogio(c, FILA_EVENTOS)
            val pendentesLocal = FilaRelogio(c, FILA_LOCAL)
            val desde = Estado.semConexaoDesde(c)
            for (linha in fila.primeiras(20)) {
                val evento = runCatching { JSONObject(linha) }.getOrNull()
                if (evento != null) {
                    val id = evento.optString("id")
                    Diario.registrar(c, "evento_envio", id, "tentativa $tentativa")
                    val corpo = JSONObject(evento.toString()).put("enviado_em", Instant.now().toString()).put("rota_envio", Rede.rota(c))
                    if (desde > 0) corpo.put("sem_conexao_desde", Instant.ofEpochMilli(desde).toString())
                    ApiRelogio.evento(conta, corpo)
                    Diario.registrar(c, "evento_ok", id)
                    if (Estado.localizacaoLigada(c)) pendentesLocal.adicionar(listOf(evento.put("tentativas_local", 0)))
                }
                fila.remover(1)
            }
            Estado.limparSemConexao(c, desde)
        }

        /** Guarda o evento em arquivo (sobrevive a app encerrado e reinício) e pede o envio. */
        fun guardar(c: Context, evento: JSONObject, rota: String) {
            val id = evento.optString("id")
            Diario.registrar(c, "evento_gerado", id, "rede $rota")
            if (rota == "sem_conexao") Estado.marcarSemConexao(c)
            FilaRelogio(c, FILA_EVENTOS).adicionar(listOf(evento))
            Diario.registrar(c, "evento_guardado", id, "fila ${FilaRelogio(c, FILA_EVENTOS).tamanho()}")
            agora(c)
            // O celular entrega a mesma queda se o relógio estiver sem internet. Sem celular, o envio de cima basta.
            PonteQueda.pedir(c)
            // Sem nenhuma rota: pede o Wi-Fi ao sistema (o envio comum só roda quando houver rede).
            if (rota == "sem_conexao") WifiUrgenteWorker.pedir(c)
        }

        fun agora(c: Context) {
            WorkManager.getInstance(c).enqueueUniqueWork(
                "lwk-saude-relogio-evento",
                ExistingWorkPolicy.APPEND_OR_REPLACE,
                pedidoUrgente(
                    OneTimeWorkRequestBuilder<EventoWorker>().tentativaRapida()
                        .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()),
                ),
            )
        }
    }
}
