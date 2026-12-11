package com.nexora.app

import androidx.compose.animation.core.*
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.layout
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject
import kotlin.math.sin

/*
 * NEXORA 7.0 · "Aurora" arayüzü (sahip onaylı Yön A, 03.12.2026). Sakin, premium: cam kartlar, büyük rakamlar (Inter Display),
 * ferah düzen; Nexo 2.0 ana ekranda asistan olarak konuşur ve alt menünün ortasında durur.
 * Menü — üye: Ana Sayfa · Gruplar · (Nexo) · İşlemler · Profil; kurucu: Ana Sayfa · Gruplar · (Nexo) · İşlemler · Yönetim.
 */

/** Aurora arka planı: koyu zemin üzerinde mor, turkuaz ve pembe ışık bulutları (yavaş kayar; sade modda durur). */
@Composable
fun AuroraArkaplan() {
    val t: State<Float> = if (Gorunum.sade) remember { mutableFloatStateOf(0f) }
        else rememberInfiniteTransition(label = "aurora").animateFloat(0f, 1f, infiniteRepeatable(tween(24000, easing = LinearEasing), RepeatMode.Reverse), label = "a")
    Canvas(Modifier.fillMaxSize()) {
        drawRect(Color(0xFF05060F))
        val w = size.width; val h = size.height; val k = t.value
        fun bulut(x: Float, y: Float, r: Float, renk: Color) =
            drawCircle(Brush.radialGradient(listOf(renk, Color.Transparent), Offset(x, y), r), r, Offset(x, y))
        bulut(w * (0.88f - 0.08f * k), h * 0.05f, w * 0.75f, Color(0x6B7C3AED))
        bulut(w * (0.02f + 0.06f * k), h * 0.36f, w * 0.65f, Color(0x2900E5FF))
        bulut(w * 0.72f, h * (0.96f - 0.04f * k), w * 0.8f, Color(0x29E040FB))
    }
}

/** LazyColumn yan boşluğunu aşıp ekranın iki kenarına uzanır (grafikler). */
fun Modifier.kenardanKenara(pay: Dp = 16.dp): Modifier = layout { olcen, kisit ->
    val p = pay.roundToPx(); val g = kisit.maxWidth + 2 * p
    val y = olcen.measure(kisit.copy(minWidth = g, maxWidth = g))
    layout(kisit.maxWidth, y.height) { y.place(-p, 0) }
}

private val AURORA_FIRCA = Brush.linearGradient(listOf(Color.White, Color(0xFFC9B8FF), Color(0xFF7CF7FF)))

@Composable
fun NexoraKelime(boy: Float = 22f) {
    Text("NEXORA", fontFamily = InterDisplay, fontWeight = FontWeight.ExtraBold, fontSize = boy.sp, letterSpacing = (boy * 0.09f).sp,
         style = TextStyle(brush = AURORA_FIRCA), maxLines = 1)
}

/** Alt çizgili sekme (1G 7G … ya da Genel · Pozisyonlar …). */
@Composable
fun CizgiSekme(secenekler: List<Pair<String, String>>, secili: String, yay: Boolean = true, sec: (String) -> Unit) {
    Row(Modifier.fillMaxWidth().let { if (!yay) it.horizontalScroll(rememberScrollState()) else it },
        horizontalArrangement = if (yay) Arrangement.SpaceBetween else Arrangement.spacedBy(20.dp)) {
        secenekler.forEach { (k, ad) ->
            val s = k == secili
            Column(Modifier.heightIn(min = 40.dp).clip(RoundedCornerShape(8.dp)).tiklaZipla { sec(k) }.padding(horizontal = 6.dp, vertical = 8.dp),
                   horizontalAlignment = Alignment.CenterHorizontally) {
                Text(ad, color = if (s) Color.White else Color(0xFF7F8AA8), fontSize = 13.5.sp, fontWeight = if (s) FontWeight.Bold else FontWeight.SemiBold)
                Spacer(Modifier.height(5.dp))
                Box(Modifier.width(if (s) 22.dp else 0.dp).height(3.dp).clip(RoundedCornerShape(3.dp))
                    .background(Brush.horizontalGradient(listOf(Nx.Lila, Nx.Gok))))
            }
        }
    }
}

// ---------------------------------------------------------------- alt menü
@Composable
fun AuroraAltMenu(kurucu: Boolean, secili: String, hal: NexoHal, sec: (String) -> Unit) {
    val ogeler = listOf(Triple("ana", "Ana Sayfa", Ik.EV), Triple("gruplar", "Gruplar", Ik.KATMAN), null, Triple("islemler", "İşlemler", Ik.OKLAR),
                        if (kurucu) Triple("panel", "Yönetim", Ik.TAC) else Triple("profil", "Profil", Ik.KISI))
    Box(Modifier.fillMaxWidth().navigationBarsPadding().padding(start = 16.dp, end = 16.dp, bottom = 10.dp, top = 6.dp), contentAlignment = Alignment.BottomCenter) {
        Row(Modifier.fillMaxWidth().height(70.dp).clip(RoundedCornerShape(26.dp)).background(Color(0xD10E1020))
            .border(1.dp, Color(0x17FFFFFF), RoundedCornerShape(26.dp)).padding(horizontal = 6.dp), verticalAlignment = Alignment.CenterVertically) {
            ogeler.forEach { o ->
                if (o == null) { Spacer(Modifier.weight(1f)); return@forEach }
                val s = o.first == secili
                Column(Modifier.weight(1f).fillMaxHeight().tiklaZipla { sec(o.first) }, horizontalAlignment = Alignment.CenterHorizontally,
                       verticalArrangement = Arrangement.Center) {
                    NxIkon(o.third, if (s) Color.White else Color(0xFF7F8AA8), 23.dp, if (s) Modifier.parilti(Nx.Lila, 12.dp, 0.6f) else Modifier)
                    Spacer(Modifier.height(4.dp))
                    Text(o.second, color = if (s) Color.White else Color(0xFF7F8AA8), fontSize = 10.5.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
                }
            }
        }
        val s = secili == "ai" || secili == "nexora"
        Box(Modifier.offset(y = (-26).dp).size(74.dp).clip(CircleShape).background(Brush.radialGradient(listOf(Color(0xFF1B1650), Color(0xFF070A1C))))
            .border(2.5.dp, Brush.sweepGradient(listOf(Nx.Lila, Nx.Gok, Nx.Pembe, Nx.Lila)), CircleShape).tiklaZipla { sec(if (kurucu) "nexora" else "ai") },
            contentAlignment = Alignment.Center) {
            Nexo2(64.dp, if (s) NexoHal.ODAK else hal, halka = false, golge = false)
        }
    }
}

// ---------------------------------------------------------------- ana ekran
/** Toplam değer, gün değişimi ve aralık serileri: kurucuda tüm gruplar (operasyon özeti), üyede kendi hesabı (/grup?kod=solana). */
private data class DegerVerisi(val deger: Double?, val gunKz: Double?, val gunPct: Double?, val seriler: JSONObject?)

private fun degerVerisi(v: Veri, sol: UcDurum?): DegerVerisi {
    if (v.kurucu) {
        val o = v.operasyon?.optJSONObject("ozet")
        if (o != null) return DegerVerisi(o.dbl("toplam_deger"), o.optJSONObject("gunluk")?.dbl("kz"), o.optJSONObject("gunluk")?.dbl("pct"), o.optJSONObject("seriler"))
    } else sol?.veri?.let { s ->
        return DegerVerisi(s.dbl("deger"), s.optJSONObject("gunluk")?.dbl("kz"), s.optJSONObject("gunluk")?.dbl("pct"), s.optJSONObject("seriler"))
    }
    val t = v.komuta?.optJSONObject("toplam")
    val kz = v.komuta?.optJSONObject("bugun")?.dbl("kz")
    val d = t?.dbl("deger") ?: v.toplam.takeIf { v.bagli || v.guncelleme > 0 }
    return DegerVerisi(d, kz, if (d != null && kz != null && d - kz > 0) kz / (d - kz) * 100 else null, t?.optJSONObject("seriler"))
}

fun LazyListScope.anaAurora(v: Veri, sol: UcDurum?, git: (String) -> Unit, simdiDene: () -> Unit) {
    item(key = "aa_bas") {
        Row(Modifier.fillMaxWidth().padding(top = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            NexoraKelime(22f); Spacer(Modifier.width(8.dp))
            Text("PAPER", color = Color(0xFFD8C4FF), fontSize = 10.5.sp, fontWeight = FontWeight.Bold,
                 modifier = Modifier.clip(RoundedCornerShape(20.dp)).background(Color(0x29A855F7)).padding(horizontal = 8.dp, vertical = 3.dp))
            Spacer(Modifier.weight(1f))
            BaglantiHapi(v) { git("baglanti") }
            Spacer(Modifier.width(6.dp))
            YuvarlakDugme(Ik.ZIL, "Bildirimler", nokta = v.hata.isNotEmpty()) { git("islemler") }
        }
    }
    item(key = "aa_bant") { BaglantiBandi(v, simdiDene) { git("baglanti") } }
    item(key = "aa_nexo") { NexoKahraman(v, git) }
    item(key = "aa_deger") {
        val d = degerVerisi(v, sol)
        var aralik by remember { mutableStateOf("7G") }
        Column {
            val grupSay = v.operasyon?.optJSONArray("gruplar")?.length() ?: 0
            Text(if (v.kurucu) "Toplam değer" + (if (grupSay > 0) " · $grupSay grup" else "") else "Hesap değeri", color = Nx.Soluk, fontSize = 13.sp)
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                if (d.deger == null) Text("—", color = Nx.Metin, fontSize = 42.sp, fontFamily = InterDisplay, fontWeight = FontWeight.ExtraBold)
                else SayanSayi(d.deger, { v6Para(it) }) {
                    Text(it, color = Nx.Metin, fontSize = 42.sp, fontFamily = InterDisplay, fontWeight = FontWeight.ExtraBold, letterSpacing = (-1).sp, maxLines = 1)
                }
                if (d.gunPct != null) Text((if (d.gunPct >= 0) "▲ " else "▼ ") + v6Yuzde(d.gunPct, 2, false) + " bugün", color = v6Renk(d.gunPct), fontSize = 12.5.sp,
                                           fontWeight = FontWeight.Bold, maxLines = 1,
                                           modifier = Modifier.clip(RoundedCornerShape(20.dp)).background(v6Renk(d.gunPct).copy(alpha = 0.12f)).padding(horizontal = 10.dp, vertical = 5.dp))
            }
            val araliklar = listOf("1G", "7G", "30G", "90G", "TUM").filter { d.seriler?.has(it) == true }.ifEmpty { listOf("7G") }
            val etkin = if (aralik in araliklar) aralik else araliklar.first()
            val seri = seriOku(d.seriler?.optJSONArray(etkin))
            Spacer(Modifier.height(8.dp))
            if (seri.size >= 2) EtkilesimliGrafik(seri, Nx.Lila, Nx.Gok, Modifier.kenardanKenara().height(136.dp))
            else Box(Modifier.fillMaxWidth().height(110.dp), contentAlignment = Alignment.Center) {
                if (v.guncelleme <= 0) Iskelet(satir = 3) else Text("Grafik, işlemler kapandıkça oluşur.", color = Nx.Soluk, fontSize = 12.sp)
            }
            Spacer(Modifier.height(6.dp))
            CizgiSekme(araliklar.map { it to if (it == "TUM") "Tümü" else it }, etkin) { aralik = it }
        }
    }
    item(key = "aa_grup_b") {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("İşlem grupları", color = Nx.Metin, fontSize = 17.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            Text("Tümü ›", color = Nx.Soluk, fontSize = 13.sp, modifier = Modifier.clip(RoundedCornerShape(8.dp)).tiklaZipla { git("gruplar") }.padding(8.dp))
        }
    }
    item(key = "aa_gruplar") {
        val op = v.operasyon?.optJSONArray("gruplar").nesneler()
        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Grup.values().toList().chunked(2).forEach { satir ->                   // 7.1: dört grup → 2×2
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    satir.forEach { g ->
                        val kilitli = !v.kurucu && g != Grup.SOL
                        val x = if (!v.kurucu && g == Grup.SOL) sol?.veri else op.firstOrNull { it.str("kod") == g.kod }
                        KucukGrupKarti(g, x, kilitli, Modifier.weight(1f)) { if (!kilitli) git("grup_" + g.kod) }
                    }
                }
            }
        }
    }
    if (v.kurucu) item(key = "aa_bot") {
        val gr = v.operasyon?.optJSONArray("gruplar").nesneler()
        val aktif = gr.count { it.str("durum") == "calisiyor" }
        Row(Modifier.fillMaxWidth().cam(20.dp).tiklaZipla { git("panel") }.padding(horizontal = 14.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
            NxIkon(Ik.ROBOT, Nx.MorAcik, 22.dp); Spacer(Modifier.width(10.dp))
            Column(Modifier.weight(1f)) {
                Text(if (gr.isEmpty()) "Botlar" else "Botlar $aktif/${gr.size} aktif", color = Nx.Metin, fontSize = 14.sp, fontWeight = FontWeight.SemiBold)
                Text("Başlat, durdur, risk ve sistem · Yönetim", color = Nx.Soluk, fontSize = 12.sp)
            }
            NxIkon(Ik.SAG, Nx.Soluk, 18.dp)
        }
    }
    val akis = v.komuta?.optJSONArray("akis").nesneler()
    if (akis.isNotEmpty()) {
        item(key = "aa_akis_b") { Text("Son hareketler", color = Nx.Metin, fontSize = 17.sp, fontWeight = FontWeight.Bold, modifier = Modifier.padding(top = 4.dp)) }
        item(key = "aa_akis") {
            Column(Modifier.fillMaxWidth().cam(22.dp).padding(horizontal = 14.dp, vertical = 6.dp)) {
                akis.take(5).forEachIndexed { i, a -> HareketSatiri6(a); if (i < minOf(5, akis.size) - 1) Box(Modifier.fillMaxWidth().height(1.dp).background(Color(0x0FFFFFFF))) }
            }
        }
    }
}

@Composable
private fun HareketSatiri6(a: JSONObject) {
    val g = when (a.str("hesap")) { "HL" -> Grup.HL; "BTC" -> Grup.BTC; "SCALP" -> Grup.SCALP; else -> Grup.SOL }
    val kz = a.dbl("kz") ?: a.dbl("pct")
    Row(Modifier.fillMaxWidth().padding(vertical = 9.dp), verticalAlignment = Alignment.CenterVertically) {
        GrupLogosu(g, 34.dp); Spacer(Modifier.width(11.dp))
        Column(Modifier.weight(1f)) {
            Text(a.str("metin"), color = Nx.Metin, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(g.ad + " · " + v6Once(a.dbl("ts")), color = Nx.Soluk, fontSize = 12.sp)
        }
        if (a.dbl("kz") != null) Text(v6Isaretli(a.dbl("kz")), color = v6Renk(kz), fontSize = 14.sp, fontWeight = FontWeight.Bold)
        else if (a.dbl("pct") != null) Text(v6Yuzde(a.dbl("pct")), color = v6Renk(kz), fontSize = 14.sp, fontWeight = FontWeight.Bold)
    }
}

/** Nexo kahraman kartı: ifade verinin durumundan, konuşma sunucunun kural tabanlı yorumundan; bağlamsal iki düğme. */
@Composable
private fun NexoKahraman(v: Veri, git: (String) -> Unit) {
    val hal = nexoHali(v)
    val k = v.komuta
    val r = k?.optJSONObject("hl_radar")
    val aday = if (v.kurucu && r != null) (r.optInt("kopyalanabilir") - r.optInt("kopya")).coerceAtLeast(0) else 0
    val metin = when {
        v.guncelleme <= 0 -> "Merhaba! Sunucuya bağlanıyorum…"
        hal == NexoHal.DIKKAT && !v.bagli -> "Sunucuya şu an ulaşamıyorum. Ekrandaki sayılar son başarılı anın; botlar sunucuda çalışmaya devam ediyor."
        else -> k?.optJSONObject("nexo")?.str("metin")?.ifEmpty { null } ?: "Sinyalleri izliyorum."
    }
    Row(Modifier.fillMaxWidth().belir().clip(RoundedCornerShape(24.dp))
        .background(Brush.linearGradient(listOf(Color(0x477C3AED), Color(0x1400E5FF))))
        .border(1.dp, Color(0x59A855F7), RoundedCornerShape(24.dp)).padding(start = 2.dp, end = 14.dp, top = 8.dp, bottom = 12.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Nexo2(118.dp, hal)
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text("Nexo", color = Color(0xFFC9B8FF), fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
            Text(metin, color = Nx.Metin, fontSize = 15.sp, fontWeight = FontWeight.SemiBold, lineHeight = 20.sp, maxLines = 4, overflow = TextOverflow.Ellipsis)
            if (aday > 0) Text("Hyperliquid'de $aday kopya adayı var.", color = Nx.Zumrut, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 6.dp)) {
                if (aday > 0) V6Cip("Adaylara bak", Nx.Metin, dolu = true) { git("grup_hl_aday") }
                else V6Cip("İşlemler", Nx.Metin, dolu = true) { git("islemler") }
                V6Cip("Günün özeti", Color(0xFFD9DEEE)) { git("ai") }
            }
        }
    }
}

/** Ana ekranın küçük grup kartı (7.1: 2×2 ızgara). */
@Composable
fun KucukGrupKarti(g: Grup, x: JSONObject?, kilitli: Boolean, modifier: Modifier, tikla: () -> Unit) {
    val p = x?.optJSONObject("gunluk")?.dbl("pct")
    val durum = x?.str("durum")
    Column(modifier.belir().clip(RoundedCornerShape(22.dp)).background(Brush.linearGradient(listOf(g.r1.copy(alpha = 0.20f), Color(0x08FFFFFF)),
                                                                                       Offset.Zero, Offset(300f, 500f)))
        .border(1.dp, Color(0x16FFFFFF), RoundedCornerShape(22.dp)).tiklaZipla(tikla = tikla).padding(11.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            GrupLogosu(g, 28.dp); Spacer(Modifier.weight(1f))
            if (kilitli) NxIkon(Ik.KILIT, Nx.Soluk, 14.dp)
            else Box(Modifier.size(7.dp).clip(CircleShape).background(when (durum) { "calisiyor" -> Nx.Nane; "durduruldu" -> Nx.Kirmizi; null -> Nx.Soluk; else -> Nx.Kehribar }))
        }
        Spacer(Modifier.height(8.dp))
        Text(g.ad, color = Color(0xFFC9D2EA), fontSize = 12.sp, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
        if (kilitli) { Text("Kurucuya özel", color = Nx.Soluk, fontSize = 12.sp, modifier = Modifier.padding(top = 3.dp)); Spacer(Modifier.height(30.dp)); return@Column }
        Text(v6Para(x?.dbl("deger")), color = Nx.Metin, fontSize = 17.sp, fontFamily = InterDisplay, fontWeight = FontWeight.ExtraBold, maxLines = 1)
        Text(v6Yuzde(p), color = v6Renk(p), fontSize = 12.sp, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(6.dp))
        MiniGrafik(seriOku(x?.optJSONArray("seri")), g.r1, g.r2, Modifier.fillMaxWidth().height(28.dp))
    }
}

// ---------------------------------------------------------------- grup detayı (Yön A)
private fun mevcutGrupSekmeleri(g: Grup, kurucu: Boolean): List<Pair<String, String>> =
    if (g == Grup.SCALP) kriptonArsivSekmesi(scalpMasterSekmeleri(kurucu), kurucu) else   // 7.3: Scalping Master Robot sekmeleri (V73Master.kt)
    listOf("genel" to "Genel") + (if (g == Grup.SCALP && kurucu) listOf("havuz" to "Havuz") else emptyList()) +   // 7.2: görünür yerde
    listOf("poz" to "Pozisyonlar") + (if (g == Grup.HL && kurucu) listOf("aday" to "Adaylar") else emptyList()) +
    (if (g == Grup.BTC) listOf("karar" to "Kararlar") else emptyList()) +
    (if (kurucu && havuzGrupKodu(g) != null) listOf("ihavuz" to "İndikatör Havuzu") else emptyList()) +   // 8.0: yalnız gölge ölçüm
    (if (g == Grup.SCALP) listOf("strat" to "Stratejiler", "robot" to "Robot") else emptyList()) + listOf("ayar" to "Ayarlar")

fun grupSekmeleri(g: Grup, kurucu: Boolean): List<Pair<String, String>> {
    val old = mevcutGrupSekmeleri(g, kurucu)
    return if (kurucu && g in setOf(Grup.SCALP, Grup.HL)) old.take(1) + listOf("nexora_robot" to "NEXORA Robot", "nexora_gozlem" to "NEXORA Gözlem") + old.drop(1) else old
}

fun LazyListScope.grupDetayAurora(g: Grup, d: UcDurum, kurucu: Boolean, sekme: String, sekmeSec: (String) -> Unit, geri: () -> Unit,
                                   komutIste: (BekleyenKomut) -> Unit, adaylar: (LazyListScope.() -> Unit)?, havuz: UcDurum? = null, kripton: UcDurum? = null,
                                   havuzAc: (() -> Unit)? = null, gozlem: UcDurum? = null, robot: (LazyListScope.() -> Unit)? = null, ayarEk: LazyListScope.() -> Unit) {
    val x = d.veri
    item(key = "ga_bas") {
        Row(Modifier.fillMaxWidth().padding(top = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            YuvarlakDugme(Ik.GERI, "Geri", tikla = geri)
            GrupLogosu(g, 40.dp); Spacer(Modifier.width(10.dp))
            Column(Modifier.weight(1f)) {
                Text(g.ad, color = Nx.Metin, fontSize = 18.sp, fontWeight = FontWeight.Bold, maxLines = 1)
                Text(when (g) { Grup.SOL -> "Cüzdan kopya · PAPER"; Grup.HL -> "Trader kopya · 3x · izole"; Grup.BTC -> "Rejim motoru · günde bir karar"
                                Grup.SCALP -> "Master Robot · 1/3/5 dk · PAPER" },
                     color = Nx.Soluk, fontSize = 12.sp, maxLines = 1)
            }
            DurumHapi(x?.str("durum") ?: if (d.hata == null) "yukleniyor" else "veri_yok")   // 7.1.2: veri gelmeden "Bekliyor" yazmasın
        }
    }
    if (sekme == "nexora_robot" && robot != null) {
        item(key = "ga_sekme") { CizgiSekme(grupSekmeleri(g, kurucu), sekme, yay = false, sec = sekmeSec) }
        robot.invoke(this)
        return
    }
    item(key = "ga_durum") { VeriDurumu(d.ts, d.hata) { d.yenile() } }
    if (x == null) { item(key = "ga_yuk") { CamKart { if (d.hata == null) Iskelet(satir = 5) else Text("Veri alınamadı.", color = Nx.Soluk) } }; return }
    if (x.optBoolean("hesap_yok")) { item(key = "ga_hy") { CamKart { Text("Henüz kopya hesabınız yok: Profil › Bot'tan sanal hesabınızı açın.", color = Nx.Metin) } }; return }
    if (x.optBoolean("veri_yok")) { item(key = "ga_vy") { CamKart { Text("Bu grubun veritabanı sunucuda bulunamadı (servis hiç başlamamış olabilir).", color = Nx.Soluk) } }; return }
    item(key = "ga_deger") {
        var aralik by remember { mutableStateOf("30G") }
        val ay = x.optJSONObject("aylik")
        Column {
            Text("Portföy değeri", color = Nx.Soluk, fontSize = 13.sp)
            SayanSayi(x.optDouble("deger", 0.0), { v6Para(it) }) {
                Text(it, color = Nx.Metin, fontSize = 40.sp, fontFamily = InterDisplay, fontWeight = FontWeight.ExtraBold, letterSpacing = (-1).sp)
            }
            Text(v6Isaretli(ay?.dbl("kz")) + " · " + v6Yuzde(ay?.dbl("pct")) + " bu ay", color = v6Renk(ay?.dbl("kz")), fontSize = 13.5.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(10.dp))
            if (x.optString("bolum") == "ozet" && !x.has("seriler")) {
                Text("Grafik verisi yükleniyor…", color = Nx.Soluk, fontSize = 12.sp)
            } else {
                EtkilesimliGrafik(seriOku(x.optJSONObject("seriler")?.optJSONArray(aralik)), g.r1, g.r2, Modifier.kenardanKenara().height(120.dp))
            }
            Spacer(Modifier.height(6.dp))
            CizgiSekme(listOf("1G", "7G", "30G", "90G", "TUM").map { it to if (it == "TUM") "Tümü" else it }, aralik) { aralik = it }
        }
    }
    item(key = "ga_sekme") { CizgiSekme(grupSekmeleri(g, kurucu), sekme, yay = false, sec = sekmeSec) }
    when (sekme) {
        "nexora_robot" -> robot?.invoke(this)
        "nexora_gozlem" -> if (kurucu && gozlem != null) nexoraGozlemPanel(gozlem, if (g == Grup.SCALP) "scalp" else "hl")
        "poz" -> {
            val acik = x.optJSONArray("acik_liste").nesneler(); val kap = x.optJSONArray("kapanan_liste").nesneler()
            item(key = "ga_acik_b") { Text("Açık pozisyonlar · ${acik.size}", color = Nx.Metin, fontSize = 15.sp, fontWeight = FontWeight.Bold) }
            if (acik.isEmpty()) item(key = "ga_acik0") { Text("Açık pozisyon yok.", color = Nx.Soluk, fontSize = 13.sp) }
            acik.forEachIndexed { i, p -> item(key = "ga_a$i") { IslemKarti(g, p, acik = true) } }
            item(key = "ga_kap_b") { Text("Kapanan işlemler · son ${kap.size}", color = Nx.Metin, fontSize = 15.sp, fontWeight = FontWeight.Bold) }
            if (kap.isEmpty()) item(key = "ga_kap0") { Text("Kapanan işlem yok.", color = Nx.Soluk, fontSize = 13.sp) }
            kap.take(15).forEachIndexed { i, p -> item(key = "ga_k$i") { IslemKarti(g, p, acik = false) } }
        }
        "kripton" -> if (kurucu) masterKriptonArsiv(kripton, x)
                     else item(key = "ga_kr_yok") { CamKart { Text("Kripton arşivi yalnızca kurucuya açık.", color = Nx.Soluk, fontSize = 13.sp) } }
        "aday" -> adaylar?.invoke(this)
        "strat" -> if (x.has("scalp")) scalpMaster(x, "strat") else item(key = "ga_strat") { ScalpStratejiKarnesi(x) }
        "robot" -> pocketRobot(x)
        "radar", "acik", "gecmis", "gosterge", "yz", "risk", "arsiv" -> scalpMaster(x, sekme)   // 7.3 Master sekmeleri
        "havuz" -> scalperHavuzu(x)                     // 7.2: scalper gölge havuzu
        "ihavuz" -> if (havuz != null) indikatorHavuzu(havuz, havuzGrupKodu(g), havuzAc)          // 8.0 İndikatör Havuzu (kurucu)
                    else item(key = "ga_ih_yok") { CamKart { Text("İndikatör Havuzu yalnızca kurucuya açık.", color = Nx.Soluk, fontSize = 13.sp) } }
        "karar" -> item(key = "ga_karar") {
            val gun = x.optJSONArray("gunler").nesneler()
            CamKart {
                if (gun.isEmpty()) Text("Henüz karar kaydı yok.", color = Nx.Soluk, fontSize = 13.sp)
                gun.forEach { k ->
                    val c = when (k.str("karar")) { "al" -> Nx.Nane; "sat" -> Nx.Kirmizi; else -> Nx.Soluk }
                    Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.size(9.dp).clip(CircleShape).background(c)); Spacer(Modifier.width(10.dp))
                        Text(k.str("gun"), color = Nx.Metin, fontSize = 13.sp, modifier = Modifier.width(88.dp))
                        Text(k.str("karar").uppercase(V6_TR), color = c, fontSize = 12.5.sp, fontWeight = FontWeight.Bold, modifier = Modifier.width(54.dp))
                        Text("oy ${k.dbl("oy")?.toInt() ?: "—"}/6 · BTC'de %${((k.dbl("sonra") ?: 0.0) * 100).toInt()}", color = Nx.Soluk, fontSize = 12.sp, maxLines = 1)
                    }
                }
            }
        }
        "ayar" -> {
            if (kurucu && x.optBoolean("kontrol")) item(key = "ga_kontrol") {
                CamKart {
                    KartBasligi(Ik.ROBOT, "Grup botu", if (x.str("durum") == "durduruldu") "Durduruldu: yeni pozisyon açılmıyor" else "Çalışıyor", g.r1)
                    if (x.str("durum") == "durduruldu") NeonDugme("Grubu başlat", Nx.Nane, Modifier.fillMaxWidth(), Ik.OYNAT) { komutIste(BekleyenKomut(g.kod, false)) }
                    else NeonDugme("Grubu durdur", Nx.Kirmizi, Modifier.fillMaxWidth(), Ik.DURAKLAT) { komutIste(BekleyenKomut(g.kod, true)) }
                    Text("Durdurma yalnızca yeni pozisyon açılışını keser; açık pozisyonlar kendi kurallarıyla kapanır.", color = Nx.Soluk, fontSize = 11.5.sp)
                }
            }
            ayarEk()
        }
        else -> {
            if (g == Grup.SCALP) scalpMaster(x, "genel")
            item(key = "ga_genel") { GenelOlcumler(g, x) }
        }
    }
}

@Composable
private fun GenelOlcumler(g: Grup, x: JSONObject) {
    val r = x.optJSONObject("risk")
    val kutular = listOf(
        Triple("Kullanılabilir", v6Para(x.dbl("kullanilabilir")), Nx.Metin),
        Triple("Gerçekleşen", v6Isaretli(x.dbl("gerceklesen_kz")), v6Renk(x.dbl("gerceklesen_kz"))),
        Triple("Başarı", v6Yuzde(x.dbl("basari_pct"), 0, false), Nx.Metin),
        Triple("Açık", "${x.optInt("acik")}" + (x.dbl("kapasite")?.let { " / ${it.toInt()}" } ?: ""), Nx.Metin),
        Triple("Risk", seviyeAdi(r?.str("seviye")?.ifEmpty { null }), seviyeRengi(r?.str("seviye")?.ifEmpty { null })),
        Triple("Veri", v6Once(x.dbl("veri_ts")), if ((x.dbl("veri_yasi_sn") ?: 0.0) > 3600) Nx.Kehribar else Nx.Metin))
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        for (satir in kutular.chunked(3)) Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            satir.forEach { (a, b, c) ->
                Column(Modifier.weight(1f).cam(16.dp).padding(10.dp)) {
                    Text(a, color = Nx.Soluk, fontSize = 11.5.sp, maxLines = 1)
                    Text(b, color = c, fontSize = 15.sp, fontWeight = FontWeight.Bold, maxLines = 1, modifier = Modifier.padding(top = 3.dp))
                }
            }
        }
        CamKart {
            DegerSatiri("Tahsis edilen sermaye", v6Para(x.dbl("sermaye")), ikon = Ik.PARA)
            DegerSatiri("Pozisyonlarda", v6Para(x.dbl("kullanilan")), ikon = Ik.KATMAN)
            DegerSatiri("Gerçekleşmemiş K/Z", v6Isaretli(x.dbl("acik_kz")), v6Renk(x.dbl("acik_kz")), Ik.NABIZ)
            for ((ad, k) in listOf("Bugün" to "gunluk", "Bu hafta" to "haftalik", "Bu ay" to "aylik")) {
                val o = x.optJSONObject(k)
                DegerSatiri(ad, v6Isaretli(o?.dbl("kz")) + "  " + v6Yuzde(o?.dbl("pct")), v6Renk(o?.dbl("kz")), Ik.TAKVIM)
            }
            DegerSatiri("Kapanan işlem", "${x.optInt("kapanan")}", ikon = Ik.OKLAR)
            DegerSatiri("Maks. düşüş (30 gün)", v6Yuzde(x.dbl("maks_dusus_pct"), 1, false), ikon = Ik.UYARI)
            DegerSatiri("Sinyal (bugün)", x.dbl("sinyal_bugun")?.toInt()?.toString() ?: "—", ikon = Ik.SIMSEK)
            DegerSatiri(when (g) { Grup.SOL -> "Takip edilen cüzdan"; Grup.HL -> "7 günde sinyal veren trader"; Grup.BTC -> "Trend göstergesi"; Grup.SCALP -> "İzlenen coin × vade" },
                        x.dbl("takip")?.toInt()?.toString() ?: "—", ikon = Ik.DURBUN)
            if (g == Grup.BTC) DegerSatiri("BTC fiyatı (değerleme için)", v6Para(x.dbl("btc_fiyat"), 0), ikon = Ik.PARA)
            if (g == Grup.SCALP) {
                DegerSatiri("Başa baş kazanma oranı", v6Yuzde(x.dbl("basabas_pct"), 2, false), ikon = Ik.HEDEF)
                val vadeler = x.optJSONArray("vadeler_sn")?.let { a -> (0 until a.length()).joinToString(" / ") { "${a.optInt(it) / 60}" } }
                Text("Kural: ${vadeler ?: x.dbl("sure_dk")?.toInt() ?: "—"} dk sabit vade · kazanınca tutarın %${x.dbl("odeme_pct")?.toInt() ?: "—"}'i kadar kâr · " +
                     "kaybedince tutarın tamamı gider", color = Nx.Soluk, fontSize = 12.sp, modifier = Modifier.padding(top = 4.dp))
            }
        }
        if (g == Grup.SCALP) ScalpNotu()
    }
}

// ---------------------------------------------------------------- Nexo merkezi başlığı
fun LazyListScope.nexoMerkeziBasligi(v: Veri) {
    item(key = "nm_bas") {
        val hal = if (!v.bagli && v.guncelleme > 0) NexoHal.DIKKAT else NexoHal.ODAK
        val motor = v.operasyon?.optJSONArray("gruplar").nesneler().count { it.str("durum") == "calisiyor" }
        Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
            Text("Nexo", color = Nx.Metin, fontSize = 19.sp, fontWeight = FontWeight.Bold)
            Text("Yapay zekâ analiz merkezi", color = Nx.Soluk, fontSize = 12.5.sp)
            Box(contentAlignment = Alignment.Center) {
                Canvas(Modifier.size(250.dp)) { drawCircle(Brush.radialGradient(listOf(Color(0x737C3AED), Color.Transparent)), size.minDimension / 2) }
                Nexo2(214.dp, hal)
            }
            Text(renkliMetin("● " to (if (hal == NexoHal.DIKKAT) Nx.Kehribar else Nx.Nane),
                             (if (hal == NexoHal.DIKKAT) "Bağlantı bekleniyor · son veri ${v6Once(v.guncelleme)}"
                              else "Piyasayı izliyorum" + (if (v.kurucu && motor > 0) " · $motor motor aktif" else "") + " · son veri ${v6Once(v.guncelleme)}") to null),
                 color = Nx.Metin, fontSize = 13.5.sp, textAlign = TextAlign.Center)
        }
    }
}
