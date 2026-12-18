import java.util.Properties

plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

val signingFile = rootProject.file("key.properties").takeIf { it.isFile }
    ?: file(System.getProperty("user.home") + "/.netrascreen-signing/upload.properties")
val releaseKeys = if (signingFile.isFile) Properties().apply {
    signingFile.inputStream().use { load(it) }
} else null

android {
    namespace = "org.netrascreen.patient_app"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = flutter.ndkVersion

    compileOptions {
        isCoreLibraryDesugaringEnabled = true
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        applicationId = "org.netrascreen.patient_app"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        minSdk = 26
        targetSdk = flutter.targetSdkVersion
        versionCode = flutter.versionCode
        versionName = flutter.versionName
        multiDexEnabled = true
    }

    signingConfigs {
        releaseKeys?.let { keys ->
            create("distribution") {
                fun required(name: String) = requireNotNull(keys.getProperty(name)?.takeIf { it.isNotBlank() }) {
                    "Missing $name in android/key.properties"
                }
                storeFile = rootProject.file(required("storeFile"))
                storePassword = required("storePassword")
                keyAlias = required("keyAlias")
                keyPassword = required("keyPassword")
            }
        }
    }

    buildTypes {
        release {
            // WorkManager's Room database is loaded by reflection at startup.
            // Keep the review APK unminified so R8 cannot remove that implementation.
            isMinifyEnabled = false
            isShrinkResources = false
            signingConfig = releaseKeys?.let { signingConfigs.getByName("distribution") }
        }
    }
}

tasks.matching { it.name == "preReleaseBuild" }.configureEach {
    doFirst {
        check(signingFile.isFile) { "Release signing credentials are required. See patient_app/README.md." }
    }
}

dependencies {
    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.4")
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

flutter {
    source = "../.."
}
