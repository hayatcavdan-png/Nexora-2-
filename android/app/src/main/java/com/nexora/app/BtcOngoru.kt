package com.nexora.app

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.util.Locale
import kotlin.math.roundToInt

/** 5.37 · BTC motoru ayrıntısı: ana ekrandaki Canlı Komuta panelinin BTC halkasından açılır (eski büyük ana sayfa kartının yerine).
 *  Sunucu: GET /btc (yalnızca kurucu). Ana motor: örneklem dışı sınamayı geçtiyse rejim v2, geçmediyse SMA100. YZ yalnızca gölgede. */
@Composable
fun BtcDetayEkrani(url: String, key: String) {
    var veri by remember { mutableStateOf<JSONObject?>(null) }
    var hata by remember { mutableStateOf("") }
    var sekme by remember { mutableIntStateOf(0) }
    LaunchedEffect(url, key) {
        try { veri = JSONObject(withContext(Dispatchers.IO) { api(url, key, "/btc", zamanAsimi = 15_000) }); hata = "" }
        catch (e: kotlinx.coroutines.CancellationException) { throw e }
        catch (e: Exception) { hata = if (e.message?.contains("404") == true) "Sunucu güncel değil (/btc yok)." else "Yüklenemedi: ${e.message}" }
    }
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        if (hata.isNotEmpty()) Text(hata, color = Nx.Kirmizi, fontSize = 13.sp)
        val d = veri
        if (d == null && hata.isEmpty()) YaziyorNoktalari()
        if (d != null) {
            val v2 = d.optJSONObject("v2") ?: JSONObject()
            val tr = d.optJSONObject("trend")
            val anaV2 = d.str("ana_motor") == "v2"
            val kz = if (anaV2) v2.dbl("kz_pct") else tr?.dbl("kz_pct")
            val tut = if (anaV2) v2.dbl("btc_tut_pct") else tr?.dbl("btc_tut_pct")
            val alt = if (anaV2) { val m = v2.dbl("maruziyet"); if (m == null) "ilk karar bekleniyor · paper" else if (m > 0) "BTC'de · maruziyet %${(m * 100).roundToInt()} · paper" else "Nakitte · paper" }
                      else if (tr == null) "henüz çalışmadı" else if (tr.optBoolean("piyasada")) "BTC'de (trend yukarı) · paper" else "Nakitte (trend aşağı) · paper"
            Column(Modifier.fillMaxWidth().belir().neonIsik(Nx.Kehribar, 22.dp).clip(RoundedCornerShape(22.dp)).background(Nx.Yuzey).padding(14.dp),
                   verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Box(Modifier.size(40.dp).clip(RoundedCornerShape(13.dp)).background(Brush.linearGradient(listOf(Nx.Kehribar, Nx.Turuncu))),
                        contentAlignment = Alignment.Center) { Text("₿", color = Color(0xFF2A1600), fontSize = 20.sp, fontWeight = FontWeight.Black) }
                    Column(Modifier.weight(1f)) {
                        Text(if (anaV2) "BTC rejim motoru" else "BTC trend motoru (SMA100)", color = Nx.Metin, fontSize = 14.5.sp, fontWeight = FontWeight.ExtraBold)
                        Text(alt, color = Nx.Soluk, fontSize = 11.5.sp)
                    }
                    Column(horizontalAlignment = Alignment.End) {
                        Text(btcYuzde(kz), color = if ((kz ?: 0.0) >= 0) Nx.Nane else Nx.Kirmizi, fontSize = 18.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron)
                        Text("BTC'yi tutmak " + btcYuzde(tut), color = Nx.Soluk, fontSize = 10.5.sp)
                    }
                }
                Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(Nx.Yuzey2).padding(4.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    listOf("Motor", "Karne", "Kaynak", "Günlük").forEachIndexed { i, ad -> Hap(ad, sekme == i, Modifier.weight(1f), secRenk = Nx.Kehribar) { sekme = i } }
                }
                when (sekme) {
                    0 -> BtcMotor(v2)
                    1 -> BtcKarne(d, v2, tr)
                    2 -> BtcKaynaklar(d)
                    else -> BtcGunluk(v2)
                }
            }
            Text("Gerçek para yok. Ana motor örneklem dışı sınamada SMA100'ü riske göre geçerse rejim v2, geçemezse SMA100'dür. " +
                 "Saatlik YZ öngörüsü 01.12'den beri alım yapmaz; yalnızca gölgede ölçülür.", color = Nx.Soluk, fontSize = 11.sp)
        }
    }
}

private fun btcYuzde(x: Double?): String = if (x == null) "—" else (if (x >= 0) "+" else "") + String.format(Locale("tr"), "%.2f", x) + "%"

@Composable
private fun BtcMotor(v2: JSONObject) {
    if (v2.optBoolean("bos", true)) {
        BilgiKutusu("Rejim v2 ilk günlük kararını bekliyor: sunucuda her gün, günlük mum kapandıktan sonra çalışır.")
        return
    }
    Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(Nx.Yuzey2).padding(12.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        val m = v2.optDouble("maruziyet", 0.0)
        PuanHalkasi(m.toFloat(), Nx.Kehribar, 92.dp) { Text("%" + (m * 100).roundToInt(), color = Nx.Metin, fontSize = 21.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron) }
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(5.dp)) {
            Text("Hedef maruziyet · ${v2.optInt("oy")}/${v2.optInt("oy_sayisi", 6)} trend oyu", color = Nx.Metin, fontSize = 12.sp, fontWeight = FontWeight.ExtraBold)
            val oylar = v2.optJSONObject("oylar")
            val adlar = oylar?.keys()?.asSequence()?.toList() ?: emptyList()
            adlar.chunked(2).forEach { cift ->
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                    cift.forEach { ad ->
                        val ok = oylar!!.optBoolean(ad)
                        Row(Modifier.weight(1f).clip(RoundedCornerShape(8.dp)).background(Color(0x0DFFFFFF)).padding(horizontal = 7.dp, vertical = 4.dp)) {
                            Text(ad.replace("Mom", "Mom. "), color = Nx.Metin, fontSize = 11.sp, modifier = Modifier.weight(1f), maxLines = 1)
                            Text(if (ok) "↑" else "↓", color = if (ok) Nx.Nane else Nx.Kirmizi, fontSize = 12.sp, fontWeight = FontWeight.ExtraBold)
                        }
                    }
                    if (cift.size == 1) Spacer(Modifier.weight(1f))
                }
            }
            val k = v2.optJSONObject("kurallar")
            Text("Oynaklık ayarı ×" + String.format(Locale("tr"), "%.2f", v2.optDouble("carpan", 1.0)) +
                 " · hedef yıllık %${k?.optInt("hedef_oyn_pct", 45) ?: 45} · bant ${k?.optInt("bant_puan", 20) ?: 20} puan", color = Nx.Soluk, fontSize = 10.5.sp)
        }
    }
    Text("Günde bir karar: altı trend oyunun oranı kadar BTC'de durulur; piyasa çok oynaksa oran küçülür. Hedef ile mevcut fark " +
         "20 puandan azsa işlem yapılmaz (maliyet). Tüm oylar aşağıysa nakde geçilir.", color = Nx.Soluk, fontSize = 11.sp)
}

@Composable
private fun TabloSatiri(hucreler: List<String>, renkler: List<Color> = emptyList(), baslik: Boolean = false, vurgu: Boolean = false) {
    Row(Modifier.fillMaxWidth().padding(vertical = if (baslik) 3.dp else 5.dp), verticalAlignment = Alignment.CenterVertically) {
        hucreler.forEachIndexed { i, h ->
            Text(h, color = renkler.getOrNull(i) ?: if (baslik) Nx.Soluk else if (i == 0 && vurgu) Nx.Kehribar else Nx.Metin,
                 fontSize = 11.5.sp, fontWeight = if (i == 0 && vurgu) FontWeight.ExtraBold else if (baslik) FontWeight.SemiBold else FontWeight.Normal,
                 modifier = Modifier.weight(if (i == 0) 2.2f else 1f), maxLines = 1,
                 textAlign = if (i == 0) androidx.compose.ui.text.style.TextAlign.Start else androidx.compose.ui.text.style.TextAlign.End)
        }
    }
}

private fun kzR(x: Double?): Color = if (x == null) Nx.Soluk else if (x >= 0) Nx.Nane else Nx.Kirmizi

@Composable
private fun BtcKarne(d: JSONObject, v2: JSONObject, tr: JSONObject?) {
    Column(Modifier.fillMaxWidth()) {
        TabloSatiri(listOf("Canlı paper", "Getiri", "En kötü", "İşlem"), baslik = true)
        val vk = v2.dbl("kz_pct")
        TabloSatiri(listOf("Rejim v2", btcYuzde(vk), btcYuzde(v2.dbl("en_kotu_pct")), if (v2.optBoolean("bos", true)) "—" else "${v2.optInt("islem")}"),
                    listOf(Nx.Kehribar, kzR(vk)), vurgu = true)
        val tk = tr?.dbl("kz_pct")
        TabloSatiri(listOf("SMA100 (eski trend)", btcYuzde(tk), "—", if (tr == null) "—" else "${tr.optInt("islem")}"), listOf(Nx.Metin, kzR(tk)))
        val tut = v2.dbl("btc_tut_pct") ?: tr?.dbl("btc_tut_pct")
        TabloSatiri(listOf("BTC'yi tutmak", btcYuzde(tut), "—", "—"), listOf(Nx.Metin, kzR(tut)))
        val gl = d.optJSONArray("golge")
        var yz: JSONObject? = null
        if (gl != null) for (i in 0 until gl.length()) if (gl.getJSONObject(i).str("ad") == "yz_her") yz = gl.getJSONObject(i)
        yz?.let { TabloSatiri(listOf("Eski YZ öngörü (gölge)", btcYuzde(it.dbl("kz_pct")), "—", "${it.optInt("islem")}"), listOf(Nx.Metin, kzR(it.dbl("kz_pct")))) }
    }
    val sn = v2.optJSONObject("sinama")
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(Nx.Yuzey2).padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("🧪 Örneklem dışı sınama", color = Nx.Metin, fontSize = 13.5.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            val (etiket, renk) = when { sn == null -> "SINAMA BEKLENİYOR" to Nx.Kehribar; sn.optBoolean("kabul") -> "KABUL" to Nx.Nane; else -> "KABUL EDİLMEDİ" to Nx.Kirmizi }
            Text(etiket, color = Color(0xFF120A1F), fontSize = 9.5.sp, fontWeight = FontWeight.ExtraBold,
                 modifier = Modifier.clip(RoundedCornerShape(20.dp)).background(renk).padding(horizontal = 8.dp, vertical = 3.dp))
        }
        if (sn == null) Text("Sunucu her gece BTC'nin 2017'den bugüne günlük verisiyle v2'yi SMA100 ve BTC'yi tutmakla kıyaslar.", color = Nx.Soluk, fontSize = 11.sp)
        else {
            TabloSatiri(listOf("Görülmemiş dönem", "Getiri", "Düşüş", "Sharpe"), baslik = true)
            for ((ad, etk) in listOf("v2" to "Rejim v2", "sma100" to "SMA100", "tut" to "BTC'yi tutmak")) {
                val x = sn.optJSONObject(ad) ?: continue
                TabloSatiri(listOf(etk, btcYuzde(x.dbl("getiri_pct")), btcYuzde(x.dbl("en_buyuk_dusus_pct")),
                                   x.dbl("sharpe")?.let { String.format(Locale("tr"), "%.2f", it) } ?: "—"), vurgu = ad == "v2")
            }
            Text(if (sn.optBoolean("kabul")) "v2 görülmemiş dönemde SMA100'ü riske göre geçti: ana motor v2."
                 else "v2 SMA100'ü riske göre geçemedi: ana motor SMA100, v2 paper'da ölçülmeye devam eder.", color = Nx.Soluk, fontSize = 11.sp)
        }
    }
}

@Composable
private fun BtcKaynaklar(d: JSONObject) {
    if (d.optBoolean("bos")) { BilgiKutusu(d.str("mesaj").ifEmpty { "Saatlik YZ öngörüsü henüz çalışmadı." }); return }
    val isabet = { o: JSONObject? -> if (o == null || o.optInt("n") == 0) "—" else "%" + String.format(Locale("tr"), "%.1f", o.optDouble("isabet_pct")) + " (${o.optInt("n")})" }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        BtcKutu("YZ isabeti", isabet(d.optJSONObject("yz")), Modifier.weight(1f))
        BtcKutu("Göstergeler", isabet(d.optJSONObject("topluluk")), Modifier.weight(1f))
        BtcKutu("Basit kural", isabet(d.optJSONObject("kural")), Modifier.weight(1f))
    }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        BtcKutu("Haber/sosyal", isabet(d.optJSONObject("haber")), Modifier.weight(1f))
        BtcKutu("Uzman trader'lar", isabet(d.optJSONObject("uzman")), Modifier.weight(1f))
    }
    d.optJSONObject("son_gecerli")?.let { t ->
        val yon = when (t.str("yon")) { "YUKARI" -> "▲ yukarı"; "ASAGI" -> "▼ aşağı"; else -> "◆ belirsiz" }
        Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(Nx.Yuzey2).padding(10.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Text("YZ'nin son yorumu (yalnızca gölge): $yon · güven %${t.optInt("guven")} · 4 saat", color = Nx.Metin, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
            if (t.str("gerekce").isNotEmpty()) Text(t.str("gerekce"), color = Nx.Soluk, fontSize = 11.5.sp)
        }
    }
    d.optJSONObject("duygu_son")?.let { du ->
        val parca = mutableListOf<String>()
        if (!du.isNull("korku_acgozluluk")) parca += "Korku-Açgözlülük ${du.optInt("korku_acgozluluk")}"
        if (!du.isNull("fonlama_pct")) parca += "fonlama %" + String.format(Locale("tr"), "%.4f", du.optDouble("fonlama_pct"))
        if (!du.isNull("uzman_long")) parca += "uzmanlar ${du.optInt("uzman_long")} long / ${du.optInt("uzman_short")} short"
        if (parca.isNotEmpty()) Text(parca.joinToString(" · "), color = Nx.Soluk, fontSize = 11.5.sp)
        if (du.str("haber_ozet").isNotEmpty()) Text("Haber (${du.optInt("haber_duygu")}): ${du.str("haber_ozet")}", color = Nx.Metin, fontSize = 11.5.sp)
    }
    Text("İsabet, 4 saat sonra gerçekleşen yönle ölçülür. Geçmiş sınamada kanıtlanmayan kaynağın oyu yoktur.", color = Nx.Soluk, fontSize = 11.sp)
}

@Composable
private fun BtcGunluk(v2: JSONObject) {
    val g = v2.optJSONArray("gunluk")
    if (g == null || g.length() == 0) { BilgiKutusu("Karar günlüğü ilk günlük karardan sonra dolar."); return }
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(Nx.Yuzey2).padding(12.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
        Text("🗒 Karar günlüğü", color = Nx.Metin, fontSize = 13.5.sp, fontWeight = FontWeight.Bold)
        for (i in 0 until g.length()) {
            val x = g.getJSONObject(i)
            val once = (x.optDouble("onceki", 0.0) * 100).roundToInt(); val sonra = (x.optDouble("sonra", 0.0) * 100).roundToInt()
            val k = x.str("karar")
            Column {
                Text(x.str("gun").drop(5).replace("-", ".") + " · " + (if (k == "bekle") "%$sonra korundu" else "%$once → %$sonra") + " · ${x.optInt("oy")}/6 oy",
                     color = if (k == "al") Nx.Nane else if (k == "sat") Nx.Kirmizi else Color(0xFFD9D4F5), fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                Text(x.str("neden"), color = Nx.Soluk, fontSize = 11.sp)
            }
        }
    }
}

@Composable
private fun BtcKutu(baslik: String, deger: String, mod: Modifier, renk: Color = Nx.Metin) {
    Column(mod.clip(RoundedCornerShape(14.dp)).background(Nx.Yuzey2).padding(horizontal = 10.dp, vertical = 8.dp)) {
        Text(baslik, color = Nx.Soluk, fontSize = 11.sp, maxLines = 1)
        Text(deger, color = renk, fontSize = 14.sp, fontWeight = FontWeight.Bold, maxLines = 1)
    }
}
