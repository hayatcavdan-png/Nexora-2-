package com.nexora.app

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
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
        KartBasligi(Ik.KALKAN, "Yalnızca sanal ölçüm", "Pocket Option kuralıyla puanlama", Nx.Kehribar)
        Text("Bu grup gerçek para kullanmaz; Pocket Option'a ya da başka bir platforma bağlanmaz, emir göndermez. Fiyatlar Hyperliquid'in " +
             "gerçek 1 dakikalık mumlarından gelir ve her işlem sabit vadeyle puanlanır: kazanınca ödeme oranı kadar kâr, kaybedince tutarın tamamı gider.",
             color = Nx.Metin, fontSize = 12.5.sp)
        Text("%85 ödemede başa baş için işlemlerin en az %54'ü kazanmalıdır. Kayıptan sonra tutar büyütülmez (martingale yok); işlem başı varlığın %2'si, " +
             "en çok 6 açık işlem, günlük %10 zarar sınırı.", color = Nx.Soluk, fontSize = 11.5.sp)
    }
}
