package com.nexora.app

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject

/*
 * NEXORA AI 6.0 · Raporlar (yönetici) ve Üye Yönetimi. Raporlar: günlük/haftalık/aylık dönem; toplam ve grup bazlı değişim,
 * başarı oranı, maksimum düşüş, işlem sayısı, etkileşimli değer grafiği; ayrıntılı ölçümler (kâr faktörü, maliyetler, trader bazlı)
 * mevcut rapor ekranından (ekstra). Üyeler: sayılar + maskeli liste, arama ve filtre (kişisel veri sunucuda maskelenir).
 */

fun LazyListScope.raporlarEkrani(v: Veri, donem: String, donemSec: (String) -> Unit, ekstra: LazyListScope.() -> Unit = {}) {
    val op = v.operasyon
    item(key = "r_bas") {
        Column(Modifier.belir()) {
            Text("Raporlar ve Performans", color = Nx.Metin, fontSize = 24.sp, fontWeight = FontWeight.Bold)
            Text("Tüm paper hesaplar · gerçek kayıtlardan", color = Nx.Soluk, fontSize = 13.sp)
        }
    }
    item(key = "r_donem") { AralikSecici(donem, listOf("gunluk", "haftalik", "aylik"), { donemAdi(it) }) { donemSec(it) } }
    if (op == null) { item(key = "r_yok") { CamKart { Text(if (v.operasyonYok) "Sunucu güncel değil (guncelle.sh)." else "Veri yükleniyor…", color = Nx.Soluk); Iskelet() } }; return }
    item(key = "r_ozet") {
        val o = op.optJSONObject("ozet") ?: JSONObject()
        val d = o.optJSONObject(donem)
        var aralik by remember(donem) { mutableStateOf(when (donem) { "gunluk" -> "1G"; "haftalik" -> "7G"; else -> "30G" }) }
        CamKart(vurgu = Nx.Lila, vurgu2 = Nx.Gok, parla = true) {
            Text(donemAdi(donem) + " toplam getiri", color = Nx.Soluk, fontSize = 13.sp)
            Row(verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Text(v6Yuzde(d?.dbl("pct"), 2), color = v6Renk(d?.dbl("pct")), fontSize = 32.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron)
                Text("net " + v6Isaretli(d?.dbl("kz")), color = v6Renk(d?.dbl("kz")), fontSize = 15.sp, fontWeight = FontWeight.Bold, modifier = Modifier.padding(bottom = 5.dp))
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                SayiKutusu(v6Para(o.dbl("toplam_deger")), "Toplam değer", Modifier.weight(1.3f))
                SayiKutusu(v6Yuzde(o.dbl("maks_dusus_pct"), 1, false), "Maks. düşüş 30g", Modifier.weight(1f), Nx.Kehribar)
                SayiKutusu("${op.optJSONArray("gruplar").nesneler().sumOf { it.optInt("kapanan") }}", "Kapanan işlem", Modifier.weight(1f))
            }
            EtkilesimliGrafik(seriOku(o.optJSONObject("seriler")?.optJSONArray(aralik)), Nx.Lila, Nx.Gok, Modifier.fillMaxWidth().height(180.dp))
            AralikSecici(aralik) { aralik = it }
            Text("Getiri = portföy değerindeki değişim (gerçekleşen + açık pozisyonların şimdiki K/Z'si; işlem ücretleri düşülmüş).", color = Nx.Soluk, fontSize = 11.sp)
        }
    }
    item(key = "r_grup") {
        CamKart {
            KartBasligi(Ik.CUBUK, "Grup bazlı performans", donemAdi(donem), Nx.Gok)
            Row { listOf("Grup" to 1.4f, "K/Z" to 1.1f, "Getiri" to 1f, "Başarı" to 0.9f, "Risk" to 0.9f).forEach { (a, w) ->
                Text(a, color = Nx.Soluk, fontSize = 11.sp, modifier = Modifier.weight(w)) } }
            op.optJSONArray("gruplar").nesneler().forEach { g ->
                val gr = Grup.bul(g.str("kod")) ?: return@forEach
                val d = g.optJSONObject(donem)
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Row(Modifier.weight(1.4f), verticalAlignment = Alignment.CenterVertically) { GrupLogosu(gr, 20.dp); Spacer(Modifier.width(6.dp)); Text(gr.ad, color = Nx.Metin, fontSize = 12.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis) }
                    Text(v6Isaretli(d?.dbl("kz")), color = v6Renk(d?.dbl("kz")), fontSize = 12.5.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1.1f), maxLines = 1)
                    Text(v6Yuzde(d?.dbl("pct")), color = v6Renk(d?.dbl("pct")), fontSize = 12.5.sp, modifier = Modifier.weight(1f), maxLines = 1)
                    Text(v6Yuzde(g.dbl("basari_pct"), 0, false), color = Nx.Metin, fontSize = 12.5.sp, modifier = Modifier.weight(0.9f))
                    Box(Modifier.weight(0.9f)) { SeviyeYazisi(g.optJSONObject("risk")?.str("seviye")?.ifEmpty { null }, 12.sp) }
                }
            }
        }
    }
    ekstra()
}

fun donemAdi(d: String) = when (d) { "gunluk" -> "Günlük"; "haftalik" -> "Haftalık"; else -> "Aylık" }

/** Yönetici üye ekranı. liste: /uyeler (maskeli). */
fun LazyListScope.uyelerEkrani(v: Veri, liste: UcDurum, arama: String, aramaDegis: (String) -> Unit, filtre: String, filtreSec: (String) -> Unit) {
    val u = v.operasyon?.optJSONObject("uyeler")
    item(key = "uy_bas") {
        Column(Modifier.belir()) {
            Text("Üye Yönetimi", color = Nx.Metin, fontSize = 24.sp, fontWeight = FontWeight.Bold)
            Text("Yalnızca yönetici görür · e-postalar sunucuda maskelenir", color = Nx.Soluk, fontSize = 13.sp)
        }
    }
    item(key = "uy_say") {
        fun s(a: String) = u?.dbl(a)?.toInt()?.toString() ?: "—"
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            SayiKutusu(s("toplam"), "Toplam", Modifier.weight(1f)); SayiKutusu(s("aktif"), "Aktif", Modifier.weight(1f), Nx.Nane)
            SayiKutusu(s("pasif"), "Pasif", Modifier.weight(1f), Nx.Soluk); SayiKutusu(s("oturum_acik"), "Oturumda", Modifier.weight(1f), Nx.Gok)
        }
    }
    item(key = "uy_not") {
        Text("Aktif = paper botu açık üye. Ücretsiz/paket ayrımı yok: tüm üyeler ücretsiz paper hesap kullanır (paket sistemi kurulmadı).",
             color = Nx.Soluk, fontSize = 11.5.sp)
    }
    item(key = "uy_ara") {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(arama, aramaDegis, placeholder = { Text("E-posta ya da no ile ara") }, singleLine = true, modifier = Modifier.fillMaxWidth(),
                              shape = RoundedCornerShape(14.dp), leadingIcon = { NxIkon(Ik.KISI, Nx.Soluk, 18.dp) },
                              colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = Nx.Lila, unfocusedBorderColor = Nx.Cizgi, focusedTextColor = Nx.Metin, unfocusedTextColor = Nx.Metin))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("hepsi" to "Hepsi", "aktif" to "Bot açık", "pasif" to "Pasif", "kurucu" to "Kurucu").forEach { (k, a) -> V6Cip(a, Nx.Lila, filtre == k) { filtreSec(k) } }
            }
        }
    }
    item(key = "uy_durum") { VeriDurumu(liste.ts, liste.hata) { liste.yenile() } }
    val tum = liste.veri?.optJSONArray("uyeler").nesneler()
    val suzulmus = tum.filter { x ->
        (arama.isBlank() || x.str("eposta").contains(arama.trim(), true) || x.optInt("id").toString() == arama.trim()) && when (filtre) {
            "aktif" -> x.optBoolean("bot"); "pasif" -> !x.optBoolean("bot"); "kurucu" -> x.str("rol") == "kurucu"; else -> true }
    }
    if (liste.veri == null && liste.hata == null) item(key = "uy_isk") { CamKart { Iskelet(satir = 4) } }
    item(key = "uy_sayi") { Text("${suzulmus.size} üye", color = Nx.Soluk, fontSize = 12.sp) }
    suzulmus.take(200).forEach { x ->
        item(key = "uy_" + x.optInt("id")) {
            Row(Modifier.fillMaxWidth().belir().cam(16.dp).padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.size(36.dp).clip(CircleShape).background(if (x.str("rol") == "kurucu") Nx.Kehribar else Nx.Menekse), contentAlignment = Alignment.Center) {
                    Text("${x.optInt("id")}", color = Color.White, fontSize = 13.sp, fontWeight = FontWeight.Bold)
                }
                Spacer(Modifier.width(10.dp))
                Column(Modifier.weight(1f)) {
                    Text(x.str("eposta"), color = Nx.Metin, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text("kayıt ${v6Saat(x.dbl("kayit_ts"))} · " + (if (x.optBoolean("hesap")) "hesap ${v6Para(x.dbl("baslangic"), 0)}" else "hesap açılmadı"),
                         color = Nx.Soluk, fontSize = 11.5.sp, maxLines = 1)
                }
                Column(horizontalAlignment = Alignment.End, verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    DurumHapi(if (x.optBoolean("bot")) "calisiyor" else "kapali", kucuk = true)
                    if (x.optBoolean("oturum_acik")) Text("oturumda", color = Nx.Gok, fontSize = 10.5.sp)
                    if (x.str("rol") == "kurucu") Text("kurucu", color = Nx.Kehribar, fontSize = 10.5.sp, fontWeight = FontWeight.Bold)
                }
            }
        }
    }
    item(key = "uy_yetki") {
        Text("Yetki: rol sunucuda denetlenir (kurucu / üye). Rol değiştirme ve hesap kapatma bu sürümde uygulamadan yapılmaz.", color = Nx.Soluk, fontSize = 11.sp)
    }
}
