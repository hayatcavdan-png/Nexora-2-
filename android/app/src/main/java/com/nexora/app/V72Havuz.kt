package com.nexora.app

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject
import kotlin.math.abs

/*
 * 7.2 · Scalper gölge havuzu (sahip isteği, 04.12.2026). Tamamen SANAL: emir gönderilmez, anahtar kullanılmaz.
 * Sunucu (nexora-scalphavuz) günde bir Hyperliquid liderlik tablosundan kısa vadeli işlem yapan trader'ları bulur, son dolumlarından
 * "Scalper DNA"sını çıkarır (tutma süresi, taker payı, kopya maliyeti sonrası beklenti, düşüş, kendi likidasyonu) ve uygun olan en çok
 * 10 cüzdanın işlemlerini WebSocket ile anında, gerçek gecikme ve maliyetle sanal olarak kopyalar. Veri: GET /grup?kod=scalp → "havuz".
 * Uygulama sayı uydurmaz: alan yoksa "—" gösterir.
 */

private fun kisaCuzdan(w: String): String = if (w.length > 12) w.take(6) + "…" + w.takeLast(4) else w.ifEmpty { "—" }
private fun bps(x: Double?): String = if (x == null) "—" else (if (x >= 0) "+" else "−") + String.format(V6_TR, "%.1f", abs(x)) + " bps"
private fun sayi(x: Double?, ondalik: Int = 1): String = if (x == null) "—" else String.format(V6_TR, "%.${ondalik}f", x)

private fun havuzYargiRengi(y: String): Color = when (y) {
    "kopya kârlı" -> Nx.Nane
    "kopya zararda" -> Nx.Kirmizi
    "belirsiz" -> Nx.Kehribar
    else -> Nx.Soluk
}

fun LazyListScope.scalperHavuzu(x: JSONObject) {
    val h = x.optJSONObject("havuz")
    if (h == null) {
        item(key = "sh_yok") {
            CamKart(vurgu = Grup.SCALP.r1) {
                KartBasligi(Ik.DURBUN, "Scalper gölge havuzu", "Hyperliquid kısa vadeli trader'ları · sanal kopya", Grup.SCALP.r1)
                Text("Havuz henüz başlamadı. Sunucu güncellenip gölge havuzu servisi (nexora-scalphavuz) çalışınca ilk keşif yaklaşık 2 saat sürer; " +
                     "uygun trader bulunursa işlemleri anında sanal olarak kopyalanmaya başlar.", color = Nx.Soluk, fontSize = 13.sp)
            }
        }
        item(key = "sh_not0") { HavuzNotu(null) }
        return
    }
    item(key = "sh_ozet") { HavuzOzeti(h) }
    item(key = "sh_kesif") { KesifKarti(h) }
    val takip = h.optJSONArray("takip").nesneler()
    item(key = "sh_tb") {
        Text("Gölgedeki trader'lar · ${takip.count { it.str("karar") == "takip" }}", color = Nx.Metin, fontSize = 15.sp, fontWeight = FontWeight.Bold)
    }
    if (takip.isEmpty()) item(key = "sh_t0") {
        Text("Son keşifte kopya maliyetine dayanan kısa vadeli trader bulunamadı; havuz boş kalır (zorla aday seçilmez). Keşif her gün tekrarlanır.",
             color = Nx.Soluk, fontSize = 13.sp)
    }
    takip.forEachIndexed { i, t -> item(key = "sh_t$i") { GolgeTrader(t) } }
    item(key = "sh_not") { HavuzNotu(h.optJSONObject("kurallar")) }
}

@Composable
private fun HavuzOzeti(h: JSONObject) {
    CamKart(vurgu = Grup.SCALP.r1, vurgu2 = Grup.SCALP.r2) {
        KartBasligi(Ik.DURBUN, "Scalper gölge havuzu", "Gerçek gecikme ve maliyetle sanal kopya", Grup.SCALP.r1) { DurumHapi(h.str("durum"), kucuk = true) }
        Row(verticalAlignment = Alignment.Bottom) {
            Text(v6Para(h.dbl("nakit")), color = Nx.Metin, fontSize = 26.sp, fontWeight = FontWeight.ExtraBold)
            Spacer(Modifier.width(8.dp))
            Text("toplam " + v6Isaretli(h.dbl("toplam_kz")), color = v6Renk(h.dbl("toplam_kz")), fontSize = 12.5.sp, fontWeight = FontWeight.Bold,
                 modifier = Modifier.padding(bottom = 4.dp))
        }
        MiniGrafik(seriOku(h.optJSONArray("egri")), Grup.SCALP.r1, Grup.SCALP.r2, Modifier.fillMaxWidth().height(46.dp))
        val verim = h.dbl("genel_verim_pct")
        val kutular = listOf(
            Triple("Kopya işlem", "${h.optInt("genel_islem")} · açık ${h.optInt("acik")}", Nx.Metin),
            Triple("Kazanma", v6Yuzde(h.dbl("genel_kazanma_pct"), 1, false), Nx.Metin),
            Triple("Bizim ort.", bps(h.dbl("genel_ort_bps")), v6Renk(h.dbl("genel_ort_bps"))),
            Triple("Kaynağın ort.", bps(h.dbl("genel_kaynak_ort_bps")), v6Renk(h.dbl("genel_kaynak_ort_bps"))),
            Triple("Kopya verimi", verim?.let { (if (it < 0) "−%" else "%") + abs(it).toInt() } ?: "—", when { verim == null -> Nx.Soluk; verim >= 50 -> Nx.Nane; verim > 0 -> Nx.Kehribar; else -> Nx.Kirmizi }),
            Triple("Gecikme (medyan)", h.dbl("genel_gecikme_ms")?.let { String.format(V6_TR, "%,.0f ms", it) } ?: "—", Nx.Metin))
        for (satir in kutular.chunked(3)) Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            satir.forEach { (a, b, c) ->
                Column(Modifier.weight(1f).clip(RoundedCornerShape(12.dp)).background(Color(0x66080F24)).padding(8.dp)) {
                    Text(a, color = Nx.Soluk, fontSize = 11.sp, maxLines = 1)
                    Text(b, color = c, fontSize = 13.5.sp, fontWeight = FontWeight.Bold, maxLines = 1)
                }
            }
        }
        Text("Kopya verimi = bizim tur başı getirimiz ÷ kaynağın aynı turdaki getirisi. Gecikme, kaynağın dolumu ile bizim sanal girişimiz arasındaki süre.",
             color = Nx.Soluk, fontSize = 11.sp)
    }
}

@Composable
private fun KesifKarti(h: JSONObject) {
    CamKart {
        KartBasligi(Ik.HEDEF, "Son keşif", v6Once(h.dbl("son_kesif_ts")), Nx.Lila)
        Text(renkliMetin("${h.optInt("kesif_aday")} aday incelendi · " to null, "${h.optInt("uygun_sayisi")} uygun" to Nx.Nane,
                         " · ${h.optInt("takip_sayisi")} gölgede · " to null, "${h.optInt("elenen")} elendi" to Nx.Kehribar),
             color = Nx.Metin, fontSize = 13.sp)
        val neden = h.optJSONArray("elenme_nedenleri")
        val liste = if (neden == null) emptyList() else (0 until neden.length()).mapNotNull { i ->
            neden.optJSONArray(i)?.let { it.optString(0) to it.optInt(1) } }
        val en = (liste.maxOfOrNull { it.second } ?: 0).coerceAtLeast(1)
        liste.forEach { (ad, n) ->
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                Text(ad.replaceFirstChar { it.uppercase(V6_TR) }, color = Nx.Soluk, fontSize = 12.sp, maxLines = 1, modifier = Modifier.width(150.dp))
                Box(Modifier.weight(1f).height(8.dp).clip(RoundedCornerShape(4.dp)).background(Color(0xFF1A2548))) {
                    Box(Modifier.fillMaxWidth(n.toFloat() / en).fillMaxHeight().clip(RoundedCornerShape(4.dp)).background(Nx.Kehribar.copy(alpha = 0.8f)))
                }
                Text("$n", color = Nx.Metin, fontSize = 12.sp, modifier = Modifier.padding(start = 6.dp))
            }
        }
    }
}

@Composable
private fun GolgeTrader(t: JSONObject) {
    val yargi = t.str("yargi"); val yr = havuzYargiRengi(yargi)
    val eski = t.str("karar") == "eski"
    CamKart(vurgu = if (eski) null else Grup.SCALP.r2) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(kisaCuzdan(t.str("wallet")), color = Nx.Metin, fontSize = 14.5.sp, fontWeight = FontWeight.Bold, maxLines = 1)
                Text(if (eski) "Son keşifte listede değil · açık kopyası izleniyor"
                     else listOfNotNull(t.str("tip").ifEmpty { null }, t.dbl("puan")?.let { "puan ${it.toInt()}" },
                                        t.optJSONArray("coinler")?.let { a -> (0 until a.length()).joinToString(", ") { a.optString(it) } }?.ifEmpty { null })
                         .joinToString(" · "), color = Nx.Soluk, fontSize = 12.sp, maxLines = 1)
            }
            Text(yargi.ifEmpty { "—" }, color = yr, fontSize = 12.sp, fontWeight = FontWeight.SemiBold,
                 modifier = Modifier.clip(RoundedCornerShape(8.dp)).background(yr.copy(alpha = 0.12f)).padding(horizontal = 8.dp, vertical = 3.dp))
        }
        if (!eski) Text(renkliMetin("DNA: medyan tutma " to null, "${sayi(t.dbl("tut_med_dk"), 0)} dk" to Nx.Metin,
                                    " · günde ${sayi(t.dbl("tur_gun"))} tur · maliyet sonrası " to null,
                                    bps(t.dbl("dna_biz_bps")) to v6Renk(t.dbl("dna_biz_bps")), " · PF ${sayi(t.dbl("dna_biz_pf"), 2)}" to null,
                                    " · düşüş ${v6Yuzde(t.dbl("dd_pct"), 1, false)}" to null),
                        color = Nx.Soluk, fontSize = 12.sp)
        Text(renkliMetin("Gölge: ${t.optInt("islem")} işlem · açık ${t.optInt("acik")} · bizim " to null,
                         bps(t.dbl("ort_bps")) to v6Renk(t.dbl("ort_bps")), " · kaynak " to null, bps(t.dbl("kaynak_ort_bps")) to v6Renk(t.dbl("kaynak_ort_bps")),
                         " · gecikme ${t.dbl("gecikme_ms")?.let { String.format(V6_TR, "%,.0f ms", it) } ?: "—"} · K/Z " to null,
                         v6Isaretli(t.dbl("kz")) to v6Renk(t.dbl("kz"))),
             color = Nx.Soluk, fontSize = 12.sp)
    }
}

@Composable
private fun HavuzNotu(k: JSONObject?) {
    CamKart(vurgu = Nx.Kehribar) {
        KartBasligi(Ik.KALKAN, "Nasıl seçiliyor?", "Yalnızca sanal ölçüm · gerçek işlem yok", Nx.Kehribar)
        Text("Liderlik tablosundan ay, hafta ve tüm zamanda kârlı, sık işlem yapan hesaplar alınır; son dolumlarından pozisyon turları çıkarılır. " +
             "Elenenler: piyasa yapıcılar (kârı makas ve ücret iadesinden gelir, kopyalanamaz), turlarının çoğu 1 dakikadan kısa olanlar " +
             "(saniyelik al-satı gecikmeyle yakalayamayız), kendisi likide olanlar, medyan tutması ${k?.dbl("tut_maks_dk")?.toInt() ?: 120} dakikadan uzun olanlar, " +
             "hisse/emtia (HIP-3) ağırlıklılar ve kopya maliyeti (tur başı ${sayi(k?.dbl("kopya_maliyet_bps"), 0)} bps: iki taraf taker ücreti + kayma) " +
             "düşüldüğünde kârı kalmayanlar.", color = Nx.Metin, fontSize = 12.5.sp)
        Text("Kopya: kaynak pozisyonu sıfırdan açınca biz o anki emir defteri fiyatından (alışta en iyi satış, satışta en iyi alış) " +
             "${v6Para(k?.dbl("poz_usd"), 0)} açarız, kaynak kapatınca kapatırız; " +
             "${k?.optInt("bayat_sn", 30) ?: 30} saniyeden geç görülen açılış kopyalanmaz. En az ${k?.optInt("en_az_kanit", 30) ?: 30} gölge işlemden önce " +
             "yargı verilmez; bu ekran gerçek para önerisi değildir.", color = Nx.Soluk, fontSize = 11.5.sp)
    }
}
