package br.com.lwksistemas.saude.descoberta

import android.app.Activity
import android.graphics.Color
import android.graphics.Typeface
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import kotlinx.coroutines.runBlocking
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.concurrent.thread

/**
 * Tela única do relógio.
 * - Sem pareamento: mostra um código para o responsável digitar no painel (o relógio não tem câmera).
 * - Pareado: pessoa, último envio, bateria e o que está ligado (sensores, queda, localização).
 */
class RelogioActivity : Activity() {

    private val principal = Handler(Looper.getMainLooper())
    private lateinit var titulo: TextView
    private lateinit var destaque: TextView
    private lateinit var detalhe: TextView
    private lateinit var botaoPermissoes: Button
    private lateinit var botaoEnviar: Button
    private var consultando = false
    // Pede as permissões que faltam uma vez por abertura (não insiste se a pessoa recusar).
    private var pediuNestaAbertura = false

    private val consulta = object : Runnable {
        override fun run() {
            if (!consultando) return
            consultarPareamento()
            principal.postDelayed(this, 10_000)
        }
    }

    private fun texto(tamanho: Float, cor: String, negrito: Boolean = false) = TextView(this).apply {
        setTextColor(Color.parseColor(cor))
        textSize = tamanho
        gravity = Gravity.CENTER
        if (negrito) typeface = Typeface.DEFAULT_BOLD
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        BateriaWorker.agendar(this)
        WatchdogWorker.agendar(this)
        val raiz = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setBackgroundColor(Color.BLACK)
            // Margens maiores: a tela é redonda.
            setPadding(36, 48, 36, 64)
        }
        titulo = texto(15f, "#14B8A6", negrito = true).apply { text = "LWK Saúde" }
        destaque = texto(22f, "#FFFFFF", negrito = true)
        detalhe = texto(12f, "#CBD5E1")
        botaoPermissoes = Button(this).apply {
            text = "Liberar permissões"
            setOnClickListener { pedirPermissoes() }
        }
        botaoEnviar = Button(this).apply {
            text = "Enviar agora"
            setOnClickListener { enviarAgora() }
        }
        listOf(titulo, destaque, detalhe, botaoPermissoes, botaoEnviar).forEach(raiz::addView)
        setContentView(ScrollView(this).apply { addView(raiz) })
    }

    override fun onResume() {
        super.onResume()
        atualizar()
        // Abrir o app já envia e traz do painel se a localização foi ligada.
        if (Contas.ler(this) != null) {
            EnvioWorker.agora(this)
            ligarSensores()
        }
        // Com o app na frente o Android deixa iniciar o serviço de localização (modo segurança reforçada).
        if (Contas.ler(this) != null) ConfigLocal.garantirServico(this)
        if (Contas.ler(this) != null && !pediuNestaAbertura) {
            val loc = Estado.localizacaoLigada(this)
            if (Permissoes.primeiras(this, loc).isNotEmpty() || Permissoes.fundo(this, loc).isNotEmpty()) {
                pediuNestaAbertura = true
                pedirPermissoes()
            }
        }
    }

    override fun onPause() {
        super.onPause()
        consultando = false
        principal.removeCallbacks(consulta)
    }

    private fun hora(ms: Long) = SimpleDateFormat("HH:mm", Locale.forLanguageTag("pt-BR")).format(Date(ms))

    private fun atualizar() {
        val conta = Contas.ler(this)
        if (conta == null) {
            mostrarCodigo()
            return
        }
        consultando = false
        principal.removeCallbacks(consulta)
        Estado.encerrarPedido(this)
        destaque.text = conta.pessoa.ifBlank { "Pareado" }
        val bateria = lerBateria(this)?.let { "Bateria ${it.nivel}%" + if (it.carregando) " (carregando)" else "" } ?: ""
        val ultimo = Estado.ultimoEnvio(this)
        val erro = Estado.ultimoErro(this)
        val envio = when {
            erro.isNotBlank() -> erro
            ultimo == 0L -> "Ainda não enviou"
            else -> "Enviado às ${hora(ultimo)}"
        }
        val localizacao = when {
            !Estado.localizacaoLigada(this) -> "Localização: desligada no painel"
            !Permissoes.localizacao(this) -> "Localização: falta permissão"
            else -> "Localização: ligada"
        }
        val sensores = if (Permissoes.sensores(this)) "Frequência e passos: ligados" else "Frequência e passos: falta permissão"
        val queda = if (Sensores.quedaLigada(this)) "Detecção de queda: ligada" else "Detecção de queda: desligada"
        detalhe.text = listOf(envio, bateria, sensores, queda, localizacao, "Envio pelo Wi-Fi a cada 15 min").filter { it.isNotBlank() }.joinToString("\n")
        val faltam = Permissoes.primeiras(this, Estado.localizacaoLigada(this)).isNotEmpty() ||
            Permissoes.fundo(this, Estado.localizacaoLigada(this)).isNotEmpty()
        botaoPermissoes.visibility = if (faltam) View.VISIBLE else View.GONE
        botaoEnviar.visibility = View.VISIBLE
    }

    // --- Pareamento por código -------------------------------------------------------------

    private fun mostrarCodigo() {
        botaoPermissoes.visibility = View.GONE
        botaoEnviar.visibility = View.GONE
        val existente = Estado.pedido(this)
        if (existente != null) {
            exibir(existente.first, "Esperando o painel…")
            iniciarConsulta()
            return
        }
        destaque.text = "…"
        detalhe.text = "Gerando código…"
        val (codigo, segredo) = Estado.novoPedido(this)
        thread {
            val erro = runCatching { ApiRelogio.solicitar(codigo, segredo) }.exceptionOrNull()
            runOnUiThread {
                if (erro == null) {
                    exibir(codigo, "Esperando o painel…")
                    iniciarConsulta()
                } else {
                    Estado.encerrarPedido(this)
                    destaque.text = "Sem conexão"
                    detalhe.text = "Ligue o Wi-Fi do relógio e abra o app de novo."
                }
            }
        }
    }

    private fun exibir(codigo: String, situacao: String) {
        destaque.text = "${codigo.take(4)}-${codigo.drop(4)}"
        detalhe.text = "No painel LWK Saúde, abra a pessoa e toque em \"Parear relógio\". Digite este código.\n\n$situacao"
    }

    private fun iniciarConsulta() {
        if (consultando) return
        consultando = true
        principal.postDelayed(consulta, 5_000)
    }

    private fun consultarPareamento() {
        val pedido = Estado.pedido(this) ?: run {
            consultando = false
            mostrarCodigo()
            return
        }
        thread {
            val resultado = runCatching { ApiRelogio.consultar(pedido.first, pedido.second) }
            runOnUiThread {
                val pareamento = resultado.getOrNull()
                when {
                    pareamento != null -> pareado(pareamento)
                    resultado.isFailure && (resultado.exceptionOrNull() as? ErroApi)?.message == "Código vencido." -> {
                        Estado.encerrarPedido(this)
                        consultando = false
                        mostrarCodigo()
                    }
                }
            }
        }
    }

    private fun pareado(pareamento: ApiRelogio.Pareamento) {
        consultando = false
        principal.removeCallbacks(consulta)
        Contas.salvar(this, pareamento.conta)
        LimitesRelogio.aplicar(this, pareamento.limites)
        Estado.encerrarPedido(this)
        EnvioWorker.agendar(this)
        WatchdogWorker.agendar(this)
        atualizar()
        pedirPermissoes()
    }

    // --- Permissões e envio ----------------------------------------------------------------

    private fun pedirPermissoes() {
        val comLocalizacao = Estado.localizacaoLigada(this)
        val primeiras = Permissoes.primeiras(this, comLocalizacao)
        if (primeiras.isNotEmpty()) {
            requestPermissions(primeiras, PEDIDO_PRIMEIRAS)
            return
        }
        val fundo = Permissoes.fundo(this, comLocalizacao)
        if (fundo.isNotEmpty()) {
            requestPermissions(fundo, PEDIDO_FUNDO)
            return
        }
        ligarSensores()
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == PEDIDO_PRIMEIRAS && Permissoes.sensores(this)) {
            val fundo = Permissoes.fundo(this, Estado.localizacaoLigada(this))
            if (fundo.isNotEmpty()) {
                requestPermissions(fundo, PEDIDO_FUNDO)
                return
            }
        }
        ligarSensores()
    }

    private fun ligarSensores() {
        thread {
            val erro = runCatching { runBlocking { Sensores.registrar(this@RelogioActivity) } }.getOrElse { it.message ?: "Falha ao ligar os sensores." }
            if (erro.isNotBlank()) Estado.envioFalhou(this, erro)
            EnvioWorker.agora(this)
            runOnUiThread { atualizar() }
        }
    }

    private fun enviarAgora() {
        detalhe.text = "Enviando…"
        EnvioWorker.agora(this)
        principal.postDelayed({ atualizar() }, 8_000)
    }

    companion object {
        private const val PEDIDO_PRIMEIRAS = 1
        private const val PEDIDO_FUNDO = 2
    }
}
