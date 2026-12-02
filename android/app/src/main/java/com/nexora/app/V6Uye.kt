package com.nexora.app

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject
import kotlin.math.abs

/*
 * NEXORA AI 6.0 · Üye ana ekranı (sade, anlaşılır, etkileyici). Üye yalnızca KENDİ sanal Solana hesabını görür (sunucu denetler);
 * Hyperliquid ve BTC grupları üye hesaplarına henüz açık değildir, kartları kilitli görünür (sahte değer yok).
 * Veri: /komuta (Veri.komuta) + /grup?kod=solana (üyenin kendi hesabı: değer serisi, açık/kapanan) + /kopya-ozet + /asistan.
 */

fun LazyListScope.uyeAnaV6(v: Veri, sol: UcDurum, kopya: UcDurum, asistan: UcDurum, git: (String) -> Unit, yoneticiyeDon: (() -> Unit)?) {
    item(key = "ua_bas") { UyeBaslik(v, yoneticiyeDon, { git("islemler") }, { git("profil") }) }
    item(key = "ua_portfoy") { PortfoyKarti(v, sol) }
    item(key = "ua_grup_b") { BolumBasligi("İşlem Grupları", "Üç bağımsız grup", Nx.Lila, "Tümü") { git("gruplar") } }
    item(key = "ua_gruplar") {
        val op = v.operasyon?.optJSONArray("gruplar").nesneler()
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Grup.values().forEach { g ->
                val kilitli = !v.kurucu && g != Grup.SOL
                val x = if (g == Grup.SOL && !v.kurucu) sol.veri else op.firstOrNull { it.str("kod") == g.kod } ?: if (g == Grup.SOL) sol.veri else null
                GrupKarti(g, x, Modifier.width(290.dp), kilitli) { if (!kilitli) git("grup_" + g.kod) }
            }
        }
    }
    item(key = "ua_uyari") { UyariKarti(v, sol) }
    val s = sol.veri
    val acik = s?.optJSONArray("acik_liste").nesneler()
    item(key = "ua_acik_b") { BolumBasligi("Açık işlemler", if (s == null) null else "${acik.size} pozisyon", Nx.Gok, "Tümü") { git("islemler") } }
    if (s == null) item(key = "ua_acik_y") { CamKart { if (sol.hata != null) Text("Veri alınamadı: ${sol.hata}", color = Nx.Soluk, fontSize = 13.sp) else Iskelet(satir = 2) } }
    else if (acik.isEmpty()) item(key = "ua_acik0") { Text("Şu an açık pozisyon yok.", color = Nx.Soluk, fontSize = 13.sp) }
    acik.take(3).forEachIndexed { i, p -> item(key = "ua_a$i") { IslemKarti(Grup.SOL, p, acik = true) } }
    val kap = s?.optJSONArray("kapanan_liste").nesneler()
    if (kap.isNotEmpty()) {
        item(key = "ua_kap_b") { BolumBasligi("Son kapanan işlemler", null, Nx.Lila, "Tümü") { git("islemler") } }
        kap.take(3).forEachIndexed { i, p -> item(key = "ua_k$i") { IslemKarti(Grup.SOL, p, acik = false) } }
    }
    item(key = "ua_trader") { KopyaTraderKarti(kopya) { git("cuzdanlar") } }
    item(key = "ua_kazanc") { KazancGecmisi(v) }
    item(key = "ua_ai") { AiOzetKarti(v, asistan) { git("ai") } }
}

@Composable
private fun PortfoyKarti(v: Veri, sol: UcDurum) {
    val s = sol.veri
    var aralik by remember { mutableStateOf("7G") }
    val deger = s?.dbl("deger") ?: v.toplam.takeIf { v.bagli }
    CamKart(vurgu = Nx.Lila, parla = true, vurgu2 = Nx.Gok) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Toplam portföy değeri", color = Nx.Soluk, fontSize = 13.sp, modifier = Modifier.weight(1f))
            Text("Sanal · PAPER", color = Nx.Gok, fontSize = 11.sp, fontWeight = FontWeight.Bold)
        }
        if (deger == null) Text("—", color = Nx.Metin, fontSize = 34.sp, fontWeight = FontWeight.Black)
        else SayanSayi(deger, { v6Para(it) }) { Text(it, color = Nx.Metin, fontSize = 34.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron, maxLines = 1) }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            for ((ad, k) in listOf("Bugün" to "gunluk", "Bu hafta" to "haftalik")) {
                val o = s?.optJSONObject(k)
                Column(Modifier.weight(1f).clip(RoundedCornerShape(14.dp)).background(Color(0x55080F24)).padding(horizontal = 10.dp, vertical = 7.dp)) {
                    Text(ad, color = Nx.Soluk, fontSize = 11.5.sp)
                    Text(v6Isaretli(o?.dbl("kz")) + "  " + v6Yuzde(o?.dbl("pct")), color = v6Renk(o?.dbl("kz")), fontSize = 13.5.sp, fontWeight = FontWeight.Bold, maxLines = 1)
                }
            }
        }
        val seri = seriOku(s?.optJSONObject("seriler")?.optJSONArray(aralik))
        if (seri.size >= 2) EtkilesimliGrafik(seri, Nx.Lila, Nx.Gok, Modifier.fillMaxWidth().height(170.dp))
        else Box(Modifier.fillMaxWidth().height(120.dp), contentAlignment = Alignment.Center) {
            if (s == null && sol.hata == null) Iskelet(satir = 3) else Text("Grafik, işlemler kapandıkça oluşur.", color = Nx.Soluk, fontSize = 12.sp)
        }
        AralikSecici(aralik) { aralik = it }
        VeriDurumu(sol.ts, sol.hata) { sol.yenile() }
    }
}

@Composable
private fun UyariKarti(v: Veri, sol: UcDurum) {
    val k = v.komuta
    val uyarilar = mutableListOf<Pair<String, Color>>()
    if (v.acilDurdurma) uyarilar += "Bot durduruldu: yeni alım yapılmıyor, açık pozisyonlar yerinde." to Nx.Kirmizi
    k?.optJSONObject("zarar_siniri")?.dbl("uzaklik_pct")?.let { if (it < 40) uyarilar += "Günlük zarar sınırına yaklaşıldı (%${it.toInt()} pay kaldı)." to Nx.Kehribar }
    sol.veri?.optJSONObject("risk")?.str("seviye")?.let { if (it == "yuksek" || it == "kritik") uyarilar += "Hesap riski ${seviyeAdi(it).lowercase(V6_TR)}." to Nx.Turuncu }
    if (sol.veri?.str("durum") == "baglanti_yok") uyarilar += "Takip servisi gecikti: yeni sinyal gelmiyor olabilir." to Nx.Kehribar
    if (v.hata.isNotEmpty()) uyarilar += v.hata to Nx.Kehribar
    CamKart(vurgu = if (uyarilar.isEmpty()) null else Nx.Kehribar) {
        KartBasligi(Ik.ZIL, "Bildirimler ve risk uyarıları", null, if (uyarilar.isEmpty()) Nx.Nane else Nx.Kehribar)
        if (uyarilar.isEmpty()) Row(verticalAlignment = Alignment.CenterVertically) {
            NxIkon(Ik.ONAY, Nx.Nane, 18.dp); Spacer(Modifier.width(8.dp))
            Text("Önemli bildirim yok · risk sınırları içinde.", color = Nx.Nane, fontSize = 13.sp)
        }
        uyarilar.forEach { (m, r) -> Row(verticalAlignment = Alignment.Top) {
            NxIkon(Ik.UYARI, r, 16.dp); Spacer(Modifier.width(8.dp)); Text(m, color = r, fontSize = 13.sp)
        } }
    }
}

@Composable
private fun KopyaTraderKarti(kopya: UcDurum, tumu: () -> Unit) {
    val k = kopya.veri
    val liste = k?.optJSONArray("kopyalanan").nesneler()
    CamKart {
        KartBasligi(Ik.KULLANICILAR, "Kopyalanan traderlar", "Karnesiyle seçilen Solana trader'ları (takma adla)", Nx.Gok) {
            Text("Tümü ›", color = Nx.Gok, fontSize = 13.sp, fontWeight = FontWeight.SemiBold,
                 modifier = Modifier.clip(RoundedCornerShape(8.dp)).tiklaZipla(tikla = tumu).padding(horizontal = 4.dp, vertical = 12.dp))
        }
        when {
            k == null && kopya.hazirlaniyor -> Text("Sunucu trader karnelerini hazırlıyor; birazdan görünür.", color = Nx.Kehribar, fontSize = 12.5.sp)
            k == null -> if (kopya.hata != null) VeriDurumu(null, kopya.hata) { kopya.yenile() } else Iskelet(satir = 3)
            liste.isEmpty() -> Text("Şu an kopyalanan trader yok.", color = Nx.Soluk, fontSize = 13.sp)
            else -> liste.take(4).forEachIndexed { i, t ->
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(34.dp).clip(CircleShape).background(Brush.linearGradient(listOf(Nx.Menekse, Nx.Gok))), contentAlignment = Alignment.Center) {
                        Text("${i + 1}", color = Color.White, fontWeight = FontWeight.Black, fontSize = 14.sp)
                    }
                    Spacer(Modifier.width(10.dp))
                    Column(Modifier.weight(1f)) {
                        Text(t.str("ad"), color = Nx.Metin, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
                        Text("${t.optInt("kapanan")} işlem · bizde başarı " + v6Yuzde(t.dbl("bizim_kazanma"), 0, false) + " · açık ${t.optInt("acik")}",
                             color = Nx.Soluk, fontSize = 11.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                    Text(v6Isaretli(t.dbl("kz")), color = v6Renk(t.dbl("kz")), fontSize = 14.sp, fontWeight = FontWeight.Bold)
                }
            }
        }
        if (k != null) VeriDurumu(kopya.ts, kopya.hata) { kopya.yenile() }
    }
}

@Composable
private fun KazancGecmisi(v: Veri) {
    val gunler = v.komuta?.optJSONObject("hafta")?.optJSONArray("gunler").nesneler()
    CamKart {
        KartBasligi(Ik.TAKVIM, "Kazanç geçmişi", "Son 7 gün · gerçekleşen K/Z", Nx.Lila) {
            val t = v.komuta?.optJSONObject("hafta")?.dbl("toplam")
            Text(v6Isaretli(t), color = v6Renk(t), fontSize = 14.sp, fontWeight = FontWeight.Bold)
        }
        if (gunler.isEmpty()) { Text("Veri bekleniyor.", color = Nx.Soluk, fontSize = 13.sp); return@CamKart }
        val enBuyuk = gunler.maxOf { abs(it.optDouble("kz", 0.0)) }.coerceAtLeast(0.01)
        Row(Modifier.fillMaxWidth().height(120.dp), horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.Bottom) {
            gunler.forEach { g ->
                val kz = g.optDouble("kz", 0.0)
                Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(if (abs(kz) < 0.005) "0" else String.format(V6_TR, "%+.2f", kz), color = v6Renk(kz), fontSize = 9.5.sp, maxLines = 1)
                    Canvas(Modifier.fillMaxWidth().height(76.dp)) {
                        val h = (abs(kz) / enBuyuk * size.height * 0.95).toFloat().coerceAtLeast(3f)
                        val renk = if (kz >= 0) listOf(Nx.Nane, Nx.Gok) else listOf(Nx.Kirmizi, Nx.Pembe)
                        drawRoundRect(Brush.verticalGradient(renk, size.height - h, size.height), Offset(size.width * 0.15f, size.height - h),
                                      Size(size.width * 0.7f, h), CornerRadius(6f))
                    }
                    Text(g.str("gun"), color = Nx.Soluk, fontSize = 10.5.sp, maxLines = 1)
                }
            }
        }
    }
}

@Composable
fun FiyatSatiri(v: Veri) {
    val f = v.komuta?.optJSONObject("piyasa")?.optJSONArray("fiyatlar").nesneler()
    if (f.isEmpty()) return
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        f.forEach { x ->
            val d = x.dbl("degisim_pct")
            Column(Modifier.clip(RoundedCornerShape(14.dp)).background(Color(0x66080F24)).border(1.dp, Color(0xFF26355F), RoundedCornerShape(14.dp))
                .padding(horizontal = 12.dp, vertical = 8.dp)) {
                Text(x.str("coin"), color = Nx.Soluk, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                Text(fiyatBicim(x.optDouble("fiyat")), color = Nx.Metin, fontSize = 14.sp, fontWeight = FontWeight.Bold)
                Text(v6Yuzde(d, 2), color = v6Renk(d), fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold)
            }
        }
    }
}

@Composable
private fun AiOzetKarti(v: Veri, asistan: UcDurum, ac: () -> Unit) {
    val a = asistan.veri
    CamKart(vurgu = Nx.Lila, vurgu2 = Nx.Gok) {
        KartBasligi(Ik.BEYIN, "NEXORA AI piyasa özeti", null, Nx.MorAcik) {
            Text("Merkez ›", color = Nx.Gok, fontSize = 13.sp, fontWeight = FontWeight.SemiBold,
                 modifier = Modifier.clip(RoundedCornerShape(8.dp)).tiklaZipla(tikla = ac).padding(horizontal = 4.dp, vertical = 12.dp))
        }
        FiyatSatiri(v)
        when {
            a != null -> {
                Text(a.str("metin"), color = Nx.Metin, fontSize = 13.5.sp, lineHeight = 19.sp, maxLines = 8, overflow = TextOverflow.Ellipsis)
                Text("Kaynak: " + kaynakAdi(a.str("kaynak")) + " · " + v6Saat(a.dbl("ts")), color = Nx.Soluk, fontSize = 11.sp)
            }
            asistan.hata != null -> VeriDurumu(null, asistan.hata) { asistan.yenile() }
            else -> Iskelet(satir = 3)
        }
    }
}

fun kaynakAdi(k: String): String = when (k) { "yz" -> "yapay zekâ özeti"; "onbellek" -> "yapay zekâ özeti (önbellek)"; "kural" -> "kural tabanlı özet (YZ kapalı)"; else -> k.ifEmpty { "—" } }
