import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "br.com.lwksistemas.saude.descoberta"
    compileSdk = 36

    defaultConfig {
        // Mesmo applicationId e mesma assinatura do app do celular: exigência do Wearable Data Layer.
        applicationId = "br.com.lwksistemas.saude.descoberta"
        // Wear OS 3 (Galaxy Watch4) em diante.
        minSdk = 30
        targetSdk = 36
        versionCode = 31
        versionName = "0.4.15"
        // O relógio fala direto com a API de produção (sem QR: o endereço não vem do pareamento).
        buildConfigField("String", "API_LWK", "\"https://api.lwksistemas.com.br\"")
    }
    buildFeatures {
        buildConfig = true
    }

    signingConfigs {
        // O relógio já tem o app de depuração. A atualização precisa da mesma assinatura.
        create("relogioAtualizacao") {
            storeFile = file("${System.getProperty("user.home")}/.android/debug.keystore")
            storePassword = "android"
            keyAlias = "androiddebugkey"
            keyPassword = "android"
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            isDebuggable = false
            signingConfig = signingConfigs.getByName("relogioAtualizacao")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.17.0")
    implementation("androidx.work:work-runtime-ktx:2.12.0")
    implementation("com.google.android.gms:play-services-wearable:19.0.0")
    // Sensores do relógio sem o Samsung Health (frequência cardíaca, passos, queda).
    implementation("androidx.health:health-services-client:1.1.0")
    implementation("androidx.concurrent:concurrent-futures-ktx:1.2.0")
    implementation("com.google.guava:guava:33.4.8-android")
    // Localização para a área segura (só quando o responsável liga no painel).
    implementation("com.google.android.gms:play-services-location:21.4.0")
    testImplementation("junit:junit:4.13.2")
}
