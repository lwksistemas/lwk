package br.com.lwksistemas.saude.descoberta

import android.content.Context
import org.json.JSONObject
import java.time.Instant

/** Migração da fila 0.4.15. Idempotente: a segunda execução não remove o que a primeira preservou. */
object FilaMigracao {
    private const val PREFS = "fila_relogio"
    private const val VERSAO = 1

    fun aplicar(c: Context) {
        val prefs = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val primeira = prefs.getInt("migracao_fila", 0) < VERSAO
        val fila = FilaRelogio(c)
        val prioridade = FilaRelogio(c, FilaRelogio.FILA_PRIORIDADE)
        val aceitas = ConfirmacaoFila.idsGravados(c)
        val normal = FilaRevisao.migrar(fila.linhas(), aceitas)
        val urgente = FilaRevisao.migrar(prioridade.linhas(), aceitas)
        fila.substituir(normal.linhas)
        prioridade.substituir(urgente.linhas)
        val relato = JSONObject()
            .put("em", Instant.now().toString())
            .put("versao", VERSAO)
            .put("linhas_antes", normal.antes + urgente.antes)
            .put("chaves_unicas", normal.chavesUnicas + urgente.chavesUnicas)
            .put("comprovados", normal.comprovados + urgente.comprovados)
            .put("preservados", normal.preservados + urgente.preservados)
            .put("compactados", normal.compactados + urgente.compactados)
            .put("pendentes", normal.pendentes + urgente.pendentes)
            .put("resultado", if (primeira) "aplicada" else "repetida")
        prefs.edit()
            .putInt("migracao_fila", VERSAO)
            .putString("migracao_fila_relato", relato.toString())
            .apply()
        if (primeira) {
            Diario.registrar(c, "fila_migracao", "antes ${relato.optInt("linhas_antes")} pendentes ${relato.optInt("pendentes")}")
        }
    }

    fun relato(c: Context): String =
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("migracao_fila_relato", "") ?: ""
}
