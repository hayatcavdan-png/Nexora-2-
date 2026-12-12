plugins { id("com.android.application"); id("org.jetbrains.kotlin.android") }
val releaseCode = providers.gradleProperty("nexoraReleaseCode").get().toInt()
val releaseName = providers.gradleProperty("nexoraReleaseName").get()
val versionCodeFloor = providers.gradleProperty("nexoraVersionCodeFloor").get().toInt()
require(releaseCode >= versionCodeFloor) {
    "NEXORA versionCode $releaseCode is below the distribution floor $versionCodeFloor."
}

// V31: APK'ya sabit özel IP gömülmez. Varsayılan sunucu adresi yalnız derleme anında -PnexoraDefaultServer=... ile
// verilebilir (boş = kullanıcı adresi uygulamada girer). Biçim doğrulanır; tırnak/boşluk enjeksiyonu reddedilir.
val defaultServer = (providers.gradleProperty("nexoraDefaultServer").orNull ?: "").trim()
require(defaultServer.isEmpty() || Regex("^https?://[A-Za-z0-9.\\-]+(:[0-9]{1,5})?$").matches(defaultServer)) {
    "nexoraDefaultServer geçersiz: yalnız http(s)://ana-bilgisayar[:port] kabul edilir."
}
defaultServer.substringAfterLast(':').toIntOrNull()?.let { port ->
    require(port in 1..65535) { "nexoraDefaultServer geçersiz port: $port" }
}

val relStore = (providers.gradleProperty("nexoraReleaseStoreFile").orNull ?: System.getenv("NEXORA_RELEASE_STORE_FILE"))?.takeIf { it.isNotBlank() }

android {
    namespace = "com.nexora.app"
    compileSdk = 34
    defaultConfig {
        applicationId = "com.nexora.app"; minSdk = 26; targetSdk = 34; versionCode = releaseCode; versionName = releaseName
        buildConfigField("String", "NEXORA_VARSAYILAN_SUNUCU", "\"$defaultServer\"")
    }
    // V23-12: gerçek dağıtım anahtarı yalnız ortamdan/gradle özelliğinden (depoya YAZILMAZ). Verilmezse release, depodaki
    // herkese açık debug anahtarıyla imzalanır = TEST imzası; dağıtım öncesi `nexoraReleaseGate` bunu reddeder.
    signingConfigs {
        if (relStore != null) create("nexoraRelease") {
            storeFile = file(relStore)
            storePassword = System.getenv("NEXORA_RELEASE_STORE_PASSWORD") ?: error("NEXORA_RELEASE_STORE_PASSWORD yok")
            keyAlias = System.getenv("NEXORA_RELEASE_KEY_ALIAS") ?: error("NEXORA_RELEASE_KEY_ALIAS yok")
            keyPassword = System.getenv("NEXORA_RELEASE_KEY_PASSWORD") ?: error("NEXORA_RELEASE_KEY_PASSWORD yok")
        }
        // Sabit debug anahtarı: her GitHub derlemesi aynı imzayı kullanır, uygulama üzerine güncellenebilir.
        // Yalnızca test (debug) içindir; Play Store / gerçek dağıtım anahtarı ayrı ve gizli tutulmalıdır.
        getByName("debug") {
            storeFile = rootProject.file("nexora-debug.keystore")
            storePassword = "android"; keyAlias = "androiddebugkey"; keyPassword = "android"
        }
    }
    buildTypes {
        // Hızlı, küçültülmüş sürüm (R8). Aynı sabit anahtarla imzalanır: eski sürümün üzerine kurulur.
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            signingConfig = signingConfigs.getByName(if (relStore != null) "nexoraRelease" else "debug")
        }
    }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    kotlinOptions { jvmTarget = "17" }
    buildFeatures { compose = true; buildConfig = true }
    composeOptions { kotlinCompilerExtensionVersion = "1.5.14" }
}
dependencies {
    implementation(platform("androidx.compose:compose-bom:2024.10.01"))
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.material:material-icons-core")
    implementation("androidx.activity:activity-compose:1.9.1")
    implementation("androidx.biometric:biometric:1.1.0")
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")   // Android org.json stub yerine gerçek uygulama (JVM testleri)
}

// V23-12: dağıtım kapısı. Her release derlemesi bu kapıdan geçer (assemble*/bundle*Release buna bağlıdır).
// - Gerçek anahtar ortamdan verilmişse: depo DIŞINDA ve mevcut olduğunu doğrular.
// - Verilmemişse: release TEST (depodaki herkese açık debug) anahtarıyla imzalanır; mevcut CI ve telefondaki kurulumun
//   güncellenebilmesi için bu varsayılan korunur, fakat yüksek sesle UYARILIR. -PnexoraDagitim=true (gerçek dağıtım) ise DURUR.
val dagitim = providers.gradleProperty("nexoraDagitim").orNull == "true"
tasks.register("nexoraReleaseGate") {
    group = "verification"
    description = "Gerçek dağıtım öncesi güvenlik kapısı (imza anahtarı, sürüm kodu)."
    val store = relStore
    val depoKoku = rootProject.projectDir.canonicalFile.parentFile?.canonicalPath ?: rootProject.projectDir.canonicalPath
    val zorunlu = dagitim
    doLast {
        if (store == null) {
            val m = "Release TEST anahtarıyla imzalanıyor (depodaki herkese açık debug keystore). NEXORA_RELEASE_STORE_FILE ve parolaları ortamdan verin."
            require(!zorunlu) { m }
            println("UYARI nexoraReleaseGate: $m Bu APK dağıtım için GÜVENLİ DEĞİLDİR (yalnız test).")
            return@doLast
        }
        require(file(store).isFile) { "Release keystore bulunamadı: $store" }
        require(!file(store).canonicalPath.startsWith("$depoKoku/") && file(store).canonicalPath != depoKoku) { "Release keystore depo içinde olamaz." }
        println("nexoraReleaseGate: imza anahtarı depo dışında ve ortamdan veriliyor; sürüm kodu $releaseCode ≥ $versionCodeFloor.")
    }
}
tasks.matching { (it.name.startsWith("assemble") || it.name.startsWith("bundle")) && it.name.endsWith("Release") }
    .configureEach { dependsOn("nexoraReleaseGate") }
