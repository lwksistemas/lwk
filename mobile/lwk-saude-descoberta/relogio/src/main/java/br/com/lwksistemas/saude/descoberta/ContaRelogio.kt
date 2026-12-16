package br.com.lwksistemas.saude.descoberta

import android.content.Context
import android.os.Build
import org.json.JSONObject
import java.io.File
import java.security.SecureRandom

/** Conta em que o relógio foi pareado. O token só existe aqui (no servidor fica o hash). */
data class ContaRelogio(val api: String, val loja: String, val token: String, val pessoa: String, val conta: String)

object Contas {
    private const val ARQUIVO = "conta_relogio"

    fun ler(contexto: Context): ContaRelogio? {
        val p = contexto.getSharedPreferences(ARQUIVO, Context.MODE_PRIVATE)
        val token = p.getString("token", null) ?: return null
        return ContaRelogio(
            p.getString("api", BuildConfig.API_LWK) ?: BuildConfig.API_LWK,
            p.getString("loja", "") ?: "",
            token,
            p.getString("pessoa", "") ?: "",
            p.getString("conta", "") ?: "",
        )
    }

    fun salvar(contexto: Context, conta: ContaRelogio) {
        contexto.getSharedPreferences(ARQUIVO, Context.MODE_PRIVATE).edit()
            .putString("api", conta.api)
            .putString("loja", conta.loja)
            .putString("token", conta.token)
            .putString("pessoa", conta.pessoa)
            .putString("conta", conta.conta)
            .apply()
    }

    /** Desconectado no painel: apaga a conta, a fila e volta a mostrar o código. */
    fun apagar(contexto: Context) {
        contexto.getSharedPreferences(ARQUIVO, Context.MODE_PRIVATE).edit().clear().apply()
        Estado.limpar(contexto)
        FilaRelogio(contexto).limpar()
    }
}

/** Situação do app (último envio, localização ligada no painel, código de pareamento em andamento). */
object Estado {
    private const val ARQUIVO = "estado_relogio"
    private fun p(c: Context) = c.getSharedPreferences(ARQUIVO, Context.MODE_PRIVATE)

    fun localizacaoLigada(c: Context) = p(c).getBoolean("localizacao", false)
    fun ultimoEnvio(c: Context) = p(c).getLong("ultimo_envio", 0)
    fun ultimoErro(c: Context) = p(c).getString("ultimo_erro", "") ?: ""

    fun envioOk(c: Context, localizacao: Boolean) =
        p(c).edit().putLong("ultimo_envio", System.currentTimeMillis()).putString("ultimo_erro", "").putBoolean("localizacao", localizacao).apply()

    fun envioFalhou(c: Context, erro: String) = p(c).edit().putString("ultimo_erro", erro).apply()

    /** Primeiro instante em que o relógio viu que estava sem internet (mantém o mais antigo até um envio dar certo). */
    fun marcarSemConexao(c: Context) {
        if (p(c).getLong("sem_conexao_desde", 0) == 0L) p(c).edit().putLong("sem_conexao_desde", System.currentTimeMillis()).apply()
    }

    fun semConexaoDesde(c: Context): Long = p(c).getLong("sem_conexao_desde", 0)

    /** FC fora do limite guardada e ainda não enviada (para o pedido de Wi-Fi saber que há urgência). */
    fun marcarUrgentePendente(c: Context) = p(c).edit().putBoolean("urgente_pendente", true).apply()
    fun temUrgentePendente(c: Context) = p(c).getBoolean("urgente_pendente", false)
    fun limparUrgentePendente(c: Context) = p(c).edit().putBoolean("urgente_pendente", false).apply()

    /** Envio deu certo: só limpa se ninguém marcou de novo depois do instante enviado. */
    fun limparSemConexao(c: Context, enviado: Long) {
        if (enviado != 0L && p(c).getLong("sem_conexao_desde", 0) == enviado) p(c).edit().remove("sem_conexao_desde").apply()
    }

    /** Limites da pessoa que o servidor devolve a cada envio (0 = ainda não sabe). */
    fun guardarLimites(c: Context, resposta: org.json.JSONObject) {
        val limites = resposta.optJSONObject("limites") ?: return
        EnergiaRelogio.guardarNiveis(c, limites.optJSONArray("bateria"))
        p(c).edit()
            .putInt("fc_maxima", limites.optInt("fc_maxima", 0))
            .putInt("fc_minima", limites.optInt("fc_minima", 0))
            .apply()
    }

    fun fcForaDoLimite(c: Context, bpm: Double): Boolean {
        val maxima = p(c).getInt("fc_maxima", 0)
        val minima = p(c).getInt("fc_minima", 0)
        return (maxima > 0 && bpm > maxima) || (minima > 0 && bpm < minima)
    }

    /** Intervalo mínimo entre envios urgentes (o servidor já evita repetir o mesmo alerta; isto poupa a bateria). */
    const val INTERVALO_URGENTE_MS = 30_000L

    /** 0 = pode enviar já (e marca agora); senão, milissegundos até a janela abrir. */
    fun esperaEnvioUrgente(c: Context): Long {
        val agora = System.currentTimeMillis()
        val falta = INTERVALO_URGENTE_MS - (agora - p(c).getLong("ultimo_urgente", 0))
        if (falta > 0) return falta
        p(c).edit().putLong("ultimo_urgente", agora).apply()
        return 0
    }

    /** O envio urgente adiado começa agora: o intervalo mínimo conta a partir daqui. */
    fun marcarEnvioUrgente(c: Context) = p(c).edit().putLong("ultimo_urgente", System.currentTimeMillis()).apply()
    /** Código mostrado na tela e o segredo que só o relógio conhece. Vale 10 minutos. */
    fun pedido(c: Context): Pair<String, String>? {
        val codigo = p(c).getString("codigo", null) ?: return null
        val segredo = p(c).getString("segredo", null) ?: return null
        if (System.currentTimeMillis() - p(c).getLong("codigo_em", 0) > 9 * 60 * 1000) return null
        return codigo to segredo
    }

    fun novoPedido(c: Context): Pair<String, String> {
        val alfabeto = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
        val aleatorio = SecureRandom()
        val codigo = (1..8).map { alfabeto[aleatorio.nextInt(alfabeto.length)] }.joinToString("")
        val segredo = ByteArray(32).also { aleatorio.nextBytes(it) }.joinToString("") { "%02x".format(it) }
        p(c).edit().putString("codigo", codigo).putString("segredo", segredo).putLong("codigo_em", System.currentTimeMillis()).apply()
        return codigo to segredo
    }

    fun encerrarPedido(c: Context) = p(c).edit().remove("codigo").remove("segredo").remove("codigo_em").apply()

    fun limpar(c: Context) = p(c).edit().clear().apply()
}

fun modeloRelogio(): String = "${Build.MANUFACTURER.replaceFirstChar { it.uppercase() }} ${Build.MODEL}"

/**
 * Fila em disco (uma linha JSON por item). Sobrevive a relógio sem internet: o servidor ignora
 * medições repetidas, então reenviar é seguro.
 */
class FilaRelogio(contexto: Context, nome: String = "fila_medicoes.jsonl") {
    private val arquivo = File(contexto.filesDir, nome)

    fun adicionar(itens: List<JSONObject>) = synchronized(TRAVA) {
        if (itens.isEmpty()) return@synchronized
        arquivo.appendText(itens.joinToString("\n", postfix = "\n") { it.toString() })
        val linhas = arquivo.readLines().filter { it.isNotBlank() }
        if (linhas.size > MAXIMO) arquivo.writeText(linhas.takeLast(MAXIMO).joinToString("\n", postfix = "\n"))
    }

    fun primeiras(n: Int): List<String> = synchronized(TRAVA) {
        if (arquivo.exists()) arquivo.readLines().filter { it.isNotBlank() }.take(n) else emptyList()
    }

    fun remover(n: Int) = synchronized(TRAVA) {
        if (!arquivo.exists()) return@synchronized
        val resto = arquivo.readLines().filter { it.isNotBlank() }.drop(n)
        if (resto.isEmpty()) arquivo.delete() else arquivo.writeText(resto.joinToString("\n", postfix = "\n"))
    }

    fun tamanho(): Int = synchronized(TRAVA) { if (arquivo.exists()) arquivo.readLines().count { it.isNotBlank() } else 0 }

    fun limpar() = synchronized(TRAVA) { arquivo.delete() }

    companion object {
        private val TRAVA = Any()
        // ~2 dias de frequência cardíaca a cada minuto.
        private const val MAXIMO = 20_000
    }
}
