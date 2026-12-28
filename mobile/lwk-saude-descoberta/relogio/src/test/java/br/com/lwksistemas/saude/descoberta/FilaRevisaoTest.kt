package br.com.lwksistemas.saude.descoberta

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class FilaRevisaoTest {
    private fun total(tipo: String, dia: String, fim: String, valor: String) =
        """{"tipo":"$tipo","chave":"relogio-$tipo-$dia","fim":"$fim","valor":$valor,"gravado_no_hc":"$fim"}"""

    private fun fc(chave: String, inicio: String, valor: String, minimo: String, maximo: String) =
        """{"tipo":"frequencia_cardiaca","chave":"$chave","inicio":"$inicio","fim":"$inicio","valor":$valor,"valor_min":$minimo,"valor_max":$maximo}"""

    @Test
    fun confirmacaoAntigaDaChaveNaoRemoveRevisaoNova() {
        val antiga = FilaRevisao.carimbar(total("passos", "2026-12-27", "2026-12-27T10:00:00Z", "100"))
        val nova = FilaRevisao.carimbar(total("passos", "2026-12-27", "2026-12-27T18:00:00Z", "400"))
        val aceitas = setOf("passos:relogio-passos-2026-12-27", FilaRevisao.idRevisao(antiga))
        val resto = FilaRevisao.removerConfirmadas(listOf(antiga, nova), aceitas)
        assertEquals(listOf(nova), resto)
    }

    @Test
    fun migracaoNaoUsaChaveAntigaComoProva() {
        val caloriasCedo = total("calorias", "2026-12-27", "2026-12-27T05:00:00Z", "20")
        val caloriasTarde = total("calorias", "2026-12-27", "2026-12-27T22:00:00Z", "80")
        val batimento = fc("relogio-fc-m-1", "2026-12-28T00:28:45Z", "85", "84", "86")
        val resultado = FilaRevisao.migrar(
            listOf(caloriasCedo, caloriasTarde, batimento),
            aceitasRevisao = emptySet(),
        )
        assertEquals(3, resultado.antes)
        assertEquals(2, resultado.chavesUnicas)
        assertEquals(0, resultado.comprovados)
        assertEquals(1, resultado.compactados)
        assertEquals(2, resultado.pendentes)
        assertTrue(resultado.linhas.any { it.contains("\"valor\":80") })
        assertTrue(resultado.linhas.any { it.contains("frequencia_cardiaca") })
        assertFalse(resultado.linhas.any { it.contains("\"valor\":20") })
    }

    @Test
    fun migracaoEIdempotente() {
        val linha = total("distancia", "2026-12-28", "2026-12-28T03:00:00Z", "12")
        val primeira = FilaRevisao.migrar(listOf(linha), emptySet())
        val segunda = FilaRevisao.migrar(primeira.linhas, emptySet())
        assertEquals(primeira.linhas, segunda.linhas)
        assertEquals(0, segunda.compactados)
    }

    @Test
    fun revisaoComprovadaPodeSair() {
        val linha = FilaRevisao.carimbar(fc("relogio-fc-m-2", "2026-12-28T01:00:00Z", "76", "75", "79"))
        val resultado = FilaRevisao.migrar(listOf(linha), setOf(FilaRevisao.idRevisao(linha)))
        assertEquals(1, resultado.comprovados)
        assertEquals(0, resultado.pendentes)
    }

    @Test
    fun quedaNaoECompactada() {
        val a = """{"tipo":"queda","chave":"queda-1","fim":"2026-12-28T01:00:00Z","valor":1,"prioritario":true}"""
        val b = """{"tipo":"queda","chave":"queda-1","fim":"2026-12-28T01:00:01Z","valor":1,"prioritario":true}"""
        val resultado = FilaRevisao.migrar(listOf(a, b), emptySet())
        assertEquals(2, resultado.pendentes)
        assertEquals(0, resultado.compactados)
    }
}
