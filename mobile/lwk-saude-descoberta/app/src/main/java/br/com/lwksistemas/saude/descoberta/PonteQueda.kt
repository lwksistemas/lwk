package br.com.lwksistemas.saude.descoberta

import android.content.Context
import android.os.Build
import android.util.Log
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.OutOfQuotaPolicy
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.google.android.gms.tasks.Tasks
import com.google.android.gms.wearable.Wearable
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.time.Instant
import java.util.concurrent.TimeUnit

/**
 * Queda recebida do relógio pelo Bluetooth. O celular entrega ao LWK pela internet dele
 * (Wi-Fi ou rede móvel), com o mesmo id. O servidor não avisa de novo se o relógio também enviar.
 */
object PonteQueda {
    const val CAMINHO = "/lwk-saude/queda"
    private const val CAMINHO_OK = "/lwk-saude/queda-ok"
    private const val API = "https://api.lwksistemas.com.br"
    private const val PREFS = "ponte_queda"
    private val ID = Regex("^[A-Za-z0-9_.:-]{6,64}$")
    private val LOJA = Regex("^[A-Za-z0-9_-]{1,64}$")

    fun receber(c: Context, dados: ByteArray, origem: String) {
        val json = runCatching { JSONObject(String(dados, Charsets.UTF_8)) }.getOrNull() ?: return
        val evento = json.optJSONObject("evento") ?: return
        val id = evento.optString("id")
        val api = json.optString("api").trimEnd('/')
        val loja = json.optString("loja")
        val token = json.optString("token")
        if (api != API || !LOJA.matches(loja) || token.length !in 20..200) return
        if (evento.optString("tipo") != "queda" || !ID.matches(id)) return
        val comLocal = evento.optJSONObject("localizacao")?.let { it.has("latitude") && it.has("longitude") } == true
        if (!comLocal) evento.remove("localizacao")
        if (jaEnviado(c, id, comLocal)) {
            confirmar(c, origem, id, comLocal)
            return
        }
        // A confirmação ao relógio só sai depois que o servidor aceitar. Até lá o relógio tenta de novo.
        json.put("origem", origem)
        FilaQueda(c).adicionar(json)
        PonteQuedaWorker.agora(c)
        Log.i("LWKPonte", "queda $id local=$comLocal")
    }

    internal fun confirmar(c: Context, origem: String, id: String, comLocal: Boolean) {
        if (origem.isBlank()) return
        val corpo = JSONObject().put("id", id).put("local", comLocal).toString().toByteArray(Charsets.UTF_8)
        Thread {
            runCatching {
                Tasks.await(Wearable.getMessageClient(c).sendMessage(origem, CAMINHO_OK, corpo), 8, TimeUnit.SECONDS)
            }
        }.start()
    }

    private fun chave(id: String, comLocal: Boolean) = if (comLocal) "$id+local" else id

    private fun jaEnviado(c: Context, id: String, comLocal: Boolean) =
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getStringSet("enviados", emptySet()).orEmpty().contains(chave(id, comLocal))

    fun marcarEnviado(c: Context, id: String, comLocal: Boolean) {
        val prefs = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val atual = prefs.getStringSet("enviados", emptySet()).orEmpty().toMutableSet()
        atual.add(chave(id, comLocal))
        prefs.edit().putStringSet("enviados", atual).commit()
    }
}

/** Fila da queda até o LWK responder. O arquivo fica só no app e sai depois do envio. */
class FilaQueda(contexto: Context) {
    private val arquivo = File(contexto.filesDir, "fila_queda.jsonl")

    fun adicionar(item: JSONObject) = synchronized(TRAVA) {
        val id = item.optJSONObject("evento")?.optString("id").orEmpty()
        val comLocal = item.optJSONObject("evento")?.has("localizacao") == true
        val linhas = ler().filterNot { linha ->
            val evento = runCatching { JSONObject(linha).optJSONObject("evento") }.getOrNull()
            evento?.optString("id") == id && (evento.has("localizacao") == comLocal)
        }
        arquivo.writeText((linhas + item.toString()).takeLast(MAXIMO).joinToString("\n", postfix = "\n"))
    }

    fun linhas(): List<String> = synchronized(TRAVA) { ler() }

    fun remover(linha: String) = synchronized(TRAVA) {
        val resto = ler().filterNot { it == linha }
        if (resto.isEmpty()) arquivo.delete() else arquivo.writeText(resto.joinToString("\n", postfix = "\n"))
    }

    private fun ler(): List<String> = if (arquivo.exists()) arquivo.readLines().filter { it.isNotBlank() } else emptyList()

    companion object {
        private val TRAVA = Any()
        private const val MAXIMO = 30
    }
}

/** Medições e posição do relógio quando ele está sem internet. O celular entrega pela rede dele. */
object PonteEnvio {
    const val CAMINHO = "/lwk-saude/envio"
    private const val CAMINHO_OK = "/lwk-saude/envio-ok"

    fun receber(c: Context, dados: ByteArray, origem: String) {
        val json = runCatching { JSONObject(String(dados, Charsets.UTF_8)) }.getOrNull() ?: return
        val corpo = json.optJSONObject("corpo") ?: return
        val id = json.optString("id")
        val api = json.optString("api").trimEnd('/')
        val loja = json.optString("loja")
        val token = json.optString("token")
        if (api != "https://api.lwksistemas.com.br" || loja.isBlank() || token.length !in 20..200 || id.isBlank()) return
        val rede = corpo.optJSONObject("rede") ?: JSONObject()
        corpo.put("rede", rede.put("rota", "bluetooth"))
        // Preserva o horário original do relógio. O celular só acrescenta os próprios horários.
        if (!corpo.has("relogio_enviado_em")) {
            corpo.put("relogio_enviado_em", corpo.optString("enviado_em"))
        }
        corpo.put("celular_recebido_em", Instant.now().toString())
        json.put("origem", origem)
        FilaQuedaArquivo(c, "fila_ponte_envio.jsonl").adicionar(id, json)
        PonteEnvioWorker.agora(c)
        Log.i("LWKPonte", "envio $id")
    }

    internal fun confirmar(c: Context, origem: String, id: String, aceitas: JSONArray = ApiLwk.ultimoAceitas) {
        if (origem.isBlank() || id.isBlank()) return
        val corpo = JSONObject().put("id", id).put("aceitas", aceitas).toString().toByteArray(Charsets.UTF_8)
        Thread {
            runCatching {
                Tasks.await(Wearable.getMessageClient(c).sendMessage(origem, CAMINHO_OK, corpo), 8, TimeUnit.SECONDS)
            }
        }.start()
    }
}

class FilaQuedaArquivo(contexto: Context, nome: String) {
    private val arquivo = File(contexto.filesDir, nome)

    fun adicionar(id: String, item: JSONObject) = synchronized(TRAVA) {
        val linhas = ler().filterNot { it.contains("\"id\":\"$id\"") }
        arquivo.writeText((linhas + item.toString()).takeLast(20).joinToString("\n", postfix = "\n"))
    }

    fun linhas(): List<String> = synchronized(TRAVA) { ler() }

    fun remover(linha: String) = synchronized(TRAVA) {
        val resto = ler().filterNot { it == linha }
        if (resto.isEmpty()) arquivo.delete() else arquivo.writeText(resto.joinToString("\n", postfix = "\n"))
    }

    private fun ler(): List<String> = if (arquivo.exists()) arquivo.readLines().filter { it.isNotBlank() } else emptyList()

    companion object {
        private val TRAVA = Any()
    }
}

class PonteEnvioWorker(contexto: Context, parametros: WorkerParameters) : CoroutineWorker(contexto, parametros) {
    override suspend fun doWork(): Result {
        val c = applicationContext
        val fila = FilaQuedaArquivo(c, "fila_ponte_envio.jsonl")
        var tentar = false
        for (linha in fila.linhas()) {
            val json = runCatching { JSONObject(linha) }.getOrNull()
            val corpo = json?.optJSONObject("corpo")
            if (json == null || corpo == null) {
                fila.remover(linha)
                continue
            }
            corpo.put("celular_encaminhado_em", Instant.now().toString())
            val resultado = runCatching {
                ApiLwk.medicoesDoRelogio(c, json.optString("api"), json.optString("loja"), json.optString("token"), corpo)
            }.getOrDefault("tentar")
            when (resultado) {
                "ok", "descartar" -> {
                    fila.remover(linha)
                    if (resultado == "ok") PonteEnvio.confirmar(c, json.optString("origem"), json.optString("id"))
                    Log.i("LWKPonte", "envio ${json.optString("id")} $resultado")
                }
                "bloqueado" -> {
                    PonteEnvioWorker.aposLimite(c, LimitesCelular.restanteS(c).coerceAtLeast(ApiLwk.ultimoRetryAfterS))
                    return Result.success()
                }
                else -> tentar = true
            }
        }
        return if (tentar) Result.retry() else Result.success()
    }

    companion object {
        fun agora(c: Context) {
            val pedido = OneTimeWorkRequestBuilder<PonteEnvioWorker>()
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                .setBackoffCriteria(BackoffPolicy.LINEAR, 10, TimeUnit.SECONDS)
            if (Build.VERSION.SDK_INT >= 31) pedido.setExpedited(OutOfQuotaPolicy.RUN_AS_NON_EXPEDITED_WORK_REQUEST)
            WorkManager.getInstance(c).enqueueUniqueWork(
                "lwk-saude-ponte-envio",
                ExistingWorkPolicy.APPEND_OR_REPLACE,
                pedido.build(),
            )
        }

        fun aposLimite(c: Context, retryAfterS: Int) {
            val esperaS = retryAfterS.coerceAtLeast(60).coerceAtMost(3600).toLong()
            WorkManager.getInstance(c).enqueueUniqueWork(
                "lwk-saude-ponte-envio-apos-limite",
                ExistingWorkPolicy.REPLACE,
                OneTimeWorkRequestBuilder<PonteEnvioWorker>()
                    .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                    .setInitialDelay(esperaS, TimeUnit.SECONDS)
                    .build(),
            )
        }
    }
}

class PonteQuedaWorker(contexto: Context, parametros: WorkerParameters) : CoroutineWorker(contexto, parametros) {
    override suspend fun doWork(): Result {
        val c = applicationContext
        val fila = FilaQueda(c)
        var tentar = false
        for (linha in fila.linhas()) {
            val json = runCatching { JSONObject(linha) }.getOrNull()
            val evento = json?.optJSONObject("evento")
            if (json == null || evento == null) {
                fila.remover(linha)
                continue
            }
            val comLocal = evento.has("localizacao")
            val corpo = JSONObject(evento.toString())
                .put("enviado_em", Instant.now().toString())
                .put("rota_envio", "bluetooth")
            val resultado = runCatching {
                ApiLwk.eventoDoRelogio(json.optString("api"), json.optString("loja"), json.optString("token"), corpo)
            }.getOrDefault("tentar")
            when (resultado) {
                "ok", "descartar" -> {
                    if (resultado == "ok") PonteQueda.marcarEnviado(c, evento.optString("id"), comLocal)
                    fila.remover(linha)
                    PonteQueda.confirmar(c, json.optString("origem"), evento.optString("id"), comLocal)
                    if (resultado == "ok") Log.i("LWKPonte", "enviada ${evento.optString("id")} local=$comLocal")
                }
                else -> tentar = true
            }
        }
        return if (tentar) Result.retry() else Result.success()
    }

    companion object {
        fun agora(c: Context) {
            val pedido = OneTimeWorkRequestBuilder<PonteQuedaWorker>()
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                .setBackoffCriteria(BackoffPolicy.LINEAR, 10, TimeUnit.SECONDS)
            if (Build.VERSION.SDK_INT >= 31) pedido.setExpedited(OutOfQuotaPolicy.RUN_AS_NON_EXPEDITED_WORK_REQUEST)
            WorkManager.getInstance(c).enqueueUniqueWork(
                "lwk-saude-ponte-queda",
                ExistingWorkPolicy.APPEND_OR_REPLACE,
                pedido.build(),
            )
        }
    }
}
