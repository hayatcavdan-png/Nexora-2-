package com.nexora.app

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date

/*
 * NEXORA 8 · 27 AI motoru kontrol merkezi (HL-01…HL-240, BTC-01…BTC-240, SC-01…SC-240).
 * Veri: GET /havuz → "v8"."motor27" (sunucu: nexora/v8/motor27.ekran_ozeti). Durum SUNUCUDAN gelir; uygulama durum üretmez/yükseltmez.
 * Aşamalar ayrı gösterilir: Tanımlı (27) · Eğitildi · Doğrulandı · Aktif (yalnız PAPER_APPROVED). FIXTURE (sentetik) çalıştırma
 * sonucu "FIXTURE" etiketiyle gösterilir ve performans kanıtı değildir. Alan yoksa "—"; gerçek emir yok.
 */

private val EGITILDI = setOf("REJECTED", "TRAINED", "VALIDATION_PENDING", "SHADOW_READY", "PAPER_APPROVED")
private val DOGRULANDI = setOf("SHADOW_READY", "PAPER_APPROVED")

private fun m27Renk(d: String): Color = when (d) {
    "PAPER_APPROVED" -> Nx.Nane; "SHADOW_READY", "VALIDATION_PENDING", "TRAINED" -> Nx.Kehribar
    "REJECTED", "TRAINING_FAILED" -> Nx.Kirmizi; else -> Nx.Soluk
}

private fun m27Kisa(d: String): String = when (d) {
    "DATA_BLOCKED" -> "Veri engeli"; "TRAINING_FAILED" -> "Eğitim hatası"; "REJECTED" -> "Reddedildi"; "TRAINED" -> "Eğitildi"
    "VALIDATION_PENDING" -> "Doğrulama bekliyor"; "SHADOW_READY" -> "Gölgeye hazır"; "PAPER_APPROVED" -> "PAPER onaylı"; else -> d.ifEmpty { "—" }
}

private fun s4(x: Double?): String = if (x == null) "—" else String.format(java.util.Locale.ROOT, "%.4f", x)
private fun tarih(ts: Double?): String = if (ts == null) "—" else SimpleDateFormat("dd.MM.yyyy HH:mm", java.util.Locale.ROOT).format(Date((ts * 1000).toLong()))

@Composable
internal fun Motor27Karti(m: JSONObject, grup: String?) {
    val hepsi = m.optJSONArray("motorlar").nesneler()
    val ms = hepsi.filter { grup == null || it.str("grup") == grup }
    val egitildi = ms.count { it.str("durum") in EGITILDI }
    val dogrulandi = ms.count { it.str("durum") in DOGRULANDI }
    val aktif = ms.count { it.str("durum") == "PAPER_APPROVED" }
    CamKart(vurgu = Nx.Gok) {
        KartBasligi(Ik.BEYIN, "27 AI motoru", "Her profil ayrı model · durum kanıta bağlı · terfi manuel onay ister", Nx.MorAcik) {
            SmEtiket("$aktif aktif", if (aktif > 0) Nx.Nane else Nx.Soluk, dolu = aktif > 0)
        }
        Text("Tanımlı ${ms.size} · Eğitildi $egitildi · Doğrulandı $dogrulandi · Aktif (PAPER) $aktif", color = Nx.Metin, fontSize = 12.sp,
             fontWeight = FontWeight.SemiBold)
        Text("HL ücreti: ${m.str("ucret_durum").ifEmpty { "—" }} (bilinmeyen kademe → muhafazakâr taker)", color = Nx.Kehribar, fontSize = 11.sp)
        Column(Modifier.horizontalScroll(rememberScrollState())) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                for ((b, w) in listOf("Motor" to 64, "Durum" to 120, "Model" to 110, "Sürüm" to 120, "Son eğitim" to 104, "Eğitim n" to 64,
                                      "İsabet" to 56, "ECE" to 56, "Net EV" to 64, "Azami düşüş" to 72, "Isınma dk" to 72, "Engel" to 380))
                    Text(b, color = Nx.Soluk, fontSize = 10.sp, fontWeight = FontWeight.Bold, modifier = Modifier.width(w.dp))
            }
            for (x in ms) {
                val t = x.optJSONObject("tahmin"); val n = x.optJSONObject("net_beklenti"); val d = x.str("durum")
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp),
                    modifier = Modifier.padding(vertical = 2.dp)) {
                    Text(x.str("motor"), color = Nx.Metin, fontSize = 12.sp, fontWeight = FontWeight.Bold, modifier = Modifier.width(64.dp))
                    Box(Modifier.width(120.dp)) { SmEtiket(m27Kisa(d), m27Renk(d), dolu = d == "PAPER_APPROVED") }
                    Text((x.str("model").ifEmpty { "—" }) + if (x.optBoolean("fixture")) " · FIXTURE" else "", color = Nx.Metin, fontSize = 11.sp,
                         maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.width(110.dp))
                    Text(x.str("model_hash").ifEmpty { "—" }, color = Nx.Soluk, fontSize = 10.sp, maxLines = 1, modifier = Modifier.width(120.dp))
                    Text(tarih(x.dbl("son_egitim_ts")), color = Nx.Soluk, fontSize = 10.sp, modifier = Modifier.width(104.dp))
                    Text(x.tam("egitim_ornek")?.toString() ?: "—", color = Nx.Metin, fontSize = 11.sp, modifier = Modifier.width(64.dp))
                    Text(s4(t?.dbl("isabet")), color = Nx.Metin, fontSize = 11.sp, modifier = Modifier.width(56.dp))
                    Text(s4(t?.dbl("ece")), color = Nx.Metin, fontSize = 11.sp, modifier = Modifier.width(56.dp))
                    Text(s4(n?.dbl("ort")), color = Nx.Metin, fontSize = 11.sp, modifier = Modifier.width(64.dp))
                    Text(s4(x.dbl("azami_dusus")), color = Nx.Metin, fontSize = 11.sp, modifier = Modifier.width(72.dp))
                    Text(x.tam("isinma_dk")?.toString() ?: "—", color = Nx.Metin, fontSize = 11.sp, modifier = Modifier.width(72.dp))
                    Text(x.str("engel").ifEmpty { "—" }, color = Nx.Soluk, fontSize = 10.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                         modifier = Modifier.width(380.dp))
                }
                val g = x.optJSONArray("gostergeler")
                if (g != null && g.length() > 0) Text("   Göstergeler: " + (0 until g.length()).joinToString(", ") { g.optString(it) } +
                                                      " · veri: " + x.str("veri_kaynagi").ifEmpty { "—" },
                                                      color = Nx.Soluk, fontSize = 10.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                                                      modifier = Modifier.width(900.dp))
            }
        }
        m.optJSONArray("kural")?.let { k -> for (i in 0 until k.length()) Text("• " + k.optString(i), color = Nx.Soluk, fontSize = 11.sp) }
    }
}
