package com.nexora.app

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject

/*
 * NEXORA AI 6.0 · İşlem Grupları. Solana, Hyperliquid ve BTC eşit önemde, birbirinden bağımsız işlem gruplarıdır; her birinin
 * kendi işlem merkezi (detay ekranı) vardır. Alt menüde gruplara özel düğme yoktur: gruplara bu merkezden ve ana ekrandaki
 * kartlardan girilir. Veri: /operasyon (özet), /grup?kod=… (detay). Üyede Hyperliquid ve BTC kilitlidir (sunucu yalnızca
 * kurucuya açar); kilitli kart sahte sayı göstermez.
 */

/** Grup kartı: logo, durum, portföy değeri, günlük değişim, mini grafik, açık pozisyon, toplam K/Z, başarı, risk. */
@Composable
fun GrupKarti(g: Grup, x: JSONObject?, modifier: Modifier = Modifier, kilitli: Boolean = false, tikla: () -> Unit) {
    Column(modifier.belir().cam(22.dp, g.r1, parla = !kilitli, vurgu2 = g.r2).tiklaZipla(tikla = tikla).padding(14.dp),
           verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            GrupLogosu(g, 38.dp); Spacer(Modifier.width(10.dp))
            Text(g.ad, color = Nx.Metin, fontSize = 18.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f), maxLines = 1)
            DurumHapi(if (kilitli) "kilitli" else x?.str("durum"))
        }
        if (kilitli) {
            Text("Bu işlem grubu şu an yalnızca kurucu hesabında çalışıyor; üye hesapları için henüz açılmadı.", color = Nx.Soluk, fontSize = 12.5.sp)
            return@Column
        }
        if (x == null) { Text("Veri alınamadı", color = Nx.Soluk, fontSize = 13.sp); Iskelet(satir = 2); return@Column }
        val gun = x.optJSONObject("gunluk")
        Row(verticalAlignment = Alignment.Bottom) {
            Column(Modifier.weight(1f)) {
                Text(v6Para(x.dbl("deger")), color = Nx.Metin, fontSize = 26.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron, maxLines = 1)
                Text((if ((gun?.dbl("pct") ?: 0.0) >= 0) "▲ " else "▼ ") + v6Yuzde(gun?.dbl("pct")) + " bugün", color = v6Renk(gun?.dbl("pct")),
                     fontSize = 13.sp, fontWeight = FontWeight.Bold)
            }
            MiniGrafik(seriOku(x.optJSONArray("seri")), g.r1, g.r2, Modifier.width(110.dp).height(46.dp))
        }
        Box(Modifier.fillMaxWidth().height(1.dp).background(Brush.horizontalGradient(listOf(g.r1.copy(alpha = 0.5f), Color.Transparent))))
        val toplamKz = x.dbl("deger")?.let { d -> x.dbl("sermaye")?.let { d - it } }
        Row {
            Bilgi(Ik.CUZDAN, "Açık", "${x.optInt("acik")}" + (x.dbl("kapasite")?.let { "/${it.toInt()}" } ?: ""), Modifier.weight(1f))
            Bilgi(null, "K/Z", v6Isaretli(toplamKz), Modifier.weight(1f), v6Renk(toplamKz))
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Bilgi(Ik.HEDEF, "Başarı", v6Yuzde(x.dbl("basari_pct"), 0, false), Modifier.weight(1f))
            Row(Modifier.weight(1f), verticalAlignment = Alignment.CenterVertically) {
                Text("Risk: ", color = Nx.Soluk, fontSize = 12.5.sp); SeviyeYazisi(x.optJSONObject("risk")?.str("seviye")?.ifEmpty { null }, 12.5.sp)
                Spacer(Modifier.weight(1f)); NxIkon(Ik.SAG, Nx.Soluk, 18.dp)
            }
        }
    }
}

@Composable
private fun Bilgi(ik: Ik?, ad: String, deger: String, modifier: Modifier, renk: Color = Nx.Metin) {
    Row(modifier, verticalAlignment = Alignment.CenterVertically) {
        if (ik != null) { NxIkon(ik, Nx.Soluk, 15.dp); Spacer(Modifier.width(5.dp)) }
        Text("$ad: ", color = Nx.Soluk, fontSize = 12.5.sp); Text(deger, color = renk, fontSize = 12.5.sp, fontWeight = FontWeight.Bold, maxLines = 1)
    }
}

/** İşlem Grupları merkezi (üye ve yönetici). */
fun LazyListScope.gruplarMerkezi(v: Veri, uyeSol: JSONObject?, git: (String) -> Unit) {
    item(key = "gm_bas") {
        Column(Modifier.belir()) {
            Text("İşlem Grupları", color = Nx.Metin, fontSize = 26.sp, fontWeight = FontWeight.Bold)
            Text("Üç bağımsız işlem merkezi · her biri kendi sermayesi, botu ve risk sınırıyla · PAPER", color = Nx.Soluk, fontSize = 13.sp)
        }
    }
    val gruplar = v.operasyon?.optJSONArray("gruplar").nesneler()
    Grup.values().forEach { g ->
        item(key = "gm_" + g.kod) {
            val kilitli = !v.kurucu && g != Grup.SOL
            val x = if (v.kurucu) gruplar.firstOrNull { it.str("kod") == g.kod } else if (g == Grup.SOL) uyeSol else null
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                GrupKarti(g, x, Modifier.fillMaxWidth(), kilitli) { if (!kilitli) git("grup_" + g.kod) }
                if (!kilitli && x != null) Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    SayiKutusu(v6Yuzde(x.optJSONObject("haftalik")?.dbl("pct")), "Haftalık", Modifier.weight(1f), v6Renk(x.optJSONObject("haftalik")?.dbl("pct")))
                    SayiKutusu(v6Yuzde(x.optJSONObject("aylik")?.dbl("pct")), "Aylık", Modifier.weight(1f), v6Renk(x.optJSONObject("aylik")?.dbl("pct")))
                    SayiKutusu(x.dbl("sinyal_bugun")?.toInt()?.toString() ?: "—", "Sinyal (bugün)", Modifier.weight(1f), Nx.Gok)
                }
            }
        }
    }
}

/** Grup detay ekranı: kendi işlem merkezi. ekstra: grubun mevcut uzman ekranları (Trader Lab, BTC Motoru, işlem geçmişi). */
fun LazyListScope.grupDetay(g: Grup, d: UcDurum, kurucu: Boolean, geri: () -> Unit, komutIste: (BekleyenKomut) -> Unit,
                             ekstra: LazyListScope.() -> Unit = {}) {
    val x = d.veri
    item(key = "gd_bas") {
        Column(Modifier.fillMaxWidth().belir().cam(24.dp, g.r1, parla = true, vurgu2 = g.r2).padding(14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                YuvarlakDugme(Ik.GERI, "Geri", tikla = geri)
                GrupLogosu(g, 46.dp); Spacer(Modifier.width(10.dp))
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    Text(g.ad, color = Nx.Metin, fontSize = 21.sp, fontWeight = FontWeight.Black, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    DurumHapi(x?.str("durum") ?: if (d.hata == null) "yukleniyor" else "veri_yok", kucuk = true)
                }
            }
            Text(when (g) { Grup.SOL -> "Cüzdan kopya işlem merkezi"; Grup.HL -> "Trader kopya işlem merkezi (3x kaldıraç, izole teminat)"; Grup.BTC -> "Rejim motoru işlem merkezi (günde bir karar)"
                        Grup.SCALP -> "Kısa vadeli sinyal ölçümü (Pocket Option kuralı)" } + " · PAPER",
                 color = Nx.Soluk, fontSize = 12.sp)
            if (kurucu && x != null && x.optBoolean("kontrol")) Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                val durdu = x.str("durum") == "durduruldu"
                if (durdu) NeonDugme("Grubu Başlat", Nx.Nane, Modifier.weight(1f), Ik.OYNAT) { komutIste(BekleyenKomut(g.kod, false)) }
                else NeonDugme("Grubu Durdur", Nx.Kirmizi, Modifier.weight(1f), Ik.DURAKLAT) { komutIste(BekleyenKomut(g.kod, true)) }
            }
        }
    }
    item(key = "gd_durum") { VeriDurumu(d.ts, d.hata) { d.yenile() } }
    if (x == null) { item(key = "gd_yuk") { CamKart { if (d.hata == null) Iskelet(satir = 5) else Text("Veri alınamadı.", color = Nx.Soluk) } }; return }
    if (x.optBoolean("hesap_yok")) { item(key = "gd_hy") { CamKart { Text("Henüz kopya hesabınız yok: Profil › Bot'tan sanal hesabınızı açın.", color = Nx.Metin) } }; return }
    if (x.optBoolean("veri_yok")) { item(key = "gd_vy") { CamKart { Text("Bu grubun veritabanı sunucuda bulunamadı (servis hiç başlamamış olabilir).", color = Nx.Soluk) } }; return }
    item(key = "gd_deger") {
        var aralik by remember { mutableStateOf("7G") }
        CamKart(vurgu = g.r1, vurgu2 = g.r2) {
            Text("Toplam portföy değeri", color = Nx.Soluk, fontSize = 12.5.sp)
            SayanSayi(x.optDouble("deger", 0.0), { v6Para(it) }) { Text(it, color = Nx.Metin, fontSize = 32.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron) }
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                for ((ad, k) in listOf("Gün" to "gunluk", "Hafta" to "haftalik", "Ay" to "aylik")) {
                    val p = x.optJSONObject(k)?.dbl("pct")
                    V6Cip("$ad ${v6Yuzde(p)}", v6Renk(p))
                }
            }
            EtkilesimliGrafik(seriOku(x.optJSONObject("seriler")?.optJSONArray(aralik)), g.r1, g.r2, Modifier.fillMaxWidth().height(170.dp))
            AralikSecici(aralik) { aralik = it }
        }
    }
    item(key = "gd_metrik") {
        CamKart {
            KartBasligi(Ik.CUBUK, "Grup ölçümleri", "Kaynak: grubun kendi paper defteri", g.r1)
            val r = x.optJSONObject("risk")
            DegerSatiri("Tahsis edilen sermaye", v6Para(x.dbl("sermaye")), ikon = Ik.PARA)
            DegerSatiri("Kullanılabilir bakiye", v6Para(x.dbl("kullanilabilir")), ikon = Ik.CUZDAN)
            DegerSatiri("Pozisyonlarda", v6Para(x.dbl("kullanilan")), ikon = Ik.KATMAN)
            DegerSatiri("Gerçekleşen K/Z (tümü)", v6Isaretli(x.dbl("gerceklesen_kz")), v6Renk(x.dbl("gerceklesen_kz")), Ik.ONAY)
            DegerSatiri("Gerçekleşmemiş K/Z (açık)", v6Isaretli(x.dbl("acik_kz")), v6Renk(x.dbl("acik_kz")), Ik.NABIZ)
            for ((ad, k) in listOf("Günlük" to "gunluk", "Haftalık" to "haftalik", "Aylık" to "aylik")) {
                val o = x.optJSONObject(k)
                DegerSatiri("$ad performans", v6Isaretli(o?.dbl("kz")) + "  " + v6Yuzde(o?.dbl("pct")), v6Renk(o?.dbl("kz")), Ik.TAKVIM)
            }
            DegerSatiri("Açık / kapanan pozisyon", "${x.optInt("acik")}" + (x.dbl("kapasite")?.let { "/${it.toInt()}" } ?: "") + " · ${x.optInt("kapanan")}", ikon = Ik.OKLAR)
            DegerSatiri("Başarı oranı", v6Yuzde(x.dbl("basari_pct"), 1, false), ikon = Ik.HEDEF)
            DegerSatiri("Maks. düşüş (30 gün)", v6Yuzde(x.dbl("maks_dusus_pct"), 1, false), ikon = Ik.UYARI)
            Row(verticalAlignment = Alignment.CenterVertically) {
                NxIkon(Ik.KALKAN, Nx.Soluk, 16.dp); Spacer(Modifier.width(8.dp))
                Text("Risk seviyesi", color = Nx.Soluk, fontSize = 13.sp, modifier = Modifier.weight(1f))
                SeviyeYazisi(r?.str("seviye")?.ifEmpty { null }); Text("  (skor ${r?.dbl("skor")?.toInt() ?: "—"})", color = Nx.Soluk, fontSize = 12.sp)
            }
            DegerSatiri("Sinyal (bugün)", x.dbl("sinyal_bugun")?.toInt()?.toString() ?: "—", ikon = Ik.SIMSEK)
            DegerSatiri(when (g) { Grup.SOL -> "Takip edilen cüzdan"; Grup.HL -> "Son 7 günde sinyal veren trader"; Grup.BTC -> "Trend göstergesi (oy)"; Grup.SCALP -> "Strateji × coin" },
                        x.dbl("takip")?.toInt()?.toString() ?: "—", ikon = Ik.DURBUN)
            DegerSatiri("Veri güncelliği", v6Once(x.dbl("veri_ts")), if ((x.dbl("veri_yasi_sn") ?: 0.0) > 3600) Nx.Kehribar else Nx.Metin, Ik.YENILE)
            if (g == Grup.BTC) DegerSatiri("BTC piyasa fiyatı (değerleme için)", v6Para(x.dbl("btc_fiyat"), 0), ikon = Ik.PARA)
            if (g == Grup.HL) x.optJSONObject("kadro")?.let { k ->
                DegerSatiri("Kadro: kopya · deneniyor · elendi", "${k.optInt("kopya")} · ${k.optInt("deneniyor")} · ${k.optInt("elendi")}", ikon = Ik.KULLANICILAR)
            }
        }
    }
    val acik = x.optJSONArray("acik_liste").nesneler()
    item(key = "gd_acik_b") { BolumBasligi("Açık pozisyonlar", "${acik.size}", g.r1) }
    if (acik.isEmpty()) item(key = "gd_acik0") { Text("Açık pozisyon yok.", color = Nx.Soluk, fontSize = 13.sp) }
    acik.forEachIndexed { i, p -> item(key = "gd_a$i") { IslemKarti(g, p, acik = true) } }
    val kap = x.optJSONArray("kapanan_liste").nesneler()
    item(key = "gd_kap_b") { BolumBasligi("Kapanan işlemler", "son ${kap.size}", g.r2) }
    if (kap.isEmpty()) item(key = "gd_kap0") { Text("Kapanan işlem yok.", color = Nx.Soluk, fontSize = 13.sp) }
    kap.take(10).forEachIndexed { i, p -> item(key = "gd_k$i") { IslemKarti(g, p, acik = false) } }
    if (g == Grup.BTC) x.optJSONArray("gunler").nesneler().takeIf { it.isNotEmpty() }?.let { gun ->
        item(key = "gd_gun_b") { BolumBasligi("Günlük kararlar", "son ${gun.size}", Nx.Kehribar) }
        item(key = "gd_gun") {
            CamKart {
                gun.forEach { k ->
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(k.str("gun"), color = Nx.Soluk, fontSize = 12.sp, fontFamily = V6_MONO, modifier = Modifier.width(92.dp))
                        Text(k.str("karar").uppercase(V6_TR), color = when (k.str("karar")) { "al" -> Nx.Nane; "sat" -> Nx.Kirmizi; else -> Nx.Soluk },
                             fontSize = 12.sp, fontWeight = FontWeight.Bold, modifier = Modifier.width(52.dp))
                        Text("oy ${k.dbl("oy")?.toInt() ?: "—"}/6 · BTC'de %${((k.dbl("sonra") ?: 0.0) * 100).toInt()}", color = Nx.Metin, fontSize = 12.sp,
                             modifier = Modifier.weight(1f), maxLines = 1)
                    }
                }
            }
        }
    }
    ekstra()
}

/** Profesyonel işlem kartı (açık ya da kapanan). Alan yoksa gösterilmez; uydurulmaz. */
@Composable
fun IslemKarti(g: Grup, p: JSONObject, acik: Boolean) {
    val ad = p.str("sembol").ifEmpty { p.str("token").let { if (it.length > 10) it.take(4) + "…" + it.takeLast(4) else it } }
    val kz = p.dbl("kz") ?: p.dbl("pnl")
    val pct = p.dbl("pct") ?: p.dbl("cost")?.takeIf { it > 0 }?.let { c -> kz?.let { it / c * 100 } }
    val yon = p.str("yon").let { when (it) { "LONG", "al" -> "LONG"; "SHORT" -> "SHORT"; "sat" -> "SAT"; else -> if (g == Grup.SOL) "ALIM" else it } }
    Column(Modifier.fillMaxWidth().belir().cam(18.dp, if ((kz ?: 0.0) >= 0) Nx.Nane.copy(alpha = 0.5f) else Nx.Kirmizi.copy(alpha = 0.5f)).padding(12.dp),
           verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(38.dp).clip(CircleShape).background(Brush.linearGradient(listOf(g.r1, g.r2))), contentAlignment = Alignment.Center) {
                Text(ad.take(1).uppercase(V6_TR), color = Color.White, fontSize = 16.sp, fontWeight = FontWeight.Black)
            }
            Spacer(Modifier.width(10.dp))
            Column(Modifier.weight(1f)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(ad, color = Nx.Metin, fontSize = 15.sp, fontWeight = FontWeight.Bold, maxLines = 1)
                    Text(yon, color = if (yon == "SHORT" || yon == "SAT") Nx.Kirmizi else Nx.Nane, fontSize = 10.5.sp, fontWeight = FontWeight.Black,
                         modifier = Modifier.clip(RoundedCornerShape(6.dp)).background(Color(0x33FFFFFF)).padding(horizontal = 5.dp, vertical = 1.dp))
                    p.dbl("kaldirac")?.let { Text("${it.toInt()}x", color = Nx.Soluk, fontSize = 11.sp) }
                }
                Text(g.ad + " · " + (if (acik) "açılış " + v6Saat(p.dbl("acilis_ts") ?: p.dbl("opened_ts")) else "kapanış " + v6Saat(p.dbl("closed_ts"))),
                     color = Nx.Soluk, fontSize = 11.5.sp, maxLines = 1)
            }
            Column(horizontalAlignment = Alignment.End) {
                Text(v6Isaretli(kz), color = v6Renk(kz), fontSize = 15.sp, fontWeight = FontWeight.Black)
                Text(v6Yuzde(pct), color = v6Renk(kz), fontSize = 12.sp, fontWeight = FontWeight.Bold)
            }
        }
        val satirlar = listOfNotNull(
            p.dbl("giris_px")?.let { "Giriş" to fiyatBicim(it) },
            (p.dbl("guncel_px") ?: p.dbl("cikis_px") ?: p.dbl("fiyat"))?.let { (if (acik) "Güncel" else "Çıkış") to fiyatBicim(it) },
            (p.dbl("buyukluk") ?: p.dbl("deger") ?: p.dbl("maliyet") ?: p.dbl("cost") ?: p.dbl("usd"))?.let { "Büyüklük" to v6Para(abs2(it)) },
            if (!acik && p.dbl("opened_ts") != null && p.dbl("closed_ts") != null) "Süre" to sureBicim(p.optDouble("closed_ts") - p.optDouble("opened_ts")) else null)
        if (satirlar.isNotEmpty()) Row(Modifier.fillMaxWidth()) {
            satirlar.forEach { (a, b) ->
                Column(Modifier.weight(1f)) { Text(a, color = Nx.Soluk, fontSize = 10.5.sp); Text(b, color = Nx.Metin, fontSize = 12.5.sp, fontWeight = FontWeight.SemiBold, maxLines = 1) }
            }
        }
        val neden = p.str("neden")
        if (neden.isNotEmpty()) Text((if (acik) "Açılış: " else "Kapanış: ") + neden, color = Nx.Soluk, fontSize = 11.5.sp, maxLines = 2)
        if (p.str("wallet").isNotEmpty() && p.str("wallet") != "gizli") Text("Kaynak: " + p.str("wallet").let { if (it.length > 12) it.take(5) + "…" + it.takeLast(4) else it },
                                                                            color = Nx.Soluk, fontSize = 11.sp)
    }
}

private fun abs2(x: Double) = kotlin.math.abs(x)
fun fiyatBicim(x: Double): String = when {
    x >= 1000 -> "$" + String.format(V6_TR, "%,.0f", x); x >= 1 -> "$" + String.format(V6_TR, "%,.2f", x)
    x >= 0.001 -> "$" + String.format(V6_TR, "%.5f", x); else -> "$" + String.format(V6_TR, "%.3e", x)
}
fun sureBicim(sn: Double): String = when { sn < 3600 -> "${(sn / 60).toInt()} dk"; sn < 86400 -> String.format(V6_TR, "%.1f sa", sn / 3600); else -> String.format(V6_TR, "%.1f gün", sn / 86400) }
