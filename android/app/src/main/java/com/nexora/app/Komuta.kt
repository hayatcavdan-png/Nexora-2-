package com.nexora.app

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject
import java.util.Locale
import kotlin.math.abs
import kotlin.math.roundToInt

/*
 * 5.37 · Ana ekran (tasarım 2, sahip onaylı 01.12.2026): NEXO kartı ve "Bana bir şey sor" kaldırıldı; yerine NEXO'nun
 * canlı yorum yaptığı "Canlı Komuta" paneli ve alttaki BTC kartının yerine "Haftanın nabzı". Veri: GET /komuta (Veri.komuta).
 * BTC ayrıntısı paneldeki BTC halkasından açılır (BtcDetayEkrani).
 */

private val TR = Locale("tr")
private fun dolar(x: Double): String = (if (x >= 0) "+" else "−") + String.format(TR, "%.2f", abs(x)) + "$"
private fun yuzdeTr(x: Double): String = (if (x >= 0) "+" else "−") + String.format(TR, "%.1f", abs(x)) + "%"
private fun hesapRengi(h: String): Color = when (h) { "SOL" -> Nx.Gok; "HL" -> Nx.Pembe; "BTC" -> Nx.Kehribar; else -> Nx.Lila }
private val KOYU = Color(0x8C0E0B1F)
private val INCE = Color(0x14FFFFFF)

private fun onceKisa(ts: Double): String {
    val sn = (System.currentTimeMillis() / 1000.0 - ts).toInt().coerceAtLeast(0)
    return when { sn < 60 -> "şimdi"; sn < 3600 -> "${sn / 60} dk"; sn < 86400 -> "${sn / 3600} sa"; else -> "${sn / 86400} g" }
}

@Composable
fun KomutaPaneli(v: Veri, git: (String) -> Unit, durdur: () -> Unit, devam: () -> Unit) {
    val k = v.komuta
    Column(Modifier.fillMaxWidth().belir().neonIsik(Nx.Lila, 26.dp).clip(RoundedCornerShape(26.dp))
        .background(Brush.linearGradient(listOf(Color(0xFF2A145C), Color(0xFF140F2E))))
        .drawBehind {
            drawCircle(Brush.radialGradient(listOf(Nx.Pembe.copy(alpha = 0.30f), Color.Transparent), Offset(size.width, 0f), size.width * 0.75f),
                       size.width * 0.75f, Offset(size.width, 0f))
            drawCircle(Brush.radialGradient(listOf(Nx.Gok.copy(alpha = 0.22f), Color.Transparent), Offset(0f, size.height), size.width * 0.7f),
                       size.width * 0.7f, Offset(0f, size.height))
        }
        .padding(14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Box(Modifier.size(30.dp).clip(RoundedCornerShape(10.dp)).background(Brush.linearGradient(listOf(Nx.Kehribar, Nx.Pembe))),
                contentAlignment = Alignment.Center) { Text("⚡", fontSize = 16.sp) }
            Text("CANLI KOMUTA", color = Nx.Metin, fontFamily = Orbitron, fontWeight = FontWeight.Black, fontSize = 15.sp,
                 letterSpacing = 2.sp, modifier = Modifier.weight(1f), maxLines = 1)
            val durdu = v.acilDurdurma
            NabizNokta(if (durdu) Nx.Kirmizi else Nx.Nane, 6.dp)
            Text(if (durdu) "durduruldu" else "${k?.optInt("calisan") ?: 0} motor çalışıyor", color = if (durdu) Nx.Kirmizi else Nx.Nane,
                 fontSize = 11.sp, fontWeight = FontWeight.Bold, maxLines = 1)
        }
        // NEXO ve canlı yorumu
        val nx = k?.optJSONObject("nexo")
        val ifade = runCatching { NexoIfade.valueOf(nx?.str("ifade") ?: "") }.getOrDefault(NexoIfade.GULUS)
        val poz = runCatching { NexoPoz.valueOf(nx?.str("poz") ?: "") }.getOrDefault(NexoPoz.SELAM)
        val balon = RoundedCornerShape(topStart = 18.dp, topEnd = 18.dp, bottomEnd = 18.dp, bottomStart = 6.dp)
        Row(verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Nexo(104.dp, ifade, poz)
            Column(Modifier.weight(1f).padding(bottom = 14.dp).clip(balon).background(Color(0xB80E0B1F))
                .border(1.5.dp, Nx.Nane.copy(alpha = 0.55f), balon).padding(horizontal = 12.dp, vertical = 10.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("NEXO", color = Nx.Metin, fontFamily = Orbitron, fontWeight = FontWeight.Black, fontSize = 12.sp, letterSpacing = 1.5.sp)
                    Text("  · canlı yorum", color = Nx.Soluk, fontSize = 11.sp)
                }
                Text(nx?.str("metin")?.ifEmpty { null } ?: if (k == null) "Sunucudan veriler geliyor…" else "Sinyalleri tartıyorum.",
                     color = Color(0xFFECEBFF), fontSize = 12.5.sp, lineHeight = 18.sp)
            }
        }
        // günün K/Z'si ve seri
        val b = k?.optJSONObject("bugun")
        val kz = b?.optDouble("kz", 0.0) ?: 0.0
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(dolar(kz), color = if (kz >= 0) Nx.Nane else Nx.Kirmizi, fontSize = 32.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron, maxLines = 1)
            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(if (v.kurucu) "bugün gerçekleşen · tüm paper hesaplar" else "bugün gerçekleşen · senin hesabın", color = Color(0xFFD9D4F5), fontSize = 12.sp)
                val seri = k?.optInt("seri") ?: 0
                if (seri >= 2) Text("🔥 $seri gün üst üste artı", color = Nx.Kehribar, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                else Text("açık pozisyonlar " + dolar(b?.optDouble("acik_kz", 0.0) ?: 0.0), color = Nx.Soluk, fontSize = 11.sp)
            }
        }
        k?.optJSONObject("zarar_siniri")?.let { z ->
            val u = z.optDouble("uzaklik_pct", 100.0).coerceIn(0.0, 100.0)
            Box(Modifier.fillMaxWidth().height(10.dp).clip(RoundedCornerShape(10.dp)).background(INCE)) {
                Box(Modifier.fillMaxWidth((u / 100.0).toFloat().coerceAtLeast(0.02f)).fillMaxHeight().clip(RoundedCornerShape(10.dp))
                    .background(Brush.horizontalGradient(listOf(Nx.Gok, Nx.Nane, Nx.Kehribar))))
            }
            Row(Modifier.fillMaxWidth()) {
                Text("Günlük zarar sınırına uzaklık", color = Nx.Soluk, fontSize = 11.sp, modifier = Modifier.weight(1f))
                Text((if (u >= 40) "güvenli · %" else "dikkat · %") + u.roundToInt(), color = if (u >= 40) Nx.Nane else Nx.Kirmizi,
                     fontSize = 11.sp, fontWeight = FontWeight.Bold)
            }
        }
        // motor halkaları
        val m = k?.optJSONArray("motorlar")
        if (m != null && m.length() > 0) Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            for (i in 0 until m.length()) MotorKutusu(m.getJSONObject(i), Modifier.weight(1f).fillMaxHeight()) { kod ->
                git(when (kod) { "btc" -> "btc"; "hl" -> "hlana"; else -> "islemler" })
            }
        }
        // son hareketler akışı
        val akis = k?.optJSONArray("akis")
        if (akis != null && akis.length() > 0) Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(KOYU)
            .border(1.dp, INCE, RoundedCornerShape(16.dp)).padding(horizontal = 10.dp, vertical = 4.dp)) {
            for (i in 0 until minOf(3, akis.length())) {
                val a = akis.getJSONObject(i); val h = a.str("hesap")
                Row(Modifier.fillMaxWidth().padding(vertical = 5.dp), verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(onceKisa(a.optDouble("ts", 0.0)), color = Color(0xFF8C87AA), fontSize = 11.sp, modifier = Modifier.width(40.dp))
                    Text(h, color = Color(0xFF120A1F), fontSize = 10.sp, fontWeight = FontWeight.ExtraBold,
                         modifier = Modifier.clip(RoundedCornerShape(20.dp)).background(hesapRengi(h)).padding(horizontal = 7.dp, vertical = 2.dp))
                    Text(a.str("metin"), color = Nx.Metin, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                    val deger = a.dbl("pct") ?: a.dbl("kz")
                    Text(when { a.dbl("pct") != null -> yuzdeTr(a.dbl("pct")!!); a.dbl("kz") != null -> dolar(a.dbl("kz")!!); h == "BTC" -> "—"; else -> "açık" },
                         color = when { deger == null -> Nx.Soluk; deger >= 0 -> Nx.Nane; else -> Nx.Kirmizi }, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                }
            }
        }
        // hızlı eylemler
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (v.kurucu) {
                if (v.acilDurdurma) EylemDugmesi("▶ Devam", Modifier.weight(1f), Nx.Nane) { devam() }
                else EylemDugmesi("■ Acil durdur", Modifier.weight(1f), Nx.Kirmizi) { durdur() }
            }
            EylemDugmesi("İşlemler", Modifier.weight(1f)) { git("islemler") }
            EylemDugmesi(if (v.kurucu) "Trader'lar" else "Cüzdanlar", Modifier.weight(1f)) { git(if (v.kurucu) "hlana" else "cuzdanlar") }
        }
    }
}

@Composable
private fun EylemDugmesi(metin: String, mod: Modifier, renk: Color? = null, tikla: () -> Unit) {
    val sekil = RoundedCornerShape(14.dp)
    Box(mod.clip(sekil).background(renk?.copy(alpha = 0.18f) ?: Color(0x12FFFFFF)).border(1.dp, renk?.copy(alpha = 0.6f) ?: Color(0x1AFFFFFF), sekil)
        .tiklaZipla(tikla = tikla).padding(vertical = 10.dp, horizontal = 4.dp), contentAlignment = Alignment.Center) {
        Text(metin, color = if (renk == null) Nx.Metin else renk, fontSize = 12.sp, fontWeight = FontWeight.Bold, maxLines = 1)
    }
}

@Composable
private fun MotorKutusu(m: JSONObject, mod: Modifier, tikla: (String) -> Unit) {
    val kod = m.str("kod")
    val renk = when (kod) { "hl" -> Nx.Pembe; "btc" -> Nx.Kehribar; else -> Nx.Gok }
    val btc = kod == "btc"
    val oran: Float; val merkez: String; val alt: String
    if (btc) {
        val mz = m.dbl("maruziyet")
        oran = (mz ?: 0.0).toFloat(); merkez = if (mz == null) "—" else "%" + (mz * 100).roundToInt()
        alt = (m.dbl("kz_pct")?.let { yuzdeTr(it) } ?: "—") + " · tut " + (m.dbl("tut_pct")?.let { yuzdeTr(it) } ?: "—")
    } else {
        val a = m.optInt("acik"); val kap = m.optInt("kapasite", 0)
        oran = if (kap > 0) a.toFloat() / kap else 0f; merkez = if (kap > 0) "$a/$kap" else "$a"
        alt = dolar(m.optDouble("bugun", 0.0)) + " bugün"
    }
    val sekil = RoundedCornerShape(18.dp)
    Column(mod.clip(sekil).background(KOYU).border(1.dp, if (btc) renk.copy(alpha = 0.5f) else INCE, sekil).clickable { tikla(kod) }
        .padding(vertical = 10.dp, horizontal = 6.dp), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(3.dp)) {
        PuanHalkasi(oran, renk, 58.dp) { Text(merkez, color = Nx.Metin, fontSize = 13.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron, maxLines = 1) }
        Text(m.str("ad"), color = renk, fontSize = 11.5.sp, fontWeight = FontWeight.Bold, maxLines = 1)
        Text(alt, color = Nx.Soluk, fontSize = 10.sp, maxLines = 2, textAlign = TextAlign.Center, lineHeight = 13.sp)
        if (m.str("durum") == "durduruldu") Text("durduruldu", color = Nx.Kirmizi, fontSize = 10.sp, fontWeight = FontWeight.Bold)
        if (btc) Text("Detay ›", color = Nx.Kehribar, fontSize = 10.sp, fontWeight = FontWeight.ExtraBold)
    }
}

/** Haftanın nabzı: son 7 günün gerçekleşen K/Z'si, haftanın öne çıkanları, bugünün sinyal hunisi. */
@Composable
fun HaftaNabziKarti(v: Veri) {
    val h = v.komuta?.optJSONObject("hafta") ?: return
    Column(Modifier.fillMaxWidth().belir().neonIsik(Nx.Gok, 24.dp).clip(RoundedCornerShape(24.dp))
        .background(Brush.linearGradient(listOf(Color(0xFF1B1640), Color(0xFF14112B)))).padding(15.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("📊", fontSize = 18.sp)
            Column(Modifier.weight(1f)) {
                Text("Haftanın nabzı", color = Nx.Metin, fontSize = 15.sp, fontWeight = FontWeight.Black)
                Text(if (v.kurucu) "tüm paper hesaplar · son 7 gün" else "senin hesabın · son 7 gün", color = Nx.Soluk, fontSize = 11.sp)
            }
            Column(horizontalAlignment = Alignment.End) {
                val t = h.optDouble("toplam", 0.0)
                Text(dolar(t), color = if (t >= 0) Nx.Nane else Nx.Kirmizi, fontSize = 19.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron)
                Text("${h.optInt("arti_gun")}/7 gün artı", color = Nx.Soluk, fontSize = 10.5.sp)
            }
        }
        val g = h.optJSONArray("gunler")
        if (g != null && g.length() > 0) {
            val enBuyuk = (0 until g.length()).maxOf { abs(g.getJSONObject(it).optDouble("kz", 0.0)) }.coerceAtLeast(0.01)
            Row(Modifier.fillMaxWidth().height(100.dp), horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.Bottom) {
                for (i in 0 until g.length()) {
                    val x = g.getJSONObject(i); val kz = x.optDouble("kz", 0.0); val bugun = x.str("gun") == "Bugün"
                    Column(Modifier.weight(1f).fillMaxHeight(), horizontalAlignment = Alignment.CenterHorizontally,
                           verticalArrangement = Arrangement.spacedBy(4.dp, Alignment.Bottom)) {
                        Text(if (abs(kz) < 0.005) "0" else (if (kz > 0) "+" else "−") + String.format(TR, "%.1f", abs(kz)),
                             color = if (kz > 0.004) Nx.Nane else if (kz < -0.004) Nx.Kirmizi else Nx.Soluk, fontSize = 9.5.sp, fontWeight = FontWeight.ExtraBold, maxLines = 1)
                        val boy = (6.0 + 56.0 * abs(kz) / enBuyuk).toFloat()
                        Box(Modifier.fillMaxWidth().height(boy.dp).clip(RoundedCornerShape(9.dp)).background(Brush.verticalGradient(
                            when { bugun -> listOf(Nx.Gok, Nx.Nane); kz >= 0 -> listOf(Nx.Nane, Color(0xFF1F9A55)); else -> listOf(Nx.Kirmizi, Color(0xFF9B3A4A)) })))
                        Text(x.str("gun"), color = if (bugun) Nx.Gok else Nx.Soluk, fontSize = 10.sp, maxLines = 1,
                             fontWeight = if (bugun) FontWeight.ExtraBold else FontWeight.Normal)
                    }
                }
            }
        }
        val ei = h.optJSONObject("en_iyi_islem"); val et = h.optJSONObject("en_iyi_trader"); val dk = h.optJSONObject("dikkat")
        Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(7.dp)) {
            YildizKutu("EN İYİ İŞLEM", ei?.str("ad") ?: "—", ei?.let { yuzdeTr(it.optDouble("pct")) } ?: "henüz yok", Nx.Nane, Modifier.weight(1f).fillMaxHeight())
            YildizKutu("EN İYİ TRADER", et?.str("ad") ?: "—", et?.let { it.str("hesap") + " " + dolar(it.optDouble("kz")) } ?: "henüz yok", Nx.Nane,
                       Modifier.weight(1f).fillMaxHeight(), mono = true)
            YildizKutu("DİKKAT", dk?.str("ad") ?: "yok", dk?.let { yuzdeTr(it.optDouble("pct")) + " açık" } ?: "zararda açık yok",
                       if (dk != null) Nx.Kehribar else Nx.Soluk, Modifier.weight(1f).fillMaxHeight(), vurgu = dk != null)
        }
        v.komuta?.optJSONObject("huni")?.let { hn ->
            val gelen = hn.optInt("gelen")
            Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(Color(0x990E0B1F)).border(1.dp, INCE, RoundedCornerShape(14.dp))
                .padding(horizontal = 11.dp, vertical = 10.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text("BUGÜNÜN SİNYAL HUNİSİ", color = Nx.Soluk, fontSize = 11.sp, fontWeight = FontWeight.Bold, letterSpacing = 0.4.sp)
                HuniSatiri("Gelen sinyal", gelen, gelen, Brush.horizontalGradient(listOf(Nx.Lila, Nx.Menekse)))
                HuniSatiri("Güvenlik + likidite", hn.optInt("guvenlik"), gelen, Brush.horizontalGradient(listOf(Nx.Gok, Nx.Mavi)))
                HuniSatiri("Kopyalanan", hn.optInt("kopyalanan"), gelen, Brush.horizontalGradient(listOf(Nx.Nane, Nx.Nane)))
            }
        }
    }
}

@Composable
private fun HuniSatiri(ad: String, n: Int, toplam: Int, renk: Brush) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(ad, color = Color(0xFFD9D4F5), fontSize = 11.sp, modifier = Modifier.width(118.dp), maxLines = 1)
        Box(Modifier.weight(1f).height(12.dp)) {
            val oran = if (toplam > 0) (n.toFloat() / toplam).coerceIn(0.04f, 1f) else 0.04f
            Box(Modifier.fillMaxWidth(oran).fillMaxHeight().clip(RoundedCornerShape(7.dp)).background(renk))
        }
        Text("$n", color = Nx.Metin, fontSize = 11.5.sp, fontWeight = FontWeight.Bold, modifier = Modifier.width(32.dp), textAlign = TextAlign.End)
    }
}

@Composable
private fun YildizKutu(baslik: String, ad: String, alt: String, renk: Color, mod: Modifier, mono: Boolean = false, vurgu: Boolean = false) {
    val sekil = RoundedCornerShape(14.dp)
    Column(mod.clip(sekil).background(Color(0x990E0B1F)).border(1.dp, if (vurgu) Nx.Kehribar.copy(alpha = 0.45f) else INCE, sekil)
        .padding(horizontal = 8.dp, vertical = 9.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(baslik, color = Nx.Soluk, fontSize = 9.5.sp, letterSpacing = 0.4.sp, maxLines = 1)
        Text(ad, color = Nx.Metin, fontSize = if (mono) 11.5.sp else 13.sp, fontWeight = FontWeight.Bold,
             fontFamily = if (mono) FontFamily.Monospace else null, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Text(alt, color = renk, fontSize = 10.5.sp, fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}
