// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
//
// Flingport for Android. One module at the root of android/: the sources stay where they were
// (src/, res/, AndroidManifest.xml), flavour-only files live in flavors/<name>/.
//
//   github  — the APK on GitHub Releases: updates itself (Updater), signed by android/build.sh
//             with apksigner key rotation (old key for Android 8, new key + lineage for 9+).
//   play    — the App Bundle for Google Play: no self-update and no REQUEST_INSTALL_PACKAGES,
//             signed with the upload key.
//
// Signing never reads a password from the repository: the release key comes from
// FLING_ANDROID_KS / FLING_ANDROID_KS_PASS; without them local builds fall back to the
// debug keystore in ~/.android (the key the APKs up to 0.5.0 were signed with).
import java.security.MessageDigest
import java.time.LocalDate

plugins {
    id("com.android.application") version "9.5.3"
}

fun git(vararg args: String): String = try {
    val p = ProcessBuilder("git", *args).directory(rootDir).redirectErrorStream(true).start()
    val out = p.inputStream.bufferedReader().readText().trim()
    if (p.waitFor() == 0) out else ""
} catch (e: Exception) { "" }

val commit: String = git("rev-parse", "--short", "HEAD").ifEmpty { "?" } +
        (if (git("status", "--porcelain", "--untracked-files=no").isNotEmpty()) "+" else "")
// the files Flingport pushes to the TV: Guard.asset checks each against this before it is used
val assetSums: String = (file("assets").listFiles() ?: emptyArray()).filter { it.isFile }.sortedBy { it.name }
    .joinToString(";") { f -> f.name + "=" + MessageDigest.getInstance("SHA-256").digest(f.readBytes()).joinToString("") { "%02x".format(it) } }
// SHA-256 of the GitHub APK's signing certificate (apksigner verify --print-certs android/Fling.apk):
// the release key "CN=Fling port, O=orfixe". Guard refuses the TV in a release APK signed otherwise.
// A fork that signs with its own key puts its certificate here (or sets FLING_SIGNERS).
val githubSigners: String = System.getenv("FLING_SIGNERS")?.takeIf { it.isNotBlank() }
    ?: "11a4c50e060ce01cb963129d71e17df9d5e2b64f23f84a50f02ee1a6f8009a87"
val debugKeystore = file("${System.getProperty("user.home")}/.android/debug.keystore")
val releaseKs: String? = System.getenv("FLING_ANDROID_KS")?.takeIf { it.isNotBlank() }
val releaseKsPass: String? = System.getenv("FLING_ANDROID_KS_PASS")?.takeIf { it.isNotBlank() }

android {
    namespace = "app.fling"
    compileSdk = 37

    defaultConfig {
        applicationId = "app.fling"
        minSdk = 26
        targetSdk = 36
        versionCode = 62
        versionName = "0.13.2"
        buildConfigField("String", "GIT_COMMIT", "\"$commit\"")
        buildConfigField("String", "BUILD_DATE", "\"${LocalDate.now()}\"")
        buildConfigField("String", "ASSET_SHA256", "\"$assetSums\"")
    }

    buildFeatures {
        buildConfig = true
    }

    signingConfigs {
        // this computer's debug key: debug builds only
        create("legacy") {
            storeFile = debugKeystore
            storePassword = "android"
            keyAlias = "androiddebugkey"
            keyPassword = "android"
        }
        // the release key: the Play upload key and the signer of the GitHub APK
        create("upload") {
            if (releaseKs != null && releaseKsPass != null) {
                storeFile = file(releaseKs)
                storePassword = releaseKsPass
                keyAlias = "fling"
                keyPassword = releaseKsPass
            } else {
                storeFile = debugKeystore
                storePassword = "android"
                keyAlias = "androiddebugkey"
                keyPassword = "android"
            }
        }
    }

    flavorDimensions += "store"
    productFlavors {
        create("github") {
            dimension = "store"
            buildConfigField("boolean", "SELF_UPDATE", "true")
            buildConfigField("boolean", "WIDGET_FILES", "true")
            buildConfigField("String", "SIGNERS", "\"$githubSigners\"")
            // release APKs are signed by build.sh (apksigner, key rotation), not here
            signingConfig = null
        }
        // F-Droid builds the app from source and signs it with its own key (android/fdroid/,
        // docs/packages.md): no self-update (the store updates it) and no signer pin, since the
        // pinned key would refuse F-Droid's. Otherwise the GitHub APK: user widgets, exact alarm.
        create("fdroid") {
            dimension = "store"
            buildConfigField("boolean", "SELF_UPDATE", "false")
            buildConfigField("boolean", "WIDGET_FILES", "true")
            buildConfigField("String", "SIGNERS", "\"\"")
            signingConfig = null
        }
        create("play") {
            dimension = "store"
            buildConfigField("boolean", "SELF_UPDATE", "false")
            // Play: "a webview with added JavaScript Interface that loads untrusted web content" is a violation,
            // so only the widgets that come with the app
            buildConfigField("boolean", "WIDGET_FILES", "false")
            buildConfigField("String", "SIGNERS", "\"\"")      // Play signs the app with its own key
            signingConfig = signingConfigs.getByName("upload")
        }
    }

    buildTypes {
        getByName("debug") {
            signingConfig = signingConfigs.getByName("legacy")
            // beside the release app on one phone: its own package, data and launcher label
            // (debug/res: "Flingport debug"). Release keeps applicationId "app.fling" untouched.
            applicationIdSuffix = ".debug"
            // no self-update: the release APK is another package and would not install over it
            buildConfigField("boolean", "SELF_UPDATE", "false")
        }
        getByName("release") {
            isMinifyEnabled = true
            isShrinkResources = true
            isDebuggable = false
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }

    sourceSets {
        getByName("main") {
            manifest.srcFile("AndroidManifest.xml")
            java.setSrcDirs(listOf("src"))
            res.setSrcDirs(listOf("res"))
            assets.setSrcDirs(listOf("assets"))     // tv-icons.dex (tvtool/build.sh)
        }
        getByName("debug") {
            res.setSrcDirs(listOf("debug/res"))         // app_name "Flingport debug"
        }
        getByName("github") {
            manifest.srcFile("flavors/github/AndroidManifest.xml")
            java.setSrcDirs(listOf("flavors/github/java"))
        }
        getByName("play") {
            manifest.srcFile("flavors/play/AndroidManifest.xml")
            java.setSrcDirs(listOf("flavors/play/java"))
        }
        getByName("fdroid") {
            java.setSrcDirs(listOf("flavors/play/java"))    // the Updater without self-update
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    lint {
        // Flingport talks to TVs over plain HTTP on the local network on purpose
        disable += "InsecureBaseConfiguration"
    }

    packaging {
        resources.excludes += listOf("META-INF/*.version", "META-INF/**/LICENSE*", "DebugProbesKt.bin")
    }
}

// The widgets that come with Flingport are the PC's: one copy in git, desktop/mm/modules.
abstract class WidgetModules : DefaultTask() {
    @get:InputDirectory @get:PathSensitive(PathSensitivity.RELATIVE) abstract val from: DirectoryProperty
    @get:OutputDirectory abstract val into: DirectoryProperty
    @TaskAction fun copy() {
        into.get().asFile.deleteRecursively()
        from.get().asFile.copyRecursively(into.get().asFile.resolve("mm-modules"))
    }
}
val widgetModules = tasks.register<WidgetModules>("widgetModules") { from.set(file("../desktop/mm/modules")) }

// The licences travel inside the APK (assets/licenses/): the port's LICENSE, NOTICE, CREDITS and
// THIRD-PARTY-NOTICES, the Apache-2.0 text (AndroidX, Material, scrcpy-server) and openscreen's
// BSD licence (the Cast root certificates). One copy in git: the repository's own files.
abstract class LicenceFiles : DefaultTask() {
    @get:InputFiles @get:PathSensitive(PathSensitivity.NAME_ONLY) abstract val from: ConfigurableFileCollection
    @get:OutputDirectory abstract val into: DirectoryProperty
    @TaskAction fun copy() {
        val dir = into.get().asFile.resolve("licenses")
        into.get().asFile.deleteRecursively()
        dir.mkdirs()
        from.files.forEach { it.copyTo(dir.resolve(it.name), overwrite = true) }
    }
}
val licenceFiles = tasks.register<LicenceFiles>("licenceFiles") {
    from.from(file("../LICENSE"), file("../NOTICE"), file("../CREDITS.md"), file("../THIRD-PARTY-NOTICES.md"),
        fileTree("licenses"))
}
androidComponents {
    onVariants {
        it.sources.assets?.addGeneratedSourceDirectory(widgetModules, WidgetModules::into)
        it.sources.assets?.addGeneratedSourceDirectory(licenceFiles, LicenceFiles::into)
    }
}

dependencies {
    implementation("androidx.core:core:1.19.1")
    implementation("androidx.appcompat:appcompat:1.8.0")
    implementation("androidx.activity:activity:1.13.0")
    implementation("androidx.webkit:webkit:1.14.0")          // WidgetView.seal: the proxy of the web view
    implementation("com.google.android.material:material:1.14.0")
}
