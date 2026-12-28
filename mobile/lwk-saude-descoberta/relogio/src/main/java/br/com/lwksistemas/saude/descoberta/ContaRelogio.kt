package br.com.lwksistemas.saude.descoberta

import android.content.Context
import android.os.Build
import org.json.JSONObject
import java.io.File
import java.security.SecureRandom
import java.time.Instant

/** Conta em que o relógio foi pareado. O token só existe aqui (no servidor fica o hash). */
data class ContaRelogio(
    val api: String,
    val loja: String,
    val token: String,
    val pessoa: String,
    val conta: String,
    val pessoaId: Int = 0,
)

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
            p.getInt("pessoa_id", 0),
        )
    }

    fun salvar(contexto: Context, conta: ContaRelogio) {
        contexto.getSharedPreferences(ARQUIVO, Context.MODE_PRIVATE).edit()
            .putString("api", conta.api)
            .putString("loja", conta.loja)
            .putString("token", conta.token)
            .putString("pessoa", conta.pessoa)
            .putString("conta", conta.conta)
            .putInt("pessoa_id", conta.pessoaId)
            .apply()
        if (!LimitesRelogio.conhecidos(contexto)) LimitesRelogio.limpar(contexto)
    }

    /** Desconectado no painel: apaga a conta, a fila e volta a mostrar o código. */
    fun apagar(contexto: Context) {
        contexto.getSharedPreferences(ARQUIVO, Context.MODE_PRIVATE).edit().clear().apply()
        Estado.limpar(contexto)
        LimitesRelogio.limpar(contexto)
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

    /** Limites da pessoa que o servidor devolve a cada envio. Sem limites válidos, não classifica. */
    fun guardarLimites(c: Context, resposta: org.json.JSONObject) {
        LimitesRelogio.aplicar(c, resposta.optJSONObject("limites"))
    }

    fun fcForaDoLimite(c: Context, bpm: Double): Boolean {
        if (!LimitesRelogio.conhecidos(c)) return false
        val maxima = LimitesRelogio.maxima(c)
        val minima = LimitesRelogio.minima(c)
        return bpm > maxima || bpm < minima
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
class FilaRelogio(private val contexto: Context, nome: String = "fila_medicoes.jsonl") {
    fun contexto() = contexto
    private val arquivo = File(contexto.filesDir, nome)

    fun adicionar(itens: List<JSONObject>) = synchronized(TRAVA) {
        if (itens.isEmpty()) return@synchronized
        val carimbados = itens.map { JSONObject(FilaRevisao.carimbar(it.toString())) }
        val atuais = if (arquivo.exists()) arquivo.readLines().filter { it.isNotBlank() } else emptyList()
        gravarAtomico(compactarTotais(atuais + carimbados.map { it.toString() }))
        reduzirSePreciso()
    }

    /** Totais do dia: só a atualização pendente mais recente. Frequência e eventos não entram nesta troca. */
    private fun compactarTotais(linhas: List<String>): List<String> {
        val saida = mutableListOf<String>()
        val ultimo = linkedMapOf<String, String>()
        for (linha in linhas) {
            val tipo = FilaRevisao.campo(linha, "tipo")
            val prioritario = FilaRevisao.campo(linha, "prioritario") == "true"
            if (tipo in FilaRevisao.TOTAIS_DIARIOS && !prioritario) {
                val id = FilaRevisao.idLegado(linha)
                val anterior = ultimo[id]
                ultimo[id] = if (anterior == null) linha else FilaRevisao.maisNova(anterior, linha)
            } else {
                saida += linha
            }
        }
        saida += ultimo.values
        return saida
    }

    private fun gravarAtomico(linhas: List<String>) {
        val tmp = File(arquivo.parentFile, arquivo.name + ".tmp")
        if (linhas.isEmpty()) {
            arquivo.delete()
            tmp.delete()
            return
        }
        tmp.writeText(linhas.joinToString("\n", postfix = "\n"))
        if (arquivo.exists() && !arquivo.delete()) {
            // A troca abaixo ainda tenta substituir o arquivo anterior.
        }
        if (!tmp.renameTo(arquivo)) {
            arquivo.writeText(tmp.readText())
            tmp.delete()
        }
    }

    /** Acima de 3.000 linhas, tira primeiro medição normal antiga. Evento prioritário não sai em silêncio. */
    private fun reduzirSePreciso() {
        if (!arquivo.exists()) return
        val linhas = arquivo.readLines().filter { it.isNotBlank() }
        if (linhas.size <= MAXIMO) return
        val prioridade = mutableListOf<String>()
        val normais = mutableListOf<String>()
        for (linha in linhas) {
            val json = runCatching { JSONObject(linha) }.getOrNull()
            if (json != null && json.optBoolean("prioritario")) prioridade += linha else normais += linha
        }
        val vagasNormais = (MAXIMO - prioridade.size).coerceAtLeast(0)
        val manterNormais = if (normais.size > vagasNormais) normais.takeLast(vagasNormais) else normais
        val descartados = linhas.size - (prioridade.size + manterNormais.size)
        if (descartados > 0) {
            val prefs = contexto.getSharedPreferences("fila_relogio", Context.MODE_PRIVATE)
            prefs.edit().putInt("descartados", prefs.getInt("descartados", 0) + descartados).apply()
        }
        val resto = manterNormais + prioridade
        gravarAtomico(resto)
    }

    /** Uma frequência cardíaca por minuto, com a mínima e a máxima daquele minuto. */
    fun enxugar() = synchronized(TRAVA) {
        if (!arquivo.exists()) return@synchronized
        val linhas = arquivo.readLines().filter { it.isNotBlank() }
        val outras = mutableListOf<String>()
        val porMinuto = linkedMapOf<Long, JSONObject>()
        val minPorMinuto = mutableMapOf<Long, Double>()
        val maxPorMinuto = mutableMapOf<Long, Double>()
        for (linha in linhas) {
            val json = runCatching { JSONObject(linha) }.getOrNull()
            if (json == null || json.optString("tipo") != "frequencia_cardiaca") {
                outras += linha
                continue
            }
            val inicio = runCatching { Instant.parse(json.optString("inicio")).epochSecond }.getOrNull() ?: continue
            val minuto = inicio / 60
            val bpm = json.optDouble("valor")
            val minimo = minOf(bpm, json.optDouble("valor_min", bpm))
            val maximo = maxOf(bpm, json.optDouble("valor_max", bpm))
            minPorMinuto[minuto] = minOf(minPorMinuto[minuto] ?: minimo, minimo)
            maxPorMinuto[minuto] = maxOf(maxPorMinuto[minuto] ?: maximo, maximo)
            val atual = porMinuto[minuto]
            porMinuto[minuto] = if (atual == null) json else preferirFrequencia(contexto, atual, json)
        }
        val fc = porMinuto.map { (minuto, json) ->
            json.put("chave", "relogio-fc-m-$minuto")
            json.put("valor_min", minPorMinuto[minuto])
            json.put("valor_max", maxPorMinuto[minuto])
            json.remove("revisao")
            FilaRevisao.carimbar(json.toString())
        }
        val resto = outras + fc
        if (resto == linhas) return@synchronized
        gravarAtomico(resto)
    }

    fun primeiras(n: Int): List<String> = synchronized(TRAVA) {
        if (arquivo.exists()) arquivo.readLines().filter { it.isNotBlank() }.take(n) else emptyList()
    }

    fun removerIguais(linhas: Collection<String>) = synchronized(TRAVA) {
        if (!arquivo.exists() || linhas.isEmpty()) return@synchronized
        val tirar = linhas.toSet()
        gravarAtomico(arquivo.readLines().filter { it.isNotBlank() && it !in tirar })
    }

    /** Tira só a revisão confirmada. Uma confirmação antiga da mesma chave não remove a atualização nova. */
    fun removerChaves(aceitas: Collection<String>) = synchronized(TRAVA) {
        if (!arquivo.exists() || aceitas.isEmpty()) return@synchronized
        val resto = FilaRevisao.removerConfirmadas(arquivo.readLines(), aceitas.toSet())
        gravarAtomico(resto)
        contexto.getSharedPreferences("fila_relogio", Context.MODE_PRIVATE)
            .edit().putString("ultima_remocao_em", java.time.Instant.now().toString()).apply()
    }

    fun pendentes(n: Int): List<String> = synchronized(TRAVA) {
        if (!arquivo.exists()) return@synchronized emptyList()
        val aceitas = ConfirmacaoFila.idsGravados(contexto)
        arquivo.readLines().filter { linha ->
            linha.isNotBlank() && !FilaRevisao.confirmada(linha, aceitas)
        }.take(n)
    }

    fun substituir(linhas: List<String>) = synchronized(TRAVA) { gravarAtomico(linhas) }

    fun linhas(): List<String> = synchronized(TRAVA) {
        if (arquivo.exists()) arquivo.readLines().filter { it.isNotBlank() } else emptyList()
    }

    fun remover(n: Int) = synchronized(TRAVA) {
        if (!arquivo.exists()) return@synchronized
        gravarAtomico(arquivo.readLines().filter { it.isNotBlank() }.drop(n))
    }

    fun tamanho(): Int = synchronized(TRAVA) { if (arquivo.exists()) arquivo.readLines().count { it.isNotBlank() } else 0 }

    fun maisAntigaEm(): String? = synchronized(TRAVA) {
        if (!arquivo.exists()) return@synchronized null
        arquivo.readLines().firstOrNull { it.isNotBlank() }?.let { linha ->
            runCatching { JSONObject(linha).optString("inicio").ifBlank { JSONObject(linha).optString("momento") } }.getOrNull()
        }?.ifBlank { null }
    }

    fun bytes(): Long = synchronized(TRAVA) { if (arquivo.exists()) arquivo.length() else 0L }

    fun porTipoPendentes(): Map<String, Int> = synchronized(TRAVA) {
        if (!arquivo.exists()) return@synchronized emptyMap()
        val aceitas = ConfirmacaoFila.idsGravados(contexto)
        val contagem = mutableMapOf<String, Int>()
        for (linha in arquivo.readLines()) {
            if (linha.isBlank() || FilaRevisao.confirmada(linha, aceitas)) continue
            val tipo = FilaRevisao.campo(linha, "tipo").ifBlank { "outro" }
            contagem[tipo] = (contagem[tipo] ?: 0) + 1
        }
        contagem
    }

    fun confirmadasNoArquivo(): Int = synchronized(TRAVA) {
        if (!arquivo.exists()) return@synchronized 0
        val aceitas = ConfirmacaoFila.idsGravados(contexto)
        arquivo.readLines().count { it.isNotBlank() && FilaRevisao.confirmada(it, aceitas) }
    }

    fun porTipo(): Map<String, Int> = synchronized(TRAVA) {
        if (!arquivo.exists()) return@synchronized emptyMap()
        val contagem = mutableMapOf<String, Int>()
        for (linha in arquivo.readLines()) {
            if (linha.isBlank()) continue
            val tipo = runCatching { JSONObject(linha).optString("tipo") }.getOrNull().orEmpty().ifBlank { "outro" }
            contagem[tipo] = (contagem[tipo] ?: 0) + 1
        }
        contagem
    }

    fun descartados(): Int =
        contexto.getSharedPreferences("fila_relogio", Context.MODE_PRIVATE).getInt("descartados", 0)

    fun limpar() = synchronized(TRAVA) { arquivo.delete() }

    companion object {
        private val TRAVA = Any()
        // Dois dias de frequência cardíaca, uma por minuto, com folga para os totais do dia.
        const val MAXIMO = 3_000
        const val FILA_PRIORIDADE = "fila_prioridade.jsonl"
    }
}
