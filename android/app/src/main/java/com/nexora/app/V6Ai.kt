package com.nexora.app

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject

/*
 * NEXORA AI 6.0 · Analiz Merkezi (alt menünün ortasındaki daire). Mevcut analizlere tek yerden erişim; Solana, Hyperliquid
 * ve BTC filtresi. Her kartta verinin KAYNAĞI ve ZAMANI yazar. Sistemde olmayan analiz (anormal işlem tespiti) "henüz yok"
 * olarak görünür; tamamlanmış gibi gösterilmez. Üye yalnızca kendi hesabını ve herkese açık piyasa/özet verisini görür.
 */

fun LazyListScope.aiMerkezi(v: Veri, asistan: UcDurum, kopya: UcDurum, sol: UcDurum?, filtre: String, filtreSec: (String) -> Unit,
                            git: (String) -> Unit, yzKarti: (@Composable () -> Unit)? = null, baslik: Boolean = true) {
    if (baslik) item(key = "ai_bas") {
        Row(Modifier.fillMaxWidth().belir().cam(24.dp, Nx.Lila, parla = true, vurgu2 = Nx.Gok).padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text("NEXORA AI", color = Nx.Metin, fontSize = 24.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron)
                Text("Analiz Merkezi", color = Nx.MorAcik, fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
                Text("Trend, trader DNA, cüzdan, token, risk ve bot performansı · her analiz kaynağı ve zamanıyla", color = Nx.Soluk, fontSize = 12.sp)
            }
            Box(Modifier.size(84.dp), contentAlignment = Alignment.Center) {
                Canvas(Modifier.size(84.dp)) { drawCircle(Brush.radialGradient(listOf(Nx.Lila.copy(alpha = 0.6f), Nx.Gok.copy(alpha = 0.15f), Color.Transparent)), size.minDimension / 2) }
                NxIkon(Ik.BEYIN, Color(0xFFE9D5FF), 60.dp)
            }
        }
    }
    item(key = "ai_filtre") {
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally)) {
            listOf("tumu" to "Tümü", "solana" to "Solana", "hl" to "Hyperliquid", "btc" to "BTC").forEach { (k, ad) ->
                val g = Grup.bul(k)
                V6Cip(ad, g?.r1 ?: Nx.Gok, dolu = filtre == k) { filtreSec(k) }
            }
        }
    }
    fun goster(vararg kod: String) = filtre == "tumu" || kod.contains(filtre) || kod.contains("hepsi")
    val k = v.komuta
    if (goster("btc")) item(key = "ai_rejim") {
        val btc = k?.optJSONArray("motorlar").nesneler().firstOrNull { it.str("kod") == "btc" }
        val px = k?.optJSONObject("piyasa")?.optJSONArray("fiyatlar").nesneler().firstOrNull { it.str("coin") == "BTC" }
        AnalizKarti("Piyasa rejimi ve trend", Ik.NABIZ, listOf(Grup.BTC), "BTC rejim motoru v2 (6 trend oyu, günlük karar) · Hyperliquid fiyat akışı",
                    k?.dbl("ts")) {
            if (btc == null) Text(if (v.kurucu) "BTC motor verisi yok." else "BTC rejim motoru kurucu hesabında çalışır; piyasa fiyatları aşağıda.", color = Nx.Soluk, fontSize = 13.sp)
            else {
                val oy = btc.dbl("oy")?.toInt(); val n = btc.optInt("oy_sayisi", 6)
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    for (i in 0 until n) Box(Modifier.weight(1f).height(9.dp).clip(RoundedCornerShape(5.dp)).background(if (oy != null && i < oy) Nx.Kehribar else Color(0xFF1A2548)))
                }
                Text(renkliMetin("Trend oyu " to null, (if (oy == null) "—" else "$oy/$n") to Nx.Kehribar,
                                 (if (oy == null) "" else if (oy * 2 >= n) " · yükseliş eğilimi" else " · zayıf/düşüş eğilimi") to null,
                                 " · BTC'de pay " to null, v6Yuzde(btc.dbl("maruziyet")?.times(100), 0, false) to Nx.Metin), color = Nx.Soluk, fontSize = 13.sp)
                Text("Motor getirisi ${v6Yuzde(btc.dbl("kz_pct"))} · aynı dönemde BTC tutmak ${v6Yuzde(btc.dbl("tut_pct"))} · sonraki karar ${v6Saat(btc.dbl("sonraki_karar_ts"))}",
                     color = Nx.Soluk, fontSize = 12.sp)
            }
            if (px != null) Text("BTC ${fiyatBicim(px.optDouble("fiyat"))} · 24 sa ${v6Yuzde(px.dbl("degisim_pct"), 2)}", color = v6Renk(px.dbl("degisim_pct")),
                                 fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
            FiyatSatiri(v)
        }
    }
    if (goster("hl")) item(key = "ai_dna") {
        val hl = v.operasyon?.optJSONObject("kesif")?.optJSONObject("hl") ?: k?.optJSONObject("hl_radar")
        val hareket = k?.optJSONObject("hl_radar")?.optJSONArray("hareketler").nesneler()
        AnalizKarti("Trader DNA", Ik.KOD, listOf(Grup.HL), "Hyperliquid liderlik tablosu + son 90 günlük dolum analizi (0–100 puan)", v.operasyonTs.takeIf { it > 0 } ?: k?.dbl("ts")) {
            if (hl == null) { Text(if (v.kurucu) "Trader DNA verisi henüz yok." else "Trader DNA, kurucunun Hyperliquid grubunda çalışır.", color = Nx.Soluk, fontSize = 13.sp); return@AnalizKarti }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                SayiKutusu("${hl.optInt("analiz")}", "Analiz", Modifier.weight(1f)); SayiKutusu("${hl.optInt("kopyalanabilir")}", "Kopyalanabilir", Modifier.weight(1f), Nx.Nane)
                SayiKutusu("${hl.optInt("deneniyor")}", "Deneniyor", Modifier.weight(1f), Nx.Kehribar); SayiKutusu("${hl.optInt("kopya")}", "Kopyada", Modifier.weight(1f), Nx.Zumrut)
            }
            hareket.take(3).forEach { h ->
                Text(renkliMetin(h.str("yon") to (if (h.str("yon") == "LONG") Nx.Nane else Nx.Kirmizi), " ${h.str("coin")} · ${h.str("wallet")}" to null,
                                 (h.dbl("puan")?.let { " · DNA ${it.toInt()}" } ?: "") to Nx.Zumrut, " · ${v6Once(h.dbl("ts"))}" to null), color = Nx.Soluk, fontSize = 12.5.sp)
            }
            if (v.kurucu) NeonDugme("Trader Laboratuvarı ›", Nx.Zumrut, Modifier.fillMaxWidth(), Ik.DURBUN) { git("grup_hl") }
        }
    }
    if (goster("solana")) item(key = "ai_cuzdan") {
        val kz = kopya.veri
        AnalizKarti("Cüzdan analizi", Ik.CUZDAN, listOf(Grup.SOL), "Cüzdan karnesi (kazanma, kâr faktörü, düşüş) + bizim paper sonuçlarımız", kz?.dbl("_ts")) {
            val kes = v.operasyon?.optJSONObject("kesif")
            if (kes != null) Text("Taranan ${kes.dbl("taranan")?.toInt() ?: "—"} · kopyalanabilir ${kes.dbl("kopyalanabilir")?.toInt() ?: "—"} · takipte ${kes.dbl("takip")?.toInt() ?: "—"}",
                                  color = Nx.Soluk, fontSize = 12.5.sp)
            when {
                kz == null && kopya.hazirlaniyor -> Text("Sunucu karneleri hazırlıyor.", color = Nx.Kehribar, fontSize = 12.5.sp)
                kz == null -> if (kopya.hata != null) VeriDurumu(null, kopya.hata) { kopya.yenile() } else Iskelet(satir = 2)
                else -> kz.optJSONArray("kopyalanan").nesneler().take(3).forEach { t ->
                    DegerSatiri(t.str("ad") + " · bizde " + v6Yuzde(t.dbl("bizim_kazanma"), 0, false) + " başarı", v6Isaretli(t.dbl("kz")), v6Renk(t.dbl("kz")))
                }
            }
            NeonDugme("Kopyalanan cüzdanlar ›", Nx.Lila, Modifier.fillMaxWidth(), Ik.KULLANICILAR) { git(if (v.kurucu) "kesfet" else "cuzdanlar") }
        }
    }
    if (goster("solana")) item(key = "ai_token") {
        AnalizKarti("Token skoru", Ik.HEDEF, listOf(Grup.SOL), "Token radarı: takip edilen cüzdanların alımları, likidite, organik hacim", v.guncelleme.takeIf { it > 0 }) {
            if (v.radar.isEmpty()) Text("Radar verisi yok (sunucuda token radarı boş ya da yetki yok).", color = Nx.Soluk, fontSize = 13.sp)
            v.radar.sortedByDescending { it.cuzdan }.take(4).forEach { r ->
                DegerSatiri((r.sembol.ifEmpty { r.token.take(6) }) + " · ${r.cuzdan} cüzdan · ${r.alim} alım", r.organik?.let { "organik " + v6Yuzde(it, 0, false) } ?: "—")
            }
            if (v.kurucu) NeonDugme("Token radarı ›", Nx.Gok, Modifier.fillMaxWidth(), Ik.HEDEF) { git("kesfet") }
        }
    }
    if (goster("hepsi")) item(key = "ai_risk") {
        val r = v.operasyon?.optJSONObject("risk")
        val solRisk = sol?.veri?.optJSONObject("risk")
        AnalizKarti("Risk analizi", Ik.KALKAN, Grup.values().toList(), "Risk motoru: gerçek açık pozisyon, günlük zarar ve teminat ölçümü", v.operasyonTs.takeIf { it > 0 } ?: sol?.ts) {
            if (r != null) {
                Text(renkliMetin("Genel risk " to null, seviyeAdi(r.str("seviye").ifEmpty { null }) to seviyeRengi(r.str("seviye").ifEmpty { null }),
                                 " · skor ${r.dbl("skor")?.toInt() ?: "—"} · sermaye kullanımı ${v6Yuzde(r.dbl("sermaye_kullanim_pct"), 0, false)}" to null),
                     color = Nx.Soluk, fontSize = 13.sp)
                r.optJSONArray("uyarilar")?.let { u -> for (i in 0 until u.length()) Text("⚠ " + u.optString(i), color = Nx.Kehribar, fontSize = 12.5.sp) }
                Text(r.str("aciklama"), color = Nx.Soluk, fontSize = 11.sp)
            } else if (solRisk != null) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("Hesap riski ", color = Nx.Soluk, fontSize = 13.sp); SeviyeYazisi(solRisk.str("seviye").ifEmpty { null })
                    Text("  skor ${solRisk.dbl("skor")?.toInt() ?: "—"}", color = Nx.Soluk, fontSize = 12.5.sp)
                }
                k?.optJSONObject("zarar_siniri")?.let { z -> Text("Günlük zarar sınırına uzaklık %${z.optInt("uzaklik_pct")}", color = Nx.Soluk, fontSize = 12.5.sp) }
            } else Text("Risk verisi bekleniyor.", color = Nx.Soluk, fontSize = 13.sp)
        }
    }
    if (goster("hepsi")) item(key = "ai_bot") {
        AnalizKarti("Bot performans analizi", Ik.ROBOT, Grup.values().toList(), if (yzKarti != null) "Yapay zekâ yorumu (sunucudaki YZ servisi) + paper defterleri"
                    else "Kendi paper hesabın", v.operasyonTs.takeIf { it > 0 } ?: sol?.ts) {
            val gr = v.operasyon?.optJSONArray("gruplar").nesneler().ifEmpty { listOfNotNull(sol?.veri) }
            gr.forEach { g ->
                val gg = Grup.bul(g.str("kod")) ?: return@forEach
                DegerSatiri("${gg.ad} · ${g.optInt("kapanan")} kapanan · başarı ${v6Yuzde(g.dbl("basari_pct"), 0, false)}",
                            "ay " + v6Yuzde(g.optJSONObject("aylik")?.dbl("pct")), v6Renk(g.optJSONObject("aylik")?.dbl("pct")))
            }
            if (gr.isEmpty()) Text("Grup verisi bekleniyor.", color = Nx.Soluk, fontSize = 13.sp)
            yzKarti?.invoke()
        }
    }
    if (goster("hepsi")) item(key = "ai_gun") {
        val a = asistan.veri
        AnalizKarti("Günlük sistem değerlendirmesi", Ik.RAPOR, Grup.values().toList(), "NEXORA özeti · " + kaynakAdi(a?.str("kaynak") ?: ""), a?.dbl("ts")) {
            when {
                a != null -> Text(a.str("metin"), color = Nx.Metin, fontSize = 13.5.sp, lineHeight = 19.sp)
                asistan.hata != null -> VeriDurumu(null, asistan.hata) { asistan.yenile() }
                else -> Iskelet(satir = 3)
            }
        }
    }
    if (goster("hepsi")) item(key = "ai_anormal") {
        AnalizKarti("Anormal işlem tespiti", Ik.UYARI, Grup.values().toList(), "Henüz yok", null, pasif = true) {
            Text("Bu analiz NEXORA'da henüz bulunmuyor. Tamamlanmış gibi gösterilmez; geliştirildiğinde burada görünecek.", color = Nx.Soluk, fontSize = 13.sp)
        }
    }
}

@Composable
private fun AnalizKarti(baslik: String, ik: Ik, gruplar: List<Grup>, kaynak: String, ts: Double?, pasif: Boolean = false,
                        icerik: @Composable ColumnScope.() -> Unit) {
    CamKart(vurgu = if (pasif) null else gruplar.singleOrNull()?.r1 ?: Nx.Lila, vurgu2 = gruplar.singleOrNull()?.r2 ?: Nx.Gok) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            NxIkon(ik, if (pasif) Nx.Soluk else gruplar.singleOrNull()?.r1 ?: Nx.MorAcik, 24.dp); Spacer(Modifier.width(10.dp))
            Text(baslik, color = if (pasif) Nx.Soluk else Nx.Metin, fontSize = 16.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f), maxLines = 1,
                 overflow = TextOverflow.Ellipsis)
            gruplar.forEach { GrupLogosu(it, 18.dp); Spacer(Modifier.width(3.dp)) }
        }
        icerik()
        Text("Kaynak: $kaynak" + (if (ts != null) " · ${v6Saat(ts)}" else ""), color = Nx.Soluk.copy(alpha = 0.8f), fontSize = 10.5.sp)
    }
}
