package br.com.lwksistemas.saude.descoberta

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import org.json.JSONArray
import java.time.Instant

/**
 * Bateria por faixas e economia de energia, conferidas a cada leitura dos sensores (alguns minutos) e
 * nos envios, sem esperar o ciclo de 15 min. Só recursos oficiais: BatteryManager (ACTION_BATTERY_CHANGED,
 * EXTRA_BATTERY_LOW) e PowerManager.isPowerSaveMode().
 *
 * - Faixa nova e mais grave (fora do carregador): aviso na tela do relógio e envio imediato ao servidor,
 *   que decide o aviso aos contatos (um por faixa, só a mais grave). Sem internet: o aviso local aparece e
 *   o percentual vai no próximo envio; o servidor ignora leitura antiga.
 * - Economia ligada: aviso na tela; sem nenhuma rota, deixa claro que os alertas não saem agora.
 */
object EnergiaRelogio {
    private const val PREFS = "energia_relogio"
    private const val CANAL = "lwk-saude-bateria"
    private const val ID_BATERIA = 2001
    private const val ID_ECONOMIA = 2002
    private const val MARGEM = 5

    private fun p(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    /** Níveis vindos do servidor ({nome, pct}), do maior para o menor. Sem resposta ainda: padrão aprovado. */
    fun guardarNiveis(c: Context, niveis: JSONArray?) {
        if (niveis == null || niveis.length() == 0) return
        p(c).edit().putString("niveis", niveis.toString()).apply()
    }

    private fun niveis(c: Context): List<Pair<String, Int>> {
        val bruto = p(c).getString("niveis", null)
        val lista = runCatching {
            val a = JSONArray(bruto ?: "")
            (0 until a.length()).map { a.getJSONObject(it).let { o -> o.getString("nome") to o.getInt("pct") } }
        }.getOrNull()
        return (lista?.takeIf { it.isNotEmpty() } ?: listOf("preventivo" to 30, "baixa" to 20, "critica" to 10, "desligamento" to 5))
            .sortedByDescending { it.second }
    }

    data class Leitura(val nivel: Int, val carregando: Boolean, val baixaSistema: Boolean, val economia: Boolean)

    fun ler(c: Context): Leitura? {
        val i = c.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED)) ?: return null
        val nivel = i.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
        val escala = i.getIntExtra(BatteryManager.EXTRA_SCALE, -1)
        if (nivel < 0 || escala <= 0) return null
        val status = i.getIntExtra(BatteryManager.EXTRA_STATUS, -1)
        val carregando = status == BatteryManager.BATTERY_STATUS_CHARGING || status == BatteryManager.BATTERY_STATUS_FULL
        val baixa = i.getBooleanExtra(BatteryManager.EXTRA_BATTERY_LOW, false)
        val economia = c.getSystemService(PowerManager::class.java)?.isPowerSaveMode == true
        return Leitura(nivel * 100 / escala, carregando, baixa, economia)
    }

    /** Desde quando a economia está ligada (ISO) ou null. */
    fun economiaDesde(c: Context): String? = p(c).getString("economia_desde", null)

    /** Confere faixa e economia. Devolve true se algo mudou e vale enviar ao servidor agora. */
    fun verificar(c: Context): Boolean {
        val l = ler(c) ?: return false
        var enviar = false
        val prefs = p(c)
        // --- Economia de energia ---
        val antes = prefs.getBoolean("economia", false)
        if (l.economia != antes) {
            prefs.edit().putBoolean("economia", l.economia)
                .apply { if (l.economia) putString("economia_desde", Instant.now().toString()) else remove("economia_desde") }
                .apply()
            Diario.registrar(c, if (l.economia) "economia_ligada" else "economia_desligada", detalhe = "${l.nivel}%")
            if (l.economia) avisarEconomia(c) else NotificationManagerCompat.from(c).cancel(ID_ECONOMIA)
            enviar = true
        } else if (l.economia && Rede.rota(c) == "sem_conexao" && !prefs.getBoolean("economia_sem_rota_avisado", false)) {
            avisarEconomia(c)
        }
        if (!l.economia) prefs.edit().putBoolean("economia_sem_rota_avisado", false).apply()
        // --- Aviso oficial de bateria baixa do sistema: registra o percentual (uma vez por descarga) ---
        if (l.baixaSistema && !prefs.getBoolean("baixa_sistema", false)) {
            prefs.edit().putBoolean("baixa_sistema", true).apply()
            Diario.registrar(c, "bateria_baixa_sistema", detalhe = "${l.nivel}%")
            enviar = true
        } else if (!l.baixaSistema && prefs.getBoolean("baixa_sistema", false)) {
            prefs.edit().putBoolean("baixa_sistema", false).apply()
        }
        // --- Faixas de bateria ---
        val lista = niveis(c)
        val avisada = prefs.getInt("faixa", -1) // % da faixa já avisada nesta descarga
        val atual = lista.lastOrNull { l.nivel <= it.second }
        val recuperada = (lista.maxOfOrNull { it.second } ?: 30) + MARGEM
        if (avisada >= 0 && l.nivel >= recuperada) {
            prefs.edit().putInt("faixa", -1).apply()
            NotificationManagerCompat.from(c).cancel(ID_BATERIA)
            Diario.registrar(c, "bateria_recuperada", detalhe = "${l.nivel}%")
        } else if (atual != null && !l.carregando && (avisada < 0 || atual.second < avisada)) {
            prefs.edit().putInt("faixa", atual.second).apply()
            avisarBateria(c, atual.first, l.nivel)
            Diario.registrar(c, "bateria_faixa_${atual.first}", detalhe = "${l.nivel}%")
            enviar = true
        } else if (l.carregando && avisada >= 0) {
            // Carregando: tira o aviso da tela, mas a faixa só zera quando a bateria se recuperar de fato.
            NotificationManagerCompat.from(c).cancel(ID_BATERIA)
        }
        return enviar
    }

    private fun canal(c: Context) {
        c.getSystemService(NotificationManager::class.java)
            .createNotificationChannel(NotificationChannel(CANAL, "Bateria e conexão do LWK Saúde", NotificationManager.IMPORTANCE_HIGH))
    }

    private fun abrir(c: Context) = PendingIntent.getActivity(
        c, 0, Intent(c, RelogioActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    private fun avisarBateria(c: Context, nome: String, nivel: Int) {
        canal(c)
        val texto = when (nome) {
            "preventivo" -> "Bateria em $nivel%. Programe o carregamento do relógio."
            "baixa" -> "Bateria baixa ($nivel%). Carregue o relógio assim que possível."
            "critica" -> "Bateria crítica ($nivel%). Carregue agora: o monitoramento pode parar."
            else -> "Bateria em $nivel%: o relógio pode desligar e o monitoramento vai parar. Carregue imediatamente."
        }
        val n = NotificationCompat.Builder(c, CANAL)
            .setSmallIcon(R.drawable.ic_launcher_foreground)
            .setContentTitle("LWK Saúde")
            .setContentText(texto)
            .setStyle(NotificationCompat.BigTextStyle().bigText(texto))
            .setContentIntent(abrir(c))
            .setAutoCancel(true)
            .build()
        runCatching { NotificationManagerCompat.from(c).notify(ID_BATERIA, n) }
    }

    private fun avisarEconomia(c: Context) {
        canal(c)
        val semRota = Rede.rota(c) == "sem_conexao"
        if (semRota) p(c).edit().putBoolean("economia_sem_rota_avisado", true).apply()
        val texto = if (semRota) {
            "Economia de energia ligada e sem conexão: os alertas não poderão ser enviados agora. " +
                "Aproxime o celular, carregue o relógio ou desative a economia."
        } else {
            "A economia de energia pode impedir o envio dos alertas sem o celular por perto. " +
                "Carregue o relógio ou desative a economia quando possível."
        }
        val n = NotificationCompat.Builder(c, CANAL)
            .setSmallIcon(R.drawable.ic_launcher_foreground)
            .setContentTitle("LWK Saúde")
            .setContentText(texto)
            .setStyle(NotificationCompat.BigTextStyle().bigText(texto))
            .setContentIntent(abrir(c))
            .setOnlyAlertOnce(!semRota)
            .build()
        runCatching { NotificationManagerCompat.from(c).notify(ID_ECONOMIA, n) }
    }
}
