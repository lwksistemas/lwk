package br.com.lwksistemas.saude.descoberta

import android.content.Context
import java.io.File
import java.time.Instant
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

data class Execucao(val em: Instant, val resultado: String, val novas: Int, val detalhe: String) {
    val envioFalhou: Boolean get() = detalhe.startsWith("envio falhou")
    val falhou: Boolean get() = resultado == "erro" || resultado == "sem_permissao" || envioFalhou

    val descricao: String
        get() = when (resultado) {
            "inicio" -> "Monitoramento iniciado"
            "ok" -> when (novas) {
                0 -> "Nenhuma medição nova"
                1 -> "1 medição nova"
                else -> "$novas medições novas"
            } + when {
                envioFalhou -> " · envio falhou"
                detalhe.startsWith("enviado") -> " · enviado ao LWK"
                else -> ""
            }
            "token_expirado" -> "Leitura reiniciada"
            "sem_permissao" -> "Sem permissão de leitura"
            else -> "Erro: ${detalhe.ifBlank { resultado }}"
        }
}

data class Monitorado(val quantidade: Int, val atrasoMedianoAteAppMin: Double?, val atrasoMaximoAteAppMin: Double?)

/**
 * Guarda os resultados em CSV dentro do app (pasta privada "relatorios").
 * Nada sai do celular, a não ser que o usuário toque em "Compartilhar relatório".
 */
class Registro(contexto: Context) {

    private val pasta = File(contexto.filesDir, "relatorios").apply { mkdirs() }
    private val formato = DateTimeFormatter.ISO_OFFSET_DATE_TIME.withZone(ZoneId.systemDefault())

    fun hora(instante: Instant?): String = instante?.let { formato.format(it) } ?: ""

    private fun campo(valor: Any?): String = when (valor) {
        null -> ""
        is Double -> String.format(Locale.ROOT, "%.2f", valor)
        else -> valor.toString().replace(';', ',').replace('\n', ' ').replace('\r', ' ')
    }

    private fun linha(vararg valores: Any?): String = valores.joinToString(";") { campo(it) }

    private fun anexar(nome: String, cabecalho: String, conteudo: String) = synchronized(TRAVA) {
        val arquivo = File(pasta, nome)
        if (!arquivo.exists()) arquivo.writeText(cabecalho + "\n")
        arquivo.appendText(conteudo + "\n")
    }

    private fun sobrescrever(nome: String, cabecalho: String, linhas: List<String>) = synchronized(TRAVA) {
        File(pasta, nome).writeText((listOf(cabecalho) + linhas).joinToString("\n") + "\n")
    }

    /** Uma medição nova percebida pelo monitoramento em segundo plano. */
    fun medicaoMonitorada(vistoEm: Instant, m: Medicao) = anexar(
        MONITORAMENTO,
        "visto_pelo_app_em;tipo;medido_inicio;medido_fim;gravado_no_hc;atraso_ate_hc_min;atraso_ate_app_min;" +
            "origem;dispositivo;metodo;valor;amostras;id",
        linha(
            hora(vistoEm), m.tipo, hora(m.inicio), hora(m.fim), hora(m.gravadoNoHc),
            m.atrasoAteHcMin, minutosEntre(m.fim, vistoEm),
            m.origem, m.dispositivo, m.metodo, m.valor, m.qtdAmostras, m.id,
        ),
    )

    fun execucao(em: Instant, resultado: String, novos: Int, detalhe: String) = anexar(
        EXECUCOES,
        "executado_em;resultado;medicoes_novas;detalhe",
        linha(hora(em), resultado, novos, detalhe),
    )

    fun salvarLeitura(medicoes: List<Medicao>) = sobrescrever(
        LEITURA,
        "tipo;medido_inicio;medido_fim;gravado_no_hc;atraso_ate_hc_min;origem;dispositivo;metodo;valor;amostras;id",
        medicoes.sortedWith(compareBy({ it.tipo }, { it.fim })).map { m ->
            linha(
                m.tipo, hora(m.inicio), hora(m.fim), hora(m.gravadoNoHc), m.atrasoAteHcMin,
                m.origem, m.dispositivo, m.metodo, m.valor, m.qtdAmostras, m.id,
            )
        },
    )

    fun salvarResumo(resumos: List<Resumo>, lidoEm: Instant) = sobrescrever(
        RESUMO,
        "lido_em;tipo;situacao;registros;amostras;primeira;ultima;intervalo_mediano_min;" +
            "atraso_mediano_ate_hc_min;atraso_maximo_ate_hc_min;origens;dispositivos;metodos;ultimo_valor",
        resumos.map { r ->
            linha(
                hora(lidoEm), r.tipo.chave, r.situacao, r.registros, r.amostras, hora(r.primeira), hora(r.ultima),
                r.intervaloMedianoMin, r.atrasoMedianoMin, r.atrasoMaximoMin,
                r.origens, r.dispositivos, r.metodos, r.ultimoValor,
            )
        },
    )

    private fun linhasDe(nome: String): List<List<String>> = synchronized(TRAVA) {
        val arquivo = File(pasta, nome)
        if (!arquivo.exists()) return emptyList()
        arquivo.readLines().drop(1).filter { it.isNotBlank() }.map { it.split(';') }
    }

    private fun instante(texto: String?): Instant? =
        texto?.takeIf { it.isNotBlank() }?.let { runCatching { OffsetDateTime.parse(it).toInstant() }.getOrNull() }

    /** Todas as execuções do monitoramento, da mais antiga para a mais nova. */
    fun execucoes(): List<Execucao> = linhasDe(EXECUCOES).mapNotNull { c ->
        val em = instante(c.getOrNull(0)) ?: return@mapNotNull null
        Execucao(em, c.getOrNull(1).orEmpty(), c.getOrNull(2)?.toIntOrNull() ?: 0, c.getOrNull(3).orEmpty())
    }

    /** Medições novas vistas pelo monitoramento, agrupadas por tipo. */
    fun monitoradasPorTipo(): Map<String, Monitorado> = linhasDe(MONITORAMENTO)
        .groupBy { it.getOrNull(1).orEmpty() }
        .mapValues { (_, linhas) ->
            val atrasos = linhas.mapNotNull { it.getOrNull(6)?.toDoubleOrNull() }.sorted()
            Monitorado(
                quantidade = linhas.size,
                atrasoMedianoAteAppMin = atrasos.getOrNull(atrasos.size / 2),
                atrasoMaximoAteAppMin = atrasos.lastOrNull(),
            )
        }

    /** Pasta onde o PDF é gravado; apaga PDFs antigos para não acumular. */
    fun novoPdf(nome: String): File = synchronized(TRAVA) {
        pasta.listFiles { f -> f.name.endsWith(".pdf") }?.forEach { it.delete() }
        File(pasta, nome)
    }

    fun apagarTudo() = synchronized(TRAVA) { pasta.listFiles()?.forEach { it.delete() } }

    companion object {
        private val TRAVA = Any()
        const val MONITORAMENTO = "monitoramento.csv"
        const val EXECUCOES = "execucoes.csv"
        const val LEITURA = "leitura_7dias.csv"
        const val RESUMO = "resumo_7dias.csv"
    }
}
