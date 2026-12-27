package br.com.lwksistemas.saude.descoberta

import java.time.Duration
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

/** Formatos usados na tela e no PDF. */
object Formato {
    private val zona: ZoneId get() = ZoneId.systemDefault()
    private val dataHora = DateTimeFormatter.ofPattern("dd/MM/yyyy HH:mm")
    private val diaHora = DateTimeFormatter.ofPattern("dd/MM HH:mm")
    private val dia = DateTimeFormatter.ofPattern("dd/MM/yyyy")
    private val arquivo = DateTimeFormatter.ofPattern("yyyyMMdd_HHmm")

    fun dataHora(i: Instant?): String = i?.let { dataHora.withZone(zona).format(it) } ?: "—"
    fun diaHora(i: Instant?): String = i?.let { diaHora.withZone(zona).format(it) } ?: "—"
    fun dia(i: Instant): String = dia.withZone(zona).format(i)
    fun arquivo(i: Instant): String = arquivo.withZone(zona).format(i)

    /** Duração em minutos, escrita na unidade mais legível. */
    fun duracao(minutos: Double?): String = when {
        minutos == null -> "—"
        minutos < 1 -> "${String.format(Locale.ROOT, "%.0f", minutos * 60)} s"
        minutos < 120 -> "${String.format(Locale.ROOT, "%.0f", minutos)} min"
        minutos < 48 * 60 -> "${String.format(Locale.ROOT, "%.1f", minutos / 60).replace('.', ',')} h"
        else -> "${String.format(Locale.ROOT, "%.0f", minutos / 1440)} dias"
    }

    /** "agora", "há 5 min", "há 3 h", "há 2 dias". */
    fun relativo(i: Instant?, agora: Instant = Instant.now()): String {
        if (i == null) return "—"
        val min = Duration.between(i, agora).toMinutes()
        return when {
            min < 1 -> "agora"
            min < 60 -> "há $min min"
            min < 48 * 60 -> "há ${min / 60} h"
            else -> "há ${min / 1440} dias"
        }
    }

    /** Situação curta para tabela e cartões. */
    fun situacao(r: Resumo): String = when {
        r.registros > 0 -> "com dados"
        r.situacao.startsWith("sem dados") -> "sem dados"
        r.situacao.startsWith("erro") -> "erro"
        else -> r.situacao
    }
}
