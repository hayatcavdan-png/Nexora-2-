package com.nexora.app

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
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
 * 6.0.1 · Hyperliquid kopyalanabilir trader'ları işleme alma (sahip isteği, 03.12.2026). Veri: GET /hl/aday; komut: POST /hl/kadro.
 * Otomatik kural değişmedi (gölgede ≥10 işlem, artı getiri, düşüş < %8 → kopya). Yönetici, DNA kararı 'kopyalanabilir' olan ve
 * elenmemiş trader'ı bu beklemeden PAPER kopyaya alabilir. Eleme kuralları ve pozisyon sınırları aynen geçerlidir.
 * 7.1 (sahip onayı, 04.12.2026): DNA 55–69 olup gölgede ≥30 işlemle artıda ve düşüşü %8'den küçük trader da aday olur ("gölgede kanıtlandı").
 */

data class HlKomut(val wallet: String, val kopya: Boolean, val sayi: Int = 1)

private fun kisaCuzdan(w: String) = if (w.length > 12) w.take(6) + "…" + w.takeLast(4) else w

@Composable
fun HlAdayKarti(d: UcDurum, iste: (HlKomut) -> Unit) {
    val a = d.veri
    val liste = a?.optJSONArray("adaylar").nesneler()
    val alinabilir = liste.count { it.optBoolean("kopyalanabilir") }
    val kopyada = liste.count { it.str("durum") == "kopya" }
    val k = a?.optJSONObject("kurallar")
    CamKart(vurgu = Nx.Zumrut, parla = alinabilir > 0, vurgu2 = Nx.Gok) {
        KartBasligi(Ik.KULLANICILAR, "Kopya adayları", "DNA ≥ 70 ya da gölgede kanıtlanmış · kopyada $kopyada", Nx.Zumrut) {
            Text("$alinabilir alınabilir", color = if (alinabilir > 0) Nx.Nane else Nx.Soluk, fontSize = 12.5.sp, fontWeight = FontWeight.Bold)
        }
        VeriDurumu(d.ts, d.hata) { d.yenile() }
        when {
            a == null && d.hata == null -> Iskelet(satir = 3)
            a?.optBoolean("veri_yok") == true -> Text("Hyperliquid veritabanı sunucuda yok (nexora-hl servisi hiç çalışmamış).", color = Nx.Soluk, fontSize = 13.sp)
            a != null && liste.isEmpty() -> Text("Henüz kopyaya alınabilecek trader yok.", color = Nx.Soluk, fontSize = 13.sp)
        }
        if (alinabilir > 1) NeonDugme("Tümünü kopyaya al ($alinabilir)", Nx.Zumrut, Modifier.fillMaxWidth(), Ik.OYNAT, dolu = true) {
            iste(HlKomut("hepsi", true, alinabilir))
        }
        liste.forEach { x -> HlAdaySatiri(x, if (x.str("yol") == "golge") k?.optInt("kanit_islem", 30) ?: 30 else k?.optInt("terfi_islem", 10) ?: 10, iste) }
        Text("Otomatik kural: gölgede ${k?.optInt("pencere_gun", 14) ?: 14} gün içinde ≥${k?.optInt("terfi_islem", 10) ?: 10} kapanan işlem, artı getiri ve " +
             "düşüş < %${k?.optDouble("terfi_dusus", 8.0)?.toInt() ?: 8} olunca kopyaya geçer. Elle alınan trader da DNA ${k?.optInt("ele_puan", 55) ?: 55}'in altına " +
             "inerse ya da gölge düşüşü %${k?.optDouble("ele_dusus", 12.0)?.toInt() ?: 12}'yi aşarsa otomatik elenir. PAPER: pozisyon başı %5 teminat, 3x, en fazla 5 açık pozisyon." +
             (if (k?.has("kanit_islem") == true) " Gölge yolu: DNA ${k.optInt("kanit_puan", 55)}–69 olan trader gölgede ≥${k.optInt("kanit_islem", 30)} işlemle artıda ve " +
                 "düşüşü %${k.optDouble("kanit_dusus", 8.0).toInt()}'den küçükse aday olur; yalnızca sizin onayınızla kopyaya alınır." else ""),
             color = Nx.Soluk, fontSize = 11.sp)
    }
}

@Composable
private fun HlAdaySatiri(x: JSONObject, gerekli: Int, iste: (HlKomut) -> Unit) {
    val durum = x.str("durum")
    val kopyada = durum == "kopya"
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(Color(0x66080F24)).padding(10.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(40.dp).clip(CircleShape).background(Brush.linearGradient(listOf(Nx.Zumrut, Nx.Gok))), contentAlignment = Alignment.Center) {
                Text("${x.optInt("puan")}", color = Nx.Zemin, fontSize = 15.sp, fontWeight = FontWeight.Black)
            }
            Spacer(Modifier.width(10.dp))
            Column(Modifier.weight(1f)) {
                Text(kisaCuzdan(x.str("wallet")), color = Nx.Metin, fontSize = 14.sp, fontWeight = FontWeight.Bold, fontFamily = V6_MONO, maxLines = 1)
                Text(listOfNotNull(x.str("stil").ifEmpty { null }, x.dbl("dna_islem")?.let { "90 günde ${it.toInt()} işlem" },
                                   x.dbl("kazanma_pct")?.let { "kazanma %${it.toInt()}" }, x.dbl("kar_faktoru")?.let { "KF ${String.format(V6_TR, "%.1f", it)}" })
                         .joinToString(" · "), color = Nx.Soluk, fontSize = 11.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
        Text(renkliMetin("Durum: " to null, (when (durum) { "kopya" -> "kopyada" + if (x.optBoolean("elle")) " (yönetici onayı)" else ""; "deneniyor" -> "gölgede deneniyor"
                                              "elendi" -> "elendi"; else -> "kadroda değil" }) to (if (kopyada) Nx.Nane else Nx.Metin),
                         " · gölge ${x.optInt("golge_islem")}/$gerekli işlem · " to null,
                         v6Yuzde(x.dbl("golge_getiri_pct"), 2) to v6Renk(x.dbl("golge_getiri_pct")), " · düşüş %${x.dbl("golge_dusus_pct")?.let { String.format(V6_TR, "%.1f", -it) } ?: "—"}" to null),
             color = Nx.Soluk, fontSize = 12.sp)
        if (x.str("yol") == "golge") Text("Gölgede kanıtlandı · DNA ${x.optInt("puan")} (70 altı) ama gölge yarışında ${x.optInt("golge_islem")} işlemle artıda",
                                          color = Nx.Gok, fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold)
        val coin = x.optJSONArray("coinler")?.let { c -> (0 until c.length()).joinToString(", ") { c.optString(it) } }.orEmpty()
        if (coin.isNotEmpty() || x.dbl("dna_dusus_pct") != null) Text("Coinler: ${coin.ifEmpty { "—" }} · 90 gün en büyük düşüş %${x.dbl("dna_dusus_pct")?.toInt() ?: "—"}" +
                                                                    (x.dbl("kaldirac")?.let { " · kaldıraç ~${it.toInt()}x" } ?: ""), color = Nx.Soluk, fontSize = 11.sp)
        when {
            kopyada -> NeonDugme("Kopyadan çıkar", Nx.Kirmizi, Modifier.fillMaxWidth(), Ik.DURAKLAT) { iste(HlKomut(x.str("wallet"), false)) }
            x.optBoolean("kopyalanabilir") -> NeonDugme("Kopyaya al (PAPER)", Nx.Zumrut, Modifier.fillMaxWidth(), Ik.OYNAT) { iste(HlKomut(x.str("wallet"), true)) }
            durum == "elendi" -> Text("Elendi: 14 günlük bekleme ve DNA kuralı sonrası yeniden denenir.", color = Nx.Kehribar, fontSize = 11.5.sp)
        }
    }
}

/** Onay: etkisi açıkça yazılır; sunucu onayı gelmeden başarı gösterilmez (çağıran bildirir). */
@Composable
fun HlKomutOnayi(k: HlKomut?, kapat: () -> Unit, onayla: (HlKomut) -> Unit) {
    if (k == null) return
    val kim = if (k.wallet == "hepsi") "${k.sayi} trader" else kisaCuzdan(k.wallet) + " trader'ı"
    val metin = if (k.kopya)
        "$kim gölge yarışı tamamlanmadan PAPER kopyaya alınacak.\n\nBundan sonra açtığı YENİ pozisyonlar sanal Hyperliquid hesabında kopyalanır: " +
        "pozisyon başı %5 teminat, 3x kaldıraç, en fazla 5 açık pozisyon. Şu an açık olan pozisyonları kopyalanmaz.\n\n" +
        "DNA 55'in altına inerse ya da gölge düşüşü %12'yi aşarsa otomatik elenir. Gerçek para kullanılmaz."
    else "$kim kopyadan çıkarılıp gölge denemesine döner. Yeni pozisyonları kopyalanmaz; açık paper pozisyonu kendi çıkış kuralıyla kapanır."
    AlertDialog(onDismissRequest = kapat,
        icon = { NxIkon(if (k.kopya) Ik.OYNAT else Ik.DURAKLAT, if (k.kopya) Nx.Zumrut else Nx.Kirmizi, 32.dp) },
        title = { Text(if (k.kopya) "Kopyaya alınsın mı?" else "Kopyadan çıkarılsın mı?", color = Nx.Metin) },
        text = { Text(metin, color = Nx.Soluk, fontSize = 14.sp) },
        confirmButton = { TextButton({ kapat(); onayla(k) }) { Text(if (k.kopya) "Evet, kopyaya al" else "Evet, çıkar", color = if (k.kopya) Nx.Zumrut else Nx.Kirmizi, fontWeight = FontWeight.Bold) } },
        dismissButton = { TextButton(kapat) { Text("Vazgeç", color = Nx.Metin) } },
        containerColor = Nx.Yuzey, shape = RoundedCornerShape(24.dp))
}
