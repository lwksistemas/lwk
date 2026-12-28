package br.com.lwksistemas.saude.descoberta

import android.content.Context
import androidx.health.connect.client.HealthConnectClient
import java.time.Instant

/** Situação do último envio para o LWK, mostrada na tela. */
data class SituacaoEnvio(val ultimoEnvio: Instant?, val ultimoErro: String, val pendentes: Int)

object Sincronizacao {
    private const val PREFS = "sincronizacao"

    fun situacao(contexto: Context): SituacaoEnvio {
        val p = contexto.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val envio = p.getLong("ultimo_envio", 0L).takeIf { it > 0 }?.let { Instant.ofEpochMilli(it) }
        return SituacaoEnvio(envio, p.getString("ultimo_erro", "") ?: "", FilaEnvio(contexto).tamanho())
    }

    /** Envia a fila. Devolve um texto curto para o histórico de execuções. Nunca lança exceção. */
    fun enviar(contexto: Context, conta: Conta): String {
        val prefs = contexto.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        if (LimitesCelular.bloqueado(contexto)) {
            val falta = LimitesCelular.restanteS(contexto)
            prefs.edit().putString("ultimo_erro", "Aguardando Retry-After: ${falta}s").apply()
            EnvioWorker.aposLimite(contexto, falta)
            return "envio falhou: bloqueado por ${falta}s"
        }
        return try {
            val novas = ApiLwk.enviarFila(contexto, conta, FilaEnvio(contexto), Bateria.paraEnvio(contexto))
            prefs.edit().putLong("ultimo_envio", System.currentTimeMillis()).putString("ultimo_erro", "").apply()
            "enviado ao LWK: $novas novas"
        } catch (e: ErroEnvio) {
            if (e.despareado) desparear(contexto)
            if (e.limite) EnvioWorker.aposLimite(contexto, e.retryAfterS)
            prefs.edit().putString("ultimo_erro", e.message ?: "erro").apply()
            "envio falhou: ${e.message}"
        } catch (e: Exception) {
            prefs.edit().putString("ultimo_erro", "Sem conexão com o LWK.").apply()
            "envio falhou: ${e.javaClass.simpleName}"
        }
    }

    fun historicoEnviado(contexto: Context): Boolean =
        contexto.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean("historico_enviado", false)

    /**
     * Garante que os últimos 7 dias foram para a fila uma vez depois do pareamento,
     * mesmo que as permissões tenham sido liberadas depois (ou fora do app).
     * Devolve quantas medições entraram na fila (0 se já tinha feito ou sem permissão).
     */
    suspend fun garantirHistorico(contexto: Context): Int {
        if (Contas.atual(contexto) == null || historicoEnviado(contexto)) return 0
        val cliente = HealthConnectClient.getOrCreate(contexto)
        val concedidas = runCatching { cliente.permissionController.getGrantedPermissions() }.getOrDefault(emptySet())
        if (TiposSaude.permissoesLeitura.none { it in concedidas }) return 0
        val total = enfileirarHistorico(contexto)
        contexto.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean("historico_enviado", true).apply()
        return total
    }

    /** Depois de parear: põe na fila os últimos [dias] dias de todos os tipos liberados. */
    suspend fun enfileirarHistorico(contexto: Context, dias: Long = 7): Int {
        val cliente = HealthConnectClient.getOrCreate(contexto)
        val concedidas = runCatching { cliente.permissionController.getGrantedPermissions() }.getOrDefault(emptySet())
        val fila = FilaEnvio(contexto)
        var total = 0
        for (tipo in TiposSaude.todos) {
            if (tipo.permissao !in concedidas) continue
            val itens = runCatching { registrosDosUltimosDias(cliente, tipo, dias) }.getOrDefault(emptyList())
                .flatMap { paraEnvio(it, tipo.chave, importacao = true) }
            fila.adicionar(itens)
            total += itens.size
        }
        return total
    }

    fun desparear(contexto: Context) {
        Contas.limpar(contexto)
        FilaEnvio(contexto).limpar()
        contexto.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().clear().apply()
    }
}
