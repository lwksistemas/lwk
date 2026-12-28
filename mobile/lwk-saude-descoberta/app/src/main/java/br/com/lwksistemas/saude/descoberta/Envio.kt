package br.com.lwksistemas.saude.descoberta

import android.content.Context
import android.os.Build
import android.provider.Settings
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
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.time.Duration
import java.time.Instant

/** Erro de envio com mensagem para a tela. [despareado] = o servidor não reconhece mais este celular. */
class ErroEnvio(
    mensagem: String,
    val despareado: Boolean = false,
    val limite: Boolean = false,
    val retryAfterS: Int = 0,
) : IOException(mensagem)

private fun item(
    tipo: String,
    chave: String,
    inicio: Instant,
    fim: Instant,
    valor: Double,
    registro: Record,
    valor2: Double? = null,
    detalhe: String = "",
): JSONObject {
    val meta = registro.metadata
    val aparelho = meta.device?.let {
        listOfNotNull(it.manufacturer, it.model).joinToString(" ").trim().ifEmpty { "sem nome" } + " (${tipoAparelho(it.type)})"
    } ?: ""
    return JSONObject()
        .put("tipo", tipo)
        .put("chave", chave)
        .put("inicio", inicio.toString())
        .put("fim", fim.toString())
        .put("valor", valor)
        .apply { if (valor2 != null) put("valor2", valor2) }
        .put("detalhe", detalhe)
        .put("origem", nomeOrigem(meta.dataOrigin.packageName))
        .put("aparelho", aparelho)
        .put("gravado_no_hc", meta.lastModifiedTime.toString())
        .put("lido_em", Instant.now().toString())
}

private fun minutos(inicio: Instant, fim: Instant) = Duration.between(inicio, fim).toMinutes().toDouble()

/** Converte um registro do Health Connect nos itens que a API do LWK recebe. Frequência cardíaca vira uma linha por amostra. */
fun paraEnvio(registro: Record, tipo: String, importacao: Boolean = false): List<JSONObject> =
    itensDoRegistro(registro, tipo).onEach { it.put("importacao", importacao) }

private fun itensDoRegistro(registro: Record, tipo: String): List<JSONObject> {
    val id = registro.metadata.id
    return when (registro) {
        is HeartRateRecord -> registro.samples.map {
            item(tipo, "$id@${it.time.toEpochMilli()}", it.time, it.time, it.beatsPerMinute.toDouble(), registro)
        }
        is RestingHeartRateRecord -> listOf(item(tipo, id, registro.time, registro.time, registro.beatsPerMinute.toDouble(), registro))
        is OxygenSaturationRecord -> listOf(item(tipo, id, registro.time, registro.time, registro.percentage.value, registro))
        is BloodPressureRecord -> listOf(
            item(
                tipo, id, registro.time, registro.time, registro.systolic.inMillimetersOfMercury, registro,
                valor2 = registro.diastolic.inMillimetersOfMercury,
            ),
        )
        is RespiratoryRateRecord -> listOf(item(tipo, id, registro.time, registro.time, registro.rate, registro))
        is HeartRateVariabilityRmssdRecord -> listOf(item(tipo, id, registro.time, registro.time, registro.heartRateVariabilityMillis, registro))
        is BodyTemperatureRecord -> listOf(item(tipo, id, registro.time, registro.time, registro.temperature.inCelsius, registro))
        is SkinTemperatureRecord -> {
            val base = registro.baseline?.inCelsius
            val delta = registro.deltas.lastOrNull()?.delta?.inCelsius ?: 0.0
            val valor = (base ?: 0.0) + delta
            listOf(item(tipo, id, registro.startTime, registro.endTime, valor, registro, detalhe = if (base == null) "variação" else ""))
        }
        is StepsRecord -> listOf(item(tipo, id, registro.startTime, registro.endTime, registro.count.toDouble(), registro))
        is TotalCaloriesBurnedRecord -> listOf(item(tipo, id, registro.startTime, registro.endTime, registro.energy.inKilocalories, registro))
        is ActiveCaloriesBurnedRecord -> listOf(item(tipo, id, registro.startTime, registro.endTime, registro.energy.inKilocalories, registro))
        is DistanceRecord -> listOf(item(tipo, id, registro.startTime, registro.endTime, registro.distance.inMeters, registro))
        is FloorsClimbedRecord -> listOf(item(tipo, id, registro.startTime, registro.endTime, registro.floors, registro))
        is ElevationGainedRecord -> listOf(item(tipo, id, registro.startTime, registro.endTime, registro.elevation.inMeters, registro))
        is Vo2MaxRecord -> listOf(item(tipo, id, registro.time, registro.time, registro.vo2MillilitersPerMinuteKilogram, registro))
        is WeightRecord -> listOf(item(tipo, id, registro.time, registro.time, registro.weight.inKilograms, registro))
        is BodyFatRecord -> listOf(item(tipo, id, registro.time, registro.time, registro.percentage.value, registro))
        is BasalMetabolicRateRecord -> listOf(item(tipo, id, registro.time, registro.time, registro.basalMetabolicRate.inKilocaloriesPerDay, registro))
        is BloodGlucoseRecord -> listOf(item(tipo, id, registro.time, registro.time, registro.level.inMilligramsPerDeciliter, registro))
        is HeightRecord -> listOf(item(tipo, id, registro.time, registro.time, registro.height.inMeters * 100, registro))
        is SleepSessionRecord -> listOf(
            item(
                tipo, id, registro.startTime, registro.endTime, minutos(registro.startTime, registro.endTime), registro,
                detalhe = if (registro.stages.isEmpty()) "" else "${registro.stages.size} estágios",
            ),
        )
        is ExerciseSessionRecord -> listOf(
            item(
                tipo, id, registro.startTime, registro.endTime, minutos(registro.startTime, registro.endTime), registro,
                detalhe = "tipo ${registro.exerciseType}",
            ),
        )
        else -> emptyList()
    }
}

/**
 * Fila de envio em disco (uma linha JSON por medição). Sobrevive a celular sem internet:
 * o servidor ignora repetidas, então reenviar é seguro.
 */
class FilaEnvio(contexto: Context) {
    private val arquivo = File(contexto.filesDir, "fila_envio.jsonl")

    fun adicionar(itens: List<JSONObject>) = synchronized(TRAVA) {
        if (itens.isEmpty()) return@synchronized
        arquivo.appendText(itens.joinToString("\n", postfix = "\n") { it.toString() })
        // Teto de segurança: sem internet por muitos dias, guarda as mais recentes.
        val linhas = arquivo.readLines().filter { it.isNotBlank() }
        if (linhas.size > MAXIMO) arquivo.writeText(linhas.takeLast(MAXIMO).joinToString("\n", postfix = "\n"))
    }

    fun tamanho(): Int = synchronized(TRAVA) { if (arquivo.exists()) arquivo.readLines().count { it.isNotBlank() } else 0 }

    fun primeiras(n: Int): List<String> = synchronized(TRAVA) {
        if (arquivo.exists()) arquivo.readLines().filter { it.isNotBlank() }.take(n) else emptyList()
    }

    fun remover(n: Int) = synchronized(TRAVA) {
        if (!arquivo.exists()) return@synchronized
        val resto = arquivo.readLines().filter { it.isNotBlank() }.drop(n)
        if (resto.isEmpty()) arquivo.delete() else arquivo.writeText(resto.joinToString("\n", postfix = "\n"))
    }

    fun limpar() = synchronized(TRAVA) { arquivo.delete() }

    companion object {
        private val TRAVA = Any()
        private const val MAXIMO = 50_000
    }
}

object ApiLwk {
    private const val LOTE = 1000
    private val TRAVA_ENVIO = Any()
    @Volatile var ultimoRetryAfterS: Int = 0
    @Volatile var ultimoAceitas: JSONArray = JSONArray()

    private fun chamar(url: String, metodo: String, corpo: JSONObject?, conta: Conta?): Pair<Int, JSONObject> {
        val conexao = URL(url).openConnection() as HttpURLConnection
        try {
            conexao.requestMethod = metodo
            conexao.connectTimeout = 15_000
            conexao.readTimeout = 30_000
            conexao.setRequestProperty("Accept", "application/json")
            conexao.setRequestProperty("User-Agent", "LWK-Saude-Android/${BuildConfig.VERSION_NAME}")
            if (conta != null) {
                conexao.setRequestProperty("X-Lwk-Loja", conta.loja)
                conexao.setRequestProperty("X-Dispositivo-Token", conta.token)
            }
            if (corpo != null) {
                conexao.doOutput = true
                conexao.setRequestProperty("Content-Type", "application/json; charset=utf-8")
                conexao.outputStream.use { it.write(corpo.toString().toByteArray()) }
            }
            val codigo = conexao.responseCode
            val fluxo = if (codigo in 200..299) conexao.inputStream else conexao.errorStream
            val texto = fluxo?.bufferedReader()?.use { it.readText() }.orEmpty()
            ultimoRetryAfterS = conexao.getHeaderField("Retry-After")?.trim()?.toIntOrNull() ?: 0
            return codigo to (runCatching { JSONObject(texto) }.getOrNull() ?: JSONObject())
        } finally {
            conexao.disconnect()
        }
    }

    /** Modelo técnico (ex.: "Samsung SM-S948B"). */
    fun modelo(): String = "${Build.MANUFACTURER.replaceFirstChar { it.uppercase() }} ${Build.MODEL}"

    /** Nome do aparelho em Configurações > Sobre o telefone (ex.: "Galaxy S26 Ultra"). Sem ele, usa o modelo. */
    fun nomeAparelho(contexto: Context): String =
        runCatching { Settings.Global.getString(contexto.contentResolver, Settings.Global.DEVICE_NAME) }
            .getOrNull()?.trim()?.take(120)?.ifEmpty { null } ?: modelo()

    /** Troca o código do QR pelo token deste celular. */
    fun parear(contexto: Context, convite: ConviteQr): Conta {
        val corpo = JSONObject()
            .put("loja", convite.loja)
            .put("codigo", convite.codigo)
            .put("aparelho", nomeAparelho(contexto))
            .put("modelo", modelo())
            .put("versao_app", BuildConfig.VERSION_NAME)
        val (codigo, resposta) = try {
            chamar("${convite.api}/api/lwk-saude/celular/parear/", "POST", corpo, null)
        } catch (e: IOException) {
            throw ErroEnvio("Sem conexão com o LWK. Confira a internet e tente de novo.")
        }
        if (codigo != 201) throw ErroEnvio(resposta.optString("error").ifBlank { "Não foi possível parear (erro $codigo)." })
        return Conta(convite.api, convite.loja, resposta.getString("token"), resposta.optString("pessoa"), resposta.optString("conta"))
    }

    /** Envia a fila em lotes. Devolve quantas medições o servidor gravou como novas. */
    fun enviarFila(contexto: Context, conta: Conta, fila: FilaEnvio, bateria: JSONObject? = null): Int {
        if (LimitesCelular.bloqueado(contexto)) {
            throw ErroEnvio(
                "Muitos envios seguidos; tenta de novo depois.",
                limite = true,
                retryAfterS = LimitesCelular.restanteS(contexto),
            )
        }
        var novas = 0
        var primeira = true
        while (true) {
            val linhas = fila.primeiras(LOTE)
            // Fila vazia ainda manda um envio vazio: avisa o painel que o celular está vivo
            // (sem isso o servidor dispara "celular sem enviar dados").
            if (linhas.isEmpty() && !primeira) return novas
            primeira = false
            val medicoes = JSONArray()
            linhas.forEach { linha -> runCatching { JSONObject(linha) }.getOrNull()?.let { medicoes.put(it) } }
            val corpo = JSONObject()
                .put("medicoes", medicoes)
                .put("versao_app", BuildConfig.VERSION_NAME)
                .put("aparelho", nomeAparelho(contexto))
                .put("modelo", modelo())
                .put("enviado_em", Instant.now().toString())
            if (bateria != null && bateria.length() > 0) corpo.put("bateria", bateria)
            val (codigo, resposta) = synchronized(TRAVA_ENVIO) {
                chamar("${conta.api}/api/lwk-saude/celular/medicoes/", "POST", corpo, conta)
            }
            when {
                codigo == 200 -> {
                    novas += resposta.optInt("novas") + resposta.optInt("atualizadas")
                    if (linhas.isEmpty()) return novas
                    fila.remover(linhas.size)
                }
                codigo == 401 -> throw ErroEnvio("Este celular foi desconectado no painel. Leia um QR novo.", despareado = true)
                codigo == 429 -> {
                    LimitesCelular.registrar429(contexto, ultimoRetryAfterS)
                    throw ErroEnvio(
                        "Muitos envios seguidos; o app tenta de novo depois.",
                        limite = true,
                        retryAfterS = ultimoRetryAfterS,
                    )
                }
                else -> throw ErroEnvio(resposta.optString("error").ifBlank { "Servidor respondeu $codigo." })
            }
        }
    }

    /**
     * Queda que o relógio pediu para o celular entregar. Usa o identificador do relógio.
     * "ok" chegou; "descartar" não adianta repetir; "tentar" espera a internet do celular.
     */
    fun eventoDoRelogio(api: String, loja: String, token: String, evento: JSONObject): String {
        val base = api.trimEnd('/')
        val (codigo, _) = try {
            chamar("$base/api/lwk-saude/celular/evento/", "POST", evento, Conta(base, loja, token, "", ""))
        } catch (_: IOException) {
            return "tentar"
        }
        return when (codigo) {
            200 -> "ok"
            400, 401 -> "descartar"
            else -> "tentar"
        }
    }

    /** Medições e posição que o relógio pediu para o celular entregar. O identificador é o do relógio. */
    fun medicoesDoRelogio(contexto: Context, api: String, loja: String, token: String, corpo: JSONObject): String {
        val prioritario = corpo.optBoolean("prioritario") || temMedicaoPrioritaria(corpo)
        if (!prioritario && LimitesCelular.bloqueado(contexto)) return "bloqueado"
        val base = api.trimEnd('/')
        val rota = if (prioritario) "/api/lwk-saude/celular/prioridade/" else "/api/lwk-saude/celular/medicoes/"
        var (codigo, resposta) = try {
            synchronized(TRAVA_ENVIO) {
                chamar("$base$rota", "POST", corpo, Conta(base, loja, token, "", ""))
            }
        } catch (_: IOException) {
            return "tentar"
        }
        // Recusa de prioridade: reenvia o mesmo lote na rota normal. Não descarta a medição.
        if (prioritario && codigo == 400) {
            if (LimitesCelular.bloqueado(contexto)) return "bloqueado"
            val normal = try {
                synchronized(TRAVA_ENVIO) {
                    chamar("$base/api/lwk-saude/celular/medicoes/", "POST", corpo, Conta(base, loja, token, "", ""))
                }
            } catch (_: IOException) {
                return "tentar"
            }
            codigo = normal.first
            resposta = normal.second
        }
        ultimoAceitas = resposta.optJSONArray("aceitas") ?: JSONArray()
        return when (codigo) {
            200 -> "ok"
            400, 401 -> "descartar"
            429 -> {
                LimitesCelular.registrar429(contexto, ultimoRetryAfterS)
                "bloqueado"
            }
            else -> "tentar"
        }
    }

    private fun temMedicaoPrioritaria(corpo: JSONObject): Boolean {
        val medicoes = corpo.optJSONArray("medicoes") ?: return false
        for (i in 0 until medicoes.length()) {
            if (medicoes.optJSONObject(i)?.optBoolean("prioritario") == true) return true
        }
        return false
    }
}
