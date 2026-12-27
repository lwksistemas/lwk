package br.com.lwksistemas.saude.descoberta

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

/**
 * Tela exigida pelo Health Connect: explica por que o app pede cada dado.
 * Aberta pelo próprio Health Connect quando o usuário toca em "política de privacidade".
 */
class PrivacidadeActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme {
                Column(
                    modifier = Modifier
                        .fillMaxSize()
                        .safeDrawingPadding()
                        .verticalScroll(rememberScrollState())
                        .padding(20.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    Text("Uso dos dados de saúde", style = MaterialTheme.typography.headlineSmall)
                    Text(
                        "Este é um app de teste da LWK Sistemas. Ele lê do Health Connect frequência cardíaca, " +
                            "oxigenação, pressão arterial, respiração, variabilidade da frequência cardíaca, " +
                            "temperatura, passos, sono e exercício, só para medir quais dados o relógio entrega, " +
                            "com que frequência e com que atraso.",
                    )
                    Text(
                        "Sem pareamento, os dados ficam só neste celular. Depois que você lê o QR code de uma " +
                            "conta LWK Saúde, as medições passam a ser enviadas, por conexão segura, só para os " +
                            "servidores da LWK Sistemas (lwksistemas.com.br), e aparecem para o responsável pela conta.",
                    )
                    Text(
                        "Você pode desparear o celular no app, revogar as permissões nas configurações do " +
                            "Health Connect e apagar os dados guardados no celular pelo botão \"Apagar dados do teste\".",
                    )
                    Button(onClick = { finish() }) { Text("Fechar") }
                }
            }
        }
    }
}
