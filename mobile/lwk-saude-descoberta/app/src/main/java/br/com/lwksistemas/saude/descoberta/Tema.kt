package br.com.lwksistemas.saude.descoberta

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

/** Cores do LWK Saúde (verde-azulado), as mesmas do PDF. */
object Cores {
    val Verde = Color(0xFF0F766E)
    val VerdeClaro = Color(0xFF14B8A6)
    val VerdeFundo = Color(0xFFCCFBF1)
    val VerdeTexto = Color(0xFF134E4A)
    val Fundo = Color(0xFFF3F6F8)
    val Borda = Color(0xFFE2E8EC)
    val Cinza = Color(0xFF6B7280)
    val CinzaFundo = Color(0xFFEFF3F5)
    val Ambar = Color(0xFFB45309)
    val AmbarFundo = Color(0xFFFFF7ED)
    val AmbarBorda = Color(0xFFFED7AA)
    val Vermelho = Color(0xFFB91C1C)
    val Texto = Color(0xFF1F2937)
}

private val esquema = lightColorScheme(
    primary = Cores.Verde,
    onPrimary = Color.White,
    primaryContainer = Cores.VerdeFundo,
    onPrimaryContainer = Cores.VerdeTexto,
    secondary = Cores.VerdeClaro,
    secondaryContainer = Cores.VerdeFundo,
    onSecondaryContainer = Cores.VerdeTexto,
    background = Cores.Fundo,
    onBackground = Cores.Texto,
    surface = Color.White,
    onSurface = Cores.Texto,
    surfaceVariant = Cores.CinzaFundo,
    onSurfaceVariant = Cores.Cinza,
    outline = Cores.Borda,
    error = Cores.Vermelho,
)

@Composable
fun TemaSaude(conteudo: @Composable () -> Unit) = MaterialTheme(colorScheme = esquema, content = conteudo)
