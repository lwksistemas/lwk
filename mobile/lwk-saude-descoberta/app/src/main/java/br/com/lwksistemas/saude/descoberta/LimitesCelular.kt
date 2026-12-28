package br.com.lwksistemas.saude.descoberta

import android.content.Context
import java.time.Instant

/**
 * Bloqueio do canal normal após HTTP 429. Relógio e celular usam o mesmo token:
 * cada um grava o Retry-After que o servidor devolveu. O canal de queda não usa este bloqueio.
 */
object LimitesCelular {
    private const val ARQUIVO = "limites_celular"

    private fun p(c: Context) = c.getSharedPreferences(ARQUIVO, Context.MODE_PRIVATE)

    fun registrar429(c: Context, retryAfterS: Int) {
        val espera = retryAfterS.coerceAtLeast(60)
        p(c).edit()
            .putString("ultimo_429_em", Instant.now().toString())
            .putInt("retry_after_s", retryAfterS.coerceAtLeast(0))
            .putLong("bloqueado_ate_ms", System.currentTimeMillis() + espera * 1000L)
            .apply()
        BloqueioCanal.avisarRelogio(c, espera)
    }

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

    fun restanteS(c: Context): Int {
        val falta = p(c).getLong("bloqueado_ate_ms", 0L) - System.currentTimeMillis()
        return if (falta <= 0) 0 else ((falta + 999) / 1000).toInt()
    }
}
