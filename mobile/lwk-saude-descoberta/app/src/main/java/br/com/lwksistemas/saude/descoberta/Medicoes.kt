package br.com.lwksistemas.saude.descoberta

import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.records.ActiveCaloriesBurnedRecord
import androidx.health.connect.client.records.BasalMetabolicRateRecord
import androidx.health.connect.client.records.BloodGlucoseRecord
import androidx.health.connect.client.records.BloodPressureRecord
import androidx.health.connect.client.records.BodyFatRecord
import androidx.health.connect.client.records.BodyTemperatureRecord
import androidx.health.connect.client.records.DistanceRecord
import androidx.health.connect.client.records.ElevationGainedRecord
import androidx.health.connect.client.records.ExerciseSessionRecord
import androidx.health.connect.client.records.FloorsClimbedRecord
import androidx.health.connect.client.records.HeartRateRecord
import androidx.health.connect.client.records.HeartRateVariabilityRmssdRecord
import androidx.health.connect.client.records.HeightRecord
import androidx.health.connect.client.records.OxygenSaturationRecord
import androidx.health.connect.client.records.Record
import androidx.health.connect.client.records.RespiratoryRateRecord
import androidx.health.connect.client.records.RestingHeartRateRecord
import androidx.health.connect.client.records.SkinTemperatureRecord
import androidx.health.connect.client.records.SleepSessionRecord
import androidx.health.connect.client.records.StepsRecord
import androidx.health.connect.client.records.TotalCaloriesBurnedRecord
import androidx.health.connect.client.records.Vo2MaxRecord
import androidx.health.connect.client.records.WeightRecord
import androidx.health.connect.client.request.ReadRecordsRequest
import androidx.health.connect.client.time.TimeRangeFilter
import java.time.Duration
import java.time.Instant
import java.util.Locale
import kotlin.math.roundToLong
import kotlin.reflect.KClass

/** Teto de registros lidos por tipo, para não travar o celular. */
private const val LIMITE_REGISTROS = 20_000

/** Um registro do Health Connect, reduzido ao que interessa para a descoberta. */
data class Medicao(
    val id: String,
    val tipo: String,
    val inicio: Instant,
    /** Horário da última medição contida no registro. */
    val fim: Instant,
    /** Quando o registro foi gravado ou atualizado no Health Connect. */
    val gravadoNoHc: Instant,
    val origem: String,
    val dispositivo: String,
    val metodo: String,
    val valor: String,
    /** Frequência cardíaca vem em série: um registro tem várias amostras. */
    val qtdAmostras: Int,
    /** Intervalo entre amostras da série, em segundos (só frequência cardíaca). */
    val intervalosSeg: List<Long>,
) {
    /** Tempo entre a medição e o dado aparecer no Health Connect. */
    val atrasoAteHcMin: Double?
        get() = minutosEntre(fim, gravadoNoHc)
}

data class Resumo(
    val tipo: TipoSaude,
    val situacao: String,
    val registros: Int = 0,
    val amostras: Int = 0,
    val primeira: Instant? = null,
    val ultima: Instant? = null,
    val intervaloMedianoMin: Double? = null,
    val atrasoMedianoMin: Double? = null,
    val atrasoMaximoMin: Double? = null,
    val origens: String = "",
    val dispositivos: String = "",
    val metodos: String = "",
    val ultimoValor: String = "",
)

fun minutosEntre(de: Instant, ate: Instant): Double? {
    val ms = Duration.between(de, ate).toMillis()
    return if (ms < 0) null else ms / 60_000.0
}

private fun numero(valor: Double, casas: Int = 1): String =
    String.format(Locale.ROOT, "%.${casas}f", valor)

/** 430 min vira "7 h 10 min". */
private fun horasMinutos(d: Duration): String {
    val h = d.toHours()
    val m = d.toMinutes() % 60
    return when {
        h == 0L -> "$m min"
        m == 0L -> "$h h"
        else -> "$h h $m min"
    }
}

private fun metodoGravacao(codigo: Int): String = when (codigo) {
    1 -> "medição ativa"
    2 -> "automática"
    3 -> "lançamento manual"
    0 -> "não informado"
    else -> "código $codigo"
}

/** Nome legível do app que gravou o dado. */
internal fun nomeOrigem(pacote: String): String = when {
    pacote == "com.sec.android.app.shealth" -> "Samsung Health"
    pacote.startsWith("com.android.healthconnect") -> "Android (contador do celular)"
    pacote == "com.google.android.apps.fitness" -> "Google Fit"
    else -> pacote
}

internal fun tipoAparelho(tipo: Int): String = when (tipo) {
    1 -> "relógio"
    2 -> "celular"
    3 -> "balança"
    4 -> "anel"
    6 -> "pulseira"
    7 -> "cinta peitoral"
    else -> "tipo $tipo"
}

/** Início e fim da medição. As interfaces comuns da biblioteca são internas, por isso um caso por tipo. */
private fun periodo(registro: Record): Pair<Instant, Instant> = when (registro) {
    is HeartRateRecord -> registro.startTime to registro.endTime
    is RestingHeartRateRecord -> registro.time to registro.time
    is OxygenSaturationRecord -> registro.time to registro.time
    is BloodPressureRecord -> registro.time to registro.time
    is RespiratoryRateRecord -> registro.time to registro.time
    is HeartRateVariabilityRmssdRecord -> registro.time to registro.time
    is BodyTemperatureRecord -> registro.time to registro.time
    is SkinTemperatureRecord -> registro.startTime to registro.endTime
    is StepsRecord -> registro.startTime to registro.endTime
    is TotalCaloriesBurnedRecord -> registro.startTime to registro.endTime
    is ActiveCaloriesBurnedRecord -> registro.startTime to registro.endTime
    is DistanceRecord -> registro.startTime to registro.endTime
    is FloorsClimbedRecord -> registro.startTime to registro.endTime
    is ElevationGainedRecord -> registro.startTime to registro.endTime
    is Vo2MaxRecord -> registro.time to registro.time
    is WeightRecord -> registro.time to registro.time
    is BodyFatRecord -> registro.time to registro.time
    is BasalMetabolicRateRecord -> registro.time to registro.time
    is BloodGlucoseRecord -> registro.time to registro.time
    is HeightRecord -> registro.time to registro.time
    is SleepSessionRecord -> registro.startTime to registro.endTime
    is ExerciseSessionRecord -> registro.startTime to registro.endTime
    else -> Instant.EPOCH to Instant.EPOCH
}

fun converter(registro: Record, chaveTipo: String): Medicao {
    var (inicio, fim) = periodo(registro)
    var qtdAmostras = 1
    var intervalos = emptyList<Long>()
    if (registro is HeartRateRecord) {
        val tempos = registro.samples.map { it.time }.sorted()
        qtdAmostras = tempos.size
        if (tempos.isNotEmpty()) {
            inicio = tempos.first()
            fim = tempos.last()
        }
        intervalos = tempos.zipWithNext { a, b -> Duration.between(a, b).seconds }.filter { it > 0 }
    }

    val valor = when (registro) {
        is HeartRateRecord -> registro.samples.maxByOrNull { it.time }?.let { "${it.beatsPerMinute} bpm" } ?: "série vazia"
        is RestingHeartRateRecord -> "${registro.beatsPerMinute} bpm"
        is OxygenSaturationRecord -> "${numero(registro.percentage.value)}%"
        is BloodPressureRecord ->
            "${registro.systolic.inMillimetersOfMercury.roundToLong()}/" +
                "${registro.diastolic.inMillimetersOfMercury.roundToLong()} mmHg"
        is RespiratoryRateRecord -> "${numero(registro.rate)} rpm"
        is HeartRateVariabilityRmssdRecord -> "${numero(registro.heartRateVariabilityMillis, 0)} ms"
        is BodyTemperatureRecord -> "${numero(registro.temperature.inCelsius)} °C"
        is StepsRecord -> "${registro.count} passos"
        is TotalCaloriesBurnedRecord -> "${numero(registro.energy.inKilocalories, 0)} kcal"
        is ActiveCaloriesBurnedRecord -> "${numero(registro.energy.inKilocalories, 0)} kcal ativas"
        is DistanceRecord -> "${numero(registro.distance.inMeters, 0)} m"
        is FloorsClimbedRecord -> "${numero(registro.floors, 1)} andares"
        is ElevationGainedRecord -> "${numero(registro.elevation.inMeters, 0)} m"
        is Vo2MaxRecord -> "${numero(registro.vo2MillilitersPerMinuteKilogram)} ml/kg/min"
        is WeightRecord -> "${numero(registro.weight.inKilograms)} kg"
        is BodyFatRecord -> "${numero(registro.percentage.value)}%"
        is BasalMetabolicRateRecord -> "${numero(registro.basalMetabolicRate.inKilocaloriesPerDay, 0)} kcal"
        is BloodGlucoseRecord -> "${numero(registro.level.inMilligramsPerDeciliter, 0)} mg/dL"
        is HeightRecord -> "${numero(registro.height.inMeters * 100, 0)} cm"
        is SleepSessionRecord -> {
            val duracao = horasMinutos(Duration.between(registro.startTime, registro.endTime))
            if (registro.stages.isEmpty()) duracao else "$duracao, ${registro.stages.size} estágios"
        }
        is ExerciseSessionRecord ->
            "exercício tipo ${registro.exerciseType}, ${horasMinutos(Duration.between(registro.startTime, registro.endTime))}"
        else -> "registro recebido"
    }

    val meta = registro.metadata
    val aparelho = meta.device
    val dispositivo = if (aparelho == null) {
        "não informado"
    } else {
        val nome = listOfNotNull(aparelho.manufacturer, aparelho.model).joinToString(" ").trim()
        "${nome.ifEmpty { "sem nome" }} (${tipoAparelho(aparelho.type)})"
    }

    return Medicao(
        id = meta.id,
        tipo = chaveTipo,
        inicio = inicio,
        fim = fim,
        gravadoNoHc = meta.lastModifiedTime,
        origem = nomeOrigem(meta.dataOrigin.packageName),
        dispositivo = dispositivo,
        metodo = metodoGravacao(meta.recordingMethod),
        valor = valor,
        qtdAmostras = qtdAmostras,
        intervalosSeg = intervalos,
    )
}

/** Registros crus de um tipo nos últimos [dias] dias, página por página. */
suspend fun registrosDosUltimosDias(cliente: HealthConnectClient, tipo: TipoSaude, dias: Long): List<Record> {
    val ate = Instant.now()
    val desde = ate.minus(Duration.ofDays(dias))
    @Suppress("UNCHECKED_CAST")
    val classe = tipo.classe as KClass<Record>
    val saida = mutableListOf<Record>()
    var pagina: String? = null
    do {
        val resposta = cliente.readRecords(
            ReadRecordsRequest(
                recordType = classe,
                timeRangeFilter = TimeRangeFilter.between(desde, ate),
                pageSize = 1000,
                pageToken = pagina,
            ),
        )
        saida += resposta.records
        pagina = resposta.pageToken
    } while (pagina != null && saida.size < LIMITE_REGISTROS)
    return saida
}

/** Lê os registros de um tipo nos últimos [dias] dias, já resumidos para o relatório. */
suspend fun lerUltimosDias(cliente: HealthConnectClient, tipo: TipoSaude, dias: Long): List<Medicao> =
    registrosDosUltimosDias(cliente, tipo, dias).map { converter(it, tipo.chave) }

private fun mediana(valores: List<Double>): Double? {
    if (valores.isEmpty()) return null
    val s = valores.sorted()
    val meio = s.size / 2
    return if (s.size % 2 == 1) s[meio] else (s[meio - 1] + s[meio]) / 2
}

private fun contagem(valores: List<String>): String =
    valores.groupingBy { it }.eachCount().entries
        .sortedByDescending { it.value }
        .joinToString(" | ") { "${it.key} (${it.value})" }

fun resumir(tipo: TipoSaude, medicoes: List<Medicao>): Resumo {
    if (medicoes.isEmpty()) return Resumo(tipo, situacao = "sem dados nos últimos 7 dias")
    val ordenadas = medicoes.sortedBy { it.fim }

    // Frequência cardíaca: intervalo entre amostras da série. Outros tipos: entre registros.
    val intervalosSerie = medicoes.flatMap { it.intervalosSeg }.map { it / 60.0 }
    val intervalos = intervalosSerie.ifEmpty {
        ordenadas.zipWithNext { a, b -> minutosEntre(a.fim, b.fim) }.filterNotNull().filter { it > 0 }
    }
    val atrasos = medicoes.mapNotNull { it.atrasoAteHcMin }

    return Resumo(
        tipo = tipo,
        situacao = "com dados",
        registros = medicoes.size,
        amostras = medicoes.sumOf { it.qtdAmostras },
        primeira = ordenadas.first().inicio,
        ultima = ordenadas.last().fim,
        intervaloMedianoMin = mediana(intervalos),
        atrasoMedianoMin = mediana(atrasos),
        atrasoMaximoMin = atrasos.maxOrNull(),
        origens = contagem(medicoes.map { it.origem }),
        dispositivos = contagem(medicoes.map { it.dispositivo }),
        metodos = contagem(medicoes.map { it.metodo }),
        ultimoValor = ordenadas.last().valor,
    )
}
