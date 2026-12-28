package br.com.lwksistemas.saude.descoberta

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/**
 * Confirmação persistida dos registros aceitos pelo servidor.
 * Sobrevive a reinício: o mesmo tipo:chave não volta a ser enviado.
 */
object ConfirmacaoFila {
    private const val ARQUIVO = "confirmacao_aceitas.json"
    private const val MAXIMO = 4_000
    private val TRAVA = Any()

    private fun arquivo(c: Context) = File(c.filesDir, ARQUIVO)

    fun gravar(c: Context, aceitas: Collection<String>) {
        if (aceitas.isEmpty()) return
        synchronized(TRAVA) {
            val atuais = ler(c).toMutableList()
            for (id in aceitas) {
                if (id.isNotBlank() && id !in atuais) atuais += id
            }
            val manter = if (atuais.size > MAXIMO) atuais.takeLast(MAXIMO) else atuais
            val tmp = File(c.filesDir, "$ARQUIVO.tmp")
            tmp.writeText(JSONArray(manter).toString())
            if (!tmp.renameTo(arquivo(c))) {
                arquivo(c).writeText(tmp.readText())
                tmp.delete()
            }
            c.getSharedPreferences("fila_relogio", Context.MODE_PRIVATE)
                .edit().putString("ultima_confirmacao_em", java.time.Instant.now().toString()).apply()
        }
    }

    fun jaAceita(c: Context, tipo: String, chave: String): Boolean {
        if (tipo.isBlank() || chave.isBlank()) return false
        return "$tipo:$chave" in ler(c)
    }

    fun idsGravados(c: Context): Set<String> = ler(c).toSet()

    fun ids(resposta: JSONObject): List<String> {
        val array = resposta.optJSONArray("aceitas") ?: return emptyList()
        return (0 until array.length()).mapNotNull { i -> array.optString(i).takeIf { it.isNotBlank() } }
    }

    fun aplicar(c: Context, resposta: JSONObject) {
        val aceitas = ids(resposta)
        if (aceitas.isEmpty()) return
        gravar(c, aceitas)
        FilaRelogio(c).removerChaves(aceitas)
        FilaRelogio(c, FilaRelogio.FILA_PRIORIDADE).removerChaves(aceitas)
    }

    private fun ler(c: Context): List<String> {
        val texto = runCatching { arquivo(c).readText() }.getOrNull().orEmpty()
        val array = runCatching { JSONArray(texto) }.getOrNull() ?: return emptyList()
        return (0 until array.length()).mapNotNull { i -> array.optString(i).takeIf { it.isNotBlank() } }
    }
}
