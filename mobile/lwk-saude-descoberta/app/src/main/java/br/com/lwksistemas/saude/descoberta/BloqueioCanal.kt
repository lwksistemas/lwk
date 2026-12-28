package br.com.lwksistemas.saude.descoberta

import android.content.Context
import com.google.android.gms.tasks.Tasks
import com.google.android.gms.wearable.Wearable
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/** Relógio e celular usam o mesmo token. O bloqueio do canal normal é compartilhado pelo Bluetooth. */
object BloqueioCanal {
    const val CAMINHO = "/lwk-saude/bloqueio"

    fun avisarRelogio(c: Context, retryAfterS: Int) {
        val corpo = JSONObject()
            .put("retry_after_s", retryAfterS.coerceAtLeast(60))
            .put("canal", "normal")
            .toString()
            .toByteArray(Charsets.UTF_8)
        Thread {
            val nos = runCatching {
                Tasks.await(Wearable.getNodeClient(c).connectedNodes, 8, TimeUnit.SECONDS)
            }.getOrNull().orEmpty()
            nos.forEach { no ->
                runCatching {
                    Tasks.await(Wearable.getMessageClient(c).sendMessage(no.id, CAMINHO, corpo), 8, TimeUnit.SECONDS)
                }
            }
        }.start()
    }
}
