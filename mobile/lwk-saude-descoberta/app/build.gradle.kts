import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

android {
    namespace = "br.com.lwksistemas.saude.descoberta"
    // A connect-client 1.1.0 exige compileSdk 36 e AGP 8.9.1 ou mais novo.
    compileSdk = 36

    defaultConfig {
        applicationId = "br.com.lwksistemas.saude.descoberta"
        // O Health Connect funciona do Android 9 em diante.
        minSdk = 28
        targetSdk = 36
        versionCode = 12
        versionName = "0.4.6"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }
}

// Gera bytecode Java 17 com qualquer JDK 17 ou mais novo (o Android Studio traz o 21).
kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

dependencies {
    implementation("androidx.health.connect:connect-client:1.1.0")
    implementation("androidx.work:work-runtime-ktx:2.12.0")
    implementation("androidx.activity:activity-compose:1.13.0")
    implementation("androidx.core:core-ktx:1.17.0")

    // 2026.08.00 em diante exige compileSdk 37 e AGP 9.1; esta é a mais nova compatível com AGP 8.13.
    implementation(platform("androidx.compose:compose-bom:2026.06.01"))
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.material3:material3")
    // Ícones das medições. A BOM não traz mais a versão; 1.7.8 é a última publicada.
    implementation("androidx.compose.material:material-icons-extended:1.7.8")
    // Leitor de QR do Google Play services: não pede permissão de câmera ao app.
    implementation("com.google.android.gms:play-services-code-scanner:16.1.0")
    // O leitor traz o Fragment 1.0 por tabela; o resultado das permissões exige 1.3+.
    implementation("androidx.fragment:fragment-ktx:1.8.9")
    // Recebe a bateria do app do relógio (Wearable Data Layer, pelo Bluetooth).
    implementation("com.google.android.gms:play-services-wearable:19.0.0")
}
