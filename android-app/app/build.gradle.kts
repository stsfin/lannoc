plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "fi.z9.companion"
    compileSdk = 36

    defaultConfig {
        applicationId = "fi.z9.companion"
        minSdk = 26
        targetSdk = 36
        versionCode = (project.findProperty("Z9_VERSION_CODE") as String?)?.toIntOrNull() ?: 1
        versionName = (project.findProperty("Z9_VERSION_NAME") as String?) ?: "1.0.0"
    }

    signingConfigs {
        create("release") {
            val ks = System.getenv("ANDROID_KEYSTORE_PATH")
            if (!ks.isNullOrBlank()) {
                storeFile = file(ks)
                storePassword = System.getenv("ANDROID_KEYSTORE_PASSWORD") ?: "z9companion"
                keyAlias = System.getenv("ANDROID_KEY_ALIAS") ?: "z9companion"
                keyPassword = System.getenv("ANDROID_KEY_PASSWORD") ?: "z9companion"
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            val ks = System.getenv("ANDROID_KEYSTORE_PATH")
            signingConfig = if (!ks.isNullOrBlank()) {
                signingConfigs.getByName("release")
            } else {
                signingConfigs.getByName("debug")
            }
        }
    }

    // Google Play would only install the language of the phone, but another one can be chosen in the app.
    bundle {
        language {
            enableSplit = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("androidx.biometric:biometric:1.1.0")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")

    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")
}
