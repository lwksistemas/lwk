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
        if (!ligou) return "Não foi possível ligar a medição."
        c.getSharedPreferences("estado_relogio", Context.MODE_PRIVATE).edit()
            .putBoolean("queda_ligada", eventos.isNotEmpty())
            .apply()
        return ""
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
        if (Contas.ler(this) == null) return
        val boot = inicioDoBoot()
        val agora = Instant.now()
        val rota = Rede.rota(this)
        val itens = mutableListOf<JSONObject>()
        var urgente = false
        for (ponto in dataPoints.getData(DataType.HEART_RATE_BPM)) {
            val em = ponto.getTimeInstant(boot)
            // 0 = sensor sem leitura (fora do pulso).
            if (ponto.value > 0) {
                itens += item("frequencia_cardiaca", "relogio-fc-${em.toEpochMilli()}", em, em, ponto.value, agora).put("rede_na_leitura", rota)
                if (Estado.fcForaDoLimite(this, ponto.value)) urgente = true
            }
        }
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
        FilaRelogio(this).adicionar(itens)
        // A cada lote de medições (alguns minutos): faixa de bateria e economia, sem esperar os 15 min.
        if (runCatching { EnergiaRelogio.verificar(this) }.getOrDefault(false) && !urgente) EnvioWorker.agora(this, urgente = true)
        // Fora do limite: manda já para o servidor avisar os contatos (não espera os 15 min).
        // Dentro do intervalo mínimo: agenda para quando a janela abrir (não espera o ciclo de 15 min).
        if (urgente) {
            Estado.marcarUrgentePendente(this)
            Diario.registrar(this, "fc_fora_limite_guardada")
            EnvioWorker.urgente(this, Estado.esperaEnvioUrgente(this))
            if (rota == "sem_conexao") {
                Estado.marcarSemConexao(this)
                WifiUrgenteWorker.pedir(this)
            }
        }
    }

    override fun onHealthEventReceived(event: HealthEvent) {
        if (event.type != HealthEvent.Type.FALL_DETECTED || Contas.ler(this) == null) return
        // Id único da ocorrência: o servidor não duplica o alerta e liga a localização que vem depois.
        val rota = Rede.rota(this)
        val evento = JSONObject().put("tipo", "queda").put("id", UUID.randomUUID().toString()).put("em", event.eventTime.toString())
            .put("rede_no_evento", rota)
        EventoWorker.guardar(this, evento, rota)
    }

    override fun onPermissionLost() {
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
    val local = runCatching { Tasks.await(cliente.getCurrentLocation(pedido, null), 40, TimeUnit.SECONDS) }.getOrNull()
        ?: runCatching { Tasks.await(cliente.lastLocation, 10, TimeUnit.SECONDS) }.getOrNull()
        ?: return null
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
        .apply { if (comPulso) ForaDoPulso.noPulso(c)?.let { put("no_pulso", it) } }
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
        // Garante a medição ligada (o Android pode desfazer após atualização do app).
        runCatching { Sensores.registrar(c) }
        runCatching { EnergiaRelogio.verificar(c) }
        // Urgente (FC fora do limite) não espera o GPS (até 50 s): a posição vai no próximo envio normal.
        val urgente = inputData.getBoolean(URGENTE, false)
        // Dentro do intervalo mínimo: o trabalho já começou (prioritário) e espera aqui só o que falta,
        // em vez de pedir ao Android um atraso (que ele cumpre com folga de segundos ou minutos).
        val esperaMs = inputData.getLong(ESPERA_MS, 0L)
        if (urgente && esperaMs > 0) {
            kotlinx.coroutines.delay(esperaMs.coerceAtMost(INTERVALO_MAXIMO_MS))
            Estado.marcarEnvioUrgente(c)
        }
        val posicoes = JSONArray().apply { if (!urgente) lerPosicao(c)?.let { put(it) } }
        val desde = Estado.semConexaoDesde(c)
        if (urgente) Diario.registrar(c, "envio_urgente_inicio", detalhe = "tentativa ${runAttemptCount + 1}")
        return try {
            val localizacao = ApiRelogio.enviar(
                conta, FilaRelogio(c), bateriaParaEnvio(c, comPulso = !urgente), posicoes, Permissoes.localizacaoCompleta(c),
                redeParaEnvio(c, desde), ConfigLocal.confirmacao(c),
            ) {
                Estado.guardarLimites(c, it)
                respostaLocalizacao(c, it)
            }
            Estado.envioOk(c, localizacao)
            Estado.limparSemConexao(c, desde)
            Estado.limparUrgentePendente(c)
            if (urgente || desde > 0) Diario.registrar(c, "envio_ok")
            // Ligaram a localização no painel e o relógio ainda não tem permissão: avisa na tela do relógio.
            if (localizacao && !Permissoes.localizacaoCompleta(c)) Aviso.faltaLocalizacao(c) else Aviso.limpar(c)
            Result.success()
        } catch (e: ErroApi) {
            if (e.desconectado) {
                Contas.apagar(c)
                return Result.success()
            }
            Estado.envioFalhou(c, e.message ?: "Falha ao enviar.")
            Diario.registrar(c, "envio_falhou", detalhe = e.message ?: "")
            // 429 já contou. Tentar na hora só repete a recusa; o envio periódico manda de novo.
            if (e.limite) Result.success() else Result.retry()
        } catch (e: Exception) {
            // Não chegou ao servidor: só marca "sem conexão" se o Android também não vê internet.
            if (Rede.rota(c) == "sem_conexao") Estado.marcarSemConexao(c)
            Estado.envioFalhou(c, "Sem internet no relógio.")
            Diario.registrar(c, "envio_sem_rede", detalhe = e.javaClass.simpleName)
            Result.retry()
        }
    }

    companion object {
        private const val PERIODICO = "lwk-saude-relogio-envio"
        private const val AGORA = "lwk-saude-relogio-envio-agora"
        private const val URGENTE_ADIADO = "lwk-saude-relogio-envio-urgente-adiado"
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
