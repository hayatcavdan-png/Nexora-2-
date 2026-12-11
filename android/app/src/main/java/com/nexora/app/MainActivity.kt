package com.nexora.app

import android.content.Context
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.ui.graphics.Color
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.*
import org.json.JSONObject

class MainActivity : androidx.fragment.app.FragmentActivity() {   // BiometricPrompt FragmentActivity ister
    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        window.setBackgroundDrawable(android.graphics.drawable.ColorDrawable(0xFF0E0B1F.toInt()))
        setContent { MaterialTheme(colorScheme = NxRenkler, typography = NxYazi) { Surface(color = Nx.Zemin) { App() } } }
    }
}

// 5.26.0 yeni arayüz: üyenin 4 sekmesi + ayrı yönetici modu (yalnızca kurucu; turuncu şerit, alt menü yok)
private val ANA_SEKMELER = setOf("ana", "cuzdanlar", "islemler", "profil")
private val YONETICI = setOf("yonetici", "karne", "kesfet", "portfoy", "bot", "sistem", "hl", "rapor", "yol", "hazir", "takip")
private val ALT_EKRAN = mapOf("baglanti" to "Bağlantı Testi", "rapor" to "Günlük Rapor", "yol" to "Yol Haritası", "takip" to "Takip Edilen Cüzdanlar", "uye" to "Hesabım", "hazir" to "Hazırlık Karnesi",
                                    "hl" to "Hyperliquid Takibi", "hlana" to "Hyperliquid", "sistem" to "Sistem Sağlığı", "ayarlar" to "Ayarlar",
                                    "btc" to "BTC Motoru", "ihavuz" to "İndikatör Havuzu")

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun App() {
    val ctx = androidx.compose.ui.platform.LocalContext.current
    val sp = remember { ctx.getSharedPreferences("nx", Context.MODE_PRIVATE) }
    var url by remember { mutableStateOf(sp.getString("url", "http://127.0.0.1:8000")!!) }
    var key by remember { mutableStateOf(Kasa.oku(sp, "key").trim()) }
    remember { Oturum.deger = Kasa.oku(sp, "oturum"); 0 }      // API anahtarı yoksa istekler üye oturumuyla gider
    var ekran by rememberSaveable { mutableStateOf("ana") }
    var durdurOnay by remember { mutableStateOf(false) }
    var acilis by rememberSaveable { mutableStateOf(true) }
    LaunchedEffect(Unit) { Gorunum.sade = sp.getBoolean("sade", false) }
    val v = remember { Veri() }
    var yenileniyor by remember { mutableStateOf(false) }

    // ekran durumları
    var gizle by remember { mutableStateOf(sp.getBoolean("gizle", false)) }
    var aralik by rememberSaveable { mutableStateOf("1G") }
    var kesfetSekme by rememberSaveable { mutableIntStateOf(0) }
    var eko by rememberSaveable { mutableStateOf("tumu") }
    var radarArama by rememberSaveable { mutableStateOf("") }
    var radarSira by rememberSaveable { mutableIntStateOf(0) }
    var favoriler by remember { mutableStateOf(sp.getStringSet("favori", emptySet())!!.toSet()) }
    var dnaAdres by rememberSaveable { mutableStateOf("") }
    var dnaSonuc by remember { mutableStateOf<JSONObject?>(null) }
    var dnaHata by remember { mutableStateOf("") }
    var dnaYukleniyor by remember { mutableStateOf(false) }
    var portfoySekme by rememberSaveable { mutableIntStateOf(0) }
    var seciliToken by rememberSaveable { mutableStateOf("") }
    var islemSonuc by remember { mutableStateOf("") }
    var islemMesgul by remember { mutableStateOf(false) }
    var islemFiltre by rememberSaveable { mutableIntStateOf(0) }
    // 6.0: yönetici / üye modu (yalnızca kurucu geçebilir; sunucu yetkiyi ayrıca denetler) ve yeni ekran durumları
    var grupSekme by rememberSaveable { mutableStateOf("genel") }      // 7.0: grup ekranı sekmesi
    var bekleyen by remember { mutableStateOf<BekleyenKomut?>(null) }
    var aiFiltre by rememberSaveable { mutableStateOf("tumu") }
    var raporDonem by rememberSaveable { mutableStateOf("haftalik") }
    var uyeArama by rememberSaveable { mutableStateOf("") }
    var uyeFiltre by rememberSaveable { mutableStateOf("hepsi") }

    // kilit
    var kilitli by remember { mutableStateOf(Kilit.var_(sp)) }
    val yasam = androidx.compose.ui.platform.LocalLifecycleOwner.current
    DisposableEffect(yasam) {
        var arka = 0L
        val g = androidx.lifecycle.LifecycleEventObserver { _, olay ->
            if (olay == androidx.lifecycle.Lifecycle.Event.ON_STOP) arka = System.currentTimeMillis()
            if (olay == androidx.lifecycle.Lifecycle.Event.ON_START && arka > 0 &&
                System.currentTimeMillis() - arka > 60_000 && Kilit.var_(sp)) kilitli = true
        }
        yasam.lifecycle.addObserver(g)
        onDispose { yasam.lifecycle.removeObserver(g) }
    }

    // bildirim
    var bildirim by remember { mutableStateOf(sp.getBoolean("bildirim", false)) }
    fun bildirimAyarla(acik: Boolean) {
        bildirim = acik
        sp.edit().putBoolean("bildirim", acik).apply()
        if (acik) BildirimServisi.baslat(ctx) else BildirimServisi.durdur(ctx)
    }
    val izinIste = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { verildi ->
        bildirimAyarla(verildi)
        if (!verildi) v.hata = "Bildirim izni verilmedi: telefon ayarlarından NEXORA için bildirimlere izin verin."
    }
    LaunchedEffect(Unit) { if (bildirim) BildirimServisi.baslat(ctx) }
    val scope = rememberCoroutineScope()

    val tur = remember { intArrayOf(0) }
    val turboYuklemeKilidi = remember { kotlinx.coroutines.sync.Mutex() }
    suspend fun yukleSessiz(hepsi: Boolean = false) {
        if (key.isEmpty() && Oturum.deger.isEmpty()) return
        // 7.0: her 15 sn yalnızca /canli; ≈60 sn'de işlemler/eğri; ilk açılış, elle yenileme ve ≈5 dk'da ağır raporlar
        if (!turboYuklemeKilidi.tryLock()) return
        try {
        val ilk = v.sonBasari == 0.0
        val seviye = if (hepsi) 2 else if (ilk) 0 else if (tur[0] % 20 == 2) 2 else if (tur[0] % 4 == 1) 1 else 0
        val tam = seviye == 2
        tur[0]++
        try {
            withContext(Dispatchers.IO) { v.yukle(url, key, seviye) }
            v.bagli = true; v.hata = ""; v.guncelleme = System.currentTimeMillis() / 1000.0; v.ardisikHata = 0; v.sonBasari = v.guncelleme
            v.sonCanliHam?.let { ham ->           // 7.0: son veri telefona yazılır; uygulama açılınca beklemeden gösterilir
                withContext(Dispatchers.IO) { try { java.io.File(ctx.filesDir, "son_canli.json").writeText(v.guncelleme.toString() + "\n" + ham) } catch (e: Exception) { } }
            }
        } catch (e: kotlinx.coroutines.CancellationException) { throw e }
        catch (e: Exception) {
            v.ardisikHata++
            // 5.37.3: son başarılı yenilemeden bu yana 2 dk dolmadıysa uyarı gösterilmez; son veriler kalır, sessizce yeniden denenir
            val gecen = System.currentTimeMillis() / 1000.0 - v.sonBasari
            if (v.sonBasari > 0 && gecen < 120 && e.message?.contains("401") != true) { if (tam) tur[0] = 0; return }
            v.bagli = false
            v.hata = when {
                e.message?.contains("401") == true && key.isEmpty() -> "Oturum süresi doldu: Profil › Hesabım'dan yeniden giriş yapın."
                e.message?.contains("401") == true -> "API anahtarı sunucudakiyle aynı değil."
                url.contains("127.0.0.1") -> "Sunucuya bağlanılamadı: adres hâlâ telefonun kendisi (127.0.0.1)."
                else -> "Sunucuya bağlanılamadı: " + baglantiNedeni(e)       // 7.0.1: gerçek neden (zaman aşımı, reddedildi, HTTP kodu…)
            }
        }
        } finally { turboYuklemeKilidi.unlock() }
    }
    fun yenile() = scope.launch { yukleSessiz() }
    // Gösterge her durumda kapanabilsin diye en az 600 ms sürer (anında biten yenileme göstergeyi askıda bırakıyordu).
    fun cekYenile() = scope.launch {
        yenileniyor = true
        val bas = System.currentTimeMillis()
        tur[0] = 0                                   // ağır uçlar bir sonraki otomatik turda (arka planda) gelir
        yukleSessiz(hepsi = false)                   // 5.37.3: aşağı çekince yalnızca hızlı uçlar: gösterge hemen kapanır
        val kalan = 600 - (System.currentTimeMillis() - bas)
        if (kalan > 0) delay(kalan)
        yenileniyor = false
    }
    fun mesaj(m: String) = android.widget.Toast.makeText(ctx, m, android.widget.Toast.LENGTH_LONG).show()
    fun komut(path: String) = scope.launch {
        try { withContext(Dispatchers.IO) { api(url, key, path, true) }; yukleSessiz() }
        catch (e: Exception) { v.hata = "Komut gönderilemedi: ${e.message}"; mesaj("Komut gönderilemedi: ${e.message}") }
    }
    fun riskKaydet(j: JSONObject) = scope.launch {
        try {
            withContext(Dispatchers.IO) { api(url, key, "/ayarlar", true, j.toString()) }
            yukleSessiz(); mesaj("Risk ayarı kaydedildi")
        } catch (e: Exception) { v.hata = "Kaydedilemedi: ${e.message}"; mesaj("Kaydedilemedi: ${e.message}") }
    }
    fun modelKapat() = scope.launch {
        try {
            withContext(Dispatchers.IO) { api(url, key, "/model-filtre", true, "{\"acik\": false}") }
            yukleSessiz(); mesaj("Yapay zekâ filtresi kapatıldı")
        } catch (e: Exception) { v.hata = "Kapatılamadı: ${e.message}"; mesaj("Kapatılamadı: ${e.message}") }
    }
    fun yedekIndir() = scope.launch {
        try {
            val yer = withContext(Dispatchers.IO) {
                api(url, key, "/yedek", true)
                val (ad, veri) = Yedek.indir(url, key)
                Yedek.kaydet(ctx, ad, veri).also { sp.edit().putString("yedek_son_ad", ad).apply() }
            }
            mesaj("Yedek kaydedildi: $yer")
        } catch (e: Exception) {
            val neden = if (e.message?.contains("404") == true) "sunucu güncel değil (sudo bash /opt/nexora/deploy/guncelle.sh)" else e.message
            v.hata = "Yedek indirilemedi: $neden"; mesaj("Yedek indirilemedi: $neden")
        }
    }
    fun dnaAnaliz() = scope.launch {
        dnaYukleniyor = true; dnaHata = ""
        try {
            val r = withContext(Dispatchers.IO) {
                api(url, key, "/cuzdan-dna", true, JSONObject().put("adres", dnaAdres.trim()).toString(), zamanAsimi = 90_000)
            }
            dnaSonuc = JSONObject(r)
        } catch (e: Exception) {
            dnaHata = when {
                e.message?.contains("429") == true -> "Günlük analiz sınırı doldu (Helius kredisi korunuyor)."
                e.message?.contains("404") == true -> "Sunucu güncel değil: sudo bash /opt/nexora/deploy/guncelle.sh"
                else -> "Analiz yapılamadı: ${e.message}"
            }
        }
        dnaYukleniyor = false
    }
    fun manuelIslem(token: String, yon: String, usdTutar: Double?) = scope.launch {
        islemMesgul = true; islemSonuc = ""
        try {
            val g = JSONObject().put("token", token).put("yon", yon); if (usdTutar != null) g.put("usd", usdTutar)
            val r = JSONObject(withContext(Dispatchers.IO) { api(url, key, "/manuel", true, g.toString(), zamanAsimi = 45_000) })
            islemSonuc = "${r.str("decision")}: ${r.str("reason")}"
            yukleSessiz()
        } catch (e: Exception) {
            islemSonuc = if (e.message?.contains("404") == true) "Sunucu güncel değil: sudo bash /opt/nexora/deploy/guncelle.sh"
                         else "İşlem yapılamadı: ${e.message}"
        }
        islemMesgul = false
    }
    // 7.0: açılışta telefondaki son veri hemen gösterilir (zamanıyla); sonra sunucudan tazelenir.
    LaunchedEffect(Unit) {
        withContext(Dispatchers.IO) {
            try {
                val f = java.io.File(ctx.filesDir, "son_canli.json")
                if (f.exists() && v.sonBasari == 0.0) {
                    val (ts, ham) = f.readText().split("\n", limit = 2).let { it[0].toDouble() to it[1] }
                    v.canliUygula(JSONObject(ham)); v.guncelleme = ts; v.onbellekten = true
                }
            } catch (e: Exception) { }
        }
    }
    // 7.0: başarıda 15 sn; art arda hatada 5 → 10 → 20 → 30 sn (kopuk ağda pil ve veri harcanmaz, dönünce hızla bağlanır)
    LaunchedEffect(key, url) {
        while (true) {
            yukleSessiz()
            delay(when (v.ardisikHata) { 0 -> 15_000L; 1 -> 5_000L; 2 -> 10_000L; 3 -> 20_000L; else -> 30_000L })
        }
    }
    // 7.0 Aurora: tek arayüz; kurucunun yönetim ekranları "Yönetim" (panel) altında
    val yonetimAlt = setOf("bot", "kesfet", "sistem", "uyeler", "yol", "raporlar", "karne", "portfoy", "hazir", "takip", "hl", "hlana", "btc", "rapor", "yonetici", "ihavuz")
    fun ust(e: String) = when {
        e.startsWith("grup_") -> "gruplar"
        v.kurucu && e in yonetimAlt -> "panel"
        e in setOf("uye", "ayarlar", "baglanti") -> if (v.kurucu) "panel" else "profil"
        else -> "ana" }
    fun git(r: String) { if (r == "grup_hl_aday") { grupSekme = "aday"; ekran = "grup_hl" } else { if (r.startsWith("grup_") && r != ekran) grupSekme = "genel"; ekran = if (r == "panel" && !v.kurucu) "profil" else r } }
    BackHandler(enabled = ekran != "ana") { ekran = ust(ekran) }

    // 6.0: ekran başına yükleyiciler (son iyi veri korunur; başarısız istek sıfır gösterilmez)
    val grupYol = "/grup?kod=" + (if (ekran.startsWith("grup_")) ekran.removePrefix("grup_") else "solana")
    val uyeAnaEkran = ekran == "ana" && !v.kurucu
    // TURBO V5: only the general Scalping view opts into the V4 projection.
    // Keep the full response for all other tabs until their dependencies are verified.
    val turboOzet = v.kurucu && ekran == "grup_scalp" && grupSekme in setOf("genel", "ayar", "ihavuz", "nexora_gozlem", "nexora_robot")
    val robotSekmesi = ekran in setOf("grup_scalp", "grup_hl") && grupSekme == "nexora_robot"
    val grupEtkin = !robotSekmesi && v.bagli && (ekran.startsWith("grup_") || uyeAnaEkran || (ekran in setOf("gruplar", "ai") && !v.kurucu))
    val tamGrupD = rememberUc(url, key, grupYol, 20_000, grupEtkin && !turboOzet)
    val ozetGrupD = rememberTurboScalp(url, key, grupEtkin && turboOzet)
    val grupD = if (turboOzet) ozetGrupD else tamGrupD
    val kopyaD = rememberUc(url, key, "/kopya-ozet", 60_000, v.bagli && (uyeAnaEkran || ekran == "ai"))
    val asistanD = rememberUc(url, key, "/asistan", 300_000, v.bagli && (uyeAnaEkran || ekran == "ai"))
    val uyelerD = rememberUc(url, key, "/uyeler", 60_000, v.bagli && v.kurucu && ekran == "uyeler")
    val hlAdayD = rememberUc(url, key, "/hl/aday", 60_000, v.bagli && v.kurucu && ekran == "grup_hl" && grupSekme == "aday")      // 6.0.1
    // 8.0 İndikatör Havuzu: tam ekran ya da Scalping / BTC / Hyperliquid grup sekmesi açıkken (yalnız kurucu)
    val robotOturum = if (key.isBlank()) Oturum.deger else ""
    val robotD = rememberRobotUc(url, key, robotOturum,
        (key.isNotBlank() || robotOturum.isNotBlank()) && (ekran == "nexora" || robotSekmesi))
    val robotKurucu = v.kurucu || robotD.veri != null
    val gozlemD = rememberUc(url, key, "/nexora-gozlem", 60_000,
        v.bagli && v.kurucu && (ekran in setOf("ihavuz", "nexora") || (ekran in setOf("grup_scalp", "grup_hl") && grupSekme == "nexora_gozlem")))
    val genesisD = rememberUc(url, key, "/genesis", 60_000,
        v.bagli && v.kurucu && ekran == "ihavuz")
    val havuzD = rememberUc(url, key, "/havuz", 60_000, v.bagli && v.kurucu &&
                            (ekran == "ihavuz" || (ekran in setOf("grup_scalp", "grup_btc", "grup_hl") && grupSekme == "ihavuz")))
    val kriptonArsivYolu = "/kripton-arsiv"
    val kriptonArsivVar = tamGrupD.veri?.optJSONObject("scalp")?.optJSONObject("kripton")
        ?.optString("arsiv_yolu") == kriptonArsivYolu
    val kriptonD = rememberUc(url, key, kriptonArsivYolu, 300_000,
        kriptonArsivVar && v.bagli && v.kurucu && ekran == "grup_scalp" && grupSekme == "kripton")
    // V20 P0: başarı yalnız sunucunun TAZE durumu istenen geçişi doğrularsa gösterilir (önceden şema eşleşmesi yetiyordu).
    fun robotKomut(d: JSONObject, done: (String) -> Unit) { scope.launch {
        if (!d.has("command_id")) d.put("command_id", "apk-" + java.util.UUID.randomUUID())   // V21: idempotent komut kimliği
        val r = komutGonder(url, key, "/nexora-robot/control", d)
        val sonra = if (r.isSuccess) try {
            robotKaydi(JSONObject(withContext(Dispatchers.IO) { api(url, key, "/nexora-robot", zamanAsimi = 20_000) }), d.optString("group"))
        } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: Exception) { null } else null
        val s = komutSonucu(d.optString("action"), r.getOrNull(), r.exceptionOrNull(), sonra)
        done(s.mesaj + if (s.basarili) "" else " [" + s.kod + "]")
        robotD.yenile()
    } }
    var hlKomut by remember { mutableStateOf<HlKomut?>(null) }
    fun hlKadroKomut(k: HlKomut) = scope.launch {
        val r = komutGonder(url, key, "/hl/kadro", JSONObject().put("wallet", k.wallet).put("kopya", k.kopya))
        val j = r.getOrNull()
        if (j != null && j.optBoolean("ok")) {
            val n = j.optJSONArray("sonuc")?.length() ?: 0
            mesaj(if (n == 0) "Kopyaya alınabilecek trader kalmamış." else "Sunucu onayladı: $n trader " + if (k.kopya) "kopyaya alındı (PAPER)" else "kopyadan çıkarıldı")
        } else if (j != null) mesaj("Sunucu komutu tam uygulayamadı; liste yenilendi.")
        else {
            val m = (r.exceptionOrNull() as? Exception)?.message.orEmpty()
            mesaj(if (m.startsWith("HTTP 400")) "Yapılmadı: " + m.substringAfter("HTTP 400: ", "geçersiz istek")
                  else "Komut gönderilemedi: " + kisaHata((r.exceptionOrNull() as? Exception) ?: Exception("bilinmeyen hata")))
        }
        hlAdayD.yenile(); grupD.yenile()
    }
    fun grupKomut(k: BekleyenKomut) = scope.launch {
        val r = komutGonder(url, key, if (k.durdur) "/grup/durdur" else "/grup/baslat", JSONObject().put("kod", k.kod))
        val j = r.getOrNull()
        if (j != null && j.optBoolean("ok")) {
            val gr = j.optJSONObject("durduruldu")?.keys()?.asSequence()?.joinToString() ?: k.kod
            mesaj("Sunucu onayladı: $gr " + if (k.durdur) "durduruldu" else "başlatıldı")
        } else if (j != null) mesaj("Sunucu komutu tam uygulayamadı; durum ekranda yenilendi.")
        else mesaj("Komut gönderilemedi: " + kisaHata((r.exceptionOrNull() as? Exception) ?: Exception("bilinmeyen hata")))
        grupD.yenile(); yukleSessiz()
    }

    if (acilis) { AcilisEkrani { acilis = false }; return }
    if (kilitli) { Box(Modifier.fillMaxSize()) { AiArkaplan(); KilitEkrani(sp) { kilitli = false } }; return }

    if (durdurOnay) {
        AlertDialog(
            onDismissRequest = { durdurOnay = false },
            icon = { IkonKalkan(Nx.Kirmizi, 32.dp) },
            title = { Text("NEXORA Shield · Acil durdurma") },
            text = { Text("Bot yeni alım yapmayı durduracak. Açık pozisyonlar yerinde kalır. Emin misiniz?") },
            confirmButton = { TextButton({ durdurOnay = false; komut("/acil-durdur") }) { Text("Durdur", color = Nx.Kirmizi) } },
            dismissButton = { TextButton({ durdurOnay = false }) { Text("Vazgeç") } },
            containerColor = Nx.Yuzey2, shape = RoundedCornerShape(24.dp),
        )
    }

    KomutOnayDiyalogu(bekleyen, { bekleyen = null }) { grupKomut(it) }
    HlKomutOnayi(hlKomut, { hlKomut = null }) { hlKadroKomut(it) }

    val yonetici = ekran in YONETICI                 // eski yönetici alt ekranları (karne, keşfet, bot, sistem…)
    val menuSecili = when {
        ekran in setOf("ana", "gruplar", "ai", "islemler", "nexora") -> ekran; ekran.startsWith("grup_") -> "gruplar"; ekran == "cuzdanlar" -> "ana"
        v.kurucu -> "panel"; else -> "profil" }
    Box(Modifier.fillMaxSize()) {
    AuroraArkaplan()
    Scaffold(containerColor = Color.Transparent,
             bottomBar = { AuroraAltMenu(v.kurucu, menuSecili, nexoHali(v)) { git(it) } }) { pad ->
        PullToRefreshBox(isRefreshing = yenileniyor, onRefresh = { cekYenile() }, modifier = Modifier.padding(pad).fillMaxSize()) {
            LazyColumn(
                Modifier.fillMaxSize(),
                contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 8.dp, bottom = 24.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                if (ekran in ALT_EKRAN) item(key = "alt_bas") {
                    SayfaBasligi(ALT_EKRAN[ekran]!!, when (ekran) { "takip" -> "Analiz ve takip durumu"; "uye" -> "Giriş, güvenlik ve bağlantılar"; "hazir" -> "Gerçek paraya geçiş ölçütleri"; "hl" -> "Trader Laboratuvarı · DNA, gölge yarış, sosyal nabız"; "hlana" -> "Trader Laboratuvarı · paper kopya"; "btc" -> "Rejim motoru · paper"; "ihavuz" -> "8.0.1 · en iyi 100 gösterge · Scalping, BTC, Hyperliquid"; "sistem" -> "Servisler, sürüm ve canlı tutarlılık"; "ayarlar" -> "Bildirimler, kilit, görünüm, sunucu"; else -> "NEXORA" }, geri = { ekran = ust(ekran) })
                }
                val bagliDegil = !v.bagli && v.guncelleme == 0.0
                if (v.hata.isNotEmpty() && !(bagliDegil && ekran == "ana") && ekran != "baglanti") item(key = "hata") {
                    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(18.dp)).background(Nx.Kirmizi.copy(alpha = 0.10f))
                        .border(1.dp, Nx.Kirmizi.copy(alpha = 0.35f), RoundedCornerShape(18.dp)).padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text(v.hata, color = Nx.Kirmizi, fontSize = 13.sp)
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            V6Cip("Şimdi dene", Nx.Metin, dolu = true) { yenile() }
                            V6Cip("Bağlantı testi", Nx.Kehribar) { ekran = "baglanti" }
                        }
                    }
                }
                if (bagliDegil && ekran == "ana") item(key = "baglan_test") {
                    V6Cip("Bağlantı testi: sorun nerede?", Nx.Kehribar) { ekran = "baglanti" }
                }
                if (bagliDegil && ekran == "ana") item(key = "baglan") {
                    BaglanKarti(url, key, v.hata) { u, k ->
                        url = u; key = k
                        sp.edit().putString("url", u).apply(); Kasa.yaz(sp, "key", k)
                        if (k.isBlank() && Oturum.deger.isEmpty()) ekran = "uye" else cekYenile()   // üye: önce giriş
                    }
                } else if (yonetici && !v.kurucu) item(key = "yon_uye") { BilgiKutusu(KURUCU_NOTU) }
                else when (ekran) {
                    // ---- üye görünümü
                    // ---- 7.0 Aurora: ana ekran (herkes), Yönetim = 6.0 Operasyon Merkezi (kurucu)
                    "ana" -> anaAurora(v, if (!v.kurucu) grupD else null, { git(it) }) { yenile() }
                    "panel" -> if (v.kurucu) operasyonMerkezi(v, BuildConfig.VERSION_NAME, { git(if (it == "panel") "panel" else it) }, { ekran = "profil" }) { bekleyen = it }
                               else uyeProfil(v, url, key) { ekran = it }
                    "baglanti" -> item(key = "baglanti") { BaglantiTestiEkrani(url, key, v.kurucu) }
                    "gruplar" -> gruplarMerkezi(v, if (grupYol.endsWith("solana")) grupD.veri else null) { git(it) }
                    "grup_solana", "grup_hl", "grup_btc", "grup_scalp" -> {
                        val g = Grup.bul(ekran.removePrefix("grup_")) ?: Grup.SOL
                        val grupKurucu = v.kurucu || (robotSekmesi && robotKurucu)
                        val sekme = if (grupSekmeleri(g, grupKurucu).any { it.first == grupSekme }) grupSekme else "genel"
                        grupDetayAurora(g, grupD, grupKurucu, sekme, { grupSekme = it }, { ekran = "gruplar" }, { bekleyen = it },
                            if (g == Grup.HL && v.kurucu) ({ item(key = "gd_hl_aday") { HlAdayKarti(hlAdayD) { hlKomut = it } } }) else null,
                            havuz = if (v.kurucu) havuzD else null, kripton = if (v.kurucu && kriptonArsivVar) kriptonD else null, havuzAc = { ekran = "ihavuz" }, gozlem = if (v.kurucu) gozlemD else null, robot = if (grupKurucu) ({ item(key = "nx_robot_group") { NexoraRobotPanel(robotD, if (g == Grup.SCALP) "scalp" else "hl", ::robotKomut) } }) else null) {
                            when (g) {
                                Grup.SOL -> item(key = "gd_sol_ek") {
                                    NeonDugme(if (v.kurucu) "Risk ve bot ayarları ›" else "Bot ve hesap ayarları ›", Nx.Lila, Modifier.fillMaxWidth(), Ik.DISLI) {
                                        ekran = if (v.kurucu) "bot" else "profil" }
                                }
                                Grup.HL -> if (v.kurucu && v.bagli) {
                                    item(key = "gd_hl_b") { BolumBasligi("Trader Laboratuvarı", "DNA · gölge yarış · sosyal · ölçüm", Nx.Zumrut) }
                                    item(key = "gd_hl") { HlEkrani(url, key) }
                                }
                                Grup.BTC -> if (v.kurucu && v.bagli) {
                                    item(key = "gd_btc_b") { BolumBasligi("BTC Motoru", "Motor · karne · kaynak · günlük", Nx.Kehribar) }
                                    item(key = "gd_btc") { BtcDetayEkrani(url, key) }
                                }
                                Grup.SCALP -> item(key = "gd_sc_not") { ScalpNotu() }
                            }
                        }
                    }
                    "ai" -> { nexoMerkeziBasligi(v)
                              aiMerkezi(v, asistanD, kopyaD, if (!v.kurucu) grupD else null, aiFiltre, { aiFiltre = it }, { git(it) },
                                        if (v.kurucu && v.bagli) ({ YzAnalizKarti(url, key, "teshis") }) else null, baslik = false) }
                    "raporlar" -> raporlarEkrani(v, raporDonem, { raporDonem = it }) {
                        if (v.bagli) item(key = "r_teshis") { TeshisKarti(url, key) }
                        item(key = "r_detay") { Column(verticalArrangement = Arrangement.spacedBy(12.dp)) { RaporEkrani(v) } }
                    }
                    "uyeler" -> if (v.kurucu) uyelerEkrani(v, uyelerD, uyeArama, { uyeArama = it }, uyeFiltre, { uyeFiltre = it })
                                else item(key = "uy_yok") { BilgiKutusu(KURUCU_NOTU) }
                    "cuzdanlar" -> item(key = "cz") { KopyaCuzdanlarEkrani(url, key) }
                    "islemler" -> uyeIslemler(v, islemFiltre) { islemFiltre = it }
                    "profil" -> uyeProfil(v, url, key) { ekran = it }
                    "btc" -> if (v.kurucu) item(key = "btc") { BtcDetayEkrani(url, key) } else item(key = "btc_yok") { BilgiKutusu("BTC motoru yalnızca kurucuya açık.") }
                    "nexora" -> if (robotKurucu) {
                        item(key = "nx_center") { NexoraRobotNav(robotD, { ekran = "grup_scalp"; grupSekme = "nexora_robot" }, { ekran = "grup_hl"; grupSekme = "nexora_robot" }, { ekran = "ai" }) }
                        nexoraGozlemPanel(gozlemD, "all")
                    } else item(key = "nx_no") { BilgiKutusu(KURUCU_NOTU) }
                    "ihavuz" -> if (v.kurucu) { nexoraGozlemPanel(gozlemD, "all"); genesisLivePanel(genesisD); quantumResearchPanel(); indikatorHavuzu(havuzD) } else item(key = "ih_uye") { BilgiKutusu(KURUCU_NOTU) }    // 8.0
                    "uye" -> item(key = "uye") { UyeEkrani(url, key, sp, v.kurucu) { cekYenile() } }
                    "ayarlar" -> {
                        item(key = "ayarlar") { Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                            AyarlarEkrani(v, url, key, bildirim, { acik ->
                                if (acik && android.os.Build.VERSION.SDK_INT >= 33 &&
                                    androidx.core.content.ContextCompat.checkSelfPermission(ctx, android.Manifest.permission.POST_NOTIFICATIONS) !=
                                    android.content.pm.PackageManager.PERMISSION_GRANTED) {
                                    izinIste.launch(android.Manifest.permission.POST_NOTIFICATIONS)
                                } else bildirimAyarla(acik)
                            }, { riskKaydet(it) }, { yedekIndir() }) { u, k ->
                                url = u; key = k
                                sp.edit().putString("url", u).apply(); Kasa.yaz(sp, "key", k)
                                if (k.isBlank() && Oturum.deger.isEmpty()) {             // anahtar silindi, oturum yok: giriş ekranına
                                    v.bagli = false; mesaj("API anahtarı yok: hesabınızla giriş yapın"); ekran = "uye"
                                } else yenile()
                            }
                            KilitAyari(sp)
                            GorunumAyari(sp)
                        } }
                    }
                    // ---- yönetici modu (yalnızca kurucu)
                    "yonetici" -> {
                        yoneticiPaneli(v, url, key) { ekran = it }
                        item(key = "yp_bugun") { BugunKarti(v, { durdurOnay = true }) { ekran = "portfoy" } }
                        item(key = "yp_eko") { EkosistemOzeti(v) { ekran = "karne" } }
                    }
                    "karne" -> karne(v, { ekran = it }, if (v.bagli) ({ TutarlilikKarti(url, key) }) else null)
                    "kesfet" -> {
                        item(key = "k_bas") { SekmeBasligi("kesfet", true, geri = { ekran = "yonetici" }) }
                        item(key = "k_sekme") {
                            Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(50)).background(Nx.Yuzey2).padding(4.dp),
                                horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                listOf("Solana", "Hyperliquid", "Token'lar", "Analiz")
                                    .forEachIndexed { i, ad -> Hap(ad, kesfetSekme == i, Modifier.weight(1f)) { kesfetSekme = i } }
                            }
                        }
                        if (kesfetSekme == 0) item(key = "k_acik0") {
                            BilgiKutusu("Solana'da takip edilen cüzdanlar: üstteki 'kopyalanan' cüzdanların alımları sanal parayla kopyalanır; " +
                                        "diğerleri yalnızca izlenir ve ölçülür.")
                        }
                        if (kesfetSekme == 2) item(key = "k_eko") { EkosistemSecici(eko, { eko = it }) { mesaj(it) } }
                        when (kesfetSekme) {
                            0 -> takipListesi(v)
                            1 -> if (v.bagli) item(key = "hl_k") { HlEkrani(url, key) } else item(key = "hl_kb") { BilgiKutusu("Sunucuya bağlı değil.") }
                            2 -> tokenRadar(v, radarArama, { radarArama = it }, radarSira, { radarSira = it }, favoriler,
                                    { t -> favoriler = if (t in favoriler) favoriler - t else favoriler + t; sp.edit().putStringSet("favori", favoriler).apply() },
                                    { t -> seciliToken = t.token; portfoySekme = 0; ekran = "portfoy" }, eko)
                            else -> walletDna(v, dnaAdres, { dnaAdres = it; dnaSonuc = null }, dnaYukleniyor, dnaSonuc, dnaHata) { dnaAnaliz() }
                        }
                    }
                    "takip" -> takipListesi(v)
                    "bot" -> {
                        autoPilot(v, { ekran = "yonetici" }, { riskKaydet(it) }, { komut("/devam") }, { durdurOnay = true }, { modelKapat() })
                        item(key = "bot_ayrinti") { Column(verticalArrangement = Arrangement.spacedBy(12.dp)) { BotEkrani(v, { durdurOnay = true }, { komut("/devam") }) } }
                        if (ekosistemKapsamDisi(eko)) item(key = "sinyal_eko") { BilgiKutusu("Sinyal akışı şimdilik yalnızca Solana öncü cüzdanlarındandır. Bu ekosistemin sinyalleri ayrı izlenir; sonuçları Karne sekmesinde.") }
                        else items(v.sinyaller, key = { "s_" + it.ts + it.token + it.yon }) { SinyalKarti(it) }
                    }
                    "portfoy" -> {
                        item(key = "pf_eko") { EkosistemSecici(eko, { eko = it }) { mesaj(it) } }
                        portfoy(v, { ekran = "yonetici" }, portfoySekme, { portfoySekme = it }, { t ->
                        manuelIslem(t, "sell", null); mesaj("Kapatma isteği gönderildi") }, eko) {
                        IslemFormu(v, seciliToken, { seciliToken = it }, { t, y, u -> manuelIslem(t, y, u) }, islemSonuc, islemMesgul)
                    } }
                    "hazir" -> item(key = "hazir") { HazirlikEkrani(v) }
                    "sistem" -> if (v.bagli) {
                        item(key = "sistem_tut") { TutarlilikKarti(url, key) }
                        item(key = "sistem") { SistemEkrani(url, key) }
                    } else item(key = "sistem_yok") { BilgiKutusu("Sunucuya bağlı değil.") }
                    "hl", "hlana" -> if (v.bagli) item(key = "hl") { HlEkrani(url, key) } else item(key = "hl_yok") { BilgiKutusu("Sunucuya bağlı değil.") }
                    "rapor" -> {
                        if (v.bagli) item(key = "teshis") { TeshisKarti(url, key) }
                        if (v.bagli) item(key = "teshis_yz") { YzAnalizKarti(url, key, "teshis") }
                        item(key = "rapor") { Column(verticalArrangement = Arrangement.spacedBy(12.dp)) { RaporEkrani(v) } }
                    }
                    "yol" -> {
                        item(key = "yol_ozet") {
                            val ort = if (v.asamalar.isEmpty()) 0 else v.asamalar.sumOf { it.yuzde } / v.asamalar.size
                            NeonKart(Modifier.fillMaxWidth(), dolgu = Nx.DolguMor) {
                                Text("Genel ilerleme %$ort", color = Nx.Metin, fontSize = 20.sp, fontWeight = FontWeight.Bold)
                                Text("${v.asamalar.count { it.durum == "ileri" }} ileri · ${v.asamalar.count { it.durum == "devam" }} devam ediyor · " +
                                     "${v.asamalar.count { it.durum == "baslamadi" }} başlamadı", color = Nx.Soluk, fontSize = 13.sp)
                                if (v.asamaGuncelleme.isNotEmpty()) Text(v.asamaGuncelleme, color = Nx.Soluk, fontSize = 11.sp)
                            }
                        }
                        items(v.asamalar, key = { "a_" + it.kod }) { AsamaKarti(it) }
                    }
                }
                if (v.guncelleme > 0) item(key = "son") {
                    Text("Son güncelleme ${saat(v.guncelleme)} · aşağı çekerek yenileyin", color = Nx.Soluk, fontSize = 11.sp,
                         modifier = Modifier.fillMaxWidth())
                }
            }
        }
    }
    }
}

fun androidx.compose.foundation.lazy.LazyListScope.takipListesi(v: Veri) {
    item(key = "t_ozet") { CuzdanOzeti(v) }
    if (v.cuzdanlar.isEmpty()) item(key = "t_bos") { Text("Cüzdan analizi bulunamadı: sunucuda cuzdan_analiz.py çalıştırın.", color = Nx.Soluk) }
    itemsIndexed(v.cuzdanlar, key = { _, c -> "c_" + c.adres }) { i, c -> CuzdanKarti(i + 1, c) }
}

@Composable
fun AnaUstBaslik(git: (String) -> Unit, kurucu: Boolean = true) {
    var menu by remember { mutableStateOf(false) }
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Box {
            IconButton({ menu = true }) { Icon(Icons.Filled.Menu, "Menü", tint = Nx.Metin) }
            DropdownMenu(menu, { menu = false }, containerColor = Nx.Yuzey2) {
                DropdownMenuItem({ Text("Günlük Rapor") }, { menu = false; git("rapor") })
                DropdownMenuItem({ Text("Yol Haritası") }, { menu = false; git("yol") })
                if (kurucu) DropdownMenuItem({ Text("Takip Edilen Cüzdanlar") }, { menu = false; git("takip") })
                if (kurucu) DropdownMenuItem({ Text("Hyperliquid Takibi") }, { menu = false; git("hl") })
                if (kurucu) DropdownMenuItem({ Text("Sistem Sağlığı") }, { menu = false; git("sistem") })
                DropdownMenuItem({ Text("Ayarlar") }, { menu = false; git("profil") })
            }
        }
        Box(Modifier.weight(1f), contentAlignment = Alignment.Center) { Logo(24.sp) }
        Box {
            IconButton({ git("rapor") }) { Icon(Icons.Filled.Notifications, "Rapor", tint = Nx.Metin) }
            Box(Modifier.align(Alignment.TopEnd).padding(top = 10.dp, end = 10.dp).size(8.dp).clip(CircleShape).background(Nx.Mor))
        }
    }
}


/** Bağlantı yokken Ana Sayfa'da yalnızca bu kart görünür (sıfır bakiye gibi yanıltıcı değerler gösterilmez). */
@Composable
fun BaglanKarti(url: String, key: String, hata: String, kaydet: (String, String) -> Unit) {
    var u by remember(url) { mutableStateOf(if (url.contains("127.0.0.1")) "http://100.105.213.95:8000" else url) }
    var k by remember(key) { mutableStateOf(key) }
    Column {
    NexoKonusuyor(if (hata.isEmpty()) "Merhaba! Ben Nexo, NEXORA'nın yapay zekâ robotu. Sunucuya bağlanınca işe koyuluyorum."
                  else "Sunucuya ulaşamadım. Tailscale açık mı? Adresi ve anahtarı bir kontrol edelim.",
                  if (hata.isEmpty()) NexoIfade.KIRPMA else NexoIfade.DUSUN, Modifier.fillMaxWidth().padding(bottom = 12.dp),
                  poz = if (hata.isEmpty()) NexoPoz.SELAM else NexoPoz.SERBEST)
    NeonKart(Modifier.fillMaxWidth(), kenar = Nx.KenarParlak, dolgu = Nx.DolguMor) {
        Text("Sunucuya bağlan", color = Nx.Metin, fontSize = 20.sp, fontWeight = FontWeight.Bold)
        Text("Bakiye, bot ve işlemler sunucudan gelir. Telefonda Tailscale açık olmalı.", color = Nx.Soluk, fontSize = 13.sp)
        OutlinedTextField(u, { u = it }, label = { Text("Sunucu adresi") }, singleLine = true, modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(14.dp))
        OutlinedTextField(k, { k = it }, label = { Text("API anahtarı") }, singleLine = true, modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(14.dp), visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation())
        Button({ kaydet(u.trim(), k.trim()) }, enabled = u.isNotBlank(), colors = NxButonRenk(),
            modifier = Modifier.fillMaxWidth().height(52.dp), shape = RoundedCornerShape(14.dp)) {
            NexoYuz(30.dp, NexoIfade.KIRPMA); Text(" Bağlan", fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
        }
        if (hata.isNotEmpty()) Text(hata, color = Nx.Kirmizi, fontSize = 13.sp)
        Text("Üyeyseniz anahtarı boş bırakın: Bağlan'a basınca hesabınızla giriş yaparsınız. " +
             "Kurucu anahtarı sunucuda: sudo grep NEXORA_API_KEY /etc/nexora.env", color = Nx.Soluk, fontSize = 11.sp)
    }
    }
}

/** Üye ekranlarında kurucuya ait bölümler yerine gösterilir. Yetki sunucuda denetlenir; bu yalnızca açıklamadır. */
const val KURUCU_NOTU = "Bu bölüm kurucu tarafından yönetilir: cüzdan seçimi, risk sınırları ve acil durdurma. " +
    "Sonuçları Ana Sayfa, Cüzdanlar ve İşlemler'de görebilirsiniz."
