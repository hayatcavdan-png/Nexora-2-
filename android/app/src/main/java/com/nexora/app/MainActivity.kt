package com.nexora.app

import android.content.Context
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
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
        window.setBackgroundDrawable(android.graphics.drawable.ColorDrawable(0xFF030712.toInt()))
        setContent { MaterialTheme(colorScheme = NxRenkler) { Surface(color = Nx.Zemin) { App() } } }
    }
}

private val ANA_SEKMELER = setOf("ana", "cuzdanlar", "islemler", "profil", "gruplar", "ai")
private val YONETICI = setOf("yonetici", "yon_btc", "yon_ayarlar", "yon_gruplar", "yon_ai", "yon_ayar", "yon_uyeler", "karne", "kesfet", "portfoy", "bot", "sistem", "hl", "rapor", "yol", "hazir", "takip")
private val ALT_EKRAN = mapOf("rapor" to "Günlük Rapor", "yol" to "Yol Haritası", "takip" to "Takip Edilen Cüzdanlar", "uye" to "Hesabım", "hazir" to "Hazırlık Karnesi",
                                    "hl" to "Hyperliquid Takibi", "hlana" to "Hyperliquid", "sistem" to "Sistem Sağlığı", "ayarlar" to "Ayarlar",
                                    "btc" to "BTC Motoru")

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun App() {
    val ctx = androidx.compose.ui.platform.LocalContext.current
    val sp = remember { ctx.getSharedPreferences("nx", Context.MODE_PRIVATE) }
    var url by remember { mutableStateOf(sp.getString("url", "http://127.0.0.1:8000")!!) }
    var key by remember { mutableStateOf(Kasa.oku(sp, "key").trim()) }
    remember { Oturum.deger = Kasa.oku(sp, "oturum"); Unit }
    val oturum = if (key.isBlank()) Oturum.deger else ""
    var ekran by rememberSaveable { mutableStateOf("ana") }
    var durdurOnay by remember { mutableStateOf(false) }
    var acilis by rememberSaveable { mutableStateOf(true) }
    LaunchedEffect(Unit) { Gorunum.sade = sp.getBoolean("sade", false) }
    val v = remember(url, key, oturum) { Veri() }
    var ilkEkranSecildi by remember(v) { mutableStateOf(false) }
    val yenilemeKilidi = remember(v) { kotlinx.coroutines.sync.Mutex() }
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
    }
    val izinIste = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { verildi ->
        bildirimAyarla(verildi)
        if (!verildi) v.hata = "Bildirim izni verilmedi: telefon ayarlarından NEXORA için bildirimlere izin verin."
    }
    LaunchedEffect(v.kurucu, bildirim) {
        if (bildirim && v.kurucu) BildirimServisi.baslat(ctx) else BildirimServisi.durdur(ctx)
    }
    val scope = rememberCoroutineScope()

    val tur = remember(v) { intArrayOf(0) }
    suspend fun yukleSessiz(hepsi: Boolean = false) {
        if (key.isEmpty() && oturum.isEmpty()) return
        yenilemeKilidi.lock()
        try {
            val tam = hepsi || v.guncelleme == 0.0 || tur[0] % 4 == 0
            tur[0]++
            val hedef = ekran
            val sekme = kesfetSekme
            withContext(Dispatchers.IO) { v.yukle(url, key, oturum, hedef, sekme, tam) }
            v.bagli = true; v.hata = ""; v.guncelleme = System.currentTimeMillis() / 1000.0; v.ardisikHata = 0; v.sonBasari = v.guncelleme
        } catch (e: Exception) {
            if (e is kotlinx.coroutines.CancellationException) throw e
            v.ardisikHata++
            val yetkisiz = (e as? ApiHatasi)?.kod in setOf(401, 403)
            // Bağlantı hatasını ilk başarısız istekte göster; eski veriyi silme.
            if (yetkisiz) {
                v.rol = ""
                v.komuta = null
                v.komutaAlindi = 0.0
                v.portfoyHazir = false
            }
            v.bagli = false
            v.hata = when {
                yetkisiz && key.isEmpty() -> "Oturum süresi doldu: Profil › Hesabım'dan yeniden giriş yapın."
                yetkisiz -> "Sunucu API anahtarını kabul etmedi."
                url.contains("127.0.0.1") -> "Sunucuya bağlanılamadı: adres hâlâ telefonun kendisi (127.0.0.1)."
                e is java.net.SocketTimeoutException -> "Sunucu zamanında yanıt vermedi. Sunucu servisini ve ağ bağlantısını kontrol edin."
                e is java.net.UnknownHostException -> "Sunucu adresi çözümlenemedi. Adresi ve DNS bağlantısını kontrol edin."
                e is java.net.ConnectException -> "Sunucu bağlantıyı kabul etmedi. Servis, port ve Tailscale bağlantısını kontrol edin."
                e is javax.net.ssl.SSLException -> "TLS güvenli bağlantı hatası. Sunucu sertifikasını kontrol edin."
                e is java.net.NoRouteToHostException -> "Sunucuya ağ yolu bulunamadı. Tailscale ve internet bağlantısını kontrol edin."
                e is ApiHatasi -> "Sunucu HTTP ${e.kod} hatası döndürdü."
                e is org.json.JSONException -> "Sunucu geçerli API yanıtı döndürmedi."
                else -> "Sunucuya bağlanılamadı. Adres ve ağ bağlantısını kontrol edin."
            }
        } finally {
            yenilemeKilidi.unlock()
        }
    }
    fun yenile() = scope.launch { yukleSessiz() }
    fun cekYenile() = scope.launch {
        if (yenileniyor) return@launch
        yenileniyor = true
        try { yukleSessiz(hepsi = true) }
        finally { yenileniyor = false }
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
    LaunchedEffect(v, ekran, if (ekran == "kesfet") kesfetSekme else 0) {
        yukleSessiz(hepsi = true)
        while (true) { delay(15_000); yukleSessiz() }
    }
    LaunchedEffect(v, v.rol) {
        if (v.rol.isNotEmpty() && !ilkEkranSecildi) {
            ilkEkranSecildi = true
            if (v.kurucu && ekran in setOf("ana", "uye")) ekran = "yonetici"
        }
    }
    fun ust(e: String) = when (e) {
        "yonetici" -> "profil"; "yon_btc" -> "yon_gruplar"; "yon_ayarlar" -> "yon_ayar"; in YONETICI -> "yonetici"; "uye", "ayarlar" -> "profil"; else -> "ana" }
    BackHandler(enabled = ekran != "ana") { ekran = if (ekran in ANA_SEKMELER) "ana" else ust(ekran) }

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

    val yonetici = ekran in YONETICI && v.kurucu
    val kontrolPaneli = yonetici && ekran == "yonetici"
    val menuSecili = if (ekran in ANA_SEKMELER) ekran else if (ekran == "btc" || ekran == "hlana") "ana" else "profil"
    Box(Modifier.fillMaxSize()) {
    if (!kontrolPaneli) AiArkaplan()
    Scaffold(containerColor = if (kontrolPaneli) Color(0xFF020711) else Color.Transparent,
             topBar = { if (yonetici && !kontrolPaneli) YonetimSeridi({ ekran = "yonetici" }) { ekran = "profil" } },
             bottomBar = { if (yonetici) YonetimAltMenu(ekran) { ekran = it } else V6AltMenu(menuSecili) { ekran = it } }) { pad ->
        PullToRefreshBox(isRefreshing = yenileniyor, onRefresh = { cekYenile() }, modifier = Modifier.padding(pad).fillMaxSize()) {
            LazyColumn(
                Modifier.fillMaxSize(),
                contentPadding = if (kontrolPaneli) PaddingValues(horizontal = 8.dp, vertical = 7.dp)
                    else PaddingValues(start = 16.dp, end = 16.dp, top = 8.dp, bottom = 24.dp),
                verticalArrangement = Arrangement.spacedBy(if (kontrolPaneli) 7.dp else 14.dp),
            ) {
                if (ekran in ALT_EKRAN) item(key = "alt_bas") {
                    SayfaBasligi(ALT_EKRAN[ekran]!!, when (ekran) { "takip" -> "Analiz ve takip durumu"; "uye" -> "Giriş, güvenlik ve bağlantılar"; "hazir" -> "Gerçek paraya geçiş ölçütleri"; "hl" -> "Trader Laboratuvarı · DNA, gölge yarış, sosyal nabız"; "hlana" -> "Trader Laboratuvarı · paper kopya"; "btc" -> "Rejim motoru · paper"; "sistem" -> "Servisler, sürüm ve canlı tutarlılık"; "ayarlar" -> "Bildirimler, kilit, görünüm, sunucu"; else -> "NEXORA" }, geri = { ekran = ust(ekran) })
                }
                val bagliDegil = !v.bagli && v.guncelleme == 0.0
                if (v.hata.isNotEmpty() && !(bagliDegil && ekran == "ana")) item(key = "hata") { Text(v.hata, color = Nx.Kirmizi, fontSize = 13.sp) }
                if (bagliDegil && ekran == "ana") item(key = "baglan") {
                    BaglanKarti(url, key, v.hata) { u, k ->
                        url = u; key = k
                        sp.edit().putString("url", u).apply(); Kasa.yaz(sp, "key", k)
                        if (k.isBlank() && Oturum.deger.isEmpty()) ekran = "uye" else cekYenile()   // üye: önce giriş
                    }
                } else if (ekran in YONETICI && !v.kurucu) item(key = "yon_uye") { BilgiKutusu(KURUCU_NOTU) }
                else when (ekran) {
                    // ---- üye görünümü
                    "ana" -> uyeAnaSayfa(v, gizle, { gizle = !gizle; sp.edit().putBoolean("gizle", gizle).apply() }, aralik, { aralik = it },
                                         { ekran = it }, url, key, { durdurOnay = true }, { komut("/devam") })
                    "gruplar", "yon_gruplar" -> item(key = "v6_groups") { V6Gruplar(v, yonetici) { ekran = it } }
                    "ai", "yon_ai" -> item(key = "v6_ai") { V6Ai(v, yonetici) { ekran = it } }
                    "yon_ayar" -> item(key = "v6_settings") { V6Yonetim { ekran = it } }
                    "cuzdanlar" -> item(key = "cz") { KopyaCuzdanlarEkrani(url, key) }
                    "islemler" -> uyeIslemler(v, islemFiltre) { islemFiltre = it }
                    "profil" -> uyeProfil(v, url, key) { ekran = it }
                    "btc", "yon_btc" -> if (v.kurucu) item(key = "btc") { BtcDetayEkrani(url, key) } else item(key = "btc_yok") { BilgiKutusu("BTC motoru yalnızca kurucuya açık.") }
                    "uye" -> item(key = "uye") { UyeEkrani(url, key, sp, v.kurucu) }
                    "ayarlar", "yon_ayarlar" -> {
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
                    "yonetici" -> yoneticiPaneli(v, { komut("/devam") }, { durdurOnay = true }, { ekran = it }) { sekme ->
                        kesfetSekme = sekme
                        ekran = "kesfet"
                    }
                    "yon_uyeler" -> item(key = "panel_uyeler") { PanelUyeler(v) }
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
