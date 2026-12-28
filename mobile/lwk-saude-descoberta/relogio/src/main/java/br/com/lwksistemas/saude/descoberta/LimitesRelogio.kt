package br.com.lwksistemas.saude.descoberta

import android.content.Context
import org.json.JSONObject
import java.time.Instant

/**
 * Últimos limites válidos da pessoa pareada. Sem limites, o relógio não inventa valor clínico
 * e não trata a medição como normal.
 */
object LimitesRelogio {
    private const val ARQUIVO = "limites_relogio"
    const val INTERVALO_SEM_LIMITES_MS = 60_000L

    private fun p(c: Context) = c.getSharedPreferences(ARQUIVO, Context.MODE_PRIVATE)

    fun limpar(c: Context) = p(c).edit().clear().apply()

    fun conhecidos(c: Context): Boolean {
        val conta = Contas.ler(c) ?: return false
        if (p(c).getString("loja", "") != conta.loja) return false
        if (conta.pessoaId > 0 && p(c).getInt("pessoa_id", 0) != conta.pessoaId) return false
        if (conta.pessoaId <= 0 && p(c).getString("pessoa", "") != conta.pessoa) return false
        return p(c).getInt("fc_maxima", 0) > 0 && p(c).getInt("fc_minima", 0) > 0
    }

    fun maxima(c: Context) = if (conhecidos(c)) p(c).getInt("fc_maxima", 0) else 0
    fun minima(c: Context) = if (conhecidos(c)) p(c).getInt("fc_minima", 0) else 0
    fun versao(c: Context) = p(c).getString("versao", "") ?: ""
    fun alteradoEm(c: Context) = p(c).getString("alterado_em", "") ?: ""
    fun recebidoEm(c: Context) = p(c).getString("recebido_em", "") ?: ""
    fun aplicadoEm(c: Context) = p(c).getString("aplicado_em", "") ?: ""

    /** Aplica só se for da pessoa/conta atuais e não for mais antiga que a já gravada. */
    fun aplicar(c: Context, limites: JSONObject?): Boolean {
        if (limites == null) return false
        val conta = Contas.ler(c) ?: return false
        val pessoaId = limites.optInt("pessoa_id", 0)
        if (pessoaId > 0 && conta.pessoaId > 0 && pessoaId != conta.pessoaId) return false
        val maxima = limites.optInt("fc_maxima", 0)
        val minima = limites.optInt("fc_minima", 0)
        if (maxima <= 0 || minima <= 0) return false
        val versao = limites.optString("versao").ifBlank { limites.optString("alterado_em") }
        val alterado = limites.optString("alterado_em")
        val atualAlterado = alteradoEm(c)
        if (conhecidos(c) && atualAlterado.isNotBlank() && alterado.isNotBlank() && alterado < atualAlterado) return false
        val agora = Instant.now().toString()
        EnergiaRelogio.guardarNiveis(c, limites.optJSONArray("bateria"))
        p(c).edit()
            .putString("loja", conta.loja)
            .putInt("pessoa_id", if (pessoaId > 0) pessoaId else conta.pessoaId)
            .putString("pessoa", conta.pessoa)
            .putInt("fc_maxima", maxima)
            .putInt("fc_minima", minima)
            .putString("versao", versao)
            .putString("alterado_em", limites.optString("alterado_em").ifBlank { versao })
            .putString("recebido_em", agora)
            .putString("aplicado_em", agora)
            .apply()
        return true
    }

    fun confirmacao(c: Context): JSONObject? {
        if (!conhecidos(c)) return null
        return JSONObject()
            .put("pessoa_id", p(c).getInt("pessoa_id", 0))
            .put("fc_minima", minima(c))
            .put("fc_maxima", maxima(c))
            .put("versao", versao(c))
            .put("alterado_em", alteradoEm(c))
            .put("recebido_em", recebidoEm(c))
            .put("aplicado_em", aplicadoEm(c))
    }

    fun registrar429(c: Context, retryAfterS: Int) {
        val prefs = p(c)
        val espera = retryAfterS.coerceAtLeast(60)
        prefs.edit()
            .putString("ultimo_429_em", Instant.now().toString())
            .putInt("bloqueios_recentes", prefs.getInt("bloqueios_recentes", 0) + 1)
            .putInt("retry_after_s", retryAfterS.coerceAtLeast(0))
            .putLong("bloqueado_ate_ms", System.currentTimeMillis() + espera * 1000L)
            .apply()
        BloqueioCanal.avisarCelular(c, espera)
    }

    /** Bloqueio recebido do celular, no mesmo token. Não reduz um bloqueio já maior. */
    fun aplicarRemoto(c: Context, retryAfterS: Int) {
        val espera = retryAfterS.coerceAtLeast(60)
        val ate = System.currentTimeMillis() + espera * 1000L
        val atual = p(c).getLong("bloqueado_ate_ms", 0L)
        if (ate <= atual) return
        p(c).edit()
            .putInt("retry_after_s", retryAfterS.coerceAtLeast(0))
            .putLong("bloqueado_ate_ms", ate)
            .apply()
    }

    fun bloqueado(c: Context) = System.currentTimeMillis() < p(c).getLong("bloqueado_ate_ms", 0L)

    fun restanteBloqueioS(c: Context): Int {
        val falta = p(c).getLong("bloqueado_ate_ms", 0L) - System.currentTimeMillis()
        return if (falta <= 0) 0 else ((falta + 999) / 1000).toInt()
    }

    fun ultimo429Em(c: Context) = p(c).getString("ultimo_429_em", "") ?: ""
    fun bloqueiosRecentes(c: Context) = p(c).getInt("bloqueios_recentes", 0)
    fun retryAfterS(c: Context) = p(c).getInt("retry_after_s", 0)

    fun esperaSemLimites(c: Context): Long {
        val falta = INTERVALO_SEM_LIMITES_MS - (System.currentTimeMillis() - p(c).getLong("ultimo_envio_sem_limites", 0))
        return falta.coerceAtLeast(0)
    }

    fun marcarEnvioSemLimites(c: Context) =
        p(c).edit().putLong("ultimo_envio_sem_limites", System.currentTimeMillis()).apply()

    fun situacao(c: Context): String = when {
        Contas.ler(c) == null -> "relogio_sem_comunicacao"
        !conhecidos(c) -> "limites_desconhecidos"
        else -> "aguardando_confirmacao_servidor"
    }
}
