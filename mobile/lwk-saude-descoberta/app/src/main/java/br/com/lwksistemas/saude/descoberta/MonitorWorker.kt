package br.com.lwksistemas.saude.descoberta

import android.content.Context
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.changes.UpsertionChange
import androidx.health.connect.client.request.ChangesTokenRequest
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.time.Instant
import java.util.concurrent.TimeUnit

/**
 * Roda em segundo plano (o Android decide o horário; o mínimo é 15 minutos)
 * e registra cada medição nova que apareceu no Health Connect desde a última execução.
 *
 * Mede duas coisas:
 *  - atraso até o Health Connect: medição no relógio → gravação no Health Connect;
 *  - atraso até o app: medição no relógio → este app perceber o dado.
 */
class MonitorWorker(contexto: Context, parametros: WorkerParameters) : CoroutineWorker(contexto, parametros) {

    override suspend fun doWork(): Result {
        val agora = Instant.now()
        val registro = Registro(applicationContext)
        val prefs = applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        return try {
            val cliente = HealthConnectClient.getOrCreate(applicationContext)
            val concedidas = cliente.permissionController.getGrantedPermissions()
            val liberados = TiposSaude.todos.filter { it.permissao in concedidas }
            if (liberados.isEmpty()) {
                registro.execucao(agora, "sem_permissao", 0, "nenhum tipo liberado")
                return Result.success()
            }
            // Token antigo não enxerga tipo novo. Recria e puxa os 7 dias só quando o conjunto muda.
            val assinatura = liberados.joinToString(",") { it.chave }
            var tokenSalvo = prefs.getString(CHAVE_TOKEN, null)
            if (prefs.getString(CHAVE_TIPOS, null) != assinatura) {
                prefs.edit().remove(CHAVE_TOKEN).putString(CHAVE_TIPOS, assinatura).apply()
                tokenSalvo = null
                if (Contas.atual(applicationContext) != null) Sincronizacao.enfileirarHistorico(applicationContext)
            }
            if (tokenSalvo == null) {
                val novoToken = cliente.getChangesToken(
                    ChangesTokenRequest(recordTypes = liberados.map { it.classe }.toSet()),
                )
                prefs.edit().putString(CHAVE_TOKEN, novoToken).apply()
                registro.execucao(agora, "inicio", 0, "monitoramento iniciado; mede a partir de agora")
                return Result.success()
            }

            val conta = Contas.atual(applicationContext)
            val fila = FilaEnvio(applicationContext)
            var token: String = tokenSalvo
            var novas = 0
            do {
                val resposta = cliente.getChanges(token)
                if (resposta.changesTokenExpired) {
                    prefs.edit().remove(CHAVE_TOKEN).apply()
                    registro.execucao(agora, "token_expirado", novas, "reiniciando na próxima execução")
                    return Result.success()
                }
                val paraFila = mutableListOf<org.json.JSONObject>()
                for (mudanca in resposta.changes) {
                    if (mudanca !is UpsertionChange) continue
                    val tipo = TiposSaude.porClasse(mudanca.record::class) ?: continue
                    registro.medicaoMonitorada(agora, converter(mudanca.record, tipo.chave))
                    if (conta != null) paraFila += paraEnvio(mudanca.record, tipo.chave)
                    novas++
                }
                // Grava na fila antes de avançar o token: se o envio falhar, nada se perde.
                fila.adicionar(paraFila)
                token = resposta.nextChangesToken
            } while (resposta.hasMore)

            prefs.edit().putString(CHAVE_TOKEN, token).apply()
            val detalheEnvio = if (conta != null) {
                Sincronizacao.garantirHistorico(applicationContext)
                Sincronizacao.enviar(applicationContext, conta)
            } else {
                ""
            }
            registro.execucao(agora, "ok", novas, detalheEnvio)
            // Health Connect do Samsung pode atrasar: confere de novo em 5 min, sem esperar o ciclo de 15.
            if (conta != null) MonitorWorker.agora(applicationContext, atrasoMin = 5)
            Result.success()
        } catch (e: SecurityException) {
            // Sem a permissão de leitura em segundo plano o Health Connect recusa a consulta.
            registro.execucao(agora, "sem_permissao", 0, e.message ?: "permissão negada")
            Result.success()
        } catch (e: Exception) {
            registro.execucao(agora, "erro", 0, "${e.javaClass.simpleName}: ${e.message ?: ""}")
            Result.retry()
        }
    }

    companion object {
        const val NOME = "lwk-saude-monitor"
        private const val PREFS = "monitor"
        private const val CHAVE_TOKEN = "token_mudancas"
        private const val CHAVE_TIPOS = "tipos_liberados"

        fun ativar(contexto: Context) {
            val pedido = PeriodicWorkRequestBuilder<MonitorWorker>(15, TimeUnit.MINUTES).build()
            WorkManager.getInstance(contexto)
                .enqueueUniquePeriodicWork(NOME, ExistingPeriodicWorkPolicy.KEEP, pedido)
            agora(contexto)
        }

        /** Lê o Health Connect agora, ou daqui a [atrasoMin] minutos. */
        fun agora(contexto: Context, atrasoMin: Long = 0) {
            val pedido = OneTimeWorkRequestBuilder<MonitorWorker>()
                .apply { if (atrasoMin > 0) setInitialDelay(atrasoMin, TimeUnit.MINUTES) }
            WorkManager.getInstance(contexto).enqueueUniqueWork(
                "$NOME-agora",
                if (atrasoMin > 0) ExistingWorkPolicy.KEEP else ExistingWorkPolicy.REPLACE,
                pedido.build(),
            )
        }

        fun desativar(contexto: Context) {
            WorkManager.getInstance(contexto).cancelUniqueWork(NOME)
            WorkManager.getInstance(contexto).cancelUniqueWork("$NOME-agora")
            contexto.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().remove(CHAVE_TOKEN).remove(CHAVE_TIPOS).apply()
        }
    }
}
