package com.nexora.app

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject

/*
 * 7.1 · Scalping grubu (sahip isteği, 04.12.2026). Tamamen SANAL: Pocket Option'a bağlanmaz, emir göndermez, anahtar kullanmaz.
 * Sunucu (nexora-scalp) Hyperliquid'in gerçek 1 dk fiyatlarıyla üç stratejiyi ölçer ve her işlemi Pocket Option kuralıyla
 * puanlar: sabit vade, kazanınca ödeme oranı kadar kâr, kaybedince tutarın tamamı. Veri: GET /grup?kod=scalp (stratejiler).
 * Uygulama sayı uydurmaz: alan yoksa "—" gösterir.
 */

private fun binlik(n: Int): String = String.format(V6_TR, "%,d", n)

private fun yargiRengi(y: String): Color = when {
    "anlamlı" in y -> Nx.Nane
    "zarar" in y -> Nx.Kirmizi
    y == "veri az" || y.isEmpty() -> Nx.Soluk
    else -> Nx.Kehribar
}

/** Strateji karnesi: kazanma oranı başa baş eşiğinin üstünde mi? (en az 100 işlem ve z ≥ 2 olmadan "anlamlı" denmez) */
@Composable
fun ScalpStratejiKarnesi(x: JSONObject) {
    val liste = x.optJSONArray("stratejiler").nesneler()
    val esik = x.dbl("basabas_pct")
    CamKart(vurgu = Grup.SCALP.r1, vurgu2 = Grup.SCALP.r2) {
        KartBasligi(Ik.HEDEF, "Strateji karnesi", "Başa baş: kazanma %${esik?.let { String.format(V6_TR, "%.2f", it) } ?: "—"} " +
                    "(ödeme %${x.dbl("odeme_pct")?.toInt() ?: "—"})", Grup.SCALP.r1)
        if (liste.isEmpty()) Text("Henüz sonuçlanan işlem yok.", color = Nx.Soluk, fontSize = 13.sp)
        liste.forEach { s -> StratejiSatiri(s, esik) }
        Text("Bir strateji ancak en az 100 işlemde kazanma oranı başa baş eşiğinin istatistiksel olarak üstündeyse (z ≥ 2) \"anlamlı\" sayılır. " +
             "Eşiğin altındaki strateji uzun vadede zarar ettirir; az veriyle karar verilmez.", color = Nx.Soluk, fontSize = 11.sp)
    }
}

@Composable
private fun StratejiSatiri(s: JSONObject, esik: Double?) {
    val oran = s.dbl("oran_pct")
    val yargi = s.str("yargi")
    val yr = yargiRengi(yargi)
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(Color(0x66080F24)).padding(10.dp),
           verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(s.str("ad"), color = Nx.Metin, fontSize = 13.5.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f), maxLines = 1)
            Text(v6Isaretli(s.dbl("kz")), color = v6Renk(s.dbl("kz")), fontSize = 13.sp, fontWeight = FontWeight.Bold)
        }
        OranCubugu(oran, esik)
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(renkliMetin("Kazanma " to null, v6Yuzde(oran, 1, false) to (if (oran != null && esik != null && oran > esik) Nx.Nane else Nx.Metin),
                             " · ${s.optInt("kazanan")}/${s.optInt("n")} işlem" to null,
                             (s.dbl("z")?.let { " · z ${String.format(V6_TR, "%+.1f", it)}" } ?: "") to null),
                 color = Nx.Soluk, fontSize = 12.sp, modifier = Modifier.weight(1f), maxLines = 1)
        }
        Text(yargi.ifEmpty { "—" }, color = yr, fontSize = 12.sp, fontWeight = FontWeight.SemiBold,
             modifier = Modifier.clip(RoundedCornerShape(8.dp)).background(yr.copy(alpha = 0.12f)).padding(horizontal = 8.dp, vertical = 3.dp))
    }
}

/** 0–100 kazanma çubuğu; dikey çizgi başa baş eşiği. */
@Composable
private fun OranCubugu(oran: Double?, esik: Double?) {
    val dolgu = if (oran != null && esik != null && oran > esik) Nx.Nane else Grup.SCALP.r1
    Canvas(Modifier.fillMaxWidth().height(10.dp)) {
        val r = CornerRadius(size.height / 2)
        drawRoundRect(Color(0xFF1A2548), cornerRadius = r)
        if (oran != null) drawRoundRect(dolgu, size = Size(size.width * (oran / 100.0).toFloat().coerceIn(0.02f, 1f), size.height), cornerRadius = r)
        if (esik != null) {
            val xx = size.width * (esik / 100.0).toFloat()
            drawLine(Color.White, Offset(xx, -2f), Offset(xx, size.height + 2f), strokeWidth = 2.5f)
        }
    }
}

/** Açık uyarı: sanal ölçüm, gerçek platform bağlantısı yok, martingale yok. */
@Composable
fun ScalpNotu() {
    CamKart(vurgu = Nx.Kehribar) {
        KartBasligi(Ik.KALKAN, "Yalnızca sanal ölçüm", "Sabit vade kuralıyla puanlama · PAPER", Nx.Kehribar)
        Text("Bu grup gerçek para kullanmaz; Pocket Option'a ya da başka bir platforma bağlanmaz, emir göndermez. Fiyatlar Hyperliquid'in " +
             "canlı akışından gelir ve her işlem 1, 3 ya da 5 dk sabit vadeyle puanlanır: kazanınca ödeme oranı kadar kâr, kaybedince tutarın tamamı gider. " +
             "Hyperliquid fiyatıyla ölçülen sonuç, bir aracı platformun kendi fiyatıyla vereceği sonuçla aynı olmayabilir.",
             color = Nx.Metin, fontSize = 12.5.sp)
        Text("%85 ödemede başa baş için işlemlerin en az %54,05'i kazanmalıdır. Kayıptan sonra tutar büyütülmez (martingale yok); işlem başı değerin %0,5'i, " +
             "en çok 3 açık işlem ve coin başına 1, günlük %3 zarar sınırı (açık riskler dahil), art arda 3 kayıpta 15 dk bekleme. " +
             "Kârlılık garantisi yoktur: aktif işlem yalnızca backtestte ve canlı gölgede kanıtlanan strateji × vadede açılır.", color = Nx.Soluk, fontSize = 11.5.sp)
    }
}

// ---------------------------------------------------------------- Pocket Robot kuralı (sanal ölçüm)
/*
 * Sahibin paylaştığı Telegram "Pocket Robot" kaydındaki kural, iki ayrı sanal hesapta (5 sn ve 1 dk vade, 1.261 $) gerçek fiyatlarla
 * ölçülür: dört gösterge oyu → yön, oturum başına 5 döngü, kayıpta tutar ×2,3 ("Smart Scaling" = martingale), en çok 7 adım.
 * Kasa sıradaki adımı karşılayamazsa hesap "battı" sayılır ve yeni tur başlar; toplam K/Z bütün turları kapsar.
 */
fun LazyListScope.pocketRobot(x: JSONObject) {
    val r = x.optJSONObject("robot")
    val hesaplar = r?.optJSONArray("hesaplar").nesneler()
    val k = r?.optJSONObject("kurallar")
    item(key = "pr_bas") {
        CamKart(vurgu = Grup.SCALP.r1, vurgu2 = Grup.SCALP.r2) {
            KartBasligi(Ik.ROBOT, "Pocket Robot kuralı", "Telegram botunun kuralı · gerçek fiyatla sanal ölçüm", Grup.SCALP.r1)
            val kad = k?.optJSONArray("kademeler")?.let { a -> (0 until a.length()).map { a.optDouble(it) } }.orEmpty()
            Text("Kayıpta tutar ×${k?.dbl("kat")?.let { String.format(V6_TR, "%.1f", it) } ?: "—"}: " +
                 (if (kad.isEmpty()) "—" else kad.joinToString(" → ") { String.format(V6_TR, "%.1f", it).removeSuffix(",0") } + " $"),
                 color = Nx.Metin, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
            Text("Oturum: sinyal yönünde ${k?.optInt("dongu", 5) ?: 5} döngü · en çok ${k?.optInt("maks_adim", 7) ?: 7} adım (tam seri kaybı " +
                 "${v6Para(k?.dbl("tam_dongu_kaybi"), 1)}) · ödeme %${k?.optInt("odeme_pct") ?: "—"} · başa baş kazanma " +
                 v6Yuzde(k?.dbl("basabas_pct"), 2, false), color = Nx.Soluk, fontSize = 12.sp)
        }
    }
    if (hesaplar.isEmpty()) {
        item(key = "pr_yok") { CamKart { Text("Ölçüm henüz başlamadı: sunucu güncellenince Scalping servisi Pocket Robot hesaplarını açar.", color = Nx.Soluk, fontSize = 13.sp) } }
        return
    }
    hesaplar.forEach { h -> item(key = "pr_" + h.str("kod")) { RobotHesabi(h) } }
    item(key = "pr_not") {
        Text("Katlama kazanma oranını değiştirmez: tek tek işlemler başa başın altındaysa toplam da eksidir. Kural çok sayıda küçük kazanç ve arada bir " +
             "çok büyük kayıp üretir; bu kart ikisini birlikte gösterir. Pocket Option OTC fiyatı dışarıdan alınamadığı için fiyat Hyperliquid'den gelir.",
             color = Nx.Soluk, fontSize = 11.sp)
    }
}

@Composable
private fun RobotHesabi(h: JSONObject) {
    val batma = h.optInt("batma")
    CamKart(vurgu = if (batma > 0) Nx.Kirmizi else Grup.SCALP.r2) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(h.str("ad"), color = Nx.Metin, fontSize = 15.sp, fontWeight = FontWeight.Bold)
                Text("Tur ${h.optInt("tur")} · başlangıç ${v6Para(h.dbl("baslangic"), 0)}", color = Nx.Soluk, fontSize = 12.sp)
            }
            Text(if (batma > 0) "$batma kez battı" else "batmadı", color = if (batma > 0) Nx.Kirmizi else Nx.Nane, fontSize = 12.5.sp, fontWeight = FontWeight.Bold,
                 modifier = Modifier.clip(RoundedCornerShape(8.dp)).background((if (batma > 0) Nx.Kirmizi else Nx.Nane).copy(alpha = 0.12f))
                     .padding(horizontal = 8.dp, vertical = 3.dp))
        }
        Row(verticalAlignment = Alignment.Bottom) {
            Text(v6Para(h.dbl("deger")), color = Nx.Metin, fontSize = 26.sp, fontWeight = FontWeight.ExtraBold)
            Spacer(Modifier.width(8.dp))
            Text("bu tur " + v6Isaretli(h.dbl("tur_kz")), color = v6Renk(h.dbl("tur_kz")), fontSize = 12.5.sp, fontWeight = FontWeight.Bold,
                 modifier = Modifier.padding(bottom = 4.dp))
        }
        MiniGrafik(seriOku(h.optJSONArray("egri")), Grup.SCALP.r1, Grup.SCALP.r2, Modifier.fillMaxWidth().height(46.dp))
        val oran = h.dbl("oran_pct"); val esik = h.dbl("basabas_pct")
        val kutular = listOf(
            Triple("Toplam K/Z", v6Isaretli(h.dbl("toplam_kz")), v6Renk(h.dbl("toplam_kz"))),
            Triple("Kazanma", v6Yuzde(oran, 1, false), if (oran != null && esik != null && oran > esik) Nx.Nane else Nx.Metin),
            Triple("İşlem", binlik(h.optInt("islem")), Nx.Metin),
            Triple("Döngü +/−", "${binlik(h.optInt("dongu_kazanilan"))} / ${binlik(h.optInt("dongu_kaybedilen") + h.optInt("dongu_kasa"))}", Nx.Metin),
            Triple("En uzun kayıp", "${h.optInt("en_uzun_seri")} art arda", if (h.optInt("en_uzun_seri") >= 5) Nx.Kehribar else Nx.Metin),
            Triple("Kasa dayanır", "${h.optInt("dayanir")} kayba", if (h.optInt("dayanir") < 7) Nx.Kirmizi else Nx.Metin))
        for (satir in kutular.chunked(3)) Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            satir.forEach { (a, b, c) ->
                Column(Modifier.weight(1f).clip(RoundedCornerShape(12.dp)).background(Color(0x66080F24)).padding(8.dp)) {
                    Text(a, color = Nx.Soluk, fontSize = 11.sp, maxLines = 1)
                    Text(b, color = c, fontSize = 13.5.sp, fontWeight = FontWeight.Bold, maxLines = 2)
                }
            }
        }
        DongDagilimi(h)
        Text(renkliMetin("Ortalama kazanılan döngü " to null, v6Isaretli(h.dbl("ort_dongu_kazanc")) to Nx.Nane,
                         " · en büyük döngü kaybı " to null, v6Isaretli(h.dbl("en_buyuk_dongu_kaybi")) to Nx.Kirmizi),
             color = Nx.Soluk, fontSize = 12.sp)
        val o = h.optJSONObject("oturum")
        Text(if (o == null) "Şu an: sinyal bekleniyor (dört göstergeden en az üçü aynı yönü göstermeli)."
             else "Şu an: ${o.str("coin")} ${o.str("yon")} · döngü ${o.optInt("dongu")}/${o.optInt("dongu_toplam")} · adım ${o.optInt("adim")} " +
                  "(${v6Para(o.dbl("tutar"), 1)})", color = if (o == null) Nx.Soluk else Nx.Metin, fontSize = 12.sp)
    }
}

/** Kazanılan döngülerin kaçıncı adımda kazanıldığı + 7 adımda kaybedilen + kasa yetmeyen. */
@Composable
private fun DongDagilimi(h: JSONObject) {
    val d = h.optJSONObject("dongu_dagilim")
    val cubuk = (1..7).map { "$it" to (d?.optInt("$it") ?: 0) } + listOf("7✗" to h.optInt("dongu_kaybedilen"), "kasa" to h.optInt("dongu_kasa"))
    val en = (cubuk.maxOfOrNull { it.second } ?: 0).coerceAtLeast(1)
    Text("Döngü kaçıncı adımda bitti", color = Nx.Soluk, fontSize = 11.5.sp)
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp), verticalAlignment = Alignment.Bottom) {
        cubuk.forEachIndexed { i, (ad, n) ->
            val kotu = i >= 7
            Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                Text(binlik(n), color = if (kotu && n > 0) Nx.Kirmizi else Nx.Soluk, fontSize = 9.5.sp, maxLines = 1)
                Box(Modifier.fillMaxWidth().height((40f * n / en).coerceAtLeast(2f).dp).clip(RoundedCornerShape(4.dp))
                    .background(if (kotu) Nx.Kirmizi else if (i >= 4) Nx.Kehribar else Grup.SCALP.r1))
                Text(ad, color = Nx.Soluk, fontSize = 10.sp, maxLines = 1)
            }
        }
    }
}
