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
import com.google.android.gms.wearable.Wearable
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.time.Instant
import java.util.UUID
import java.util.concurrent.TimeUnit

/**
 * Com o relógio sem internet, medições e posição vão pelo app do celular.
 * O relógio continua tentando direto quando a rede dele volta. O servidor ignora medição repetida.
 */
object PonteEnvio {
    const val CAMINHO = "/lwk-saude/envio"
    const val CAMINHO_OK = "/lwk-saude/envio-ok"
    private const val FILA_POS = "fila_ponte_posicoes.jsonl"
    private const val LOTE = "ponte_envio_lote.json"
    private const val PREFS = "ponte_envio"

    fun pedir(c: Context, posicoes: JSONArray?) {
        if (posicoes != null && posicoes.length() > 0) {
            val novas = ApiRelogio.posicoesNovas(c, posicoes)
            val itens = (0 until novas.length()).mapNotNull { i -> novas.optJSONObject(i) }
            if (itens.isNotEmpty()) FilaRelogio(c, FILA_POS).adicionar(itens)
        }
        val pedido = OneTimeWorkRequestBuilder<PonteEnvioWorker>()
            .setBackoffCriteria(BackoffPolicy.LINEAR, 10, TimeUnit.SECONDS)
        if (Build.VERSION.SDK_INT >= 31) pedido.setExpedited(OutOfQuotaPolicy.RUN_AS_NON_EXPEDITED_WORK_REQUEST)
        WorkManager.getInstance(c).enqueueUniqueWork("lwk-saude-ponte-envio", ExistingWorkPolicy.REPLACE, pedido.build())
    }

    fun confirmar(c: Context, id: String, aceitas: JSONArray? = null) {
        if (id.isBlank() || id != prefs(c).getString("id", "")) return
        val lote = runCatching { JSONObject(File(c.filesDir, LOTE).readText()) }.getOrNull() ?: return
        fun textos(array: JSONArray?) = (0 until (array?.length() ?: 0)).mapNotNull { i ->
            array?.optString(i)?.takeIf { it.isNotBlank() }
        }
        val ids = textos(aceitas)
        if (ids.isNotEmpty()) {
            ConfirmacaoFila.gravar(c, ids)
            FilaRelogio(c).removerChaves(ids)
            FilaRelogio(c, FilaRelogio.FILA_PRIORIDADE).removerChaves(ids)
        } else {
            val med = textos(lote.optJSONArray("medicoes"))
            FilaRelogio(c).removerIguais(med)
        }
        val pos = textos(lote.optJSONArray("posicoes"))
        FilaRelogio(c, FILA_POS).removerIguais(pos)
        File(c.filesDir, LOTE).delete()
        prefs(c).edit().remove("id").commit()
        Diario.registrar(c, "ponte_envio_ok", id)
    }

    internal fun loteAtual(c: Context) = prefs(c).getString("id", "").orEmpty()

    internal fun guardarLote(c: Context, id: String, medicoes: List<String>, posicoes: List<String>) {
        val json = JSONObject()
            .put("medicoes", JSONArray(medicoes))
            .put("posicoes", JSONArray(posicoes))
        File(c.filesDir, LOTE).writeText(json.toString())
        prefs(c).edit().putString("id", id).commit()
    }

    private fun prefs(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
}

class PonteEnvioWorker(contexto: Context, parametros: WorkerParameters) : CoroutineWorker(contexto, parametros) {
    override suspend fun doWork(): Result {
        val c = applicationContext
        val conta = Contas.ler(c) ?: return Result.success()
        FilaMigracao.aplicar(c)
        if (PonteEnvio.loteAtual(c).isNotEmpty()) {
            reenviar(c, conta)
            return Result.retry()
        }
        val medicoes = FilaRelogio(c).pendentes(40)
        val posicoes = FilaRelogio(c, "fila_ponte_posicoes.jsonl").primeiras(5)
        // Diagnóstico segue mesmo sem medição ou posição: o painel precisa do estado do relógio.
        if (!temCelular(c)) {
            Diario.registrar(c, "ponte_envio_sem_celular", detalhe = "med ${medicoes.size} pos ${posicoes.size}")
            return Result.retry()
        }
        val id = UUID.randomUUID().toString()
        val envelope = envelope(c, conta, id, medicoes, posicoes) ?: return Result.success()
        if (!enviarNos(c, envelope)) return Result.retry()
        PonteEnvio.guardarLote(c, id, medicoes, posicoes)
        Diario.registrar(c, "ponte_envio", id, "med ${medicoes.size} pos ${posicoes.size}")
        return Result.retry()
    }

    private fun reenviar(c: Context, conta: ContaRelogio) {
        val lote = runCatching { JSONObject(java.io.File(c.filesDir, "ponte_envio_lote.json").readText()) }.getOrNull() ?: return
        val id = PonteEnvio.loteAtual(c)
        val medicoes = jsonLista(lote.optJSONArray("medicoes"))
        val posicoes = jsonLista(lote.optJSONArray("posicoes"))
        if (id.isBlank()) return
        val envelope = envelope(c, conta, id, medicoes, posicoes) ?: return
        enviarNos(c, envelope)
    }

    private fun temCelular(c: Context) = runCatching {
        Tasks.await(Wearable.getNodeClient(c).connectedNodes, 8, TimeUnit.SECONDS).isNotEmpty()
    }.getOrDefault(false)

    private fun jsonLista(array: JSONArray?): List<String> =
        (0 until (array?.length() ?: 0)).mapNotNull { array?.optString(it)?.takeIf { s -> s.isNotBlank() } }

    private fun envelope(c: Context, conta: ContaRelogio, id: String, medicoes: List<String>, posicoes: List<String>): ByteArray? {
        val bytes = JSONObject()
            .put("api", conta.api)
            .put("loja", conta.loja)
            .put("token", conta.token)
            .put("id", id)
            .put("corpo", corpo(c, medicoes, posicoes))
            .toString()
            .toByteArray(Charsets.UTF_8)
        return bytes.takeIf { it.size <= 60_000 }
    }

    private fun enviarNos(c: Context, envelope: ByteArray): Boolean {
        val nos = runCatching { Tasks.await(Wearable.getNodeClient(c).connectedNodes, 8, TimeUnit.SECONDS) }.getOrNull().orEmpty()
        return nos.any { no ->
            runCatching {
                Tasks.await(Wearable.getMessageClient(c).sendMessage(no.id, PonteEnvio.CAMINHO, envelope), 8, TimeUnit.SECONDS)
                true
            }.getOrDefault(false)
        }
    }

    private fun corpo(c: Context, medicoes: List<String>, posicoes: List<String>): JSONObject {
        val lista = JSONArray()
        var prioritario = false
        medicoes.forEach { linha ->
            runCatching { JSONObject(linha) }.getOrNull()?.let {
                it.put("rota_envio", "bluetooth")
                lista.put(it)
                if (it.optBoolean("prioritario")) prioritario = true
            }
        }
        val locais = JSONArray()
        posicoes.forEach { linha -> runCatching { JSONObject(linha) }.getOrNull()?.let { locais.put(it) } }
        val rede = redeParaEnvio(c, Estado.semConexaoDesde(c)).put("rota", "bluetooth")
        val agora = Instant.now().toString()
        return JSONObject()
            .put("medicoes", lista)
            .put("versao_app", BuildConfig.VERSION_NAME)
            .put("version_code", BuildConfig.VERSION_CODE)
            .put("fabricante", android.os.Build.MANUFACTURER)
            .put("sistema", "Wear OS ${android.os.Build.VERSION.RELEASE}")
            .put("aparelho", modeloRelogio())
            .put("modelo", android.os.Build.MODEL)
            .put("enviado_em", agora)
            .put("transmitido_em", agora)
            .put("permissoes", JSONObject().put("localizacao", Permissoes.localizacaoCompleta(c)))
            .put("diagnostico_fc", DiagnosticoFc.paraEnvio(c))
            .put("rede", rede)
            .put("prioritario", prioritario)
            .apply {
                bateriaParaEnvio(c, comPulso = true)?.let { put("bateria", JSONObject().put("relogio", it)) }
                if (locais.length() > 0) put("localizacoes", locais)
                ConfigLocal.confirmacao(c)?.let { put("config_localizacao", it) }
                LimitesRelogio.confirmacao(c)?.let { put("confirmacao_limites", it) }
            }
    }
}
