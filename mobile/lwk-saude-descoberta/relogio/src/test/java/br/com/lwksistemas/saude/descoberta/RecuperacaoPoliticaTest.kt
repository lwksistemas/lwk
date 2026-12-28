package br.com.lwksistemas.saude.descoberta

import org.junit.Assert.assertEquals
import org.junit.Test

class RecuperacaoPoliticaTest {
    private val agora = 1_800_000_000_000L

    private fun base(
        carregando: Boolean = false,
        noPulso: Boolean? = true,
        pulsoLidoEmMs: Long? = agora - 60_000L,
        ultimoCallbackMs: Long? = agora - 10 * 60_000L,
        registroOk: Boolean = true,
        emExecucao: Boolean = false,
        tentativas: Int = 0,
        ultimaTentativaMs: Long? = null,
        falhaPersistente: Boolean = false,
        tentativasNaJanela: Int = 0,
        permissoes: Boolean = true,
    ) = RecuperacaoPolitica.Entrada(
        agoraMs = agora,
        permissoes = permissoes,
        carregando = carregando,
        noPulso = noPulso,
        pulsoLidoEmMs = pulsoLidoEmMs,
        ultimoCallbackMs = ultimoCallbackMs,
        ultimoRegistroMs = agora - 60 * 60_000L,
        registroOk = registroOk,
        emExecucao = emExecucao,
        tentativasConsecutivas = tentativas,
        ultimaTentativaMs = ultimaTentativaMs,
        janelaInicioMs = agora - 30 * 60_000L,
        tentativasNaJanela = tentativasNaJanela,
        falhaPersistente = falhaPersistente,
    )

    @Test
    fun callbackRecenteNaoRecupera() {
        val d = RecuperacaoPolitica.decidir(base())
        assertEquals("nenhuma", d.acao)
        assertEquals("callback_no_intervalo_wear", d.motivo)
    }

    @Test
    fun ausenciaCompletaDeCallbackRecupera() {
        val d = RecuperacaoPolitica.decidir(base(ultimoCallbackMs = agora - 50 * 60_000L))
        assertEquals("recuperar", d.acao)
        assertEquals("callback_parado", d.motivo)
    }

    @Test
    fun listenerRegistradoSemEntregaRecupera() {
        val d = RecuperacaoPolitica.decidir(base(ultimoCallbackMs = null))
        assertEquals("recuperar", d.acao)
        assertEquals("sem_callback", d.motivo)
    }

    @Test
    fun carregandoNaoRecupera() {
        val d = RecuperacaoPolitica.decidir(base(carregando = true, ultimoCallbackMs = agora - 90 * 60_000L))
        assertEquals("nenhuma", d.acao)
        assertEquals("carregando", d.motivo)
    }

    @Test
    fun foraDoPulsoNaoRecupera() {
        val d = RecuperacaoPolitica.decidir(base(noPulso = false, ultimoCallbackMs = agora - 90 * 60_000L))
        assertEquals("nenhuma", d.acao)
        assertEquals("fora_do_pulso", d.motivo)
    }

    @Test
    fun pulsoAntigoFicaDesconhecido() {
        val d = RecuperacaoPolitica.decidir(
            base(pulsoLidoEmMs = agora - 25 * 60_000L, ultimoCallbackMs = agora - 90 * 60_000L),
        )
        assertEquals("nenhuma", d.acao)
        assertEquals("pulso_desconhecido", d.motivo)
    }

    @Test
    fun retornoAoPulsoSemCallbackRecupera() {
        val d = RecuperacaoPolitica.decidir(
            base(noPulso = true, pulsoLidoEmMs = agora - 30_000L, ultimoCallbackMs = agora - 4 * 60 * 60_000L),
        )
        assertEquals("recuperar", d.acao)
    }

    @Test
    fun execucaoSimultaneaEBloqueada() {
        val d = RecuperacaoPolitica.decidir(base(emExecucao = true, ultimoCallbackMs = agora - 90 * 60_000L))
        assertEquals("recuperacao_em_andamento", d.motivo)
    }

    @Test
    fun intervaloProgressivoAposTentativa() {
        val d = RecuperacaoPolitica.decidir(
            base(ultimoCallbackMs = agora - 90 * 60_000L, tentativas = 1, ultimaTentativaMs = agora - 5 * 60_000L),
        )
        assertEquals("intervalo_progressivo", d.motivo)
    }

    @Test
    fun limiteDaJanela() {
        val d = RecuperacaoPolitica.decidir(
            base(ultimoCallbackMs = agora - 90 * 60_000L, tentativasNaJanela = 4, tentativas = 4),
        )
        assertEquals("limite_janela", d.motivo)
    }

    @Test
    fun falhaPersistenteEsperaDuasHoras() {
        val d = RecuperacaoPolitica.decidir(
            base(
                ultimoCallbackMs = agora - 90 * 60_000L,
                falhaPersistente = true,
                ultimaTentativaMs = agora - 30 * 60_000L,
                tentativas = 4,
            ),
        )
        assertEquals("falha_persistente", d.motivo)
    }

    @Test
    fun semRegistroConfirmadoPedeRegistro() {
        val d = RecuperacaoPolitica.decidir(base(registroOk = false, ultimoCallbackMs = null))
        assertEquals("registrar", d.acao)
    }

    @Test
    fun semPermissaoNaoRecupera() {
        val d = RecuperacaoPolitica.decidir(base(permissoes = false, ultimoCallbackMs = agora - 90 * 60_000L))
        assertEquals("sem_permissao", d.motivo)
    }
}
