package br.com.lwksistemas.saude.descoberta

import android.content.Context
import android.os.Build
import androidx.work.BackoffPolicy
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.OutOfQuotaPolicy
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.google.android.gms.tasks.Tasks
import com.google.android.gms.wearable.MessageEvent
import com.google.android.gms.wearable.Wearable
import com.google.android.gms.wearable.WearableListenerService
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/**
 * Redundância da queda: o relógio continua enviando sozinho quando tem internet.
 * Ao mesmo tempo entrega o mesmo evento (mesmo id) ao app LWK Saúde do celular, pelo Bluetooth.
 * O celular usa a internet dele (Wi-Fi ou rede móvel). Sem celular por perto, só o relógio envia.
 * O servidor não repete o alerta.
 */
object PonteQueda {
    const val CAMINHO = "/lwk-saude/queda"
    const val CAMINHO_OK = "/lwk-saude/queda-ok"
    private const val PREFS = "ponte_queda"
    private const val ENTREGUES = "entregues"
    private const val COM_LOCAL = "com_local"
    private const val TENTATIVAS = "tentativas_local"
    private val ID = Regex("^[A-Za-z0-9_.:-]{6,64}$")

    fun idValido(id: String) = ID.matches(id)

    fun pedir(c: Context) {
        val pedido = OneTimeWorkRequestBuilder<PonteQuedaWorker>()
            .setBackoffCriteria(BackoffPolicy.LINEAR, 10, TimeUnit.SECONDS)
        if (Build.VERSION.SDK_INT >= 31) pedido.setExpedited(OutOfQuotaPolicy.RUN_AS_NON_EXPEDITED_WORK_REQUEST)
        WorkManager.getInstance(c).enqueueUniqueWork(
            "lwk-saude-ponte-queda",
            ExistingWorkPolicy.REPLACE,
            pedido.build(),
        )
    }

    fun marcar(c: Context, id: String, comLocal: Boolean) {
        if (!ID.matches(id)) return
        val prefs = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val entregues = prefs.getStringSet(ENTREGUES, emptySet()).orEmpty().toMutableSet()
        entregues.add(id)
        val editor = prefs.edit().putStringSet(ENTREGUES, entregues)
        if (comLocal) {
            val locais = prefs.getStringSet(COM_LOCAL, emptySet()).orEmpty().toMutableSet()
            locais.add(id)
            editor.putStringSet(COM_LOCAL, locais)
        }
        editor.commit()
        Diario.registrar(c, if (comLocal) "ponte_local" else "ponte_celular", id)
    }

    internal fun entregue(c: Context, id: String) =
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getStringSet(ENTREGUES, emptySet()).orEmpty().contains(id)

    internal fun comLocal(c: Context, id: String) =
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getStringSet(COM_LOCAL, emptySet()).orEmpty().contains(id)

    internal fun tentativas(c: Context, id: String): Int =
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getStringSet(TENTATIVAS, emptySet()).orEmpty()
            .firstOrNull { it.startsWith("$id:") }?.substringAfter(':')?.toIntOrNull() ?: 0

    internal fun somarTentativa(c: Context, id: String) {
        val prefs = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val atual = prefs.getStringSet(TENTATIVAS, emptySet()).orEmpty().filterNot { it.startsWith("$id:") }.toMutableSet()
        atual.add("$id:${tentativas(c, id) + 1}")
        prefs.edit().putStringSet(TENTATIVAS, atual).commit()
    }

    /** Esquece marcas de eventos que o relógio já entregou sozinho (saíram da fila). */
    internal fun limparForaDaFila(c: Context, ids: Set<String>) {
        val prefs = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        fun manter(chave: String, prefixo: Boolean) =
            prefs.getStringSet(chave, emptySet()).orEmpty().filter { item ->
                val id = if (prefixo) item.substringBefore(':') else item
                id in ids
            }.toSet()
        prefs.edit()
            .putStringSet(ENTREGUES, manter(ENTREGUES, false))
            .putStringSet(COM_LOCAL, manter(COM_LOCAL, false))
            .putStringSet(TENTATIVAS, manter(TENTATIVAS, true))
            .commit()
    }
}

/** O celular confirma que gravou a queda. Sem isso o relógio tenta de novo. */
class PonteAckService : WearableListenerService() {
    override fun onMessageReceived(evento: MessageEvent) {
        val json = runCatching { JSONObject(String(evento.data, Charsets.UTF_8)) }.getOrNull() ?: return
        when (evento.path) {
            PonteQueda.CAMINHO_OK -> PonteQueda.marcar(this, json.optString("id"), json.optBoolean("local"))
            PonteEnvio.CAMINHO_OK -> PonteEnvio.confirmar(this, json.optString("id"), json.optJSONArray("aceitas"))
            BloqueioCanal.CAMINHO -> LimitesRelogio.aplicarRemoto(this, json.optInt("retry_after_s", 60))
        }
    }
}

class PonteQuedaWorker(contexto: Context, parametros: WorkerParameters) : CoroutineWorker(contexto, parametros) {
    override suspend fun doWork(): Result {
        val c = applicationContext
        val conta = Contas.ler(c) ?: return Result.success()
        val eventos = FilaRelogio(c, EventoWorker.FILA_EVENTOS).primeiras(20).mapNotNull { linha ->
            runCatching { JSONObject(linha) }.getOrNull()?.takeIf {
                it.optString("tipo") == "queda" && PonteQueda.idValido(it.optString("id"))
            }
        }
        PonteQueda.limparForaDaFila(c, eventos.map { it.optString("id") }.toSet())
        if (eventos.isEmpty()) return Result.success()
        val pendentes = eventos.filter { !PonteQueda.entregue(c, it.optString("id")) }
        if (pendentes.isNotEmpty()) {
            if (!temCelular(c)) {
                Diario.registrar(c, "ponte_sem_celular", detalhe = "fila ${pendentes.size}")
                return Result.retry()
            }
            pendentes.forEach { enviar(c, conta, it, null) }
            // O celular confirma só depois que o servidor aceita. Sem isso, tenta de novo.
            if (pendentes.any { !PonteQueda.entregue(c, it.optString("id")) }) return Result.retry()
        }
        val semLocal = eventos.filter {
            val id = it.optString("id")
            PonteQueda.entregue(c, id) && !PonteQueda.comLocal(c, id) && PonteQueda.tentativas(c, id) < MAX_LOCAL
        }
        if (semLocal.isEmpty() || !Estado.localizacaoLigada(c)) return Result.success()
        val posicao = lerPosicao(c)
        if (posicao == null) {
            semLocal.forEach { PonteQueda.somarTentativa(c, it.optString("id")) }
            return if (semLocal.any { PonteQueda.tentativas(c, it.optString("id")) < MAX_LOCAL }) Result.retry() else Result.success()
        }
        if (!temCelular(c)) return Result.retry()
        semLocal.forEach { enviar(c, conta, it, posicao) }
        return if (semLocal.any { !PonteQueda.comLocal(c, it.optString("id")) }) Result.retry() else Result.success()
    }

    private fun temCelular(c: Context): Boolean = runCatching {
        Tasks.await(Wearable.getNodeClient(c).connectedNodes, 8, TimeUnit.SECONDS).isNotEmpty()
    }.getOrDefault(false)

    /** Entrega o evento aos celulares conectados. Não grava o identificador do relógio no diário. */
    private fun enviar(c: Context, conta: ContaRelogio, evento: JSONObject, posicao: JSONObject?) {
        val copia = JSONObject(evento.toString()).apply { remove("tentativas_local") }
        if (posicao != null) copia.put("localizacao", posicao)
        val corpo = JSONObject()
            .put("api", conta.api)
            .put("loja", conta.loja)
            .put("token", conta.token)
            .put("evento", copia)
            .toString()
            .toByteArray(Charsets.UTF_8)
        if (corpo.size > 8_000) return
        val nos = runCatching { Tasks.await(Wearable.getNodeClient(c).connectedNodes, 8, TimeUnit.SECONDS) }.getOrNull() ?: return
        for (no in nos) {
            runCatching {
                Tasks.await(Wearable.getMessageClient(c).sendMessage(no.id, PonteQueda.CAMINHO, corpo), 8, TimeUnit.SECONDS)
            }
        }
    }

    companion object {
        private const val MAX_LOCAL = 5
    }
}
