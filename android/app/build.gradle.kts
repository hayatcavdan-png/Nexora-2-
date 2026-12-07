plugins { id("com.android.application"); id("org.jetbrains.kotlin.android") }
android {
    namespace = "com.nexora.app"
    compileSdk = 34
    defaultConfig { applicationId = "com.nexora.app"; minSdk = 26; targetSdk = 34; versionCode = 97; versionName = "8.0.1" }
    signingConfigs {
        // Sabit debug anahtarı: her GitHub derlemesi aynı imzayı kullanır, uygulama üzerine güncellenebilir.
        // Yalnızca test (debug) içindir; Play Store / gerçek dağıtım anahtarı ayrı ve gizli tutulmalıdır.
        getByName("debug") {
            storeFile = rootProject.file("nexora-debug.keystore")
            storePassword = "android"; keyAlias = "androiddebugkey"; keyPassword = "android"
        }
    }
    // 8.0.2 (ANDROID-SIGN): üretim anahtarı YALNIZ ortam değişkenlerinden (repoda parola/anahtar yok). Yoksa debug anahtarına
    // düşülür ve uygulama bunu "Debug imzası (test)" olarak açıkça gösterir (BuildConfig.IMZA); debug imzası üretim sayılmaz.
    val uretimAnahtari = System.getenv("NEXORA_KEYSTORE")?.takeIf { it.isNotBlank() && file(it).exists() }
    // Kapanış (ANDROID-SIGN): üretim derlemesi istenirse (NEXORA_URETIM=1) anahtar yoksa derleme DURUR — debug imzasıyla
    // "üretim" APK'sı çıkmaz. Varsayılan CI derlemesi test derlemesidir ve uygulama içinde "Debug imzası (test)" yazar.
    if (System.getenv("NEXORA_URETIM") == "1" && uretimAnahtari == null)
        throw GradleException("NEXORA_URETIM=1 ama NEXORA_KEYSTORE yok/okunamıyor: debug imzasıyla üretim APK'sı derlenmez")
    if (uretimAnahtari != null) signingConfigs.create("uretim") {
        storeFile = file(uretimAnahtari)
        storePassword = System.getenv("NEXORA_KEYSTORE_PASSWORD"); keyAlias = System.getenv("NEXORA_KEY_ALIAS")
        keyPassword = System.getenv("NEXORA_KEY_PASSWORD")
    }
    buildTypes {
        // Hızlı, küçültülmüş sürüm (R8). Üretim anahtarı yoksa aynı sabit debug anahtarıyla imzalanır (üzerine kurulur).
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            signingConfig = signingConfigs.getByName(if (uretimAnahtari != null) "uretim" else "debug")
            buildConfigField("String", "IMZA", if (uretimAnahtari != null) "\"uretim\"" else "\"debug\"")
        }
        debug { buildConfigField("String", "IMZA", "\"debug\"") }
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
}
