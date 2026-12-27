package br.com.lwksistemas.saude.descoberta

import android.content.Context
import android.net.Uri
import org.json.JSONObject

/** Conta LWK Saúde à qual este celular está pareado. Fica em preferências privadas do app (sem backup). */
data class Conta(val api: String, val loja: String, val token: String, val pessoa: String, val nomeConta: String)

/** Conteúdo do QR gerado no painel: {"lwksaude":1,"api":"https://…","loja":"…","codigo":"…"}. */
data class ConviteQr(val api: String, val loja: String, val codigo: String)

object Contas {
    private const val PREFS = "conta_lwk"

    fun atual(contexto: Context): Conta? {
        val p = contexto.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val token = p.getString("token", null) ?: return null
        return Conta(
            api = p.getString("api", null) ?: return null,
            loja = p.getString("loja", null) ?: return null,
            token = token,
            pessoa = p.getString("pessoa", "") ?: "",
            nomeConta = p.getString("conta", "") ?: "",
        )
    }

    fun salvar(contexto: Context, conta: Conta) {
        contexto.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putString("api", conta.api)
            .putString("loja", conta.loja)
            .putString("token", conta.token)
            .putString("pessoa", conta.pessoa)
            .putString("conta", conta.nomeConta)
            .apply()
    }

    fun limpar(contexto: Context) {
        contexto.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().clear().apply()
    }

    /**
     * Só aceita QR do LWK com API https em lwksistemas.com.br.
     * Um QR falso não consegue mandar os dados de saúde para outro servidor.
     */
    fun lerConvite(texto: String): ConviteQr? {
        val json = runCatching { JSONObject(texto) }.getOrNull() ?: return null
        if (json.optInt("lwksaude") != 1) return null
        val api = json.optString("api").trimEnd('/')
        val loja = json.optString("loja")
        val codigo = json.optString("codigo")
        val uri = runCatching { Uri.parse(api) }.getOrNull() ?: return null
        val host = uri.host?.lowercase() ?: return null
        val hostLwk = host == "lwksistemas.com.br" || host.endsWith(".lwksistemas.com.br")
        if (uri.scheme != "https" || !hostLwk || uri.port != -1) return null
        if (loja.isBlank() || loja.length > 60 || !loja.all { it.isLetterOrDigit() || it == '-' || it == '_' }) return null
        if (codigo.isBlank() || codigo.length > 64) return null
        return ConviteQr("https://$host", loja, codigo)
    }
}
