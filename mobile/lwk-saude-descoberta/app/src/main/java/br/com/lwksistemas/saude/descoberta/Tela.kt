package br.com.lwksistemas.saude.descoberta

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsTopHeight
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.DirectionsWalk
import androidx.compose.material.icons.automirrored.filled.ShowChart
import androidx.compose.material.icons.filled.Air
import androidx.compose.material.icons.filled.BatteryChargingFull
import androidx.compose.material.icons.filled.Bedtime
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.CloudDone
import androidx.compose.material.icons.filled.QrCodeScanner
import androidx.compose.material.icons.filled.DeviceThermostat
import androidx.compose.material.icons.filled.Error
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material.icons.filled.FitnessCenter
import androidx.compose.material.icons.filled.HealthAndSafety
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.MonitorHeart
import androidx.compose.material.icons.filled.PictureAsPdf
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Schedule
import androidx.compose.material.icons.filled.Speed
import androidx.compose.material.icons.filled.Thermostat
import androidx.compose.material.icons.filled.VerifiedUser
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material.icons.filled.WaterDrop
import androidx.compose.material.icons.filled.Watch
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.health.connect.client.HealthConnectClient

data class Estado(
    val conta: Conta? = null,
    val relogio: Bateria.Leitura? = null,
    val envio: SituacaoEnvio = SituacaoEnvio(null, "", 0),
    val pareando: Boolean = false,
    val enviando: Boolean = false,
    val sdk: Int = -1,
    val concedidas: Set<String> = emptySet(),
    val bateriaLiberada: Boolean = false,
    val monitorAtivo: Boolean = false,
    val lendo: Boolean = false,
    val gerandoPdf: Boolean = false,
    val ultimaLeitura: java.time.Instant? = null,
    val resumos: List<Resumo> = emptyList(),
    val execucoes: List<Execucao> = emptyList(),
) {
    val disponivel: Boolean get() = sdk == HealthConnectClient.SDK_AVAILABLE
    val liberadas: Int get() = TiposSaude.todasPermissoes.count { it in concedidas }
    val permissoesOk: Boolean get() = liberadas == TiposSaude.todasPermissoes.size
    val comDados: Int get() = resumos.count { it.registros > 0 }

    /** Tudo liberado, leitura feita e nada chegou: o problema está no Samsung Health. */
    val samsungSemDados: Boolean get() = permissoesOk && resumos.isNotEmpty() && comDados == 0
}

class Acoes(
    val pedirPermissoes: () -> Unit,
    val instalarHealthConnect: () -> Unit,
    val abrirHealthConnect: () -> Unit,
    val abrirSamsungHealth: () -> Unit,
    val liberarBateria: () -> Unit,
    val alternarMonitor: () -> Unit,
    val atualizar: () -> Unit,
    val gerarPdf: () -> Unit,
    val apagar: () -> Unit,
    val lerQr: () -> Unit,
    val enviarAgora: () -> Unit,
    val desparear: () -> Unit,
)

private val formaCartao = RoundedCornerShape(20.dp)

@Composable
private fun Cartao(modifier: Modifier = Modifier, conteudo: @Composable () -> Unit) = Card(
    modifier = modifier.fillMaxWidth(),
    shape = formaCartao,
    colors = CardDefaults.cardColors(containerColor = Color.White),
    border = BorderStroke(1.dp, Cores.Borda),
) { conteudo() }

@Composable
fun Tela(e: Estado, a: Acoes) {
    var confirmarApagar by remember { mutableStateOf(false) }

    Column(Modifier.fillMaxSize().background(Cores.Fundo)) {
        // Faixa fixa atrás da barra de status: o conteúdo rolado não passa por baixo dos ícones.
        Spacer(Modifier.fillMaxWidth().windowInsetsTopHeight(WindowInsets.statusBars).background(Cores.Verde))
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
            Conteudo(e, a, aoApagar = { confirmarApagar = true })
        }
    }

    if (confirmarApagar) {
        AlertDialog(
            onDismissRequest = { confirmarApagar = false },
            title = { Text("Apagar dados do teste?") },
            text = { Text("Apaga as leituras e o histórico do monitoramento guardados neste app. Os dados do Samsung Health não são afetados.") },
            confirmButton = {
                TextButton(onClick = { confirmarApagar = false; a.apagar() }) { Text("Apagar", color = Cores.Vermelho) }
            },
            dismissButton = { TextButton(onClick = { confirmarApagar = false }) { Text("Cancelar") } },
        )
    }
}

@Composable
private fun Conteudo(e: Estado, a: Acoes, aoApagar: () -> Unit) {
    Column {
        Cabecalho(e)
        Column(
            Modifier
                .padding(horizontal = 16.dp)
                .padding(top = 16.dp, bottom = 24.dp)
                .navigationBarsPadding(),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            ContaLwk(e, a)
            Preparacao(e, a)
            if (e.samsungSemDados) AvisoSamsung(a)
            if (e.disponivel) Relatorio(e, a)
            if (e.resumos.isNotEmpty()) Medicoes(e)
            if (e.disponivel) Monitoramento(e)
            Rodape(e, a, aoApagar)
        }
    }
}

@Composable
private fun Cabecalho(e: Estado) {
    Box(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(bottomStart = 28.dp, bottomEnd = 28.dp))
            .background(Brush.linearGradient(listOf(Cores.Verde, Cores.VerdeClaro)))
            .padding(horizontal = 20.dp, vertical = 20.dp),
    ) {
        Column(verticalArrangement = Arrangement.spacedBy(16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(
                    Modifier
                        .size(52.dp)
                        .clip(CircleShape)
                        .background(Color.White.copy(alpha = 0.18f)),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(Icons.Filled.HealthAndSafety, contentDescription = null, tint = Color.White, modifier = Modifier.size(30.dp))
                }
                Spacer(Modifier.width(14.dp))
                Column {
                    Text("LWK Saúde", style = MaterialTheme.typography.headlineSmall, color = Color.White, fontWeight = FontWeight.Bold)
                    Text("Teste do relógio Galaxy Watch", style = MaterialTheme.typography.bodyMedium, color = Color.White.copy(alpha = 0.85f))
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Etiqueta(
                    if (e.monitorAtivo) "Monitorando" else "Monitoramento parado",
                    if (e.monitorAtivo) Icons.Filled.MonitorHeart else Icons.Filled.Schedule,
                )
                if (e.conta == null) {
                    Etiqueta("Dados só neste celular", Icons.Filled.Lock)
                } else {
                    Etiqueta("Conectado ao LWK", Icons.Filled.CloudDone)
                }
            }
        }
    }
}

@Composable
private fun Etiqueta(texto: String, icone: ImageVector) {
    Row(
        Modifier
            .clip(RoundedCornerShape(50))
            .background(Color.White.copy(alpha = 0.18f))
            .padding(horizontal = 12.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(icone, contentDescription = null, tint = Color.White, modifier = Modifier.size(16.dp))
        Spacer(Modifier.width(6.dp))
        Text(texto, style = MaterialTheme.typography.labelMedium, color = Color.White)
    }
}

@Composable
private fun TituloSecao(titulo: String, subtitulo: String? = null) {
    Column(Modifier.padding(horizontal = 4.dp)) {
        Text(titulo, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
        if (subtitulo != null) Text(subtitulo, style = MaterialTheme.typography.bodySmall, color = Cores.Cinza)
    }
}

@Composable
private fun ContaLwk(e: Estado, a: Acoes) {
    var confirmar by remember { mutableStateOf(false) }
    val conta = e.conta
    TituloSecao("Conta LWK", if (conta == null) "Envie as medições para o painel da família" else "Enviando para o painel")
    Cartao {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            if (conta == null) {
                Text(
                    "No painel LWK Saúde, abra a pessoa monitorada e toque em \"Parear celular\". Depois leia o QR code aqui.",
                    style = MaterialTheme.typography.bodyMedium,
                )
                Button(
                    onClick = a.lerQr,
                    enabled = !e.pareando,
                    modifier = Modifier.fillMaxWidth().height(52.dp),
                    shape = RoundedCornerShape(14.dp),
                ) {
                    if (e.pareando) {
                        CircularProgressIndicator(Modifier.size(20.dp), color = Color.White, strokeWidth = 2.dp)
                        Spacer(Modifier.width(10.dp))
                        Text("Pareando…")
                    } else {
                        Icon(Icons.Filled.QrCodeScanner, contentDescription = null, modifier = Modifier.size(20.dp))
                        Spacer(Modifier.width(10.dp))
                        Text("Ler QR code", fontWeight = FontWeight.SemiBold)
                    }
                }
            } else {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Filled.CloudDone, contentDescription = null, tint = Cores.Verde)
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)) {
                        Text(conta.pessoa.ifBlank { "Pessoa monitorada" }, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.Medium)
                        Text(conta.nomeConta.ifBlank { "Conta LWK" }, style = MaterialTheme.typography.bodySmall, color = Cores.Cinza)
                    }
                }
                val envio = e.envio
                Text(
                    "Último envio: ${if (envio.ultimoEnvio == null) "ainda não" else Formato.relativo(envio.ultimoEnvio)}" +
                        if (envio.pendentes > 0) " · ${envio.pendentes} na fila" else "",
                    style = MaterialTheme.typography.bodySmall,
                    color = Cores.Cinza,
                )
                val relogio = e.relogio
                Text(
                    if (relogio == null) {
                        "Relógio: instale o app LWK Saúde no relógio para avisar a bateria."
                    } else {
                        "Relógio${relogio.nome.takeIf { it.isNotBlank() }?.let { " ($it)" } ?: ""}: ${relogio.nivel}% de bateria" +
                            (if (relogio.carregando) ", carregando" else "") + " · ${Formato.relativo(relogio.em)}"
                    },
                    style = MaterialTheme.typography.bodySmall,
                    color = if (relogio != null && relogio.nivel < 15 && !relogio.carregando) Cores.Vermelho else Cores.Cinza,
                )
                if (envio.ultimoErro.isNotBlank()) {
                    Text(envio.ultimoErro, style = MaterialTheme.typography.bodySmall, color = Cores.Vermelho)
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilledTonalButton(onClick = a.enviarAgora, enabled = !e.enviando) {
                        Text(if (e.enviando) "Enviando…" else "Enviar agora")
                    }
                    TextButton(onClick = { confirmar = true }) { Text("Desparear", color = Cores.Vermelho) }
                }
            }
        }
    }
    if (confirmar) {
        AlertDialog(
            onDismissRequest = { confirmar = false },
            title = { Text("Desparear este celular?") },
            text = { Text("O celular para de enviar medições. Para voltar, gere um QR novo no painel.") },
            confirmButton = { TextButton(onClick = { confirmar = false; a.desparear() }) { Text("Desparear", color = Cores.Vermelho) } },
            dismissButton = { TextButton(onClick = { confirmar = false }) { Text("Cancelar") } },
        )
    }
}

@Composable
private fun Preparacao(e: Estado, a: Acoes) {
    val feitos = listOf(e.disponivel, e.permissoesOk, e.bateriaLiberada, e.monitorAtivo).count { it }
    TituloSecao("Preparação", if (feitos == 4) "Tudo pronto" else "$feitos de 4 etapas concluídas")
    Cartao {
        Column(Modifier.padding(vertical = 6.dp)) {
            val textoSdk = when (e.sdk) {
                HealthConnectClient.SDK_AVAILABLE -> "Disponível neste celular"
                HealthConnectClient.SDK_UNAVAILABLE_PROVIDER_UPDATE_REQUIRED -> "Precisa instalar ou atualizar"
                HealthConnectClient.SDK_UNAVAILABLE -> "Não suportado neste celular"
                else -> "Verificando…"
            }
            Etapa(1, e.disponivel, "Health Connect", textoSdk,
                acao = if (e.sdk == HealthConnectClient.SDK_UNAVAILABLE_PROVIDER_UPDATE_REQUIRED) "Instalar" else null,
                aoClicar = a.instalarHealthConnect)
            Divisor()
            Etapa(2, e.permissoesOk, "Permissões de leitura",
                "${e.liberadas} de ${TiposSaude.todasPermissoes.size} liberadas",
                acao = if (e.disponivel && !e.permissoesOk) "Liberar" else null, aoClicar = a.pedirPermissoes)
            Divisor()
            Etapa(3, e.bateriaLiberada, "Economia de bateria",
                if (e.bateriaLiberada) "App liberado para rodar em segundo plano" else "O Android pode pausar a leitura",
                acao = if (!e.bateriaLiberada) "Liberar" else null, aoClicar = a.liberarBateria)
            Divisor()
            Etapa(4, e.monitorAtivo, "Monitoramento",
                if (e.monitorAtivo) "Lê o Health Connect a cada 15 minutos" else "Mede o atraso dos dados em tempo real",
                acao = if (e.disponivel && e.permissoesOk && !e.monitorAtivo) "Ligar" else null, aoClicar = a.alternarMonitor)
        }
    }
}

@Composable
private fun Divisor() = HorizontalDivider(Modifier.padding(start = 64.dp), color = Cores.Borda)

@Composable
private fun Etapa(numero: Int, feito: Boolean, titulo: String, descricao: String, acao: String?, aoClicar: () -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(
            Modifier
                .size(32.dp)
                .clip(CircleShape)
                .background(if (feito) Cores.VerdeFundo else Cores.CinzaFundo),
            contentAlignment = Alignment.Center,
        ) {
            if (feito) {
                Icon(Icons.Filled.CheckCircle, contentDescription = "Concluído", tint = Cores.Verde, modifier = Modifier.size(22.dp))
            } else {
                Text("$numero", style = MaterialTheme.typography.labelLarge, color = Cores.Cinza, fontWeight = FontWeight.Bold)
            }
        }
        Spacer(Modifier.width(16.dp))
        Column(Modifier.weight(1f)) {
            Text(titulo, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.Medium)
            Text(descricao, style = MaterialTheme.typography.bodySmall, color = Cores.Cinza)
        }
        if (acao != null) {
            Spacer(Modifier.width(8.dp))
            FilledTonalButton(onClick = aoClicar, contentPadding = PaddingValues(horizontal = 16.dp, vertical = 6.dp)) {
                Text(acao)
            }
        }
    }
}

@Composable
private fun AvisoSamsung(a: Acoes) {
    Card(
        shape = formaCartao,
        colors = CardDefaults.cardColors(containerColor = Cores.AmbarFundo),
        border = BorderStroke(1.dp, Cores.AmbarBorda),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Filled.Warning, contentDescription = null, tint = Cores.Ambar)
                Spacer(Modifier.width(10.dp))
                Text("O Samsung Health ainda não enviou dados", fontWeight = FontWeight.SemiBold, color = Cores.Ambar)
            }
            Text(
                "Este app já tem permissão, mas o Health Connect está vazio. No Samsung Health, toque em ⋮ › " +
                    "Configurações › Health Connect e ative a sincronização. Depois volte aqui e atualize.",
                style = MaterialTheme.typography.bodyMedium,
            )
            OutlinedButton(onClick = a.abrirSamsungHealth, border = BorderStroke(1.dp, Cores.AmbarBorda)) {
                Text("Abrir Samsung Health", color = Cores.Ambar)
            }
        }
    }
}

@Composable
private fun Relatorio(e: Estado, a: Acoes) {
    Cartao {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Filled.PictureAsPdf, contentDescription = null, tint = Cores.Verde)
                Spacer(Modifier.width(10.dp))
                Column {
                    Text("Relatório", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                    Text(
                        if (e.ultimaLeitura == null) "Ainda sem leitura" else "Última leitura ${Formato.relativo(e.ultimaLeitura)}",
                        style = MaterialTheme.typography.bodySmall, color = Cores.Cinza,
                    )
                }
            }
            Button(
                onClick = a.gerarPdf,
                enabled = e.permissoesOk && !e.gerandoPdf && !e.lendo,
                modifier = Modifier.fillMaxWidth().height(52.dp),
                shape = RoundedCornerShape(14.dp),
            ) {
                if (e.gerandoPdf) {
                    CircularProgressIndicator(Modifier.size(20.dp), color = Color.White, strokeWidth = 2.dp)
                    Spacer(Modifier.width(10.dp))
                    Text("Gerando PDF…")
                } else {
                    Icon(Icons.Filled.PictureAsPdf, contentDescription = null, modifier = Modifier.size(20.dp))
                    Spacer(Modifier.width(10.dp))
                    Text("Gerar e enviar PDF", fontWeight = FontWeight.SemiBold)
                }
            }
            OutlinedButton(
                onClick = a.atualizar,
                enabled = e.permissoesOk && !e.lendo && !e.gerandoPdf,
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(14.dp),
                colors = ButtonDefaults.outlinedButtonColors(contentColor = Cores.Verde),
            ) {
                if (e.lendo) {
                    CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
                } else {
                    Icon(Icons.Filled.Refresh, contentDescription = null, modifier = Modifier.size(18.dp))
                }
                Spacer(Modifier.width(8.dp))
                Text(if (e.lendo) "Lendo os últimos 7 dias…" else "Atualizar leitura")
            }
        }
    }
}

private fun icone(chave: String): ImageVector = when (chave) {
    "frequencia_cardiaca" -> Icons.Filled.Favorite
    "fc_repouso" -> Icons.Filled.MonitorHeart
    "spo2" -> Icons.Filled.WaterDrop
    "pressao" -> Icons.Filled.Speed
    "respiracao" -> Icons.Filled.Air
    "hrv" -> Icons.AutoMirrored.Filled.ShowChart
    "temp_pele" -> Icons.Filled.Thermostat
    "temp_corporal" -> Icons.Filled.DeviceThermostat
    "passos" -> Icons.AutoMirrored.Filled.DirectionsWalk
    "sono" -> Icons.Filled.Bedtime
    "exercicio" -> Icons.Filled.FitnessCenter
    else -> Icons.Filled.Watch
}

@Composable
private fun Medicoes(e: Estado) {
    TituloSecao("Medições dos últimos 7 dias", "${e.comDados} de ${e.resumos.size} chegam do relógio")
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        e.resumos.chunked(2).forEach { par ->
            Row(Modifier.height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                par.forEach { Bloco(it, Modifier.weight(1f).fillMaxHeight()) }
                if (par.size == 1) Spacer(Modifier.weight(1f))
            }
        }
    }
}

@Composable
private fun Bloco(r: Resumo, modifier: Modifier) {
    val tem = r.registros > 0
    val situacao = Formato.situacao(r)
    Card(
        modifier = modifier,
        shape = RoundedCornerShape(18.dp),
        colors = CardDefaults.cardColors(containerColor = Color.White),
        border = BorderStroke(1.dp, if (tem) Cores.VerdeFundo else Cores.Borda),
    ) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Box(
                Modifier
                    .size(36.dp)
                    .clip(CircleShape)
                    .background(if (tem) Cores.VerdeFundo else Cores.CinzaFundo),
                contentAlignment = Alignment.Center,
            ) {
                Icon(icone(r.tipo.chave), contentDescription = null, tint = if (tem) Cores.Verde else Cores.Cinza, modifier = Modifier.size(20.dp))
            }
            Text(r.tipo.nome, style = MaterialTheme.typography.labelLarge, color = Cores.Cinza, maxLines = 2, overflow = TextOverflow.Ellipsis)
            if (tem) {
                Text(r.ultimoValor, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold, maxLines = 2)
                Text(
                    "${Formato.relativo(r.ultima)} · ${r.registros} ${if (r.registros == 1) "registro" else "registros"}",
                    style = MaterialTheme.typography.bodySmall, color = Cores.Cinza,
                )
                if (r.intervaloMedianoMin != null) {
                    Text("A cada ${Formato.duracao(r.intervaloMedianoMin)}", style = MaterialTheme.typography.bodySmall, color = Cores.Verde)
                }
            } else {
                Text(
                    when (situacao) {
                        "sem dados" -> "Sem dados"
                        "sem permissão" -> "Sem permissão"
                        else -> "Erro na leitura"
                    },
                    style = MaterialTheme.typography.titleMedium,
                    color = if (situacao == "sem dados") Cores.Cinza else Cores.Vermelho,
                )
            }
        }
    }
}

@Composable
private fun Monitoramento(e: Estado) {
    TituloSecao("Monitoramento em segundo plano", "Leituras automáticas a cada 15 minutos")
    Cartao {
        Column(Modifier.padding(vertical = 6.dp)) {
            if (e.execucoes.isEmpty()) {
                Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Filled.Schedule, contentDescription = null, tint = Cores.Cinza)
                    Spacer(Modifier.width(12.dp))
                    Text("Ligue o monitoramento para as leituras aparecerem aqui.", style = MaterialTheme.typography.bodyMedium, color = Cores.Cinza)
                }
            }
            e.execucoes.take(8).forEachIndexed { i, x ->
                if (i > 0) Divisor()
                Row(
                    Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp, vertical = 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(
                        if (x.falhou) Icons.Filled.Error else if (x.novas > 0) Icons.Filled.CheckCircle else Icons.Filled.VerifiedUser,
                        contentDescription = null,
                        tint = if (x.falhou) Cores.Vermelho else if (x.novas > 0) Cores.Verde else Cores.Cinza,
                        modifier = Modifier.size(22.dp),
                    )
                    Spacer(Modifier.width(26.dp))
                    Text(x.descricao, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
                    Text(Formato.diaHora(x.em), style = MaterialTheme.typography.bodySmall, color = Cores.Cinza)
                }
            }
        }
    }
}

@Composable
private fun Rodape(e: Estado, a: Acoes, aoApagar: () -> Unit) {
    Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.fillMaxWidth()) {
        Row(horizontalArrangement = Arrangement.Center, modifier = Modifier.fillMaxWidth()) {
            if (e.disponivel) TextButton(onClick = a.abrirHealthConnect) { Text("Health Connect") }
            if (e.monitorAtivo) TextButton(onClick = a.alternarMonitor) { Text("Parar monitoramento") }
        }
        if (!e.bateriaLiberada) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Filled.BatteryChargingFull, contentDescription = null, tint = Cores.Cinza, modifier = Modifier.size(14.dp))
                Spacer(Modifier.width(4.dp))
                Text("Sem a liberação de bateria, a Samsung pode pausar o app.", style = MaterialTheme.typography.bodySmall, color = Cores.Cinza)
            }
        }
        TextButton(onClick = aoApagar) { Text("Apagar dados do teste", color = Cores.Vermelho) }
        Text("LWK Sistemas · versão de teste ${BuildConfig.VERSION_NAME}", style = MaterialTheme.typography.bodySmall, color = Cores.Cinza)
    }
}
