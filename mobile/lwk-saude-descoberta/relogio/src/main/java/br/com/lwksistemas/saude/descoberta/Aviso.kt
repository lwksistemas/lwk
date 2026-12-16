package br.com.lwksistemas.saude.descoberta

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat

/** Notificação no relógio quando falta liberar uma permissão. Tocar abre o app, que pede a permissão. */
object Aviso {
    private const val CANAL = "lwk-saude-permissoes"
    private const val ID = 1001

    fun faltaLocalizacao(c: Context) {
        val gerenciador = c.getSystemService(NotificationManager::class.java)
        gerenciador.createNotificationChannel(NotificationChannel(CANAL, "Permissões do LWK Saúde", NotificationManager.IMPORTANCE_HIGH))
        val abrir = PendingIntent.getActivity(
            c, 0,
            Intent(c, RelogioActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        val aviso = NotificationCompat.Builder(c, CANAL)
            .setSmallIcon(R.drawable.ic_launcher_foreground)
            .setContentTitle("LWK Saúde")
            .setContentText("Toque para liberar a localização (área segura).")
            .setContentIntent(abrir)
            .setAutoCancel(true)
            .setOnlyAlertOnce(true)
            .build()
        runCatching { NotificationManagerCompat.from(c).notify(ID, aviso) }
    }

    fun limpar(c: Context) {
        runCatching { NotificationManagerCompat.from(c).cancel(ID) }
    }
}
