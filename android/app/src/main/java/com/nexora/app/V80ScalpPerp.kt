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
import java.text.SimpleDateFormat
import java.util.Date

/*
 * NEXORA 8 · Scalping PERP PAPER (sahip onayı: sabit ödemeli Pocket Option benzeri modelden normal kripto PAPER modeline geçiş).
 * Veri: GET /grup?kod=scalp → "perp" (nexora/scalp_ekran.py perp()). Hyperliquid BTC / ETH / SOL perp fiyatı; LONG / SHORT; kaldıraçsız;
 * K/Z = yön × (çıkış − giriş) × miktar − ücretler − fonlama. Sabit ödeme / vade YOK; azami pozisyon süresi profil alanıdır.
 * Doğrulanamayan maliyetle (ücret kademesi, ölçülmemiş spread/kayma, bilinmeyen fonlama) elde edilen sonuç "ARAŞTIRMA" etiketlidir.
 * Uygulama sayı uydurmaz: alan yoksa "—". Gerçek emir yok.
 */

private fun pxP(x: Double?): String = if (x == null) "—" else "$" + String.format(V6_TR, when {
    x >= 1000 -> "%,.2f"; x >= 10 -> "%,.3f"; x >= 1 -> "%.4f"; else -> "%.6f" }, x)

private fun saatP(ts: Double?): String = if (ts == null || ts <= 0) "—" else SimpleDateFormat("dd.MM HH:mm", V6_TR).format(Date((ts * 1000).toLong()))

private fun cikisAdi(n: String): String = when (n) {
    "stop_loss" -> "Stop Loss"; "take_profit" -> "Take Profit"; "trailing" -> "İz süren stop"; "azami_sure" -> "Azami süre"
    else -> n.ifEmpty { "—" }
}

@Composable
private fun PerpEtiket(metin: String, renk: Color, dolu: Boolean = false) {
    Text(metin, color = if (dolu) Color.White else renk, fontSize = 10.5.sp, fontWeight = FontWeight.Bold, maxLines = 1,
         modifier = Modifier.clip(RoundedCornerShape(6.dp)).background(if (dolu) renk.copy(alpha = 0.85f) else renk.copy(alpha = 0.14f))
             .padding(horizontal = 6.dp, vertical = 2.dp))
}

@Composable
private fun YonP(yon: Int) = PerpEtiket(if (yon > 0) "LONG" else "SHORT", if (yon > 0) Nx.Nane else Nx.Kirmizi, dolu = true)

/** Perp PAPER sekmesi. x: /grup?kod=scalp yanıtı. */
fun LazyListScope.scalpPerp(x: JSONObject) {
    val p = x.optJSONObject("perp")
    if (p == null) {
        item(key = "sp_yok") {
            CamKart(vurgu = Nx.Kehribar) {
                KartBasligi(Ik.SUNUCU, "Sunucu NEXORA 8 perp motoruna güncellenmedi", "perp verisi bekleniyor", Nx.Kehribar)
                Text("Eski sabit ödemeli ölçümler arşiv sekmesinde salt okunur görünür.", color = Nx.Soluk, fontSize = 12.5.sp)
            }
        }
        return
    }
    val u = p.optJSONObject("urun"); val h = p.optJSONObject("hesap"); val r = u?.optJSONObject("risk"); val m = u?.optJSONObject("maliyet")
    item(key = "sp_urun") {
        CamKart(vurgu = Grup.SCALP.r1) {
            KartBasligi(Ik.ROBOT, "Scalping · Kripto PERP PAPER", "Hyperliquid · BTC / ETH / SOL · LONG / SHORT · kaldıraçsız", Grup.SCALP.r1)
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                PerpEtiket("Sabit ödeme yok", Nx.Nane); PerpEtiket("Gerçek emir yok", Nx.Gok)
                val esit = u?.optBoolean("lab_golge_paper_esit") == true
                PerpEtiket(if (esit) "Lab = Gölge = Paper" else "Sözleşme farkı!", if (esit) Nx.Lila else Nx.Kirmizi)
            }
            Text("K/Z = yön × (çıkış − giriş) × miktar − giriş/çıkış ücreti − fonlama. Spread ve kayma dolum fiyatının içindedir. " +
                 "Çıkış: Stop Loss, Take Profit, iz süren stop (yalnız bar kapanışında, yalnız lehte ilerler) ya da azami pozisyon süresi.",
                 color = Nx.Soluk, fontSize = 11.5.sp)
            DegerSatiri("Taker ücreti", m?.dbl("taker_pct")?.let { "%" + sayiTr(it, 3) + if (m.optBoolean("ucret_dogrulandi")) "" else " (kademe doğrulanmadı)" } ?: "—", ikon = Ik.PARA)
            DegerSatiri("Kayma varsayımı (ölçüm yoksa)", m?.dbl("kayma_varsayim_pct")?.let { "%" + sayiTr(it, 3) + " / taraf" } ?: "—", ikon = Ik.OKLAR)
            DegerSatiri("Bilinmeyen fonlama varsayımı", m?.dbl("fonlama_varsayim_saat_pct")?.let { "%" + sayiTr(it, 5) + " / saat (aleyhte)" } ?: "—", ikon = Ik.TAKVIM)
        }
    }
    item(key = "sp_hesap") {
        CamKart {
            KartBasligi(Ik.CUZDAN, "PAPER hesap", p.str("neden").ifEmpty { "Sanal sermaye · Hyperliquid kopya grubundan ayrı muhasebe" }, Nx.Gok)
            KutuIzgara(listOf(
                Triple("Varlık", v6Para(h?.dbl("varlik")), Nx.Metin),
                Triple("Nakit", v6Para(h?.dbl("nakit")), Nx.Metin),
                Triple("Bugün net", v6Para(h?.dbl("gun_kz")), if ((h?.dbl("gun_kz") ?: 0.0) < 0) Nx.Kirmizi else Nx.Nane),
                Triple("Toplam net", v6Para(h?.dbl("toplam_net")), if ((h?.dbl("toplam_net") ?: 0.0) < 0) Nx.Kirmizi else Nx.Nane),
                Triple("Açık", "${p.optJSONArray("acik")?.length() ?: 0} / ${r?.tam("maks_acik") ?: 3}", Nx.Metin),
                Triple("Araştırma etiketli", binlikTr(h?.tam("arastirma")), Nx.Kehribar)))
        }
    }
    item(key = "sp_risk") {
        CamKart {
            KartBasligi(Ik.KALKAN, "Risk sınırları", "Yalnız sıkılaştırılabilir · yapay zekâ yükseltemez · martingale yok", Nx.Lila)
            DegerSatiri("İşlem başı azami risk", r?.dbl("islem_risk_pct")?.let { yz1(it * 100, 1) } ?: "—", ikon = Ik.HEDEF)
            DegerSatiri("Günlük azami zarar", r?.dbl("gunluk_zarar_pct")?.let { yz1(it * 100, 1) } ?: "—", ikon = Ik.UYARI)
            DegerSatiri("Aynı anda en çok", "${r?.tam("maks_acik") ?: "—"} pozisyon", ikon = Ik.KATMAN)
            DegerSatiri("Kaldıraç", r?.dbl("kaldirac")?.let { sayiTr(it, 0) + "x (kaldıraçsız)" } ?: "—", ikon = Ik.KILIT)
            Text("Eksik ya da bayat fiyatla işlem açılmaz. Pozitif beklenti yeni bağımsız test penceresinde, doğrulanmış maliyetle kanıtlanmadıkça " +
                 "ve manuel onay olmadan PAPER pozisyon açılmaz; adaylar yalnız sermayesiz gölgede ölçülür. Ortak portföy risk kapısı " +
                 "aynı yönlü ve korelasyonlu pozisyonları sınırlar.", color = Nx.Soluk, fontSize = 11.5.sp)
        }
    }
    val acik = p.optJSONArray("acik").nesneler()
    item(key = "sp_acik_b") { Text("Açık pozisyonlar · ${acik.size}", color = Nx.Metin, fontSize = 15.sp, fontWeight = FontWeight.Bold) }
    if (acik.isEmpty()) item(key = "sp_acik0") { Text("Açık PAPER pozisyon yok.", color = Nx.Soluk, fontSize = 13.sp) }
    acik.forEachIndexed { i, a -> item(key = "sp_a$i") { PerpKart(a, acik = true) } }
    val kap = p.optJSONArray("kapanan").nesneler()
    item(key = "sp_kap_b") { Text("Kapanan pozisyonlar · son ${kap.size}", color = Nx.Metin, fontSize = 15.sp, fontWeight = FontWeight.Bold) }
    if (kap.isEmpty()) item(key = "sp_kap0") { Text("Kapanan PAPER pozisyon yok.", color = Nx.Soluk, fontSize = 13.sp) }
    kap.take(20).forEachIndexed { i, a -> item(key = "sp_k$i") { PerpKart(a, acik = false) } }
    item(key = "sp_golge") {
        val g = p.optJSONObject("golge")
        CamKart {
            KartBasligi(Ik.DURBUN, "Gölge ölçüm", "Sermayesiz · aynı dolum / maliyet / muhasebe kuralı", Nx.Gok)
            KutuIzgara(listOf(Triple("Açık", binlikTr(g?.tam("acik")), Nx.Metin), Triple("Sonuçlanan", binlikTr(g?.tam("kapanan")), Nx.Metin),
                              Triple("Toplam net R", sayiTr(g?.dbl("toplam_r"), 2), Nx.Metin)))
        }
    }
    item(key = "sp_prof") {
        CamKart {
            KartBasligi(Ik.TAKVIM, "Dokuz uzman profili", "Mum · tahmin ufku · azami pozisyon süresi ayrı", Nx.Lila)
            u?.optJSONArray("profiller").nesneler().forEach { f ->
                DegerSatiri("${f.str("id")} · ${f.tam("mum_dk")} dk mum", "ufuk ${f.tam("tahmin_ufku_dk")} dk · azami ${f.tam("azami_pozisyon_dk")} dk")
            }
        }
    }
    val red = p.optJSONArray("red").nesneler()
    if (red.isNotEmpty()) item(key = "sp_red") {
        CamKart {
            KartBasligi(Ik.LISTE, "Son reddedilen adaylar", "İlk başarısız kapı yazılır", Nx.Kehribar)
            red.take(10).forEach { k ->
                Text("${k.str("coin")} ${if (k.optInt("yon") > 0) "LONG" else "SHORT"} · ${k.str("profil")} · ${k.str("strateji")}: ${k.str("neden")}",
                     color = Nx.Soluk, fontSize = 11.5.sp, maxLines = 2)
            }
        }
    }
    item(key = "sp_arsiv") { Text(p.str("arsiv_not"), color = Nx.Kehribar, fontSize = 11.5.sp) }
}

@Composable
private fun PerpKart(a: JSONObject, acik: Boolean) {
    val net = a.dbl("net")
    CamKart(vurgu = if (acik) Nx.Gok else if ((net ?: 0.0) >= 0) Nx.Nane else Nx.Kirmizi) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(a.str("coin"), color = Nx.Metin, fontSize = 15.sp, fontWeight = FontWeight.Bold)
            YonP(a.optInt("yon")); PerpEtiket(a.str("profil"), Nx.Gok)
            if (a.str("kanit_sinifi") == "ARASTIRMA") PerpEtiket("ARAŞTIRMA", Nx.Kehribar)
            if (a.optInt("bosluk") == 1) PerpEtiket("veri boşluğu", Nx.Kirmizi)
            Spacer(Modifier.weight(1f))
            if (!acik) Text(v6Para(net, 2), color = if ((net ?: 0.0) >= 0) Nx.Nane else Nx.Kirmizi, fontSize = 16.sp, fontWeight = FontWeight.ExtraBold)
        }
        Text(a.str("strateji"), color = Nx.Soluk, fontSize = 11.5.sp, maxLines = 1)
        DegerSatiri("Giriş", "${pxP(a.dbl("giris_px"))} · ${saatP(a.dbl("giris_ts"))}")
        DegerSatiri("Miktar · nominal", "${sayiTr(a.dbl("miktar"), 6)} · ${v6Para(a.dbl("nominal"))}")
        DegerSatiri("Stop Loss · Take Profit", "${pxP(a.dbl("sl"))} · ${pxP(a.dbl("tp"))}")
        DegerSatiri("İz süren stop", a.dbl("iz")?.let { pxP(it) } ?: "henüz aktif değil")
        if (acik) DegerSatiri("Azami süre sonu", saatP(a.dbl("azami_ts")))
        else {
            DegerSatiri("Çıkış", "${pxP(a.dbl("cikis_px"))} · ${cikisAdi(a.str("cikis_neden"))} · ${saatP(a.dbl("cikis_ts"))}")
            DegerSatiri("Brüt K/Z", v6Para(a.dbl("brut"), 4))
            DegerSatiri("Ücret (giriş + çıkış)", v6Para((a.dbl("giris_ucret") ?: 0.0) + (a.dbl("cikis_ucret") ?: 0.0), 4))
            DegerSatiri("Fonlama", v6Para(a.dbl("fonlama"), 4) + (a.tam("fonlama_bilinmeyen")?.takeIf { it > 0 }?.let { " ($it sa varsayım)" } ?: ""))
            DegerSatiri("Spread · kayma (giriş)", "%${sayiTr(a.dbl("giris_spread_pct"), 4)} · %${sayiTr(a.dbl("giris_kayma_pct"), 4)}")
            DegerSatiri("Net R", sayiTr(a.dbl("net_r"), 2))
            if (a.str("kanit_neden").isNotEmpty()) Text(a.str("kanit_neden"), color = Nx.Kehribar, fontSize = 11.sp)
        }
    }
}
