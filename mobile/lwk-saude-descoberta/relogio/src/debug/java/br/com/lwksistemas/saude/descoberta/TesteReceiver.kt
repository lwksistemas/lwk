package br.com.lwksistemas.saude.descoberta

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.SystemClock
import android.util.Log
import org.json.JSONObject
import java.time.Instant
import java.util.UUID

/**
 * Eventos SIMULADOS (só versão de depuração), pelo mesmo caminho do evento real:
 *   adb shell am broadcast -a br.com.lwksistemas.saude.TESTE_QUEDA -p br.com.lwksistemas.saude.descoberta
 *   adb shell am broadcast -a br.com.lwksistemas.saude.TESTE_FC --ei bpm 175 -p br.com.lwksistemas.saude.descoberta
 * Agendado (acorda o relógio mesmo com a tela apagada, alarme oficial do Android):
 *   adb shell am broadcast -a br.com.lwksistemas.saude.TESTE_AGENDAR --es acao queda --ei segundos 60 -p ...
 *   adb shell am broadcast -a br.com.lwksistemas.saude.TESTE_AGENDAR --es acao fc --ei bpm 150 --ei segundos 90 -p ...
 * Recuperação passiva (só depuração, sem abrir a tela):
 *   adb shell am broadcast -a br.com.lwksistemas.saude.TESTE_FLUSH -p br.com.lwksistemas.saude.descoberta
 *   adb shell am broadcast -a br.com.lwksistemas.saude.TESTE_CANCELAR -p br.com.lwksistemas.saude.descoberta
 *   adb shell am broadcast -a br.com.lwksistemas.saude.TESTE_REGISTRAR -p br.com.lwksistemas.saude.descoberta
 *   adb shell am broadcast -a br.com.lwksistemas.saude.TESTE_RECUPERAR -p br.com.lwksistemas.saude.descoberta
 * O servidor recebe "simulado": true, manda só aos contatos de teste e não grava medição.
 */
class TesteReceiver : BroadcastReceiver() {
    override fun onReceive(c: Context, intent: Intent) {
        if (Contas.ler(c) == null) return
        when (intent.action) {
            "br.com.lwksistemas.saude.TESTE_QUEDA" -> TesteEventos.queda(c)
            "br.com.lwksistemas.saude.TESTE_FC" -> TesteEventos.fc(c, intent.getIntExtra("bpm", 175))
            "br.com.lwksistemas.saude.TESTE_AGENDAR" -> TesteEventos.agendar(
                c, intent.getStringExtra("acao") ?: "queda", intent.getIntExtra("segundos", 60), intent.getIntExtra("bpm", 150),
            )
            "br.com.lwksistemas.saude.TESTE_FLUSH" -> TesteEventos.recuperacao(c, "flush")
            "br.com.lwksistemas.saude.TESTE_CANCELAR" -> TesteEventos.recuperacao(c, "cancelar")
            "br.com.lwksistemas.saude.TESTE_REGISTRAR" -> TesteEventos.recuperacao(c, "registrar")
            "br.com.lwksistemas.saude.TESTE_RECUPERAR" -> TesteEventos.recuperacao(c, "recuperar")
        }
    }
}

/** Recebe o alarme do próprio app (não exportado: só o sistema, em nome do app, chama). */
class TesteAlarmeReceiver : BroadcastReceiver() {
    override fun onReceive(c: Context, intent: Intent) {
        if (Contas.ler(c) == null) return
        Diario.registrar(c, "teste_alarme_disparou", detalhe = intent.getStringExtra("acao") ?: "")
        // Só ações conhecidas: qualquer outra não gera evento (evita queda simulada por engano).
        when (intent.getStringExtra("acao")) {
            "fc" -> TesteEventos.fc(c, intent.getIntExtra("bpm", 150))
            "queda" -> TesteEventos.queda(c)
        }
    }
}

object TesteEventos {
    fun queda(c: Context) {
        val agora = Instant.now().toString()
        val rota = Rede.rota(c)
        val evento = JSONObject().put("tipo", "queda").put("id", "teste-${UUID.randomUUID()}")
            .put("em", agora).put("simulado", true).put("gerado_em", agora).put("rede_no_evento", rota)
        EventoWorker.guardar(c, evento, rota)
        Log.i("LWKTESTE", "queda simulada ${evento.getString("id")} $agora")
    }

    fun fc(c: Context, bpmInt: Int) {
        val agora = Instant.now().toString()
        val rota = Rede.rota(c)
        val bpm = bpmInt.toDouble()
        val item = JSONObject().put("tipo", "frequencia_cardiaca").put("chave", "teste-fc-${System.currentTimeMillis()}")
            .put("inicio", agora).put("fim", agora).put("valor", bpm).put("origem", ORIGEM_RELOGIO)
            .put("aparelho", "${modeloRelogio()} (relógio)").put("lido_em", agora).put("gerado_em", agora)
            .put("importacao", false).put("simulado", true).put("rede_na_leitura", rota)
        Diario.registrar(c, "fc_simulada_gerada", item.getString("chave"), "rede $rota")
        FilaRelogio(c).adicionar(listOf(item))
        Diario.registrar(c, "fc_simulada_guardada", item.getString("chave"))
        // Mesmo caminho da FC real fora do limite (envio urgente, intervalo mínimo de 30 s, pedido de Wi-Fi sem rota).
        Estado.marcarUrgentePendente(c)
        val espera = Estado.esperaEnvioUrgente(c)
        EnvioWorker.urgente(c, espera)
        if (rota == "sem_conexao") {
            Estado.marcarSemConexao(c)
            WifiUrgenteWorker.pedir(c)
        }
        Log.i("LWKTESTE", "FC simulada $bpm bpm $agora espera=${espera}ms")
    }

    fun recuperacao(c: Context, acao: String) {
        Diario.registrar(c, "teste_recuperacao", detalhe = acao)
        WatchdogWorker.agora(c, "adb", acao)
        Log.i("LWKTESTE", "recuperacao $acao ${Instant.now()}")
    }

    fun agendar(c: Context, acao: String, segundos: Int, bpm: Int) {
        if (acao != "queda" && acao != "fc") {
            Diario.registrar(c, "teste_acao_invalida", detalhe = acao.take(20))
            return
        }
        val am = c.getSystemService(AlarmManager::class.java) ?: return
        val intent = Intent(c, TesteAlarmeReceiver::class.java).putExtra("acao", acao).putExtra("bpm", bpm)
        val pi = PendingIntent.getBroadcast(
            c, acao.hashCode(), intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val quando = SystemClock.elapsedRealtime() + segundos.coerceIn(5, 3600) * 1000L
        val exato = android.os.Build.VERSION.SDK_INT < 31 || am.canScheduleExactAlarms()
        if (exato) am.setExactAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, quando, pi)
        else am.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, quando, pi)
        Diario.registrar(c, "teste_agendado", detalhe = "$acao em ${segundos}s exato=$exato")
    }
}
