package br.com.lwksistemas.saude.descoberta

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.util.Log
import org.json.JSONObject
import java.time.Instant
import java.util.UUID

/**
 * Eventos SIMULADOS (só versão de depuração), pelo mesmo caminho do evento real:
 *   adb shell am broadcast -a br.com.lwksistemas.saude.TESTE_QUEDA -p br.com.lwksistemas.saude.descoberta
 *   adb shell am broadcast -a br.com.lwksistemas.saude.TESTE_FC --ei bpm 175 -p br.com.lwksistemas.saude.descoberta
 * O servidor recebe "simulado": true, manda só aos contatos de teste e não grava medição.
 */
class TesteReceiver : BroadcastReceiver() {
    override fun onReceive(c: Context, intent: Intent) {
        if (Contas.ler(c) == null) return
        val agora = Instant.now().toString()
        val rota = Rede.rota(c)
        when (intent.action) {
            "br.com.lwksistemas.saude.TESTE_QUEDA" -> {
                val evento = JSONObject().put("tipo", "queda").put("id", "teste-${UUID.randomUUID()}")
                    .put("em", agora).put("simulado", true).put("gerado_em", agora).put("rede_no_evento", rota)
                EventoWorker.guardar(c, evento, rota)
                Log.i("LWKTESTE", "queda simulada ${evento.getString("id")} $agora")
            }
            "br.com.lwksistemas.saude.TESTE_FC" -> {
                val bpm = intent.getIntExtra("bpm", 175).toDouble()
                val item = JSONObject().put("tipo", "frequencia_cardiaca").put("chave", "teste-fc-${System.currentTimeMillis()}")
                    .put("inicio", agora).put("fim", agora).put("valor", bpm).put("origem", ORIGEM_RELOGIO)
                    .put("aparelho", "${modeloRelogio()} (relógio)").put("lido_em", agora).put("gerado_em", agora)
                    .put("importacao", false).put("simulado", true).put("rede_na_leitura", rota)
                if (rota == "sem_conexao") Estado.marcarSemConexao(c)
                Diario.registrar(c, "fc_simulada_gerada", item.getString("chave"), "rede $rota")
                FilaRelogio(c).adicionar(listOf(item))
                Diario.registrar(c, "fc_simulada_guardada", item.getString("chave"))
                // Mesmo caminho da FC real fora do limite (envio urgente, intervalo mínimo de 30 s).
                val espera = Estado.esperaEnvioUrgente(c)
                EnvioWorker.urgente(c, espera)
                Log.i("LWKTESTE", "FC simulada $bpm bpm $agora espera=${espera}ms")
            }
        }
    }
}
