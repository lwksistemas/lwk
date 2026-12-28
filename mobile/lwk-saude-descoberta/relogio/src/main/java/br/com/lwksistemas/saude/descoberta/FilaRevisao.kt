package br.com.lwksistemas.saude.descoberta

/**
 * Identidade de cada atualização da fila.
 * A chave diária se repete; a revisão muda quando o total ou o instante mudam.
 * Confirmação antiga da chave, sozinha, não prova que a revisão atual foi recebida.
 */
object FilaRevisao {
    val TOTAIS_DIARIOS = setOf("passos", "calorias", "calorias_ativas", "distancia", "andares", "elevacao")

    fun campo(json: String, nome: String): String {
        val marca = "\"$nome\""
        var i = json.indexOf(marca)
        if (i < 0) return ""
        i = json.indexOf(':', i + marca.length)
        if (i < 0) return ""
        i += 1
        while (i < json.length && json[i].isWhitespace()) i++
        if (i >= json.length) return ""
        if (json[i] == '"') {
            val fim = json.indexOf('"', i + 1)
            return if (fim < 0) "" else json.substring(i + 1, fim)
        }
        var fim = i
        while (fim < json.length && json[fim] != ',' && json[fim] != '}' && !json[fim].isWhitespace()) fim++
        return json.substring(i, fim)
    }

    fun revisaoDe(json: String): String {
        val existente = campo(json, "revisao")
        if (existente.isNotBlank()) return existente
        return revisaoCalculada(json)
    }

    fun revisaoCalculada(json: String): String {
        val tipo = campo(json, "tipo")
        val fim = campo(json, "fim").ifBlank { campo(json, "inicio") }
        val valor = campo(json, "valor")
        val minimo = campo(json, "valor_min")
        val maximo = campo(json, "valor_max")
        val gravado = campo(json, "gravado_no_hc")
        return if (tipo == "frequencia_cardiaca") {
            "f|$fim|$valor|$minimo|$maximo"
        } else {
            "d|$fim|$valor|$gravado"
        }
    }

    fun idRevisao(json: String): String {
        val tipo = campo(json, "tipo")
        val chave = campo(json, "chave")
        if (tipo.isBlank() || chave.isBlank()) return ""
        return "$tipo:$chave#${revisaoDe(json)}"
    }

    fun idLegado(json: String): String {
        val tipo = campo(json, "tipo")
        val chave = campo(json, "chave")
        if (tipo.isBlank() || chave.isBlank()) return ""
        return "$tipo:$chave"
    }

    fun carimbar(json: String): String {
        val revisao = revisaoCalculada(json)
        val atual = campo(json, "revisao")
        if (atual == revisao) return json
        val sem = if (atual.isBlank()) json.trim() else json.replace(Regex(""","revisao"\s*:\s*"[^"]*""""), "")
        val corte = sem.lastIndexOf('}')
        if (corte < 0) return json
        return sem.substring(0, corte) + ",\"revisao\":\"$revisao\"}"
    }

    fun confirmada(json: String, aceitas: Set<String>): Boolean {
        val revisao = idRevisao(json)
        if (revisao.isNotBlank() && revisao in aceitas) return true
        // Chave antiga sem revisão só confirma linha que ainda não tem revisão própria.
        if (campo(json, "revisao").isBlank()) {
            val legado = idLegado(json)
            return legado.isNotBlank() && legado in aceitas
        }
        return false
    }

    fun maisNova(a: String, b: String): String {
        val fimA = campo(a, "fim")
        val fimB = campo(b, "fim")
        if (fimA != fimB) return if (fimA >= fimB) a else b
        val gravA = campo(a, "gravado_no_hc")
        val gravB = campo(b, "gravado_no_hc")
        return if (gravA >= gravB) a else b
    }

    data class Migracao(
        val linhas: List<String>,
        val antes: Int,
        val chavesUnicas: Int,
        val comprovados: Int,
        val preservados: Int,
        val compactados: Int,
        val pendentes: Int,
    )

    /**
     * Não apaga a fila. Não usa a chave antiga confirmada como prova das atualizações seguintes.
     * Totais diários: fica a atualização pendente mais recente de cada chave.
     * Frequência cardíaca e eventos prioritários permanecem para reenvio idempotente.
     */
    fun migrar(linhas: List<String>, aceitasRevisao: Set<String>): Migracao {
        val limpas = linhas.filter { it.isNotBlank() }.map { carimbar(it) }
        val chaves = limpas.map { idLegado(it) }.filter { it.isNotBlank() }.toSet()
        val comprovados = limpas.count { confirmada(it, aceitasRevisao) }
        val restantes = limpas.filterNot { confirmada(it, aceitasRevisao) }
        val saida = mutableListOf<String>()
        val ultimoTotal = linkedMapOf<String, String>()
        var compactados = 0
        for (linha in restantes) {
            val tipo = campo(linha, "tipo")
            val prioritario = campo(linha, "prioritario") == "true"
            if (tipo in TOTAIS_DIARIOS && !prioritario) {
                val id = idLegado(linha)
                val anterior = ultimoTotal[id]
                if (anterior == null) {
                    ultimoTotal[id] = linha
                } else {
                    compactados += 1
                    ultimoTotal[id] = maisNova(anterior, linha)
                }
            } else {
                saida += linha
            }
        }
        saida += ultimoTotal.values
        return Migracao(
            linhas = saida,
            antes = limpas.size,
            chavesUnicas = chaves.size,
            comprovados = comprovados,
            preservados = saida.size,
            compactados = compactados,
            pendentes = saida.size,
        )
    }

    fun removerConfirmadas(linhas: List<String>, aceitas: Set<String>): List<String> =
        linhas.filter { it.isNotBlank() && !confirmada(it, aceitas) }
}
