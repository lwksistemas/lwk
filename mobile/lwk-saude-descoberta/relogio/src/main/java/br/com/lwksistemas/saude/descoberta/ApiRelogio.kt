package br.com.lwksistemas.saude.descoberta

import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.time.Instant

class ErroApi(
    mensagem: String,
    val desconectado: Boolean = false,
    val limite: Boolean = false,
    val retryAfterS: Int = 0,
) : IOException(mensagem)

/** Chamadas do relógio à API do LWK. Bloqueiam: usar fora da thread principal. */
object ApiRelogio {
    private const val LOTE = 1000

    private data class RespostaHttp(val codigo: Int, val corpo: JSONObject, val retryAfterS: Int)

    private fun chamar(url: String, corpo: JSONObject, conta: ContaRelogio?): RespostaHttp {
        // Só fala com o LWK (um endereço trocado não desvia os dados).
        require(url.startsWith("https://") && URL(url).host.endsWith("lwksistemas.com.br"))
        val conexao = URL(url).openConnection() as HttpURLConnection
        try {
            conexao.requestMethod = "POST"
            conexao.connectTimeout = 20_000
            conexao.readTimeout = 30_000
            conexao.setRequestProperty("Accept", "application/json")
            conexao.setRequestProperty("Content-Type", "application/json; charset=utf-8")
            conexao.setRequestProperty("User-Agent", "LWK-Saude-Relogio/${BuildConfig.VERSION_NAME}")
            if (conta != null) {
                conexao.setRequestProperty("X-Lwk-Loja", conta.loja)
                conexao.setRequestProperty("X-Dispositivo-Token", conta.token)
            }
            conexao.doOutput = true
            conexao.outputStream.use { it.write(corpo.toString().toByteArray()) }
            val codigo = conexao.responseCode
            val fluxo = if (codigo in 200..299) conexao.inputStream else conexao.errorStream
            val texto = fluxo?.bufferedReader()?.use { it.readText() }.orEmpty()
            val retry = conexao.getHeaderField("Retry-After")?.trim()?.toIntOrNull() ?: 0
            return RespostaHttp(codigo, runCatching { JSONObject(texto) }.getOrNull() ?: JSONObject(), retry)
        } finally {
            conexao.disconnect()
        }
    }

    private fun erro(resposta: RespostaHttp): ErroApi = when (resposta.codigo) {
        401 -> ErroApi("Relógio desconectado no painel.", desconectado = true)
        429 -> ErroApi("Muitos envios seguidos; tenta de novo depois.", limite = true, retryAfterS = resposta.retryAfterS)
        else -> ErroApi(resposta.corpo.optString("error").ifBlank { "Servidor respondeu ${resposta.codigo}." })
    }

    /** Registra o código que aparece na tela. */
    fun solicitar(codigo: String, segredo: String) {
        val corpo = JSONObject()
            .put("codigo", codigo)
            .put("segredo", segredo)
            .put("modelo", android.os.Build.MODEL)
            .put("versao_app", BuildConfig.VERSION_NAME)
        val resposta = chamar("${BuildConfig.API_LWK}/api/lwk-saude/celular/relogio/solicitar/", corpo, null)
        if (resposta.codigo != 201) throw erro(resposta)
    }

    data class Pareamento(val conta: ContaRelogio, val limites: JSONObject?)

    /** null enquanto o responsável não digitou o código no painel. */
    fun consultar(codigo: String, segredo: String): Pareamento? {
        val corpo = JSONObject().put("codigo", codigo).put("segredo", segredo)
        val http = chamar("${BuildConfig.API_LWK}/api/lwk-saude/celular/relogio/consultar/", corpo, null)
        if (http.codigo != 200) throw erro(http)
        val resposta = http.corpo
        return when (resposta.optString("status")) {
            "pareado" -> Pareamento(
                ContaRelogio(
                    resposta.optString("api").ifBlank { BuildConfig.API_LWK },
                    resposta.getString("loja"),
                    resposta.getString("token"),
                    resposta.optString("pessoa"),
                    resposta.optString("conta"),
                    resposta.optInt("pessoa_id", 0),
                ),
                resposta.optJSONObject("limites"),
            )
            "pendente" -> null
            else -> throw ErroApi("Código vencido.")
        }
    }

    /**
     * Envia a fila em lotes, com bateria e posições. Fila vazia ainda manda um envio (avisa que o relógio está vivo).
     * Devolve se a localização está ligada no painel.
     */
    fun enviar(
        conta: ContaRelogio,
        fila: FilaRelogio,
        bateria: JSONObject?,
        posicoes: JSONArray?,
        localizacaoPermitida: Boolean,
        rede: JSONObject? = null,
        configLocal: JSONObject? = null,
        aoResponder: (JSONObject) -> Unit = {},
    ): Boolean = synchronized(TRAVA_ENVIO) {
        // Um envio por vez: na volta da internet o envio urgente e o comum rodavam juntos e liam a mesma fila
        // (a mesma medição saía duas vezes). Com a trava, o segundo encontra a fila já esvaziada.
        enviarSemTrava(conta, fila, bateria, posicoes, localizacaoPermitida, rede, configLocal, aoResponder)
    }

    private val TRAVA_ENVIO = Any()

    private fun enviarSemTrava(
        conta: ContaRelogio,
        fila: FilaRelogio,
        bateria: JSONObject?,
        posicoes: JSONArray?,
        localizacaoPermitida: Boolean,
        rede: JSONObject?,
        configLocal: JSONObject?,
        aoResponder: (JSONObject) -> Unit,
    ): Boolean {
        var primeira = true
        var localizacao = false
        while (true) {
            val linhas = fila.pendentes(LOTE)
            if (linhas.isEmpty() && !primeira) return localizacao
            val medicoes = JSONArray()
            linhas.forEach { linha ->
                runCatching { JSONObject(linha) }.getOrNull()?.let { item ->
                    item.put("rota_envio", rede?.optString("rota").orEmpty().ifBlank { "wifi" })
                    medicoes.put(item)
                }
            }
            val corpo = JSONObject()
                .put("medicoes", medicoes)
                .put("versao_app", BuildConfig.VERSION_NAME)
                .put("version_code", BuildConfig.VERSION_CODE)
                .put("fabricante", android.os.Build.MANUFACTURER)
                .put("sistema", "Wear OS ${android.os.Build.VERSION.RELEASE}")
                .put("aparelho", modeloRelogio())
                .put("modelo", android.os.Build.MODEL)
                .put("enviado_em", Instant.now().toString())
                .put("transmitido_em", Instant.now().toString())
                .put("permissoes", JSONObject().put("localizacao", localizacaoPermitida))
                .put("diagnostico_fc", DiagnosticoFc.paraEnvio(fila.contexto()))
            if (primeira) {
                if (bateria != null) corpo.put("bateria", JSONObject().put("relogio", bateria))
                if (rede != null) corpo.put("rede", rede)
                if (configLocal != null) corpo.put("config_localizacao", configLocal)
                if (posicoes != null && posicoes.length() > 0) corpo.put("localizacoes", posicoes)
                LimitesRelogio.confirmacao(fila.contexto())?.let { corpo.put("confirmacao_limites", it) }
            }
            primeira = false
            val http = chamar("${conta.api}/api/lwk-saude/celular/medicoes/", corpo, conta)
            if (http.codigo != 200) throw erro(http)
            posicoes?.let { marcarPosicoesEnviadas(fila.contexto(), it) }
            val resposta = http.corpo
            localizacao = resposta.optBoolean("localizacao")
            aoResponder(resposta)
            if (linhas.isEmpty()) return localizacao
            if (resposta.has("aceitas")) {
                ConfirmacaoFila.aplicar(fila.contexto(), resposta)
            } else {
                fila.removerIguais(linhas)
            }
        }
    }

    fun evento(conta: ContaRelogio, evento: JSONObject) {
        val http = chamar("${conta.api}/api/lwk-saude/celular/evento/", evento, conta)
        if (http.codigo != 200) throw erro(http)
    }

    /**
     * Envio prioritário (FC fora do limite, bateria crítica, saída da área).
     * Servidor atual ainda não tem a rota: 404 volta falso e o chamador usa /medicoes/.
     */
    fun enviarPrioridade(
        conta: ContaRelogio,
        fila: FilaRelogio,
        bateria: JSONObject?,
        rede: JSONObject?,
        posicoes: JSONArray? = null,
    ): Boolean {
        val linhas = fila.pendentes(LOTE)
        if (linhas.isEmpty() && bateria == null && (posicoes == null || posicoes.length() == 0)) return true
        val medicoes = JSONArray()
        linhas.forEach { linha -> runCatching { JSONObject(linha) }.getOrNull()?.let { medicoes.put(it) } }
        val corpo = JSONObject()
            .put("medicoes", medicoes)
            .put("versao_app", BuildConfig.VERSION_NAME)
            .put("enviado_em", Instant.now().toString())
            .put("prioritario", true)
            .put("diagnostico_fc", DiagnosticoFc.paraEnvio(fila.contexto()))
        if (bateria != null) corpo.put("bateria", JSONObject().put("relogio", bateria))
        if (rede != null) corpo.put("rede", rede)
        if (posicoes != null && posicoes.length() > 0) corpo.put("localizacoes", posicoes)
        val http = chamar("${conta.api}/api/lwk-saude/celular/prioridade/", corpo, conta)
        // 400: o servidor recusou a prioridade. O lote segue pela rota normal, sem perder a medição.
        if (http.codigo == 404 || http.codigo == 400) return false
        if (http.codigo != 200) throw erro(http)
        if (http.corpo.has("aceitas")) {
            ConfirmacaoFila.aplicar(fila.contexto(), http.corpo)
        } else if (linhas.isNotEmpty()) {
            fila.removerIguais(linhas)
            FilaRelogio(fila.contexto()).removerIguais(linhas)
        }
        return true
    }

    fun posicaoJaEnviada(c: android.content.Context, posicao: JSONObject): Boolean {
        val em = posicao.optString("em")
        if (em.isBlank()) return false
        synchronized(TRAVA_POSICAO) {
            val prefs = prefsPosicao(c)
            val enviadas = prefs.getStringSet("posicoes_enviadas", emptySet()).orEmpty()
            return prefs.getString("ultima_posicao_em", "") == em || em in enviadas || em in reservadas
        }
    }

    /** Tira posição já confirmada e horário repetido no mesmo lote. */
    fun posicoesNovas(c: android.content.Context, posicoes: JSONArray?): JSONArray {
        val saida = JSONArray()
        if (posicoes == null) return saida
        val vistos = mutableSetOf<String>()
        for (i in 0 until posicoes.length()) {
            val pos = posicoes.optJSONObject(i) ?: continue
            val em = pos.optString("em")
            if (em.isBlank() || em in vistos || posicaoJaEnviada(c, pos)) continue
            vistos += em
            saida.put(pos)
        }
        return saida
    }

    fun reservarPosicoes(c: android.content.Context, posicoes: JSONArray) {
        synchronized(TRAVA_POSICAO) {
            for (i in 0 until posicoes.length()) {
                val em = posicoes.optJSONObject(i)?.optString("em").orEmpty()
                if (em.isNotBlank()) reservadas += em
            }
        }
    }

    fun liberarPosicoes(posicoes: JSONArray?) {
        if (posicoes == null) return
        synchronized(TRAVA_POSICAO) {
            for (i in 0 until posicoes.length()) {
                val em = posicoes.optJSONObject(i)?.optString("em").orEmpty()
                if (em.isNotBlank()) reservadas -= em
            }
        }
    }

    private fun marcarPosicoesEnviadas(c: android.content.Context, posicoes: JSONArray) {
        if (posicoes.length() == 0) return
        val novas = (0 until posicoes.length()).mapNotNull { i ->
            posicoes.optJSONObject(i)?.optString("em")?.takeIf { it.isNotBlank() }
        }
        if (novas.isEmpty()) return
        synchronized(TRAVA_POSICAO) {
            val prefs = prefsPosicao(c)
            val enviadas = (prefs.getStringSet("posicoes_enviadas", emptySet()).orEmpty() + novas).toList().takeLast(40).toSet()
            prefs.edit()
                .putString("ultima_posicao_em", novas.last())
                .putStringSet("posicoes_enviadas", enviadas)
                .apply()
            reservadas.clear()
        }
    }

    private fun prefsPosicao(c: android.content.Context) =
        c.getSharedPreferences("envio", android.content.Context.MODE_PRIVATE)

    private val TRAVA_POSICAO = Any()
    private val reservadas = mutableSetOf<String>()
}
