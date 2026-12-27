package br.com.lwksistemas.saude.descoberta

import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Typeface
import android.graphics.pdf.PdfDocument
import java.io.File
import java.time.Duration
import java.time.Instant

/** Tudo o que entra no relatório, já calculado. */
data class DadosRelatorio(
    val geradoEm: Instant,
    val aparelho: String,
    val android: String,
    val permissoesLiberadas: Int,
    val permissoesTotal: Int,
    val segundoPlano: Boolean,
    val historico: Boolean,
    val bateriaLiberada: Boolean,
    val monitorAtivo: Boolean,
    val resumos: List<Resumo>,
    val execucoes: List<Execucao>,
    val monitorados: Map<String, Monitorado>,
    val contaLwk: String = "",
)

/**
 * Gera o relatório em PDF (A4) com a API nativa do Android, sem bibliotecas extras.
 * O arquivo fica na pasta privada do app até o usuário compartilhar.
 */
class RelatorioPdf {

    private val largura = 595
    private val altura = 842
    private val margem = 40f
    private val util = largura - 2 * margem
    private val limiteInferior = altura - 56f

    private val doc = PdfDocument()
    private var pagina: PdfDocument.Page? = null
    private lateinit var tela: Canvas
    private var numero = 0
    private var y = 0f

    private fun pincel(tamanho: Float, cor: Int = CINZA_ESCURO, negrito: Boolean = false) = Paint().apply {
        isAntiAlias = true
        textSize = tamanho
        color = cor
        typeface = Typeface.create(Typeface.SANS_SERIF, if (negrito) Typeface.BOLD else Typeface.NORMAL)
    }

    private val texto = pincel(9.5f)
    private val textoNegrito = pincel(9.5f, negrito = true)
    private val textoCinza = pincel(8.5f, CINZA)
    private val titulo = pincel(13f, VERDE_ESCURO, negrito = true)
    private val celula = pincel(8.5f)
    private val celulaNegrito = pincel(8.5f, negrito = true)
    private val cabecalhoTabela = pincel(8f, BRANCO, negrito = true)
    private val preenchimento = Paint().apply { isAntiAlias = true; style = Paint.Style.FILL }
    private val contorno = Paint().apply { isAntiAlias = true; style = Paint.Style.STROKE; strokeWidth = 0.8f }

    fun gerar(d: DadosRelatorio, destino: File) {
        novaPagina(d)
        blocoAparelho(d)
        blocoConclusao(d)
        tabelaMedicoes(d)
        detalhes(d)
        monitoramento(d)
        fecharPagina()
        destino.outputStream().use { doc.writeTo(it) }
        doc.close()
    }

    // ---------- páginas ----------

    private fun novaPagina(d: DadosRelatorio) {
        numero++
        val p = doc.startPage(PdfDocument.PageInfo.Builder(largura, altura, numero).create())
        pagina = p
        tela = p.canvas
        if (numero == 1) {
            preenchimento.color = VERDE_ESCURO
            tela.drawRect(0f, 0f, largura.toFloat(), 96f, preenchimento)
            preenchimento.color = VERDE
            tela.drawRect(0f, 92f, largura.toFloat(), 96f, preenchimento)
            tela.drawText("LWK Saúde", margem, 44f, pincel(22f, BRANCO, negrito = true))
            tela.drawText("Relatório de teste do relógio", margem, 64f, pincel(11f, BRANCO_SUAVE))
            val direita = pincel(9f, BRANCO_SUAVE).apply { textAlign = Paint.Align.RIGHT }
            tela.drawText("Gerado em", largura - margem, 44f, direita)
            tela.drawText(
                Formato.dataHora(d.geradoEm), largura - margem, 60f,
                pincel(11f, BRANCO, negrito = true).apply { textAlign = Paint.Align.RIGHT },
            )
            y = 124f
        } else {
            tela.drawText("LWK Saúde · Relatório de teste do relógio", margem, 34f, pincel(9f, VERDE_ESCURO, negrito = true))
            tela.drawText(
                Formato.dataHora(d.geradoEm), largura - margem, 34f,
                pincel(9f, CINZA).apply { textAlign = Paint.Align.RIGHT },
            )
            contorno.color = CINZA_LINHA
            tela.drawLine(margem, 42f, largura - margem, 42f, contorno)
            y = 66f
        }
        dadosPagina = d
    }

    private var dadosPagina: DadosRelatorio? = null

    private fun fecharPagina() {
        val p = pagina ?: return
        contorno.color = CINZA_LINHA
        tela.drawLine(margem, altura - 40f, largura - margem, altura - 40f, contorno)
        tela.drawText(
            dadosPagina?.contaLwk?.takeIf { it.isNotBlank() }?.let { "Gerado no celular pelo app LWK Saúde. Medições enviadas à conta LWK $it." }
                ?: "Gerado no celular pelo app LWK Saúde. Celular não pareado: nada foi enviado a servidor.",
            margem, altura - 26f, textoCinza,
        )
        tela.drawText("Página $numero", largura - margem, altura - 26f, pincel(8.5f, CINZA).apply { textAlign = Paint.Align.RIGHT })
        doc.finishPage(p)
        pagina = null
    }

    /** Garante espaço; se não houver, abre outra página. */
    private fun reservar(altura: Float) {
        if (y + altura > limiteInferior) {
            fecharPagina()
            novaPagina(dadosPagina!!)
        }
    }

    // ---------- utilitários ----------

    private fun quebrar(conteudo: String, p: Paint, max: Float): List<String> {
        val linhas = mutableListOf<String>()
        conteudo.split('\n').forEach { paragrafo ->
            var atual = ""
            paragrafo.split(' ').forEach { palavra ->
                val teste = if (atual.isEmpty()) palavra else "$atual $palavra"
                if (p.measureText(teste) <= max) {
                    atual = teste
                } else {
                    if (atual.isNotEmpty()) linhas += atual
                    // Palavra maior que a coluna: corta.
                    var resto = palavra
                    while (p.measureText(resto) > max && resto.length > 1) {
                        val n = p.breakText(resto, true, max, null).coerceAtLeast(1)
                        linhas += resto.substring(0, n)
                        resto = resto.substring(n)
                    }
                    atual = resto
                }
            }
            linhas += atual
        }
        return linhas
    }

    private fun paragrafo(conteudo: String, p: Paint = texto, recuo: Float = 0f, entrelinha: Float = 13f) {
        quebrar(conteudo, p, util - recuo).forEach {
            reservar(entrelinha)
            tela.drawText(it, margem + recuo, y + p.textSize, p)
            y += entrelinha
        }
    }

    private fun tituloSecao(nome: String) {
        reservar(40f)
        y += 10f
        preenchimento.color = VERDE
        tela.drawRoundRect(RectF(margem, y + 2f, margem + 4f, y + 16f), 2f, 2f, preenchimento)
        tela.drawText(nome, margem + 12f, y + 14f, titulo)
        y += 26f
    }

    private fun sim(ok: Boolean) = if (ok) "liberada" else "NÃO liberada"

    // ---------- blocos ----------

    private fun blocoAparelho(d: DadosRelatorio) {
        val inicio = d.geradoEm.minus(Duration.ofDays(7))
        val linhas = listOf(
            "Celular" to "${d.aparelho} · Android ${d.android}",
            "Período analisado" to "${Formato.dia(inicio)} a ${Formato.dia(d.geradoEm)} (últimos 7 dias)",
            "Permissões de leitura" to "${d.permissoesLiberadas} de ${d.permissoesTotal}",
            "Leitura em segundo plano" to sim(d.segundoPlano),
            "Histórico antigo" to sim(d.historico),
            "Economia de bateria" to if (d.bateriaLiberada) "app liberado" else "app pode ser pausado pelo Android",
            "Monitoramento a cada 15 min" to if (d.monitorAtivo) "ativo" else "desligado",
        )
        val alturaBloco = linhas.size * 15f + 16f
        preenchimento.color = CINZA_FUNDO
        tela.drawRoundRect(RectF(margem, y, margem + util, y + alturaBloco), 8f, 8f, preenchimento)
        var linhaY = y + 20f
        linhas.forEach { (rotulo, valor) ->
            tela.drawText(rotulo, margem + 14f, linhaY, textoCinza)
            tela.drawText(valor, margem + 170f, linhaY, textoNegrito)
            linhaY += 15f
        }
        y += alturaBloco + 12f
    }

    private fun blocoConclusao(d: DadosRelatorio) {
        val comDados = d.resumos.filter { it.registros > 0 }
        val permissoesOk = d.permissoesLiberadas == d.permissoesTotal
        val c = when {
            comDados.isNotEmpty() -> Conclusao(
                VERDE_FUNDO, VERDE_ESCURO, "${comDados.size} de ${d.resumos.size} indicadores com dados no Health Connect",
                "Recebidas: ${comDados.joinToString(", ") { it.tipo.nome }}.",
            )
            permissoesOk -> Conclusao(
                AMBAR_FUNDO, AMBAR, "Nenhuma medição chegou ao Health Connect",
                "O app tem todas as permissões, mas o Samsung Health ainda não gravou dados no Health Connect. " +
                    "Abra o Samsung Health › Configurações › Health Connect, confira se a sincronização está ligada " +
                    "e use o relógio por algumas horas antes de gerar outro relatório.",
            )
            else -> Conclusao(
                VERMELHO_FUNDO, VERMELHO, "Permissões incompletas",
                "Libere todas as permissões no app e gere o relatório de novo.",
            )
        }
        val linhasCorpo = quebrar(c.corpo, texto, util - 28f)
        val alturaBloco = 34f + linhasCorpo.size * 13f
        reservar(alturaBloco + 12f)
        preenchimento.color = c.fundo
        val caixa = RectF(margem, y, margem + util, y + alturaBloco)
        tela.drawRoundRect(caixa, 8f, 8f, preenchimento)
        contorno.color = c.cor
        tela.drawRoundRect(caixa, 8f, 8f, contorno)
        tela.drawText(c.titulo, margem + 14f, y + 20f, pincel(11f, c.cor, negrito = true))
        var linhaY = y + 36f
        linhasCorpo.forEach { tela.drawText(it, margem + 14f, linhaY, texto); linhaY += 13f }
        y += alturaBloco + 8f
    }

    private val colunas = listOf(
        "Medição" to 118f, "Situação" to 58f, "Registros" to 52f, "Última medição" to 74f,
        "Intervalo típico" to 62f, "Atraso até o HC" to 62f, "Último valor" to 89f,
    )

    private fun linhaTabela(valores: List<String>, cabecalho: Boolean, zebra: Boolean, corSituacao: Int? = null) {
        val linhasPorCelula = valores.mapIndexed { i, v ->
            quebrar(v, if (cabecalho) cabecalhoTabela else celula, colunas[i].second - 8f)
        }
        val alturaLinha = linhasPorCelula.maxOf { it.size } * 11f + 10f
        if (!cabecalho && y + alturaLinha > limiteInferior) {
            fecharPagina()
            novaPagina(dadosPagina!!)
            cabecalhoDaTabela()
        }
        if (cabecalho || zebra) {
            preenchimento.color = if (cabecalho) VERDE_ESCURO else CINZA_FUNDO
            tela.drawRect(margem, y, margem + util, y + alturaLinha, preenchimento)
        }
        var x = margem
        linhasPorCelula.forEachIndexed { i, linhas ->
            val p = when {
                cabecalho -> cabecalhoTabela
                i == 0 -> celulaNegrito
                i == 1 && corSituacao != null -> pincel(8.5f, corSituacao, negrito = true)
                else -> celula
            }
            var ly = y + 14f
            linhas.forEach { tela.drawText(it, x + 4f, ly, p); ly += 11f }
            x += colunas[i].second
        }
        y += alturaLinha
    }

    private fun cabecalhoDaTabela() = linhaTabela(colunas.map { it.first }, cabecalho = true, zebra = false)

    private fun tabelaMedicoes(d: DadosRelatorio) {
        tituloSecao("Medições dos últimos 7 dias")
        reservar(60f)
        cabecalhoDaTabela()
        d.resumos.forEachIndexed { i, r ->
            val situacao = Formato.situacao(r)
            val cor = when (situacao) {
                "com dados" -> VERDE_ESCURO
                "sem dados" -> CINZA
                else -> VERMELHO
            }
            linhaTabela(
                listOf(
                    r.tipo.nome,
                    situacao,
                    if (r.registros > 0) "${r.registros}" + if (r.amostras != r.registros) " (${r.amostras} amostras)" else "" else "—",
                    Formato.dataHora(r.ultima),
                    Formato.duracao(r.intervaloMedianoMin),
                    Formato.duracao(r.atrasoMedianoMin),
                    r.ultimoValor.ifBlank { "—" },
                ),
                cabecalho = false, zebra = i % 2 == 1, corSituacao = cor,
            )
        }
        y += 6f
        paragrafo(
            "Intervalo típico: tempo mais comum entre duas medições. Atraso até o HC: tempo entre a medição no " +
                "relógio e o dado aparecer no Health Connect (mediana).",
            textoCinza, entrelinha = 11f,
        )
    }

    private fun detalhes(d: DadosRelatorio) {
        val comDados = d.resumos.filter { it.registros > 0 }
        if (comDados.isEmpty()) return
        tituloSecao("De onde vêm os dados")
        comDados.forEach { r ->
            reservar(60f)
            paragrafo(r.tipo.nome, textoNegrito)
            paragrafo("Primeira medição: ${Formato.dataHora(r.primeira)} · Atraso máximo até o HC: ${Formato.duracao(r.atrasoMaximoMin)}", texto, 10f)
            paragrafo("App de origem: ${r.origens}", texto, 10f)
            paragrafo("Aparelho: ${r.dispositivos}", texto, 10f)
            paragrafo("Forma de gravação: ${r.metodos}", texto, 10f)
            y += 6f
        }
    }

    private fun monitoramento(d: DadosRelatorio) {
        tituloSecao("Monitoramento em segundo plano")
        if (d.execucoes.isEmpty()) {
            paragrafo("O monitoramento ainda não rodou. Ligue-o no app para medir o atraso em tempo real.")
            return
        }
        val falhas = d.execucoes.count { it.falhou }
        val primeira = d.execucoes.first().em
        val ultima = d.execucoes.last().em
        val horas = Duration.between(primeira, ultima).toMinutes() / 60.0
        val esperadas = (horas * 4).toInt() + 1
        paragrafo(
            "Execuções: ${d.execucoes.size} (esperadas cerca de $esperadas em ${Formato.duracao(horas * 60)}) · " +
                "Falhas: $falhas · Primeira: ${Formato.dataHora(primeira)} · Última: ${Formato.dataHora(ultima)}",
        )
        y += 4f
        if (d.monitorados.isEmpty()) {
            paragrafo("Nenhuma medição nova foi percebida pelo monitoramento até agora.", textoCinza)
        } else {
            d.monitorados.entries.sortedByDescending { it.value.quantidade }.forEach { (chave, m) ->
                val nome = TiposSaude.todos.firstOrNull { it.chave == chave }?.nome ?: chave
                paragrafo(
                    "$nome: ${m.quantidade} ${if (m.quantidade == 1) "medição nova" else "medições novas"} · atraso típico até o app ${Formato.duracao(m.atrasoMedianoAteAppMin)}, " +
                        "máximo ${Formato.duracao(m.atrasoMaximoAteAppMin)}",
                    texto, 10f,
                )
            }
        }
        val recentes = d.execucoes.takeLast(12).reversed()
        y += 6f
        paragrafo("Últimas execuções", textoNegrito)
        recentes.forEach { paragrafo("${Formato.dataHora(it.em)}  ·  ${it.descricao}", if (it.falhou) pincel(9.5f, VERMELHO) else texto, 10f) }
    }

    private class Conclusao(val fundo: Int, val cor: Int, val titulo: String, val corpo: String)

    private companion object {
        const val VERDE_ESCURO = 0xFF0F766E.toInt()
        const val VERDE = 0xFF14B8A6.toInt()
        const val VERDE_FUNDO = 0xFFF0FDFA.toInt()
        const val AMBAR = 0xFFB45309.toInt()
        const val AMBAR_FUNDO = 0xFFFFF7ED.toInt()
        const val VERMELHO = 0xFFB91C1C.toInt()
        const val VERMELHO_FUNDO = 0xFFFEF2F2.toInt()
        const val CINZA_ESCURO = 0xFF1F2937.toInt()
        const val CINZA = 0xFF6B7280.toInt()
        const val CINZA_LINHA = 0xFFD1D5DB.toInt()
        const val CINZA_FUNDO = 0xFFF3F4F6.toInt()
        const val BRANCO = 0xFFFFFFFF.toInt()
        const val BRANCO_SUAVE = 0xFFCCFBF1.toInt()
    }
}
