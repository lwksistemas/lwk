plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "br.com.lwksistemas.saude.sensor.prototipo"
    compileSdk = 36

    defaultConfig {
        // Pacote isolado: convive com br.com.lwksistemas.saude.descoberta.
        applicationId = "br.com.lwksistemas.saude.sensor.prototipo"
        minSdk = 30
        targetSdk = 36
        versionCode = 1
        versionName = "0.1.0-prototipo"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.17.0")
    val aar = file("libs/samsung-health-sensor-api.aar")
    if (aar.exists()) {
        implementation(files(aar))
    }
}
