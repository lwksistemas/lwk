package br.com.lwksistemas.saude.sensor.prototipo

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat

/**
 * Protótipo isolado. Não envia alerta e não fala com o servidor LWK.
 */
class PrototipoActivity : android.app.Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        pedirPermissoes()
        val raiz = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(16, 16, 16, 16)
        }
        raiz.addView(TextView(this).apply {
            text = "Teste Sensor SDK. Não gera alerta. Roda ao lado do LWK atual."
        })
        botao(raiz, "FC sem flush", 0)
        botao(raiz, "Flush 60 s", 60_000)
        botao(raiz, "Flush 30 s", 30_000)
        botao(raiz, "Flush 15 s", 15_000)
        botao(raiz, "Flush 10 s", 10_000)
        botao(raiz, "Flush 5 s", 5_000)
        raiz.addView(Button(this).apply {
            text = "Parar FC"
            setOnClickListener {
                startService(Intent(this@PrototipoActivity, MedicaoPrototipoService::class.java).setAction(MedicaoPrototipoService.PARAR))
            }
        })
        raiz.addView(Button(this).apply {
            text = "SpO2 sob demanda"
            setOnClickListener {
                startService(Intent(this@PrototipoActivity, MedicaoPrototipoService::class.java).setAction(MedicaoPrototipoService.SPO2))
            }
        })
        setContentView(ScrollView(this).apply { addView(raiz) })
    }

    private fun botao(raiz: LinearLayout, rotulo: String, flushMs: Int) {
        raiz.addView(Button(this).apply {
            text = rotulo
            setOnClickListener {
                val i = Intent(this@PrototipoActivity, MedicaoPrototipoService::class.java)
                    .setAction(MedicaoPrototipoService.FC)
                    .putExtra(MedicaoPrototipoService.FLUSH_MS, flushMs)
                ContextCompat.startForegroundService(this@PrototipoActivity, i)
            }
        })
    }

    private fun pedirPermissoes() {
        val faltam = listOf(
            Manifest.permission.ACTIVITY_RECOGNITION,
            Manifest.permission.BODY_SENSORS,
            "android.permission.health.READ_HEART_RATE",
            "android.permission.health.READ_OXYGEN_SATURATION",
        ).filter {
            if (it == Manifest.permission.BODY_SENSORS && Build.VERSION.SDK_INT >= 36) false
            else checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED
        }
        if (faltam.isNotEmpty()) ActivityCompat.requestPermissions(this, faltam.toTypedArray(), 1)
    }
}
