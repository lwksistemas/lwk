package br.com.lwksistemas.saude.descoberta

import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.time.Instant

class ErroApi(mensagem: String, val desconectado: Boolean = false, val limite: Boolean = false) : IOException(mensagem)

/** Chamadas do relógio à API do LWK. Bloqueiam: usar fora da thread principal. */
object ApiRelogio {
    private const val LOTE = 1000

    private fun chamar(url: String, corpo: JSONObject, conta: ContaRelogio?): Pair<Int, JSONObject> {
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
            return codigo to (runCatching { JSONObject(texto) }.getOrNull() ?: JSONObject())
        } finally {
            conexao.disconnect()
        }
    }

    private fun erro(codigo: Int, resposta: JSONObject): ErroApi = when (codigo) {
        401 -> ErroApi("Relógio desconectado no painel.", desconectado = true)
        429 -> ErroApi("Muitos envios seguidos; tenta de novo depois.", limite = true)
        else -> ErroApi(resposta.optString("error").ifBlank { "Servidor respondeu $codigo." })
    }

    /** Registra o código que aparece na tela. */
    fun solicitar(codigo: String, segredo: String) {
        val corpo = JSONObject()
            .put("codigo", codigo)
            .put("segredo", segredo)
            .put("modelo", android.os.Build.MODEL)
            .put("versao_app", BuildConfig.VERSION_NAME)
        val (status, resposta) = chamar("${BuildConfig.API_LWK}/api/lwk-saude/celular/relogio/solicitar/", corpo, null)
        if (status != 201) throw erro(status, resposta)
    }

    /** null enquanto o responsável não digitou o código no painel. */
    fun consultar(codigo: String, segredo: String): ContaRelogio? {
        val corpo = JSONObject().put("codigo", codigo).put("segredo", segredo)
        val (status, resposta) = chamar("${BuildConfig.API_LWK}/api/lwk-saude/celular/relogio/consultar/", corpo, null)
        if (status != 200) throw erro(status, resposta)
        return when (resposta.optString("status")) {
            "pareado" -> ContaRelogio(
                resposta.optString("api").ifBlank { BuildConfig.API_LWK },
                resposta.getString("loja"),
                resposta.getString("token"),
                resposta.optString("pessoa"),
                resposta.optString("conta"),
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
            val linhas = fila.primeiras(LOTE)
            if (linhas.isEmpty() && !primeira) return localizacao
            val medicoes = JSONArray()
            linhas.forEach { linha -> runCatching { JSONObject(linha) }.getOrNull()?.let { medicoes.put(it) } }
            val corpo = JSONObject()
                .put("medicoes", medicoes)
                .put("versao_app", BuildConfig.VERSION_NAME)
                .put("version_code", BuildConfig.VERSION_CODE)
                .put("fabricante", android.os.Build.MANUFACTURER)
                .put("sistema", "Wear OS ${android.os.Build.VERSION.RELEASE}")
                .put("aparelho", modeloRelogio())
                .put("modelo", android.os.Build.MODEL)
                .put("enviado_em", Instant.now().toString())
                .put("permissoes", JSONObject().put("localizacao", localizacaoPermitida))
                .put("diagnostico_fc", DiagnosticoFc.paraEnvio(fila.contexto()))
            if (primeira) {
                if (bateria != null) corpo.put("bateria", JSONObject().put("relogio", bateria))
                if (rede != null) corpo.put("rede", rede)
                if (configLocal != null) corpo.put("config_localizacao", configLocal)
                if (posicoes != null && posicoes.length() > 0) corpo.put("localizacoes", posicoes)
            }
            primeira = false
            val (status, resposta) = chamar("${conta.api}/api/lwk-saude/celular/medicoes/", corpo, conta)
            if (status != 200) throw erro(status, resposta)
            localizacao = resposta.optBoolean("localizacao")
            aoResponder(resposta)
            if (linhas.isEmpty()) return localizacao
            fila.remover(linhas.size)
        }
    }

    fun evento(conta: ContaRelogio, evento: JSONObject) {
        val (status, resposta) = chamar("${conta.api}/api/lwk-saude/celular/evento/", evento, conta)
        if (status != 200) throw erro(status, resposta)
    }
}
