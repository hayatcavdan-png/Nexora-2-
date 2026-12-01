package com.nexora.app

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Hyperliquid Trader Laboratuvarı (N39, yalnızca kurucu · 5.37): Trader DNA, gölge yarış, sosyal nabız ve ölçüm. İşlem yok. */
@Composable
fun HlEkrani(url: String, key: String) {
    var d by remember { mutableStateOf<JSONObject?>(null) }
    var hata by remember { mutableStateOf("") }
    var yukleniyor by remember { mutableStateOf(false) }
    var tetik by remember { mutableIntStateOf(0) }
    var secili by remember { mutableStateOf("") }
    var sekme by remember { mutableIntStateOf(0) }
    LaunchedEffect(tetik) {
        yukleniyor = true; hata = ""
        try { d = JSONObject(withContext(Dispatchers.IO) { api(url, key, "/hl", zamanAsimi = 20_000) }) }
        catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e
            hata = when {
                e.message?.contains("403") == true -> "Bu ekran yalnızca kurucuya açık."
                e.message?.contains("404") == true -> "Sunucu güncel değil: guncelle"
                else -> "Veri alınamadı: ${e.message}"
            }
        }
        yukleniyor = false
    }
    val lab = d?.optJSONObject("lab")
    Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Column(Modifier.fillMaxWidth().belir().neonIsik(Nx.Pembe, 24.dp).clip(RoundedCornerShape(24.dp))
            .background(Brush.linearGradient(listOf(Color(0x47FF3EA5), Nx.Yuzey))).padding(14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Trader Laboratuvarı", color = Nx.Metin, fontSize = 16.sp, fontWeight = FontWeight.Black, modifier = Modifier.weight(1f))
                Text("PAPER", color = Color.White, fontSize = 10.sp, fontWeight = FontWeight.ExtraBold,
                     modifier = Modifier.clip(RoundedCornerShape(20.dp)).background(Nx.Pembe).padding(horizontal = 8.dp, vertical = 2.dp))
                TextButton({ tetik++ }, enabled = !yukleniyor) { Text(if (yukleniyor) "…" else "Yenile", color = Nx.Nane) }
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                LabSayi("analiz edilen trader", lab?.optInt("analiz"), Nx.Metin, Modifier.weight(1f))
                LabSayi("kopyalanabilir", lab?.optInt("kopyalanabilir"), Nx.Nane, Modifier.weight(1f))
                LabSayi("kopyalanıyor", lab?.optInt("kopya"), Nx.Kehribar, Modifier.weight(1f))
            }
            if (hata.isNotEmpty()) Text(hata, color = Nx.Kirmizi, fontSize = 13.sp)
        }
        Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(Nx.Yuzey).padding(4.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            listOf("DNA", "Yarış", "Sosyal", "Ölçüm").forEachIndexed { i, ad -> Hap(ad, sekme == i, Modifier.weight(1f), secRenk = Nx.Pembe) { sekme = i } }
        }
        when (sekme) {
            0 -> DnaListesi(lab, url, key)
            1 -> GolgeYaris(lab)
            2 -> SosyalNabiz(d?.optJSONObject("sosyal"))
            else -> Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
        NeonKart(Modifier.fillMaxWidth(), dolgu = Nx.DolguMor) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("Hyperliquid gölge ölçümü", color = Nx.Metin, fontSize = 17.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                    TextButton({ tetik++ }, enabled = !yukleniyor) { Text(if (yukleniyor) "…" else "Yenile", color = Nx.Nane) }
                }
                Text("Büyük trader'lar pozisyon açınca, biz gördüğümüz andaki fiyattan girseydik ne olurdu? İşlem yok; kaldıraçsız, " +
                     "ücret dahil, fonlama hariç. Son 14 gün.", color = Nx.Soluk, fontSize = 12.sp)
                if (hata.isNotEmpty()) Text(hata, color = Nx.Kirmizi, fontSize = 13.sp)
                val o = d?.optJSONObject("ozet")
                if (d != null && o == null) Text("Henüz ölçüm yok. Servis (nexora-hl) çalışıyorsa ilk sonuçlar birkaç saat içinde gelir.",
                                                 color = Nx.Soluk, fontSize = 13.sp)
                if (o != null) {
                    SatirKV("Takip edilen trader", "${d!!.optInt("liste")}")
                    SatirKV("Açık / kapanan ölçüm", "${o.optInt("acik")} / ${o.optInt("kapanan")}")
                    OzetSatiri("Biz (kopyalasaydık)", o.optJSONObject("biz"))
                    OzetSatiri("Trader'ın kendisi", o.optJSONObject("kaynak"))
                    OzetSatiri("30 dk'da çıksaydık", o.optJSONObject("dk30"))
                    if (!o.isNull("gecikme_pct")) SatirKV("Gecikme maliyeti (medyan)", hlYuzde(o.optDouble("gecikme_pct"), 3))
                    Text("Gerçekçi ölçüm", color = Nx.Metin, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 6.dp))
                    OzetSatiri("Emir defterinden (${o.optInt("boyut_usd", 100)}$)", o.optJSONObject("defter"))
                    OzetSatiri("Fonlama dahil NET", o.optJSONObject("net"))
                    if (!o.isNull("kayma_pct") && o.has("kayma_pct")) SatirKV("Giriş kayması (medyan)", hlYuzde(o.optDouble("kayma_pct"), 3))
                    o.optJSONObject("kaldirac")?.let { k -> k.keys().forEach { ad -> OzetSatiri("Trader kaldıracı $ad", k.optJSONObject(ad)) } }
                    o.optJSONArray("duraklar")?.let { a ->
                        for (i in 0 until a.length()) { val x = a.getJSONObject(i)
                            OzetSatiri("Zarar durdur %${x.optInt("durak")} (${x.optInt("tetik")} tetik)", x) }
                    }
                    Text("Gecikme ve kayma: artı = bize maliyet, eksi = bizim lehimize.", color = Nx.Soluk, fontSize = 11.sp)
                    if (o.optInt("kapanan") < 30) Text("Örneklem küçük: 30 kapanan ölçümden önce karar verilmez.", color = Nx.Kehribar, fontSize = 12.sp)
                }
            }
            d?.optJSONObject("paper")?.let { HlPaperKarti(it) }
            YzAnalizKarti(url, key, "hl", tetik)
            d?.optJSONArray("cuzdanlar")?.let { a ->
                if (a.length() > 0) NeonKart(Modifier.fillMaxWidth()) {
                    Text("Trader'lar", color = Nx.Metin, fontSize = 16.sp, fontWeight = FontWeight.Bold)
                    Text("adres · ölçüm · TOPLAM ort (açıklar dahil, sıralama buna göre) · kapanan ort · açık K/Z — ayrıntı için dokunun", color = Nx.Soluk, fontSize = 11.sp)
                    for (i in 0 until minOf(a.length(), 40)) {
                        val m = a.getJSONObject(i); val w = m.optString("wallet")
                        Row(Modifier.fillMaxWidth().clickable { secili = if (secili == w) "" else w }.padding(vertical = 4.dp),
                            verticalAlignment = Alignment.CenterVertically) {
                            Text(w.take(6) + "…" + w.takeLast(4), color = Nx.Metin, fontSize = 12.sp, fontFamily = FontFamily.Monospace, modifier = Modifier.weight(1.3f))
                            val tn = if (m.has("toplam_n")) m.optInt("toplam_n") else m.optInt("n")
                            Text("$tn", color = Nx.Soluk, fontSize = 12.sp, modifier = Modifier.weight(0.5f))
                            Text(if (m.isNull("toplam_ort")) "—" else hlYuzde(m.optDouble("toplam_ort")), color = renk(m, "toplam_ort"), fontSize = 12.sp,
                                 fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                            Text(if (m.isNull("ort")) "—" else hlYuzde(m.optDouble("ort")), color = renk(m, "ort"), fontSize = 12.sp, modifier = Modifier.weight(1f))
                            Text(if (m.isNull("acik_ort")) "${m.optInt("acik")}" else hlYuzde(m.optDouble("acik_ort")),
                                 color = renk(m, "acik_ort"), fontSize = 12.sp, modifier = Modifier.weight(1f))
                        }
                        if (secili == w) TraderDetay(url, key, w)
                    }
                }
            }
            d?.optJSONArray("son")?.let { a ->
                if (a.length() > 0) NeonKart(Modifier.fillMaxWidth()) {
                    Text("Son ölçümler", color = Nx.Metin, fontSize = 16.sp, fontWeight = FontWeight.Bold)
                    val f = SimpleDateFormat("dd.MM HH:mm", Locale.getDefault())
                    for (i in 0 until a.length()) {
                        val s = a.getJSONObject(i); val long = s.optString("yon") == "long"
                        Row(Modifier.fillMaxWidth().padding(vertical = 3.dp), verticalAlignment = Alignment.CenterVertically) {
                            Box(Modifier.clip(RoundedCornerShape(50)).background(if (long) Nx.Yesil.copy(alpha = 0.18f) else Nx.Kirmizi.copy(alpha = 0.18f))
                                .padding(horizontal = 8.dp, vertical = 2.dp)) {
                                Text(if (long) "LONG" else "SHORT", color = if (long) Nx.Yesil else Nx.Kirmizi, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                            }
                            Spacer(Modifier.width(8.dp))
                            Column(Modifier.weight(1f)) {
                                Text(s.optString("coin"), color = Nx.Metin, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                                Text(f.format(Date((s.optDouble("giris_ts") * 1000).toLong())) + " · " + s.optString("wallet").take(6) +
                                     (if (s.isNull("gecikme_pct")) "" else " · gecikme " + hlYuzde(s.optDouble("gecikme_pct"), 3)),
                                     color = Nx.Soluk, fontSize = 11.sp)
                            }
                            val sAcik = s.optString("durum") == "acik"
                            Text(if (sAcik) (if (s.isNull("anlik_pct")) "açık" else "açık " + hlYuzde(s.optDouble("anlik_pct"))) else if (s.isNull("getiri_pct")) "—" else hlYuzde(s.optDouble("getiri_pct")),
                                 color = if (sAcik) renk(s, "anlik_pct") else renk(s, "getiri_pct"), fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                        }
                    }
                }
            }
            }
        }
    }
}

@Composable
private fun LabSayi(ad: String, n: Int?, renk: Color, mod: Modifier) {
    Column(mod.clip(RoundedCornerShape(14.dp)).background(Color(0x8C0E0B1F)).padding(vertical = 8.dp, horizontal = 4.dp),
           horizontalAlignment = Alignment.CenterHorizontally) {
        Text(n?.toString() ?: "—", color = renk, fontSize = 17.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron)
        Text(ad, color = Nx.Soluk, fontSize = 10.sp, maxLines = 1)
    }
}

private fun kararCipi(k: String): Pair<String, Color> = when (k) {
    "kopyalanabilir" -> "KOPYALANABİLİR" to Nx.Nane; "izle" -> "İZLE" to Nx.Kehribar; "zayif" -> "ZAYIF" to Nx.Soluk
    "kopya" -> "KOPYALANIYOR" to Nx.Nane; "deneniyor" -> "DENENİYOR" to Nx.Kehribar; "elendi" -> "ELENDİ" to Nx.Kirmizi
    else -> "KOPYALANAMAZ" to Nx.Kirmizi
}

@Composable
private fun Cip(metin: String, renk: Color, dolu: Boolean = true) {
    Text(metin, color = if (dolu) Color(0xFF120A1F) else renk, fontSize = 9.5.sp, fontWeight = FontWeight.ExtraBold, maxLines = 1,
         modifier = Modifier.clip(RoundedCornerShape(20.dp)).background(if (dolu) renk else renk.copy(alpha = 0.14f)).padding(horizontal = 7.dp, vertical = 2.dp))
}

@Composable
private fun DnaListesi(lab: JSONObject?, url: String, key: String) {
    val dna = lab?.optJSONArray("dna")
    if (dna == null || dna.length() == 0) {
        BilgiKutusu("Henüz Trader DNA analizi yok. Servis günde bir kez liderlik tablosundan geniş bir aday havuzu seçer ve her trader'ın " +
                    "son 90 günlük işlemlerini analiz eder; ilk tur servis güncellendikten hemen sonra başlar.")
        return
    }
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text("🧬 Trader DNA · son 90 gün · puana göre", color = Nx.Metin, fontSize = 14.sp, fontWeight = FontWeight.Bold)
        for (i in 0 until dna.length()) DnaKarti(dna.getJSONObject(i), url, key)
        Text("Puan: kâr faktörü, kazanma, aylık tutarlılık, en büyük düşüş, örnek, gecikme dayanımı (tahmin). 20'den az işlem, " +
             "10 dk altı tutma, günde 200+ dolum ya da net zarar kopyalanamaz sayılır.", color = Nx.Soluk, fontSize = 11.sp)
    }
}

@Composable
private fun DnaKarti(x: JSONObject, url: String, key: String) {
    val w = x.str("wallet")
    var acik by remember(w) { mutableStateOf(false) }
    val puan = x.optInt("puan")
    val pr = if (puan >= 70) Nx.Nane else if (puan >= 55) Nx.Kehribar else Nx.Kirmizi
    Column(Modifier.fillMaxWidth().belir().clip(RoundedCornerShape(18.dp)).background(Nx.Yuzey).clickable { acik = !acik }.padding(12.dp),
           verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            PuanHalkasi(puan / 100f, pr, 50.dp) { Text("$puan", color = Nx.Metin, fontSize = 15.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron) }
            Column(Modifier.weight(1f)) {
                Text(w.take(6) + "…" + w.takeLast(4), color = Nx.Metin, fontSize = 13.sp, fontWeight = FontWeight.Bold, fontFamily = FontFamily.Monospace)
                val coinler = x.optJSONArray("coinler")
                Text(x.str("stil") + (if (coinler != null && coinler.length() > 0) " · " + (0 until coinler.length()).joinToString(", ") { coinler.optString(it) } else ""),
                     color = Nx.Soluk, fontSize = 11.sp, maxLines = 1)
            }
            Column(horizontalAlignment = Alignment.End, verticalArrangement = Arrangement.spacedBy(3.dp)) {
                val (km, kr) = kararCipi(x.str("karar")); Cip(km, kr)
                if (x.str("durum").isNotEmpty()) { val (dm, dr) = kararCipi(x.str("durum")); Cip(dm, dr, dolu = false) }
            }
        }
        val olcu = listOf(
            "${x.optInt("n")}" to "kapanan işlem", "%" + String.format(Locale.US, "%.0f", x.optDouble("kazanma_pct", 0.0)) to "kazanma",
            String.format(Locale.US, "%.1f", x.optDouble("kar_faktoru", 0.0)) to "kâr faktörü",
            x.optDouble("tutma_dk", 0.0).let { if (it >= 60) String.format(Locale.US, "%.1f sa", it / 60) else "${it.toInt()} dk" } to "medyan tutma",
            String.format(Locale.US, "%.0f%%", x.optDouble("dusus_pct", 0.0)) to "en büyük düşüş",
            (if (x.isNull("kaldirac") || !x.has("kaldirac")) "—" else "${x.optDouble("kaldirac").toInt()}x") to "kaldıraç (şu an)",
            "%${x.optInt("korunan_pct")}" to "gecikmede korunan", "${x.optInt("arti_ay")}/${x.optInt("ay")}" to "artı kapanan ay")
        olcu.chunked(4).forEach { satir ->
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                satir.forEach { (deger, ad) ->
                    Column(Modifier.weight(1f).clip(RoundedCornerShape(9.dp)).background(Color(0x0DFFFFFF)).padding(vertical = 5.dp),
                           horizontalAlignment = Alignment.CenterHorizontally) {
                        Text(deger, color = Nx.Metin, fontSize = 12.5.sp, fontWeight = FontWeight.Bold, maxLines = 1)
                        Text(ad, color = Nx.Soluk, fontSize = 9.sp, maxLines = 1)
                    }
                }
            }
        }
        val rozet = x.optJSONArray("rozetler"); val uyari = x.optJSONArray("uyarilar")
        val cipler = (0 until (rozet?.length() ?: 0)).map { rozet!!.optString(it) to Nx.Nane } + (0 until (uyari?.length() ?: 0)).map { uyari!!.optString(it) to Nx.Kehribar }
        cipler.chunked(3).forEach { r -> Row(horizontalArrangement = Arrangement.spacedBy(5.dp)) { r.forEach { (m, c) -> Cip(m, c, dolu = false) } } }
        Text(x.str("gerekce"), color = Nx.Soluk, fontSize = 11.sp)
        if (acik) TraderDetay(url, key, w)
    }
}

@Composable
private fun GolgeYaris(lab: JSONObject?) {
    val y = lab?.optJSONArray("yaris")
    val k = lab?.optJSONObject("kurallar") ?: JSONObject()
    NeonKart(Modifier.fillMaxWidth()) {
        Text("🏁 Gölge yarış", color = Nx.Metin, fontSize = 16.sp, fontWeight = FontWeight.Bold)
        Text("Takipteki her trader'a sanal 100 $ · son ${k.optInt("pencere_gun", 14)} gün · teminat %${k.optInt("teminat_pct", 20)}, " +
             "${k.optDouble("kaldirac", 3.0).toInt()}x · ücret ve fonlama dahil · açıklar şu anki fiyatla", color = Nx.Soluk, fontSize = 11.sp)
        if (y == null || y.length() == 0) Text("Henüz gölge ölçüm yok: takibe alınan trader'lar pozisyon açtıkça dolar.", color = Nx.Soluk, fontSize = 12.sp)
        else {
            Row(Modifier.fillMaxWidth()) {
                listOf("Trader" to 1.6f, "Getiri" to 1f, "Düşüş" to 1f, "İşlem" to 0.7f, "Durum" to 1.3f).forEach { (b, w) ->
                    Text(b, color = Nx.Soluk, fontSize = 11.sp, modifier = Modifier.weight(w)) }
            }
            for (i in 0 until minOf(y.length(), 20)) {
                val m = y.getJSONObject(i); val g = m.optDouble("getiri_pct", 0.0)
                Row(Modifier.fillMaxWidth().padding(vertical = 3.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text("${i + 1}. " + m.str("wallet").take(6) + "…", color = Nx.Metin, fontSize = 11.5.sp, fontFamily = FontFamily.Monospace, modifier = Modifier.weight(1.6f), maxLines = 1)
                    Text(hlYuzde(g), color = if (g >= 0) Nx.Yesil else Nx.Kirmizi, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                    Text(String.format(Locale.US, "%.1f%%", m.optDouble("dusus_pct", 0.0)), color = Nx.Soluk, fontSize = 12.sp, modifier = Modifier.weight(1f))
                    Text("${m.optInt("n")}" + (if (m.optInt("acik") > 0) "+${m.optInt("acik")}" else ""), color = Nx.Soluk, fontSize = 12.sp, modifier = Modifier.weight(0.7f))
                    Box(Modifier.weight(1.3f)) { if (m.str("durum").isNotEmpty()) { val (dm, dr) = kararCipi(m.str("durum")); Cip(dm, dr) } }
                }
            }
        }
        Text("Terfi: DNA ≥ ${k.optInt("terfi_puan", 70)} ve gölgede ≥ ${k.optInt("terfi_islem", 10)} kapanan işlem, artı getiri, düşüş " +
             "< %${k.optDouble("terfi_dusus", 8.0).toInt()}. Eleme: gölge düşüşü %${k.optDouble("ele_dusus", 12.0).toInt()}'yi aşarsa ya da DNA " +
             "${k.optInt("ele_puan", 55)}'in altına inerse; ${k.optInt("bekleme_gun", 14)} gün sonra yeniden denenebilir. Paper hesap yalnızca 'kopyalanıyor' olanları kopyalar.",
             color = Nx.Soluk, fontSize = 11.sp)
        lab?.optJSONArray("gecmis")?.let { g ->
            if (g.length() > 0) {
                Text("Son kadro değişiklikleri", color = Nx.Metin, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 4.dp))
                val f = SimpleDateFormat("dd.MM HH:mm", Locale.getDefault())
                for (i in 0 until minOf(g.length(), 6)) {
                    val x = g.getJSONObject(i)
                    Text("${f.format(Date((x.optDouble("ts") * 1000).toLong()))} · ${x.str("wallet").take(6)}… " +
                         "${x.str("eski").ifEmpty { "yeni" }} → ${x.str("yeni")}" + (if (x.str("neden").isNotEmpty()) " (${x.str("neden")})" else ""),
                         color = Nx.Soluk, fontSize = 11.sp)
                }
            }
        }
    }
}

@Composable
private fun SosyalNabiz(s: JSONObject?) {
    NeonKart(Modifier.fillMaxWidth()) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("📣 Sosyal nabız", color = Nx.Metin, fontSize = 16.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            Cip("ölçülüyor · oy yok", Nx.Soluk, dolu = false)
        }
        if (s == null) { Text("Sunucu güncel değil ya da henüz veri yok.", color = Nx.Soluk, fontSize = 12.sp); return@NeonKart }
        if (!s.optBoolean("acik")) Text("Haber/sosyal özeti kapalı (GEMINI_API_KEY yok ya da HL_SOSYAL=0). Kalabalık konumu (fonlama, açık pozisyon) yine kaydedilir.",
                                         color = Nx.Kehribar, fontSize = 12.sp)
        val c = s.optJSONArray("coinler")
        if (c == null || c.length() == 0) Text("Son 24 saatte okunan coin yok. Trader'lar pozisyon açtıkça coin başına özet çıkarılır (3 saat önbellek).",
                                                color = Nx.Soluk, fontSize = 12.sp)
        else for (i in 0 until c.length()) {
            val x = c.getJSONObject(i); val du = x.optInt("duygu")
            Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(x.str("coin"), color = Nx.Metin, fontSize = 12.5.sp, fontWeight = FontWeight.Bold, modifier = Modifier.width(52.dp), maxLines = 1)
                    Row(Modifier.weight(1f).height(8.dp).clip(RoundedCornerShape(8.dp)).background(Color(0x12FFFFFF))) {
                        Box(Modifier.weight(1f).fillMaxHeight()) {
                            if (du < 0) Box(Modifier.align(Alignment.CenterEnd).fillMaxWidth(-du / 2f).fillMaxHeight().background(Nx.Kirmizi))
                        }
                        Box(Modifier.weight(1f).fillMaxHeight()) {
                            if (du > 0) Box(Modifier.align(Alignment.CenterStart).fillMaxWidth(du / 2f).fillMaxHeight().background(Nx.Nane))
                            if (du == 0) Box(Modifier.align(Alignment.CenterStart).fillMaxWidth(0.06f).fillMaxHeight().background(Nx.Soluk))
                        }
                    }
                    val (ad, renk) = when { du >= 2 -> "çok olumlu" to Nx.Nane; du == 1 -> "olumlu" to Nx.Nane; du == 0 -> "karışık" to Nx.Soluk
                                            du == -1 -> "olumsuz" to Nx.Kirmizi; else -> "çok olumsuz" to Nx.Kirmizi }
                    Text(ad, color = renk, fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.width(76.dp), maxLines = 1,
                         textAlign = androidx.compose.ui.text.style.TextAlign.End)
                }
                if (x.str("ozet").isNotEmpty()) Text(x.str("ozet"), color = Nx.Soluk, fontSize = 11.sp)
            }
        }
        Text("Bugün ${s.optInt("bugun")}/${s.optInt("gunluk_sinir")} arama", color = Nx.Soluk, fontSize = 11.sp)
        val k = s.optJSONObject("katki")
        if (k != null) {
            Text("Katkı (kapanan ölçümler, NET getiri)", color = Nx.Metin, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 4.dp))
            if (!k.optBoolean("olculdu")) Text("Veri birikiyor: ${k.optInt("olculen")}/30 ölçüm. 30'dan önce katkı hakkında sonuç söylenmez.", color = Nx.Soluk, fontSize = 11.5.sp)
            listOf("uyumlu" to "Duygu trader'ın yönüyle aynı", "ters" to "Duygu trader'a ters", "notr" to "Duygu nötr",
                   "kalabalikla" to "Trader kalabalıkla aynı tarafta", "kalabaliga_karsi" to "Trader kalabalığa karşı").forEach { (alan, ad) ->
                OzetSatiriKisa(ad, k.optJSONObject(alan))
            }
        }
        Text("Kaynak: Gemini + Google Arama ile son 24 saatin haber ve sosyal medya özeti (X/Twitter'a doğrudan erişim yok) ve Hyperliquid " +
             "fonlama/açık pozisyon. Kanıtlanana kadar hiçbir karara girmez.", color = Nx.Soluk, fontSize = 11.sp)
    }
}

@Composable
private fun OzetSatiriKisa(ad: String, o: JSONObject?) {
    if (o == null || o.optInt("n") == 0) { SatirKV(ad, "—"); return }
    SatirKV(ad, (if (o.isNull("ort")) "—" else hlYuzde(o.optDouble("ort"))) + " · kazanan %${o.optInt("pozitif")} (n=${o.optInt("n")})")
}

@Composable
private fun OzetSatiri(ad: String, o: JSONObject?) {
    if (o == null || o.isNull("ort")) { SatirKV(ad, "—"); return }
    SatirKV(ad, "ort ${hlYuzde(o.optDouble("ort"))} · med ${hlYuzde(o.optDouble("medyan"))} · kazanan %${o.optInt("pozitif")} (n=${o.optInt("n")})")
}

private fun hlYuzde(x: Double, basamak: Int = 2) = String.format(Locale.US, "%+.${basamak}f%%", x)
private fun renk(o: JSONObject, alan: String): Color = if (o.isNull(alan)) Nx.Soluk else if (o.optDouble(alan) >= 0) Nx.Yesil else Nx.Kirmizi

/** Yapay zekâ destekli yorum (salt okunur): sunucu raporu bir dil modeline yorumlatır. Anahtar yoksa kural tabanlı özet. */
@Composable
fun YzAnalizKarti(url: String, key: String, konu: String, dis: Int = 0) {
    var d by remember { mutableStateOf<JSONObject?>(null) }
    var hata by remember { mutableStateOf("") }
    var yukleniyor by remember { mutableStateOf(false) }
    var istek by remember { mutableIntStateOf(0) }                 // 0: henüz istenmedi
    var yenile by remember { mutableStateOf(false) }               // true: önbelleği atla (yeniden üret)
    LaunchedEffect(istek, dis) {
        if (istek == 0) return@LaunchedEffect
        yukleniyor = true; hata = ""
        try { d = JSONObject(withContext(Dispatchers.IO) { api(url, key, "/yz-analiz?konu=$konu&yenile=${if (yenile) 1 else 0}", zamanAsimi = 75_000) }) }
        catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e; hata = if (e.message?.contains("404") == true) "Sunucu güncel değil: guncelle" else "Yorum alınamadı: ${e.message}" }
        yukleniyor = false
    }
    NeonKart(Modifier.fillMaxWidth(), kenar = Nx.KenarParlak) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            NexoYuz(28.dp, NexoIfade.DUSUN)
            Spacer(Modifier.width(8.dp))
            Text("Yapay zekâ analizi", color = Nx.Metin, fontSize = 16.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            TextButton({ yenile = d != null; istek++ }, enabled = !yukleniyor) {
                Text(if (yukleniyor) "Düşünüyor…" else if (d == null) "Analiz et" else "Yeniden üret", color = Nx.Nane)
            }
        }
        if (d == null && !yukleniyor && hata.isEmpty())
            Text("Rapordaki rakamları yapay zekâ yorumlar: özet, güçlü ve zayıf yanlar, sonraki adım. Hiçbir ayarı değiştirmez.",
                 color = Nx.Soluk, fontSize = 12.sp)
        if (hata.isNotEmpty()) Text(hata, color = Nx.Kirmizi, fontSize = 13.sp)
        d?.let { r ->
            if (!r.isNull("uyari") && r.optString("uyari").isNotEmpty()) Text(r.optString("uyari"), color = Nx.Kehribar, fontSize = 12.sp)
            Text(r.optString("metin"), color = Nx.Metin, fontSize = 13.sp, lineHeight = 19.sp)
            val kaynak = when (r.optString("kaynak")) { "yz" -> "yapay zekâ"; "onbellek" -> "yapay zekâ (önbellek)"; else -> "kural tabanlı" }
            Text("Kaynak: $kaynak" + (if (r.isNull("model")) "" else " · ${r.optString("model")}") + " · ${saat(r.optDouble("ts"))}",
                 color = Nx.Soluk, fontSize = 11.sp)
        }
    }
}

/** Trader detayı: son 30 günün tüm ölçümleri (net getiri, kaldıraç, en kötü an). */
@Composable
private fun TraderDetay(url: String, key: String, w: String) {
    var d by remember(w) { mutableStateOf<JSONObject?>(null) }
    var hata by remember(w) { mutableStateOf("") }
    LaunchedEffect(w) {
        try { d = JSONObject(withContext(Dispatchers.IO) { api(url, key, "/hl-cuzdan?w=$w", zamanAsimi = 20_000) }) }
        catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e; hata = if (e.message?.contains("404") == true) "Sunucu güncel değil: guncelle" else "Alınamadı: ${e.message}" }
    }
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(Nx.DolguMor).padding(10.dp),
           verticalArrangement = Arrangement.spacedBy(3.dp)) {
        Text(w, color = Nx.Soluk, fontSize = 10.sp, fontFamily = FontFamily.Monospace)
        if (hata.isNotEmpty()) Text(hata, color = Nx.Kirmizi, fontSize = 12.sp)
        if (d == null && hata.isEmpty()) Text("Yükleniyor…", color = Nx.Soluk, fontSize = 12.sp)
        d?.optJSONObject("ozet")?.let { o ->
            Text("30 gün: ${o.optInt("n")} kapanan, ${o.optInt("acik")} açık · " +
                 (if (o.isNull("ort")) "ort —" else "ort ${hlYuzde(o.optDouble("ort"))} · med ${hlYuzde(o.optDouble("medyan"))} · kazanan %${o.optInt("pozitif")}") +
                 (if (o.isNull("kaldirac_medyan")) "" else " · kaldıraç ~${o.optDouble("kaldirac_medyan").toInt()}x") +
                 (if (o.isNull("tutma_dk_medyan")) "" else " · tutma ~${o.optDouble("tutma_dk_medyan").toInt()} dk"),
                 color = Nx.Metin, fontSize = 12.sp)
            if (!o.isNull("toplam_ort")) Text("Açıklar şu anki fiyatla dahil: toplam ort ${hlYuzde(o.optDouble("toplam_ort"))}" +
                 (if (o.isNull("acik_ort")) "" else " · açıkların ort ${hlYuzde(o.optDouble("acik_ort"))}"), color = renk(o, "toplam_ort"), fontSize = 12.sp)
        }
        val f = SimpleDateFormat("dd.MM HH:mm", Locale.getDefault())
        d?.optJSONArray("olcumler")?.let { a ->
            for (i in 0 until minOf(a.length(), 20)) {
                val x = a.getJSONObject(i)
                val g = if (!x.isNull("getiri_net_pct")) x.optDouble("getiri_net_pct") else if (!x.isNull("getiri_pct")) x.optDouble("getiri_pct") else Double.NaN
                Row(Modifier.fillMaxWidth()) {
                    Text("${f.format(Date((x.optDouble("giris_ts") * 1000).toLong()))} ${x.optString("coin")} ${if (x.optInt("yon") > 0) "L" else "S"}" +
                         (if (x.isNull("kaldirac")) "" else " ${x.optDouble("kaldirac").toInt()}x") +
                         (if (x.isNull("en_kotu_pct")) "" else " · en kötü ${hlYuzde(x.optDouble("en_kotu_pct"), 1)}"),
                         color = Nx.Soluk, fontSize = 11.sp, modifier = Modifier.weight(1f))
                    val xAcik = x.optString("durum") == "acik"
                    Text(if (xAcik) (if (x.isNull("anlik_pct")) "açık" else "açık " + hlYuzde(x.optDouble("anlik_pct"))) else if (g.isNaN()) "—" else hlYuzde(g),
                         color = if (xAcik) renk(x, "anlik_pct") else if (g.isNaN()) Nx.Soluk else if (g >= 0) Nx.Yesil else Nx.Kirmizi, fontSize = 11.sp)
                }
            }
        }
    }
}


/** 5.34.0: Hyperliquid PAPER kopya hesabı. Gerçek işlem yok; uygun trader'ların long/short sinyalleri sanal hesapta kopyalanır. */
@Composable
private fun HlPaperKarti(p: JSONObject) {
    val k = p.optJSONObject("kurallar") ?: JSONObject()
    val kap = p.optJSONObject("kapanan") ?: JSONObject()
    NeonKart(Modifier.fillMaxWidth()) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Paper kopya hesabı", color = Nx.Metin, fontSize = 16.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            Box(Modifier.clip(RoundedCornerShape(50)).background(Nx.Kehribar.copy(alpha = 0.18f)).padding(horizontal = 8.dp, vertical = 2.dp)) {
                Text("PAPER", color = Nx.Kehribar, fontSize = 10.sp, fontWeight = FontWeight.Bold)
            }
        }
        Text("Gerçek para yok. Uygun trader long/short açınca kendi kurallarımızla kopyalanır: kaldıraç ${k.optDouble("kaldirac", 3.0).toInt()}x, " +
             "pozisyon başı varlığın %${k.optDouble("poz_pct", 5.0).toInt()}'i teminat, en fazla ${k.optInt("maks_poz", 5)} pozisyon. " +
             "Ücret ve fonlama dahil; fiyat %${k.optDouble("tasfiye_pct", 32.3)} ters giderse tasfiye.", color = Nx.Soluk, fontSize = 12.sp)
        val kz = p.optDouble("kz", 0.0)
        Text(String.format(Locale.US, "%.2f $", p.optDouble("varlik", 100.0)), color = Nx.Metin, fontSize = 24.sp, fontWeight = FontWeight.Bold)
        Text(String.format(Locale.US, "%+.2f $ (%+.2f%%) · başlangıç %.0f $", kz, p.optDouble("kz_pct", 0.0), p.optDouble("baslangic", 100.0)),
             color = if (kz >= 0) Nx.Yesil else Nx.Kirmizi, fontSize = 13.sp)
        SatirKV("Kapanan işlem", "${kap.optInt("n")}" + (if (kap.isNull("ort")) "" else
                String.format(Locale.US, " · ort %+.3f $ · kazanan %%%d", kap.optDouble("ort"), kap.optInt("kazanma"))))
        SatirKV("Tasfiye", "${p.optInt("tasfiye")}")
        val uy = p.optJSONArray("uygun")
        SatirKV("Kopyalanan trader", "${uy?.length() ?: 0} (kadro: DNA ≥ 70 + gölge yarış)")
        if ((uy?.length() ?: 0) == 0) Text("Şu an kadroda 'kopyalanıyor' trader yok; DNA ve gölge yarıştan geçenler otomatik kopyalanır.",
                                           color = Nx.Kehribar, fontSize = 12.sp)
        val poz = p.optJSONArray("pozisyonlar")
        if (poz != null && poz.length() > 0) {
            Text("Açık pozisyonlar", color = Nx.Metin, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 6.dp))
            for (i in 0 until poz.length()) PaperSatir(poz.getJSONObject(i), "anlik_pnl")
        }
        val son = p.optJSONArray("son_kapanan")
        if (son != null && son.length() > 0) {
            Text("Son kapananlar", color = Nx.Metin, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 6.dp))
            for (i in 0 until minOf(son.length(), 10)) PaperSatir(son.getJSONObject(i), "pnl")
        }
        if (kap.optInt("n") < 30) Text("Örneklem küçük: 30 kapanan işlemden önce sonuçtan kâr/zarar kararı çıkarılmaz.", color = Nx.Soluk, fontSize = 11.sp)
    }
}

@Composable
private fun PaperSatir(x: JSONObject, alan: String) {
    val long = x.optInt("yon") > 0
    Row(Modifier.fillMaxWidth().padding(vertical = 2.dp), verticalAlignment = Alignment.CenterVertically) {
        Text((if (long) "LONG " else "SHORT ") + x.optString("coin"), color = if (long) Nx.Yesil else Nx.Kirmizi, fontSize = 12.sp,
             fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
        Text(String.format(Locale.US, "%.2f $", x.optDouble("buyukluk")) + (if (x.isNull("neden")) "" else " · " + x.optString("neden")),
             color = Nx.Soluk, fontSize = 11.sp, modifier = Modifier.weight(1.4f))
        Text(if (x.isNull(alan)) "—" else String.format(Locale.US, "%+.3f $", x.optDouble(alan)), color = renk(x, alan), fontSize = 12.sp)
    }
}
