package com.nexora.app

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import kotlin.math.abs
import kotlin.math.sqrt

/*
 * 7.3 · Scalping AI Master Robot (sahip isteği "NEXORA 7.2 — SCALPING AI MASTER ROBOT", 04.12.2026). Tamamen PAPER: emir yok, anahtar yok.
 * Sunucu (nexora-scalp) Hyperliquid'in canlı akışıyla 1 / 3 / 5 dk sabit vadeli sinyalleri ölçer. Bir strateji × vade ancak 365 günlük
 * backtestte örneklem dışında başa başın üstünde olduğunu kanıtlarsa (karne) ve canlı gölgede teyit edilirse aktif işlem açılır.
 * Veri: GET /grup?kod=scalp → "scalp" (Master sekmeleri) ve "arsiv" (7.1 motoru + Pocket Robot, salt okunur).
 * Uygulama sayı uydurmaz: alan yoksa "—" gösterir. Sinyal skoru (0–100) kazanma olasılığı DEĞİLDİR; olasılık yalnızca onaylı hücrede gösterilir.
 */

/** Vade süzgeci (Tümü / 1 / 3 / 5 dk): sekmeler arasında korunur. */
object ScalpFiltre {
    var tf by mutableStateOf(0)
    var golge by mutableStateOf(false)
    /** Strateji kaynağı süzgeci (7.4): "" tümü · "temel" · "kripton" · "kombinasyon". */
    var kaynak by mutableStateOf("")
}

private val KAYNAK_LISTE = listOf("" to "Tümü", "temel" to "NEXORA", "kripton" to "Kripton", "kombinasyon" to "Kombinasyon")

private val TF_LISTE = listOf(0 to "Tümü", 60 to "1 dk", 180 to "3 dk", 300 to "5 dk")
internal fun tfAd(tf: Int): String = if (tf <= 0) "—" else "${tf / 60} dk"
internal fun uygunTf(tf: Int): Boolean = ScalpFiltre.tf == 0 || ScalpFiltre.tf == tf
internal fun yz1(x: Double?, o: Int = 1): String = v6Yuzde(x, o, false)
internal fun sayiTr(x: Double?, o: Int = 2): String = if (x == null) "—" else String.format(V6_TR, "%.${o}f", x)
internal fun binlikTr(n: Int?): String = if (n == null) "—" else String.format(V6_TR, "%,d", n)
internal fun JSONObject.tam(k: String): Int? = if (!has(k) || isNull(k)) null else optInt(k)
private fun saatSn(ts: Double?): String = if (ts == null || ts <= 0) "—" else SimpleDateFormat("HH:mm:ss", V6_TR).format(Date((ts * 1000).toLong()))
private fun simdiSn(): Double = System.currentTimeMillis() / 1000.0
/** Kısa vadede küçük fiyat farkı görünmeli: fiyat büyüklüğüne göre 2–6 ondalık. */
private fun pxBicim(x: Double?): String = if (x == null) "—" else "$" + String.format(V6_TR, when {
    x >= 1000 -> "%,.2f"; x >= 10 -> "%,.3f"; x >= 1 -> "%.4f"; x >= 0.01 -> "%.5f"; else -> "%.7f" }, x)

/** Wilson %95 alt sınırı (yüzde). */
private fun wilsonAlt(k: Int, n: Int): Double? {
    if (n <= 0) return null
    val z = 1.959964; val p = k.toDouble() / n; val d = 1 + z * z / n
    val m = (p + z * z / (2 * n)) / d; val h = z * sqrt(p * (1 - p) / n + z * z / (4.0 * n * n)) / d
    return (m - h) * 100
}

private val GOSTERGE_KISA = linkedMapOf(
    "rsi" to "RSI", "srsi_k" to "StochRSI", "stoch_k" to "Stoch", "macd_hist" to "MACD hist", "cci" to "CCI", "wr" to "W%R", "roc" to "ROC",
    "mom" to "Mom/ATR", "adx" to "ADX", "pdi" to "+DI", "mdi" to "−DI", "st_yon" to "Supertrend", "ichi_konum" to "Ichimoku", "psar_yon" to "PSAR",
    "serit" to "EMA şeridi", "bb_pctb" to "BB %B", "bb_gen" to "BB gen.", "atr_pct" to "ATR %", "vwap_z" to "VWAP z", "obv_egim" to "OBV eğim",
    "mfi" to "MFI", "cmf" to "CMF", "rvol" to "RVOL", "vp_konum" to "VP konum", "cvd_oran" to "CVD", "obi" to "OBI", "sikisma" to "Sıkışma")

private fun durumAdi(d: String): Pair<String, Color> = when (d) {
    "kazandi" -> "Kazandı" to Nx.Nane
    "kaybetti" -> "Kaybetti" to Nx.Kirmizi
    "berabere" -> "Berabere (iade)" to Nx.Soluk
    "gecersiz" -> "Geçersiz (iade)" to Nx.Kehribar
    "acik" -> "Açık" to Nx.Gok
    "bekliyor" -> "Giriş bekleniyor" to Nx.Soluk
    else -> d.ifEmpty { "—" } to Nx.Soluk
}

fun scalpMasterSekmeleri(kurucu: Boolean): List<Pair<String, String>> =
    listOf("genel" to "Genel", "radar" to "Fırsat Radarı", "acik" to "Açık İşlemler", "gecmis" to "İşlem Geçmişi", "gosterge" to "İndikatörler",
           "strat" to "Stratejiler", "kripton" to "Kripton İndikatörleri", "yz" to "Yapay Zekâ Öğrenme", "risk" to "Risk ve Performans") +
    (if (kurucu) listOf("ihavuz" to "İndikatör Havuzu", "havuz" to "Scalper Havuzu") else emptyList()) + listOf("arsiv" to "7.1 Arşivi", "ayar" to "Ayarlar")

/** Master sekmeleri. x: /grup?kod=scalp yanıtı. */
fun LazyListScope.scalpMaster(x: JSONObject, sekme: String) {
    if (sekme == "arsiv") { scalpArsiv(x); return }
    val s = x.optJSONObject("scalp")
    if (s == null) {
        item(key = "sm_yok") {
            CamKart(vurgu = Nx.Kehribar) {
                KartBasligi(Ik.SUNUCU, "Sunucu 7.3'e güncellenmedi", "Scalping Master Robot verisi bekleniyor", Nx.Kehribar)
                Text("Bu sekme sunucu güncellendikten sonra dolar. Eski (7.1) ölçümler \"7.1 Arşivi\" sekmesinde görünür.", color = Nx.Soluk, fontSize = 12.5.sp)
            }
        }
        return
    }
    val adlar = s.optJSONObject("gostergeler")?.optJSONArray("kutuphane").nesneler().associate { it.str("kod") to it.str("ad") }
    when (sekme) {
        "genel" -> masterGenel(s)
        "radar" -> masterRadar(s, adlar)
        "acik" -> masterAcik(s, adlar)
        "gecmis" -> masterGecmis(s, adlar)
        "gosterge" -> masterGosterge(s)
        "strat" -> masterStrateji(s)
        "kripton" -> masterKripton(s, adlar)
        "yz" -> masterOgrenme(s)
        "risk" -> masterRisk(x, s)
    }
}

// ---------------------------------------------------------------- ortak parçalar
@Composable
internal fun TfFiltre() {
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        TF_LISTE.forEach { (tf, ad) -> V6Cip(ad, Grup.SCALP.r1, dolu = ScalpFiltre.tf == tf) { ScalpFiltre.tf = tf } }
    }
}

/** Kripton sekmesi (V74Kripton.kt) için: Tema.kt'deki Etiket ile karışmasın diye ayrı ad. */
@Composable
internal fun SmEtiket(metin: String, renk: Color, dolu: Boolean = false) = Etiket(metin, renk, dolu)

@Composable
private fun Etiket(metin: String, renk: Color, dolu: Boolean = false) {
    Text(metin, color = if (dolu) Color.White else renk, fontSize = 10.5.sp, fontWeight = FontWeight.Bold, maxLines = 1,
         modifier = Modifier.clip(RoundedCornerShape(6.dp)).background(if (dolu) renk.copy(alpha = 0.85f) else renk.copy(alpha = 0.14f))
             .padding(horizontal = 6.dp, vertical = 2.dp))
}

@Composable
private fun YonEtiketi(yon: Int) = Etiket(if (yon > 0) "YUKARI" else "AŞAĞI", if (yon > 0) Nx.Nane else Nx.Kirmizi)

@Composable
private fun CoinRozeti(coin: String) {
    Box(Modifier.size(34.dp).clip(CircleShape).background(Brush.linearGradient(listOf(Grup.SCALP.r1, Grup.SCALP.r2))), contentAlignment = Alignment.Center) {
        Text(coin.take(4), color = Color.White, fontSize = if (coin.length > 3) 9.5.sp else 11.sp, fontWeight = FontWeight.Black, maxLines = 1)
    }
}

/** 0–100 çubuğu; esik verilirse dikey beyaz çizgi (başa baş). */
@Composable
internal fun Cubuk(deger: Double?, esik: Double? = null, renk: Color = Grup.SCALP.r1, alt: Double? = null, ust: Double? = null) {
    val dolgu = if (deger != null && esik != null && (alt ?: deger) > esik) Nx.Nane else renk
    Canvas(Modifier.fillMaxWidth().height(8.dp)) {
        val r = CornerRadius(size.height / 2)
        drawRoundRect(Color(0xFF1A2548), cornerRadius = r)
        if (deger != null) drawRoundRect(dolgu, size = Size(size.width * (deger / 100.0).toFloat().coerceIn(0.02f, 1f), size.height), cornerRadius = r)
        if (alt != null && ust != null) {
            val a = size.width * (alt / 100.0).toFloat(); val u = size.width * (ust / 100.0).toFloat()
            drawLine(Color(0xCCFFFFFF), Offset(a, size.height / 2), Offset(u, size.height / 2), strokeWidth = 2f)
        }
        if (esik != null) {
            val xx = size.width * (esik / 100.0).toFloat()
            drawLine(Color.White, Offset(xx, -2f), Offset(xx, size.height + 2f), strokeWidth = 2.5f)
        }
    }
}

@Composable
internal fun KutuIzgara(kutular: List<Triple<String, String, Color>>, sutun: Int = 3) {
    for (satir in kutular.chunked(sutun)) Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        satir.forEach { (a, b, c) ->
            Column(Modifier.weight(1f).clip(RoundedCornerShape(12.dp)).background(Color(0x66080F24)).padding(8.dp)) {
                Text(a, color = Nx.Soluk, fontSize = 10.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(b, color = c, fontSize = 13.sp, fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
        repeat(sutun - satir.size) { Spacer(Modifier.weight(1f)) }
    }
}

@Composable
internal fun CipSatiri(ogeler: List<String>, renk: Color = Nx.Gok) {
    if (ogeler.isEmpty()) return
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(5.dp)) {
        ogeler.forEach { Etiket(it, renk) }
    }
}

private fun degerBicim(k: String, v: Double): String = when (k) {
    "st_yon", "ichi_konum", "psar_yon", "serit" -> if (v > 0) "↑" else if (v < 0) "↓" else "="
    "sikisma" -> "${v.toInt()} mum"
    "rsi", "srsi_k", "stoch_k", "mfi", "adx", "pdi", "mdi", "wr", "cci" -> String.format(V6_TR, "%.0f", v)
    else -> String.format(V6_TR, "%.2f", if (abs(v) < 0.005) 0.0 else v)
}

@Composable
private fun GostergeDegerleri(g: JSONObject?, enCok: Int = 9) {
    if (g == null) return
    val satir = GOSTERGE_KISA.keys.filter { g.has(it) && !g.isNull(it) }.take(enCok).map { "${GOSTERGE_KISA[it]} ${degerBicim(it, g.optDouble(it))}" }
    if (satir.isNotEmpty()) Text(satir.joinToString(" · "), color = Nx.Soluk, fontSize = 11.sp, maxLines = 3)
}

// ---------------------------------------------------------------- Genel
private fun LazyListScope.masterGenel(s: JSONObject) {
    val g = s.optJSONObject("genel")
    item(key = "sm_g_durum") {
        CamKart(vurgu = Grup.SCALP.r1, vurgu2 = Grup.SCALP.r2) {
            KartBasligi(Ik.ROBOT, "Scalping AI Master Robot", "Sürüm ${s.str("surum").ifEmpty { "—" }} · PAPER · 1 / 3 / 5 dk", Grup.SCALP.r1)
            Text(s.str("durum_metni").ifEmpty { "—" }, color = Nx.Metin, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
            val onay = g?.tam("onayli_hucre"); val hucre = g?.tam("hucre")
            KutuIzgara(listOf(
                Triple("Onaylı hücre", if (onay == null) "—" else "$onay / ${hucre ?: "—"}", if ((onay ?: 0) > 0) Nx.Nane else Nx.Kehribar),
                Triple("Aktife izinli", g?.tam("aktif_izinli")?.toString() ?: "—", Nx.Metin),
                Triple("Gölge açık", binlikTr(g?.tam("golge_acik")), Nx.Metin),
                Triple("Gölge sonuçlanan", binlikTr(g?.tam("golge_toplam")), Nx.Metin),
                Triple("Son değerlendirme", v6Once(g?.dbl("son_saatlik")), Nx.Metin),
                Triple("Radar", g?.optJSONObject("saglik")?.optJSONArray("uygun")?.length()?.let { "$it coin" } ?: "—", Nx.Metin)))
        }
    }
    item(key = "sm_g_engeller") {
        val engeller = g?.optJSONObject("islem_engelleri")
        CamKart {
            KartBasligi(Ik.ROBOT, "İşlem engelleri ve modeller", "Scalping PAPER", Nx.Kehribar)
            if (engeller == null) {
                Text("Bu sunucu ayrıntılı teşhis göndermedi.", color = Nx.Soluk, fontSize = 12.sp)
            } else {
                val durdu = if (engeller.isNull("manuel_durdurma")) null
                    else engeller.optBoolean("manuel_durdurma")
                val durum = when (durdu) { true -> "Açık"; false -> "Kapalı"; null -> "Veri yok" }
                DegerSatiri("Manuel durdurma", durum, if (durdu == true) Nx.Kehribar else Nx.Metin)
                if (durdu == true) {
                    DegerSatiri("Durdurma kaydı", v6Once(engeller.dbl("manuel_durdurma_ts")))
                }
                val veto = if (engeller.isNull("karne_vetosu")) "Veri yok"
                    else binlikTr(engeller.optInt("karne_vetosu"))
                DegerSatiri("Karne vetosu · süreç toplamı", veto, Nx.Metin)
                DegerSatiri("Sayaç başlangıcı", v6Once(engeller.dbl("sayac_bas")))
                DegerSatiri("Son sayaç nabzı", v6Once(engeller.dbl("sayac_nabiz")))
                for (model in engeller.optJSONArray("model_vadeleri").nesneler()) {
                    val modelDurum = when {
                        model.isNull("karne") -> "Karne bilgisi yok"
                        !model.optBoolean("karne") -> "Karne modeli eksik"
                        !model.optBoolean("aktif_kayit") -> "Aktif ağırlık kaydı yok"
                        !model.optBoolean("golge_kayit") -> "Gölge ağırlık kaydı yok"
                        else -> "Aktif ve gölge ağırlık kayıtlı"
                    }
                    DegerSatiri("${model.optInt("tf") / 60} dk · AI Master", modelDurum)
                }
            }
        }
    }
    item(key = "sm_g_saglik") {
        val h = g?.optJSONObject("saglik")
        CamKart {
            KartBasligi(Ik.NABIZ, "Veri sağlığı", "İşlem yalnızca taze ve doğrulanabilir veride açılır", Nx.Gok)
            fun isaret(b: Boolean?) = when (b) { true -> "✓ sağlam" to Nx.Nane; false -> "✗ sorunlu" to Nx.Kirmizi; null -> "—" to Nx.Soluk }
            val (ws, wsR) = isaret(if (h?.has("ws_ok") == true) h.optBoolean("ws_ok") else null)
            val (st, stR) = isaret(if (h?.has("saat_ok") == true) h.optBoolean("saat_ok") else null)
            DegerSatiri("Fiyat akışı (WebSocket)", ws, wsR, Ik.NABIZ)
            DegerSatiri("Saat uyumu", st, stR, Ik.TAKVIM)
            DegerSatiri("Akış gecikmesi (medyan)", h?.dbl("gecikme_ms")?.let { "${it.toInt()} ms" } ?: "—", ikon = Ik.SIMSEK)
            DegerSatiri("Mum geçmişi hazır", h?.optJSONArray("hazir")?.length()?.let { "$it / ${h.optJSONArray("uygun")?.length() ?: "—"} coin" } ?: "—", ikon = Ik.KATMAN)
        }
    }
    item(key = "sm_g_kural") {
        val bb = g?.optJSONObject("basabas"); val od = g?.optJSONObject("odeme")
        CamKart {
            KartBasligi(Ik.HEDEF, "Sabit vade kuralı", "Giriş = karar sonrası ilk fiyat · vade = giriş + süre", Nx.Lila)
            for (tf in listOf(60, 180, 300)) {
                DegerSatiri("${tf / 60} dk · ödeme %${od?.dbl("$tf")?.let { (it * 100).toInt() } ?: "—"}", "başa baş ${yz1(bb?.dbl("$tf"), 2)}", ikon = Ik.TAKVIM)
            }
            Text("Sinyal skoru (0–100) göstergelerin yönü ne kadar desteklediğini ölçer; kazanma olasılığı değildir. Olasılık yalnızca backtestte " +
                 "örneklem dışı onay alan hücrede gösterilir. Vade fiyatı doğrulanamazsa (bayat ya da kesik akış) işlem geçersiz sayılır ve tutar iade edilir.",
                 color = Nx.Soluk, fontSize = 11.5.sp)
        }
    }
    item(key = "sm_g_uyari") { Text(s.str("uyari"), color = Nx.Kehribar, fontSize = 11.5.sp) }
}

// ---------------------------------------------------------------- Fırsat Radarı
private fun LazyListScope.masterRadar(s: JSONObject, adlar: Map<String, String>) {
    val r = s.optJSONObject("radar")
    val liste = r?.optJSONArray("firsat").nesneler().filter { uygunTf(it.optInt("tf")) }
    item(key = "sm_r_bas") {
        CamKart(vurgu = Grup.SCALP.r1) {
            KartBasligi(Ik.DURBUN, "Fırsat Radarı", "Son karar ${v6Once(r?.dbl("ts"))} · coin × vade × yön", Grup.SCALP.r1)
            TfFiltre()
            Text("Her mum kapanışında bütün uzmanların sinyalleri skorlanır. Aktif işlem ancak onaylı ve pozitif beklentili fırsatta, " +
                 "Risk Koruyucu izin verirse açılır; diğerleri sermayesiz gölgede ölçülür.", color = Nx.Soluk, fontSize = 11.5.sp)
        }
    }
    if (liste.isEmpty()) item(key = "sm_r0") { Text("Bu vadede son kararda sinyal yok.", color = Nx.Soluk, fontSize = 13.sp) }
    liste.forEachIndexed { i, f -> item(key = "sm_r$i") { FirsatKarti(f, adlar) } }
}

@Composable
private fun FirsatKarti(f: JSONObject, adlar: Map<String, String>) {
    val izin = f.optBoolean("izin")
    CamKart(vurgu = if (izin) Nx.Nane else null, aralik = 6.dp) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            CoinRozeti(f.str("coin"))
            Column(Modifier.weight(1f)) {
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(f.str("coin"), color = Nx.Metin, fontSize = 15.sp, fontWeight = FontWeight.Bold)
                    YonEtiketi(f.optInt("yon")); Etiket(tfAd(f.optInt("tf")), Nx.Gok)
                }
                Text(f.str("strateji_ad") + (f.str("rejim_ad").takeIf { it.isNotEmpty() }?.let { " · $it" } ?: ""), color = Nx.Soluk, fontSize = 11.5.sp, maxLines = 1)
            }
            Column(horizontalAlignment = Alignment.End) {
                Text(f.dbl("skor")?.let { String.format(V6_TR, "%.0f", it) } ?: "—", color = Nx.Metin, fontSize = 20.sp, fontWeight = FontWeight.ExtraBold)
                Text("skor / 100", color = Nx.Soluk, fontSize = 10.sp)
            }
        }
        Cubuk(f.dbl("skor"))
        Text(renkliMetin("Bağımsız aile teyidi " to null, "${f.optInt("aile")} / 5" to Nx.Metin, " · güç " to null,
                         sayiTr(f.dbl("guc")) to Nx.Metin), color = Nx.Soluk, fontSize = 11.5.sp)
        Text(f.str("neden"), color = Nx.Metin, fontSize = 12.sp, maxLines = 2)
        CipSatiri(f.optJSONArray("kullanilan")?.let { a -> (0 until a.length()).map { adlar[a.optString(it)] ?: a.optString(it) } }.orEmpty())
        if (izin) Text("Aktif işleme uygun · kalibre olasılık ${yz1(f.dbl("olasilik")?.times(100))} · beklenti ${sayiTr(f.dbl("ev"), 3)} $/$",
                       color = Nx.Nane, fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold)
        else Text("Yalnızca gölge: " + (f.str("risk_neden").ifEmpty { f.str("izin_neden") }.ifEmpty { "—" }), color = Nx.Kehribar, fontSize = 11.5.sp)
    }
}

// ---------------------------------------------------------------- Açık işlemler ve geçmiş
private fun LazyListScope.masterAcik(s: JSONObject, adlar: Map<String, String>) {
    val liste = s.optJSONArray("acik").nesneler().filter { uygunTf(it.optInt("tf")) }
    item(key = "sm_a_bas") {
        CamKart {
            KartBasligi(Ik.OKLAR, "Açık işlemler · ${liste.size}", "Aktif PAPER hesap · en çok 3 açık, coin başına 1", Grup.SCALP.r1)
            TfFiltre()
        }
    }
    if (liste.isEmpty()) item(key = "sm_a0") {
        CamKart {
            Text("Açık aktif işlem yok.", color = Nx.Metin, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
            Text(s.str("durum_metni"), color = Nx.Soluk, fontSize = 12.sp)
            Text("Gölgede şu an ${binlikTr(s.optJSONObject("genel")?.tam("golge_acik"))} sinyal ölçülüyor (sermayesiz).", color = Nx.Soluk, fontSize = 12.sp)
        }
    }
    liste.forEachIndexed { i, p -> item(key = "sm_a$i") { MasterIslemKarti(p, adlar) } }
}

private fun LazyListScope.masterGecmis(s: JSONObject, adlar: Map<String, String>) {
    val golge = ScalpFiltre.golge
    val liste = s.optJSONArray(if (golge) "golge_gecmis" else "gecmis").nesneler().filter { uygunTf(it.optInt("tf")) }
    item(key = "sm_h_bas") {
        CamKart {
            KartBasligi(Ik.LISTE, "İşlem geçmişi", "Zaman damgalı giriş ve vade fiyatı · son 60", Grup.SCALP.r1)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                V6Cip("Aktif (sermayeli)", Grup.SCALP.r2, dolu = !golge) { ScalpFiltre.golge = false }
                V6Cip("Gölge (sermayesiz)", Grup.SCALP.r2, dolu = golge) { ScalpFiltre.golge = true }
            }
            TfFiltre()
            if (golge) Text("Gölge işlemler her sinyali birim tutarla ölçer; sermayeyi etkilemez. Strateji karneleri ve karantina bu ölçümden beslenir.",
                            color = Nx.Soluk, fontSize = 11.sp)
        }
    }
    if (liste.isEmpty()) item(key = "sm_h0") {
        Text(if (golge) "Henüz sonuçlanan gölge işlem yok." else "Henüz sonuçlanan aktif işlem yok: onaylı strateji olmadan sermayeyle işlem açılmaz.",
             color = Nx.Soluk, fontSize = 13.sp)
    }
    liste.forEachIndexed { i, p -> item(key = "sm_h$i") { MasterIslemKarti(p, adlar) } }
}

@Composable
private fun MasterIslemKarti(p: JSONObject, adlar: Map<String, String>) {
    val durum = p.str("durum"); val (dAd, dRenk) = durumAdi(durum)
    val acik = durum == "acik" || durum == "bekliyor"
    val kz = p.dbl("kz")
    CamKart(vurgu = if (acik) Nx.Gok else dRenk.copy(alpha = 0.8f), aralik = 6.dp) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            CoinRozeti(p.str("token"))
            Column(Modifier.weight(1f)) {
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(p.str("token"), color = Nx.Metin, fontSize = 15.sp, fontWeight = FontWeight.Bold)
                    YonEtiketi(if (p.str("yon") == "SHORT") -1 else 1); Etiket(tfAd(p.optInt("tf")), Nx.Gok)
                }
                Text(p.str("strateji_ad") + (p.str("rejim_ad").takeIf { it.isNotEmpty() }?.let { " · $it" } ?: ""), color = Nx.Soluk, fontSize = 11.5.sp, maxLines = 1)
            }
            Column(horizontalAlignment = Alignment.End) {
                Text(if (acik) v6Para(p.dbl("buyukluk")) else v6Isaretli(kz), color = if (acik) Nx.Metin else v6Renk(kz), fontSize = 15.sp, fontWeight = FontWeight.Black)
                Text(dAd, color = dRenk, fontSize = 11.sp, fontWeight = FontWeight.Bold)
            }
        }
        val kalan = p.dbl("vade_ts")?.let { it - simdiSn() }
        KutuIzgara(listOf(
            Triple("Giriş", pxBicim(p.dbl("giris_px")) + " · " + saatSn(p.dbl("acilis_ts")), Nx.Metin),
            if (acik) Triple("Vade", saatSn(p.dbl("vade_ts")) + (kalan?.takeIf { it > 0 }?.let { " · ${it.toInt()} sn" } ?: ""), Nx.Gok)
            else Triple("Vade fiyatı", pxBicim(p.dbl("cikis_px")) + " · " + saatSn(p.dbl("closed_ts")), Nx.Metin)), sutun = 2)
        Text(renkliMetin("Skor " to null, (p.dbl("skor")?.let { String.format(V6_TR, "%.0f", it) } ?: "—") to Nx.Metin,
                         " · aile ${p.optInt("aile")}/5" to null,
                         (p.dbl("olasilik")?.let { " · kalibre olasılık " + yz1(it * 100) } ?: "") to null,
                         " · tutar ${v6Para(p.dbl("buyukluk"))}" to null), color = Nx.Soluk, fontSize = 11.5.sp, maxLines = 1)
        if (p.str("neden").isNotEmpty()) Text("Neden: " + p.str("neden"), color = Nx.Metin, fontSize = 11.5.sp, maxLines = 2)
        if (p.str("sonuc_neden").isNotEmpty()) Text(p.str("sonuc_neden"), color = Nx.Kehribar, fontSize = 11.5.sp, maxLines = 2)
        CipSatiri(p.optJSONArray("kullanilan")?.let { a -> (0 until a.length()).map { adlar[a.optString(it)] ?: a.optString(it) } }.orEmpty())
        GostergeDegerleri(p.optJSONObject("gostergeler"))
    }
}

// ---------------------------------------------------------------- İndikatörler
private fun LazyListScope.masterGosterge(s: JSONObject) {
    val gs = s.optJSONObject("gostergeler")
    val kutu = gs?.optJSONArray("kutuphane").nesneler()
    val canli = gs?.optJSONObject("canli")
    val tf = if (ScalpFiltre.tf == 0) 60 else ScalpFiltre.tf
    item(key = "sm_i_canli") {
        CamKart(vurgu = Grup.SCALP.r1) {
            KartBasligi(Ik.CUBUK, "Canlı gösterge değerleri · ${tfAd(tf)}", "Son kapanan mum · ${v6Once(canli?.dbl("ts"))}", Grup.SCALP.r1)
            TfFiltre()
            val coinler = canli?.optJSONObject("coinler")
            val sutun = listOf("rsi" to "RSI", "adx" to "ADX", "vwap_z" to "VWAP z", "cvd_oran" to "CVD", "rvol" to "RVOL", "bb_pctb" to "%B")
            Row(Modifier.fillMaxWidth()) {
                Text("Coin", color = Nx.Soluk, fontSize = 10.5.sp, modifier = Modifier.width(52.dp))
                sutun.forEach { (_, ad) -> Text(ad, color = Nx.Soluk, fontSize = 10.5.sp, modifier = Modifier.weight(1f), maxLines = 1) }
            }
            if (coinler == null || coinler.length() == 0) Text("Gösterge verisi henüz yok (mum geçmişi dolduruluyor).", color = Nx.Soluk, fontSize = 12.sp)
            coinler?.keys()?.asSequence()?.sorted()?.forEach { c ->
                val k = coinler.optJSONObject(c)?.optJSONObject("$tf")
                val d = k?.optJSONObject("d")
                Column {
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        Text(c, color = Nx.Metin, fontSize = 12.sp, fontWeight = FontWeight.Bold, modifier = Modifier.width(52.dp), maxLines = 1)
                        sutun.forEach { (kod, _) ->
                            val v = d?.takeIf { it.has(kod) && !it.isNull(kod) }?.optDouble(kod)
                            val renk = when {
                                v == null -> Nx.Soluk
                                kod == "rsi" && v >= 70 -> Nx.Kirmizi; kod == "rsi" && v <= 30 -> Nx.Nane
                                kod == "vwap_z" && abs(v) >= 2 -> Nx.Kehribar; kod == "cvd_oran" && v > 0.1 -> Nx.Nane; kod == "cvd_oran" && v < -0.1 -> Nx.Kirmizi
                                else -> Nx.Metin }
                            Text(v?.let { degerBicim(kod, it) } ?: "—", color = renk, fontSize = 12.sp, modifier = Modifier.weight(1f), maxLines = 1)
                        }
                    }
                    val rj = k?.str("rejim").orEmpty()
                    if (rj.isNotEmpty()) Text(mapOf("yukselen_trend" to "Yükselen trend", "dusen_trend" to "Düşen trend", "yatay" to "Yatay",
                                                    "yuksek_oynaklik" to "Yüksek oynaklık")[rj] ?: rj, color = Nx.Soluk, fontSize = 10.sp)
                }
            }
        }
    }
    item(key = "sm_i_kutu") {
        CamKart {
            KartBasligi(Ik.KATMAN, "Gösterge kütüphanesi · ${kutu.size}", "Aynı ailedeki göstergeler tek kanıt sayılır", Nx.Lila)
            kutu.groupBy { it.str("aile_ad") }.forEach { (aile, l) ->
                Text(aile, color = Nx.Metin, fontSize = 12.5.sp, fontWeight = FontWeight.Bold)
                Text(l.joinToString(" · ") { it.str("ad") + if (it.optBoolean("canli_yalniz")) " (yalnız canlı, kararda yok)" else "" },
                     color = Nx.Soluk, fontSize = 11.5.sp)
            }
            Text("Verisi olmayan gösterge hesaplanmaz: örneğin taker alış/satış hacmi yoksa CVD boş kalır; emir defteri dengesizliği (OBI) " +
                 "geçmişte ölçülemediği için yalnızca izlenir, işlem kararına girmez.", color = Nx.Soluk, fontSize = 11.sp)
        }
    }
}

// ---------------------------------------------------------------- Stratejiler
private fun LazyListScope.masterStrateji(s: JSONObject) {
    val tum = s.optJSONArray("stratejiler").nesneler()
    val liste = tum.filter { uygunTf(it.optInt("tf")) && (ScalpFiltre.kaynak.isEmpty() || it.str("kaynak") == ScalpFiltre.kaynak) }
    item(key = "sm_s_bas") {
        CamKart(vurgu = Grup.SCALP.r1, vurgu2 = Grup.SCALP.r2) {
            val onay = tum.count { it.optJSONObject("backtest")?.optBoolean("onay") == true }
            val kar = tum.count { it.str("durum") == "karantina" }
            KartBasligi(Ik.HEDEF, "Strateji karneleri", "Backtest onayı: $onay / ${tum.count { !it.optBoolean("ters") }} · karantinada: $kar", Grup.SCALP.r1)
            TfFiltre()
            Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                KAYNAK_LISTE.forEach { (k, ad) -> V6Cip(ad, Nx.Lila, dolu = ScalpFiltre.kaynak == k) { ScalpFiltre.kaynak = k } }
            }
            Text("Onay kuralı: doğrulamada (Holm düzeltmeli) başa baş üstü, dokunulmamış testte Wilson alt sınırı başa başın üstünde (≥ 200 işlem) ve " +
                 "aylık walk-forward oranı başa başın üstünde. Onaylı hücre canlı gölgede ≥ 100 işlemle teyit edilmeden aktife geçmez.",
                 color = Nx.Soluk, fontSize = 11.sp)
        }
    }
    liste.forEachIndexed { i, st -> item(key = "sm_s$i") { StratejiKarti(st) } }
}

@Composable
private fun StratejiKarti(st: JSONObject) {
    val bt = st.optJSONObject("backtest"); val test = bt?.optJSONObject("test"); val dog = bt?.optJSONObject("dogrulama"); val wf = bt?.optJSONObject("wf")
    val gl = st.optJSONObject("golge"); val g7 = st.optJSONObject("golge_7g"); val ak = st.optJSONObject("aktif")
    val be = st.dbl("basabas_pct"); val ters = st.optBoolean("ters"); val onay = bt?.optBoolean("onay") == true
    val kar = st.str("durum") == "karantina"
    CamKart(vurgu = when { kar -> Nx.Kirmizi; onay -> Nx.Nane; else -> null }, aralik = 6.dp) {
        Text(st.str("ad"), color = Nx.Metin, fontSize = 14.sp, fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Etiket(tfAd(st.optInt("tf")), Nx.Gok)
            when {
                ters -> Etiket("gölge hipotezi", Nx.Lila)
                onay -> Etiket("ONAYLI", Nx.Nane, dolu = true)
                else -> Etiket("onaysız", Nx.Soluk)
            }
            if (kar) Etiket("KARANTİNA", Nx.Kirmizi, dolu = true)
            when (st.str("kaynak")) {
                "kripton" -> Etiket("Kripton videosu", Nx.Kehribar)
                "kombinasyon" -> Etiket("robotun kombinasyonu · gölge", Nx.Lila)
            }
        }
        if (st.str("aciklama").isNotEmpty()) Text(st.str("aciklama"), color = Nx.Soluk, fontSize = 11.sp, maxLines = 3)
        Cubuk(test?.dbl("oran_pct"), be, alt = test?.dbl("ci_alt"), ust = test?.dbl("ci_ust"))
        Text(renkliMetin("Test kazanma " to null, yz1(test?.dbl("oran_pct"), 2) to (if ((test?.dbl("ci_alt") ?: 0.0) > (be ?: 100.0)) Nx.Nane else Nx.Metin),
                         " (%95: ${yz1(test?.dbl("ci_alt"), 1)}–${yz1(test?.dbl("ci_ust"), 1)}) · ${binlikTr(test?.tam("n"))} işlem · başa baş ${yz1(be, 2)}" to null),
             color = Nx.Soluk, fontSize = 11.5.sp)
        KutuIzgara(listOf(
            Triple("Doğrulama", yz1(dog?.dbl("oran_pct"), 1), Nx.Metin),
            Triple("Holm p", dog?.dbl("p_holm")?.let { if (it < 0.001) "<0,001" else sayiTr(it, 3) } ?: "—", if ((dog?.dbl("p_holm") ?: 1.0) < 0.05) Nx.Nane else Nx.Metin),
            Triple("Walk-forward", if (ters) "—" else yz1(wf?.dbl("oran_pct"), 1), Nx.Metin),
            Triple("Test PF", sayiTr(test?.dbl("pf"), 2), Nx.Metin),
            Triple("Test EV ($/$)", sayiTr(test?.dbl("ev"), 3), v6Renk(test?.dbl("ev"))),
            Triple("Canlı gölge", if ((gl?.tam("n") ?: 0) == 0) "—" else "${yz1(gl?.dbl("oran_pct"), 1)} · ${binlikTr(gl?.tam("n"))}",
                   if ((gl?.dbl("ci_alt") ?: 0.0) > (be ?: 100.0)) Nx.Nane else Nx.Metin),
            Triple("Gölge 7 gün", if ((g7?.tam("n") ?: 0) == 0) "—" else "${yz1(g7?.dbl("oran_pct"), 1)} · ${binlikTr(g7?.tam("n"))}", Nx.Metin),
            Triple("Aktif", if ((ak?.tam("n") ?: 0) == 0) "—" else "${yz1(ak?.dbl("oran_pct"), 1)} · ${v6Isaretli(ak?.dbl("kz"))}", v6Renk(ak?.dbl("kz")))),
            sutun = 2)   // 7.4: oran · işlem sayısı üç sütunda kesiliyordu
        val neden = if (ters) "Test verisi görüldükten sonra tanımlandı: yalnızca betimleyici, aktif işlem açmaz." else bt?.str("neden").orEmpty()
        if (neden.isNotEmpty()) Text(neden, color = if (onay) Nx.Nane else Nx.Soluk, fontSize = 11.sp, maxLines = 3)
        if (st.str("durum_neden").isNotEmpty()) Text(st.str("durum_neden"), color = if (kar) Nx.Kirmizi else Nx.Soluk, fontSize = 11.sp, maxLines = 3)
    }
}

// ---------------------------------------------------------------- Yapay zekâ öğrenme
private fun LazyListScope.masterOgrenme(s: JSONObject) {
    val o = s.optJSONObject("ogrenme")
    val kural = o?.optJSONObject("kurallar")
    val terfiN = kural?.tam("yz_terfi_n") ?: 2000
    item(key = "sm_y_bas") {
        CamKart(vurgu = Nx.Lila) {
            KartBasligi(Ik.BEYIN, "Yapay zekâ öğrenme", "Her sonuç kaydedilir · ağırlıklar önce gölgede sınanır", Nx.Lila)
            Text("Adaptive AI Master, 20 özellikli lojistik model kullanır. Her sonuçlanan sinyal gölge ağırlıkları günceller; gölge ağırlıklar ancak " +
                 "$terfiN gözlemde log-kaybı aktiften en az %0,5 iyi ve sinyal kazanma oranının Wilson alt sınırı başa başın üstündeyse aktife taşınır. " +
                 "Model risk sınırlarını okuyamaz ve değiştiremez.", color = Nx.Soluk, fontSize = 11.5.sp)
            TfFiltre()
        }
    }
    val mod = o?.optJSONObject("modeller")
    for (tf in listOf(60, 180, 300).filter { uygunTf(it) }) item(key = "sm_y_m$tf") {
        val m = mod?.optJSONObject("$tf")
        val gm = m?.optJSONObject("golge"); val km = m?.optJSONObject("karne"); val am = m?.optJSONObject("aktif")
        CamKart {
            KartBasligi(Ik.CIP, "AI Master · ${tfAd(tf)}", "Aktif ağırlık: " + (if ((am?.tam("n") ?: 0) > 0) "canlıda terfi etti (${v6Once(am?.dbl("ts"))})"
                                                                            else "backtest eğitimi (${binlikTr(km?.tam("egitim_n"))} örnek)"), Nx.Lila)
            val gozlem = gm?.tam("gozlem") ?: 0; val sn = gm?.tam("sinyal_n") ?: 0
            val sOran = gm?.dbl("sinyal_oran_pct"); val ll = gm?.dbl("ll_iyilesme_pct")
            val alt = if (sOran != null && sn > 0) wilsonAlt((sOran * sn / 100).toInt(), sn) else null
            val be = s.optJSONObject("genel")?.optJSONObject("basabas")?.dbl("$tf")
            fun ok(b: Boolean) = if (b) "✓" else "·"
            DegerSatiri("${ok(gozlem >= terfiN)} Gözlem", "${binlikTr(gozlem)} / ${binlikTr(terfiN)}", ikon = Ik.LISTE)
            DegerSatiri("${ok((ll ?: -1.0) >= 0.5)} Log-kaybı iyileşmesi", ll?.let { (if (it >= 0) "+" else "−") + "%" + sayiTr(abs(it), 2) } ?: "—", ikon = Ik.CUBUK)
            DegerSatiri("${ok(sn >= 200)} Sinyal sayısı", "${binlikTr(sn)} / 200", ikon = Ik.SIMSEK)
            DegerSatiri("${ok(alt != null && be != null && alt > be)} Sinyal kazanma", "${yz1(sOran, 1)} (alt sınır ${yz1(alt, 1)})", ikon = Ik.HEDEF)
            DegerSatiri("Karar eşiği (iç skor)", km?.dbl("esik")?.let { sayiTr(it, 2) } ?: "—", ikon = Ik.DISLI)
        }
    }
    val kar = o?.optJSONArray("karantina").nesneler()
    item(key = "sm_y_kar") {
        CamKart(vurgu = if (kar.isNotEmpty()) Nx.Kirmizi else null) {
            KartBasligi(Ik.KALKAN, "Karantina · ${kar.size}", "Saatlik değerlendirme", Nx.Kirmizi)
            if (kar.isEmpty()) Text("Karantinada strateji yok.", color = Nx.Soluk, fontSize = 12.5.sp)
            kar.forEach { k -> Text("${k.str("ad")} · ${tfAd(k.optInt("tf"))}: ${k.str("durum_neden")}", color = Nx.Metin, fontSize = 12.sp) }
            Text("Son 7 günde ≥ ${kural?.tam("karantina_n") ?: 100} gölge işlemde güven aralığının üstü bile başa başın altında kalan strateji × vade " +
                 "karantinaya alınır; sonraki ≥ ${kural?.tam("karantina_n") ?: 100} işlemde alt sınır başa başı geçerse izlemeye döner.",
                 color = Nx.Soluk, fontSize = 11.sp)
        }
    }
    val olay = o?.optJSONArray("olaylar").nesneler()
    item(key = "sm_y_olay") {
        CamKart {
            KartBasligi(Ik.RAPOR, "Öğrenme günlüğü", "Son ${olay.size} olay", Nx.Gok)
            if (olay.isEmpty()) Text("Henüz olay yok.", color = Nx.Soluk, fontSize = 12.5.sp)
            olay.take(20).forEach { e ->
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(v6Saat(e.dbl("ts")), color = Nx.Soluk, fontSize = 11.sp, modifier = Modifier.width(78.dp), maxLines = 1)
                    Text(e.str("metin"), color = if (e.str("tur") == "karantina") Nx.Kirmizi else Nx.Metin, fontSize = 11.5.sp, modifier = Modifier.weight(1f))
                }
            }
        }
    }
}

// ---------------------------------------------------------------- Risk ve performans
private fun LazyListScope.masterRisk(x: JSONObject, s: JSONObject) {
    val r = s.optJSONObject("risk"); val k = r?.optJSONObject("kurallar")
    item(key = "sm_k_kural") {
        CamKart(vurgu = Nx.Kehribar) {
            KartBasligi(Ik.KALKAN, "Risk Koruyucu", "Her aktif işlem bu kurallardan geçer · sınırlar otomatik artmaz", Nx.Kehribar)
            DegerSatiri("İşlem başı tutar", "değerin ${yz1(k?.dbl("islem_pct")?.times(100), 1)}'i", ikon = Ik.PARA)
            DegerSatiri("En çok açık işlem", "${k?.tam("maks_acik") ?: "—"} · coin başına ${k?.tam("coin_basina") ?: "—"}", ikon = Ik.KATMAN)
            DegerSatiri("Günlük zarar sınırı", "${yz1(k?.dbl("gunluk_zarar_pct")?.times(100), 0)} (açık riskler dahil)", ikon = Ik.UYARI)
            DegerSatiri("Kayıp serisi", "${k?.tam("kayip_serisi") ?: "—"} kayıpta ${(k?.tam("bekleme_sn") ?: 0) / 60} dk bekleme", ikon = Ik.DURAKLAT)
            DegerSatiri("Korelasyon", "≥ ${sayiTr(k?.dbl("korelasyon_esik"), 1)} aynı yönde en çok ${k?.tam("korelasyon_maks") ?: "—"}", ikon = Ik.OKLAR)
            Text("Martingale yok: kayıptan sonra tutar büyümez, sermaye gizlice sıfırlanmaz. Bayat ya da eksik veride, akış kesildiğinde ve saat " +
                 "uyumsuzluğunda yeni işlem açılmaz. %85 ödemede kazanma oranı %54,05'i aşmadıkça Kelly payı sıfırdır; %0,5 tutar bunun çok altındadır.",
                 color = Nx.Soluk, fontSize = 11.sp)
        }
    }
    item(key = "sm_k_bugun") {
        val gkz = r?.dbl("gun_kz"); val acikRisk = r?.dbl("acik_risk"); val sinir = r?.dbl("gun_sinir")
        val kullanim = if (sinir != null && sinir > 0) 100 * ((acikRisk ?: 0.0) - (gkz ?: 0.0)).coerceAtLeast(0.0) / sinir else null
        CamKart {
            KartBasligi(Ik.TAKVIM, "Bugün", "Türkiye saatiyle gün başından", Grup.SCALP.r1)
            KutuIzgara(listOf(
                Triple("Gün K/Z", v6Isaretli(gkz), v6Renk(gkz)), Triple("Açık risk", v6Para(acikRisk), Nx.Metin),
                Triple("Günlük sınır", v6Para(sinir), Nx.Metin)))
            Text("Sınır kullanımı ${yz1(kullanim, 0)}", color = Nx.Soluk, fontSize = 11.5.sp)
            Cubuk(kullanim, renk = if ((kullanim ?: 0.0) >= 80) Nx.Kirmizi else Nx.Kehribar)
            KutuIzgara(listOf(
                Triple("Kapanan", "${x.optInt("kapanan")}", Nx.Metin), Triple("Başarı", yz1(x.dbl("basari_pct"), 1), Nx.Metin),
                Triple("Gerçekleşen", v6Isaretli(x.dbl("gerceklesen_kz")), v6Renk(x.dbl("gerceklesen_kz")))))
        }
    }
    val p = r?.optJSONObject("portfoy")
    if (p != null) item(key = "sm_k_port") {
        val mc = p.optJSONObject("monte_carlo")
        CamKart(vurgu = Nx.Kirmizi) {
            KartBasligi(Ik.CUBUK, "Backtest portföy örneği", p.str("tur"), Nx.Kirmizi)
            KutuIzgara(listOf(
                Triple("Getiri", yz1(p.dbl("getiri_pct"), 1).let { if ((p.dbl("getiri_pct") ?: 0.0) < 0) "−$it" else it }, v6Renk(p.dbl("getiri_pct"))),
                Triple("Maks. düşüş", yz1(p.dbl("maks_dusus_pct"), 1), Nx.Kirmizi),
                Triple("Kazanma", yz1(p.dbl("kazanma_pct"), 1), Nx.Metin),
                Triple("İşlem", binlikTr(p.tam("islem")), Nx.Metin),
                Triple("Zarar günü", "${p.tam("zarar_gunu") ?: "—"} / ${p.tam("gun") ?: "—"}", Nx.Metin),
                Triple("En uzun kayıp", "${p.tam("en_uzun_seri") ?: "—"} art arda", Nx.Metin)))
            if (mc != null) Text("Monte Carlo (${binlikTr(mc.tam("tekrar"))} tekrar, gün blokları): getiri %5 ${mcYuzde(mc.dbl("getiri_p5"))} · " +
                                 "medyan ${mcYuzde(mc.dbl("getiri_p50"))} · %95 ${mcYuzde(mc.dbl("getiri_p95"))}; zarar olasılığı ${yz1(mc.dbl("kayip_olasiligi")?.times(100), 1)}, " +
                                 "düşüş %95 ${yz1(mc.dbl("dusus_p95")?.times(100), 1)}", color = Nx.Metin, fontSize = 11.5.sp)
            val red = p.optJSONObject("risk_reddi")
            if (red != null) {
                Text("Risk Koruyucu'nun engellediği", color = Nx.Soluk, fontSize = 11.sp)
                val l = red.keys().asSequence().map { it to red.optInt(it) }.sortedByDescending { it.second }.toList()
                val en = (l.maxOfOrNull { it.second } ?: 1).coerceAtLeast(1)
                l.forEach { (ad, n) ->
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(ad, color = Nx.Soluk, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.width(170.dp))
                        Box(Modifier.weight(1f).height(7.dp).clip(RoundedCornerShape(4.dp)).background(Color(0xFF1A2548))) {
                            Box(Modifier.fillMaxWidth(n.toFloat() / en).fillMaxHeight().clip(RoundedCornerShape(4.dp)).background(Nx.Kehribar))
                        }
                        Text(binlikTr(n), color = Nx.Metin, fontSize = 11.sp, modifier = Modifier.padding(start = 6.dp))
                    }
                }
            }
            Text(p.str("not_"), color = Nx.Soluk, fontSize = 10.5.sp)
        }
    }
    val kal = r?.optJSONObject("kalibrasyon")
    val tfK = if (ScalpFiltre.tf == 0) 300 else ScalpFiltre.tf
    if (kal != null) item(key = "sm_k_kal") {
        val be = s.optJSONObject("genel")?.optJSONObject("basabas")?.dbl("$tfK")
        val c = kal.optJSONObject("$tfK")
        CamKart {
            KartBasligi(Ik.HEDEF, "Skor kalibrasyonu · ${tfAd(tfK)}", c?.str("not_")?.ifEmpty { null } ?: "model dışı dönem", Nx.Gok)
            TfFiltre()
            c?.optJSONArray("skor").nesneler().forEach { d ->
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Skor " + d.str("dilim"), color = Nx.Soluk, fontSize = 11.sp, modifier = Modifier.width(86.dp), maxLines = 1)
                    Box(Modifier.weight(1f)) { Cubuk(d.dbl("oran_pct"), be, alt = d.dbl("ci_alt"), ust = d.dbl("ci_ust")) }
                    Text(yz1(d.dbl("oran_pct"), 1), color = Nx.Metin, fontSize = 11.5.sp, modifier = Modifier.width(52.dp), maxLines = 1)
                }
            }
            Text("Çizgi başa baş (${yz1(be, 2)}). Yüksek skor daha yüksek kazanma demek değildir: skor olasılık olarak kullanılmaz.", color = Nx.Soluk, fontSize = 11.sp)
        }
    }
    val kr = r?.optJSONObject("karne")
    item(key = "sm_k_karne") {
        val d = kr?.optJSONObject("donem")
        CamKart {
            KartBasligi(Ik.RAPOR, "Backtest karnesi", kr?.str("kaynak")?.ifEmpty { null } ?: "—", Nx.Lila)
            DegerSatiri("Dönem", "${d?.str("baslangic") ?: "—"} → ${d?.str("bitis") ?: "—"}", ikon = Ik.TAKVIM)
            DegerSatiri("Eğitim", d?.str("egitim") ?: "—"); DegerSatiri("Doğrulama", d?.str("dogrulama") ?: "—"); DegerSatiri("Test (dokunulmamış)", d?.str("test") ?: "—")
            DegerSatiri("Simüle işlem", binlikTr(kr?.tam("toplam_simule")), ikon = Ik.OKLAR)
            DegerSatiri("Coin hücresi onaylı", "${kr?.tam("coin_onayli") ?: "—"} / ${kr?.tam("coin_hucre") ?: "—"}", ikon = Ik.HEDEF)
        }
    }
    val lk = s.optJSONObject("genel")?.optJSONObject("likidite")
    if (lk != null) item(key = "sm_k_lik") {
        val cl = lk.optJSONObject("coinler")
        CamKart {
            KartBasligi(Ik.DURBUN, "Likidite süzgeci", "24 saat hacim ≥ ${v6Para(lk.dbl("esik_usd"), 0)} · ${v6Once(lk.dbl("ts"))}", Nx.Zumrut)
            cl?.keys()?.asSequence()?.sorted()?.forEach { c ->
                val o = cl.optJSONObject(c)
                val uy = o?.optBoolean("uygun") == true
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text(c, color = Nx.Metin, fontSize = 12.sp, fontWeight = FontWeight.Bold, modifier = Modifier.width(56.dp))
                    Text(if (uy) "✓ radarda" else "✗ " + o?.str("neden").orEmpty(), color = if (uy) Nx.Nane else Nx.Kehribar, fontSize = 11.5.sp,
                         modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text(o?.dbl("hacim")?.let { String.format(V6_TR, "%,.0f M$", it / 1e6) } ?: "—", color = Nx.Soluk, fontSize = 11.sp)
                }
            }
        }
    }
}

private fun mcYuzde(x: Double?): String = if (x == null) "—" else (if (x < 0) "−" else "+") + "%" + String.format(V6_TR, "%.1f", abs(x) * 100)

// ---------------------------------------------------------------- 7.1 arşivi
private fun LazyListScope.scalpArsiv(x: JSONObject) {
    val a = x.optJSONObject("arsiv")
    item(key = "sm_ar_bas") {
        CamKart(vurgu = Nx.Soluk) {
            KartBasligi(Ik.KILIT, "7.1 arşivi", "Salt okunur · yeni işlem açmaz", Nx.Soluk)
            Text(a?.str("not_")?.ifEmpty { null } ?: "7.1 motoru ve Pocket Robot arşivde; geçmiş kayıtlar silinmedi.", color = Nx.Metin, fontSize = 12.5.sp)
            if (a != null) KutuIzgara(listOf(
                Triple("Değer", v6Para(a.dbl("deger")), Nx.Metin), Triple("Kapanan", "${a.optInt("kapanan")}", Nx.Metin),
                Triple("Gerçekleşen", v6Isaretli(a.dbl("gerceklesen_kz")), v6Renk(a.dbl("gerceklesen_kz")))))
            Text("7.1 kuralları (arşiv): 5 dk vade, işlem başı %2, en çok 6 açık, günlük %10 sınır. Pocket Robot kuralı kayıpta tutarı ×2,3 katlıyordu " +
                 "(martingale); 7.3'te bu kural ve 5 sn vade aktif seçimden çıkarıldı.", color = Nx.Soluk, fontSize = 11.sp)
        }
    }
    item(key = "sm_ar_strat") { ScalpStratejiKarnesi(x) }
    pocketRobot(x)
}
