package br.com.lwksistemas.saude.descoberta

import android.annotation.SuppressLint
import android.content.ActivityNotFoundException
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.content.FileProvider
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.PermissionController
import androidx.health.connect.client.permission.HealthPermission
import androidx.lifecycle.lifecycleScope
import androidx.work.WorkManager
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.time.Instant

private const val PACOTE_HEALTH_CONNECT = "com.google.android.apps.healthdata"
private const val PACOTE_SAMSUNG_HEALTH = "com.sec.android.app.shealth"

class MainActivity : ComponentActivity() {

    private var estado by mutableStateOf(Estado())

    private val pedirPermissoes =
        registerForActivityResult(PermissionController.createRequestPermissionResultContract()) { concedidas ->
            // Já pareado e acabou de liberar: manda os últimos 7 dias que antes não podia ler.
            val conta = Contas.atual(this)
            if (conta != null && concedidas.isNotEmpty()) {
                lifecycleScope.launch {
                    estado = estado.copy(enviando = true)
                    // Reenviar é seguro: o servidor ignora repetidas.
                    val itens = withContext(Dispatchers.IO) { Sincronizacao.enfileirarHistorico(this@MainActivity) }
                    val resultado = withContext(Dispatchers.IO) { Sincronizacao.enviar(this@MainActivity, conta) }
                    estado = estado.copy(enviando = false)
                    avisar("$itens medições dos últimos 7 dias; $resultado.")
                    atualizarStatus()
                }
            } else {
                atualizarStatus()
            }
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        // Ícones claros sobre o cabeçalho verde.
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT),
        )
        super.onCreate(savedInstanceState)
        val acoes = Acoes(
            pedirPermissoes = { pedirPermissoes.launch(TiposSaude.todasPermissoes) },
            instalarHealthConnect = ::instalarHealthConnect,
            abrirHealthConnect = ::abrirHealthConnect,
            abrirSamsungHealth = ::abrirSamsungHealth,
            liberarBateria = ::liberarBateria,
            alternarMonitor = ::alternarMonitor,
            atualizar = { lifecycleScope.launch { ler() } },
            gerarPdf = ::gerarPdf,
            apagar = ::apagar,
            lerQr = ::lerQr,
            enviarAgora = ::enviarAgora,
            desparear = ::desparear,
        )
        setContent { TemaSaude { Tela(estado, acoes) } }
    }

    override fun onResume() {
        super.onResume()
        // Relógio sem Wi-Fi: o celular lê o Health Connect e entrega frequência e demais medições agora.
        if (Contas.atual(this) != null) MonitorWorker.agora(this)
        atualizarStatus()
    }

    private fun bateriaLiberada(): Boolean =
        getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(packageName)

    private fun atualizarStatus() {
        lifecycleScope.launch {
            val sdk = HealthConnectClient.getSdkStatus(this@MainActivity)
            val concedidas = if (sdk == HealthConnectClient.SDK_AVAILABLE) {
                runCatching {
                    HealthConnectClient.getOrCreate(this@MainActivity).permissionController.getGrantedPermissions()
                }.getOrDefault(emptySet())
            } else {
                emptySet()
            }
            val monitor = WorkManager.getInstance(this@MainActivity)
                .getWorkInfosForUniqueWorkFlow(MonitorWorker.NOME).first()
                .any { !it.state.isFinished }
            val execucoes = withContext(Dispatchers.IO) { Registro(this@MainActivity).execucoes().asReversed() }
            val envio = withContext(Dispatchers.IO) { Sincronizacao.situacao(this@MainActivity) }
            estado = estado.copy(
                conta = Contas.atual(this@MainActivity),
                relogio = Bateria.relogio(this@MainActivity),
                envio = envio,
                sdk = sdk,
                concedidas = concedidas,
                bateriaLiberada = bateriaLiberada(),
                monitorAtivo = monitor,
                execucoes = execucoes,
            )
            // Pareado e com permissão, mas o histórico ainda não foi: manda agora.
            val conta = estado.conta
            if (conta != null && !estado.enviando && !Sincronizacao.historicoEnviado(this@MainActivity) && estado.liberadas > 0) {
                estado = estado.copy(enviando = true)
                val itens = withContext(Dispatchers.IO) { Sincronizacao.garantirHistorico(this@MainActivity) }
                val resultado = withContext(Dispatchers.IO) { Sincronizacao.enviar(this@MainActivity, conta) }
                estado = estado.copy(enviando = false, envio = withContext(Dispatchers.IO) { Sincronizacao.situacao(this@MainActivity) })
                if (itens > 0) avisar("$itens medições dos últimos 7 dias; $resultado.")
            }
            // Primeira abertura com tudo liberado: já mostra as medições.
            if (estado.permissoesOk && estado.resumos.isEmpty() && !estado.lendo) ler()
        }
    }

    /** Lê os últimos 7 dias de todos os tipos e grava os CSVs internos. */
    private suspend fun ler(): List<Resumo> {
        estado = estado.copy(lendo = true)
        val cliente = HealthConnectClient.getOrCreate(this)
        val concedidas = runCatching { cliente.permissionController.getGrantedPermissions() }.getOrDefault(emptySet())
        val todas = mutableListOf<Medicao>()
        val resumos = mutableListOf<Resumo>()
        for (tipo in TiposSaude.todos) {
            if (tipo.permissao !in concedidas) {
                resumos += Resumo(tipo, situacao = "sem permissão")
                continue
            }
            try {
                val medicoes = lerUltimosDias(cliente, tipo, 7)
                todas += medicoes
                resumos += resumir(tipo, medicoes)
            } catch (e: Exception) {
                resumos += Resumo(tipo, situacao = "erro: ${e.javaClass.simpleName}")
            }
        }
        val agora = Instant.now()
        withContext(Dispatchers.IO) {
            val registro = Registro(this@MainActivity)
            registro.salvarLeitura(todas)
            registro.salvarResumo(resumos, agora)
        }
        estado = estado.copy(lendo = false, resumos = resumos, ultimaLeitura = agora)
        return resumos
    }

    private fun gerarPdf() {
        lifecycleScope.launch {
            estado = estado.copy(gerandoPdf = true)
            try {
                val resumos = ler()
                val agora = Instant.now()
                val arquivo = withContext(Dispatchers.IO) {
                    val registro = Registro(this@MainActivity)
                    val dados = DadosRelatorio(
                        geradoEm = agora,
                        aparelho = ApiLwk.nomeAparelho(applicationContext).let { n -> if (n == ApiLwk.modelo()) n else "$n (${ApiLwk.modelo()})" },
                        android = Build.VERSION.RELEASE,
                        permissoesLiberadas = estado.liberadas,
                        permissoesTotal = TiposSaude.todasPermissoes.size,
                        segundoPlano = HealthPermission.PERMISSION_READ_HEALTH_DATA_IN_BACKGROUND in estado.concedidas,
                        historico = HealthPermission.PERMISSION_READ_HEALTH_DATA_HISTORY in estado.concedidas,
                        bateriaLiberada = estado.bateriaLiberada,
                        monitorAtivo = estado.monitorAtivo,
                        resumos = resumos,
                        execucoes = registro.execucoes(),
                        monitorados = registro.monitoradasPorTipo(),
                        contaLwk = estado.conta?.nomeConta.orEmpty(),
                    )
                    registro.novoPdf("relatorio_lwk_saude_${Formato.arquivo(agora)}.pdf").also {
                        RelatorioPdf().gerar(dados, it)
                    }
                }
                compartilhar(arquivo)
            } catch (e: Exception) {
                avisar("Não foi possível gerar o PDF: ${e.message ?: e.javaClass.simpleName}")
            } finally {
                estado = estado.copy(gerandoPdf = false)
            }
        }
    }

    private fun compartilhar(arquivo: java.io.File) {
        val uri = FileProvider.getUriForFile(this, "$packageName.arquivos", arquivo)
        val envio = Intent(Intent.ACTION_SEND).apply {
            type = "application/pdf"
            putExtra(Intent.EXTRA_STREAM, uri)
            putExtra(Intent.EXTRA_SUBJECT, "LWK Saúde — relatório de teste do relógio")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        abrir(Intent.createChooser(envio, "Enviar relatório PDF"))
    }

    private fun alternarMonitor() {
        if (estado.monitorAtivo) MonitorWorker.desativar(this) else MonitorWorker.ativar(this)
        atualizarStatus()
    }

    private fun avisar(texto: String) = Toast.makeText(this, texto, Toast.LENGTH_LONG).show()

    private fun abrir(intent: Intent) {
        try {
            startActivity(intent)
        } catch (e: ActivityNotFoundException) {
            avisar("Não foi possível abrir esta tela neste celular.")
        }
    }

    private fun abrirHealthConnect() {
        val acao = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            "android.health.connect.action.HEALTH_HOME_SETTINGS"
        } else {
            "androidx.health.ACTION_HEALTH_CONNECT_SETTINGS"
        }
        abrir(Intent(acao))
    }

    private fun abrirSamsungHealth() {
        val intent = packageManager.getLaunchIntentForPackage(PACOTE_SAMSUNG_HEALTH)
        if (intent == null) avisar("Samsung Health não encontrado neste celular.") else abrir(intent)
    }

    private fun instalarHealthConnect() {
        val uri = Uri.parse("market://details?id=$PACOTE_HEALTH_CONNECT&url=healthconnect%3A%2F%2Fonboarding")
        abrir(Intent(Intent.ACTION_VIEW, uri).setPackage("com.android.vending"))
    }

    /** Abre direto a pergunta "permitir rodar em segundo plano?"; se o celular bloquear, abre a lista geral. */
    @SuppressLint("BatteryLife")
    private fun liberarBateria() {
        try {
            startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:$packageName")))
        } catch (e: ActivityNotFoundException) {
            abrir(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
        }
    }

    /** Abre o leitor de QR do Google (não pede permissão de câmera ao app). */
    private fun lerQr() {
        val opcoes = GmsBarcodeScannerOptions.Builder()
            .setBarcodeFormats(Barcode.FORMAT_QR_CODE)
            .build()
        GmsBarcodeScanning.getClient(this, opcoes).startScan()
            .addOnSuccessListener { codigo -> parear(codigo.rawValue.orEmpty()) }
            .addOnFailureListener { avisar("Não foi possível abrir o leitor de QR: ${it.message ?: ""}") }
    }

    private fun parear(texto: String) {
        val convite = Contas.lerConvite(texto)
        if (convite == null) {
            avisar("Este QR não é de uma conta LWK Saúde.")
            return
        }
        lifecycleScope.launch {
            estado = estado.copy(pareando = true)
            try {
                val conta = withContext(Dispatchers.IO) { ApiLwk.parear(applicationContext, convite) }
                withContext(Dispatchers.IO) {
                    FilaEnvio(this@MainActivity).limpar()
                    Contas.salvar(this@MainActivity, conta)
                }
                // Liga o monitoramento e manda os últimos 7 dias logo de cara.
                if (!estado.monitorAtivo) MonitorWorker.ativar(this@MainActivity)
                val itens = withContext(Dispatchers.IO) { Sincronizacao.garantirHistorico(this@MainActivity) }
                val resultado = withContext(Dispatchers.IO) { Sincronizacao.enviar(this@MainActivity, conta) }
                avisar("Pareado com ${conta.pessoa}. $itens medições dos últimos 7 dias; $resultado.")
            } catch (e: ErroEnvio) {
                avisar(e.message ?: "Não foi possível parear.")
            } catch (e: Exception) {
                avisar("Não foi possível parear: ${e.message ?: e.javaClass.simpleName}")
            } finally {
                estado = estado.copy(pareando = false)
                atualizarStatus()
            }
        }
    }

    private fun enviarAgora() {
        val conta = estado.conta ?: return
        lifecycleScope.launch {
            estado = estado.copy(enviando = true)
            // "Enviar agora" também reenvia os últimos 7 dias (o servidor ignora repetidas).
            val itens = withContext(Dispatchers.IO) { Sincronizacao.enfileirarHistorico(this@MainActivity) }
            val resultado = withContext(Dispatchers.IO) { Sincronizacao.enviar(this@MainActivity, conta) }
            estado = estado.copy(enviando = false)
            avisar("$itens medições conferidas; $resultado.")
            atualizarStatus()
        }
    }

    private fun desparear() {
        Sincronizacao.desparear(this)
        avisar("Celular despareado. Para desconectar também no painel, use \"Desconectar\" lá.")
        atualizarStatus()
    }

    private fun apagar() {
        Registro(this).apagarTudo()
        estado = estado.copy(resumos = emptyList(), execucoes = emptyList(), ultimaLeitura = null)
        avisar("Dados do teste apagados.")
    }
}
