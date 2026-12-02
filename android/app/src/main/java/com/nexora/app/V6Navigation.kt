package com.nexora.app

import androidx.compose.foundation.Canvas
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

@Composable
fun V6AltMenu(secili: String, admin: Boolean, sec: (String) -> Unit) {
    val tabs = if (admin) listOf("yonetici" to "Kontrol", "yon_gruplar" to "Gruplar", "yon_ai" to "NEXORA AI", "rapor" to "Raporlar", "yon_ayar" to "Ayarlar")
        else listOf("ana" to "Ana Sayfa", "gruplar" to "Gruplar", "ai" to "NEXORA AI", "islemler" to "İşlemler", "profil" to "Profil")
    val active = when (secili) {
        "hl", "btc", "yon_btc", "portfoy" -> "yon_gruplar"
        "kesfet", "takip" -> "yon_ai"
        "sistem", "bot", "yol", "hazir", "karne", "yon_ayarlar" -> "yon_ayar"
        else -> secili
    }
    Column(Modifier.fillMaxWidth().background(Nx.Zemin).navigationBarsPadding()) {
        Box(Modifier.fillMaxWidth().height(1.dp).background(Nx.KenarParlak))
        Row(Modifier.fillMaxWidth().padding(horizontal = 4.dp, vertical = 6.dp)) {
            tabs.forEachIndexed { index, (id, label) ->
                val selected = active == id
                val color = if (selected || index == 2) Nx.Gok else Nx.Soluk
                val shape = RoundedCornerShape(16.dp)
                Column(Modifier.weight(1f).heightIn(min = 64.dp).tiklaZipla { sec(id) },
                    horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Box(Modifier.size(if (index == 2) 42.dp else 36.dp).clip(shape)
                        .background(Brush.linearGradient(if (selected || index == 2) listOf(Nx.Menekse, Nx.Yuzey2) else listOf(Nx.Yuzey, Nx.Yuzey)))
                        .border(1.dp, color.copy(alpha = if (selected || index == 2) .8f else .15f), shape),
                        contentAlignment = Alignment.Center) {
                        when (index) {
                            0 -> Icon(Icons.Filled.Home, null, tint = color)
                            1 -> IkonCuzdan(color)
                            2 -> Text("N", color = color, fontSize = 24.sp, fontWeight = FontWeight.Black)
                            3 -> IkonAkis(color)
                            else -> Icon(if (admin) Icons.Filled.Settings else Icons.Filled.AccountCircle, null, tint = color)
                        }
                    }
                    Text(label, color = color, fontSize = 10.sp, textAlign = TextAlign.Center, maxLines = 1)
                }
            }
        }
    }
}

@Composable
fun V6Gruplar(v: Veri, admin: Boolean, git: (String) -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Baslik("İşlem Grupları", "Bağımsız paper işlem merkezleri")
        val motors = v.komuta?.optJSONArray("motorlar")
        if (admin && v.kurucu) V6SermayeRisk(v)
        listOf(Triple("solana", "Solana", Nx.Lila), Triple("hl", "Hyperliquid", Nx.Nane), Triple("btc", "BTC", Nx.Kehribar)).forEach { (code, name, color) ->
            val data = motors?.let { arr -> (0 until arr.length()).mapNotNull { arr.optJSONObject(it) }.firstOrNull { it.optString("kod") == code } }
            NeonKart(Modifier.fillMaxWidth(), dolgu = Brush.linearGradient(listOf(color.copy(alpha = .13f), Nx.Yuzey))) {
                Text(name, color = color, fontSize = 22.sp, fontWeight = FontWeight.Bold)
                if ((admin && v.kurucu) || (code == "solana" && !v.kurucu)) {
                    Satir("Paper değer", data?.optDouble("varlik")?.takeIf { it.isFinite() }?.let { "$" + usd(it) } ?: "—")
                    Satir("Günlük K/Z", data?.optDouble("bugun")?.takeIf { it.isFinite() }?.let { isaretli(it) } ?: "—")
                    val acik = data?.optDouble("acik")?.takeIf { it.isFinite() && it >= 0 }?.toInt()
                    val kapasite = data?.optDouble("kapasite")?.takeIf { it.isFinite() && it > 0 }?.toInt()
                    Satir("Açık pozisyon", acik?.let { if (kapasite != null) "$it / $kapasite" else it.toString() } ?: "—")
                    if (acik != null && kapasite != null) V6Cubuk((acik.toFloat() / kapasite).coerceIn(0f, 1f), color)
                    Satir("Durum", data?.optString("durum")?.takeIf { it.isNotBlank() } ?: "Veri bekleniyor")
                    data?.dbl("veri_ts")?.let { Satir("Son ölçüm", onceMetni(it)) }
                } else if (!v.kurucu) Text("Yönetici erişimi", color = Nx.Soluk)
                if (v.kurucu || code == "solana") Button(onClick = {
                    git(when (code) { "solana" -> if (v.kurucu) "portfoy" else "islemler"; "hl" -> "hl"; else -> "yon_btc" })
                }, colors = NxButonRenk()) { Text("İşlem merkezi") }
            }
        }
    }
}

@Composable
fun V6Ai(v: Veri, admin: Boolean, git: (String) -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        NeonKart(Modifier.fillMaxWidth(), kenar = Nx.KenarParlak, dolgu = Nx.DolguMor) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Baslik("NEXORA AI", "Analiz ve keşif merkezi")
                    CanliHap(v) { git(if (admin && v.kurucu) "sistem" else "profil") }
                }
                Nexo(90.dp, NexoIfade.DUSUN, NexoPoz.SERBEST)
            }
        }
        if (admin && v.kurucu) {
            val huni = v.komuta?.optJSONObject("huni")
            NeonKart(Modifier.fillMaxWidth()) {
                Baslik("Sinyal akışı", "Sunucunun bildirdiği günlük ölçümler")
                val gelen = huni?.optDouble("gelen")?.takeIf { it.isFinite() && it >= 0 }
                listOf("gelen" to "Gelen sinyal", "guvenlik" to "Güvenlikten geçen", "kopyalanan" to "Kopyalanan").forEachIndexed { i, (kod, ad) ->
                    val n = huni?.optDouble(kod)?.takeIf { it.isFinite() && it >= 0 }
                    val renk = listOf(Nx.Lila, Nx.Gok, Nx.Nane)[i]
                    Satir(ad, n?.toInt()?.toString() ?: "—", renk)
                    if (n != null && gelen != null && gelen > 0) V6Cubuk((n / gelen).toFloat(), renk)
                }
                if (huni == null) Text("Sinyal verisi bekleniyor.", color = Nx.Soluk, fontSize = 12.sp)
            }
            V6AnalizModul("Cüzdan keşfi", "Takip listesi ve aktif trader'lar", Nx.Lila) { git("takip") }
            V6AnalizModul("Trader DNA ve token radar", "Mevcut keşif laboratuvarı", Nx.Gok) { git("kesfet") }
            V6AnalizModul("Bot sinyalleri", "Sinyal geçmişi ve risk kontrolleri", Nx.Nane) { git("bot") }
            V6AnalizModul("AI sistem teşhisi", "Sunucu analiz raporu ve tutarlılık", Nx.Pembe) { git("rapor") }
            V6AnalizModul("Performans karnesi", "Gerçekleşen paper sonuçları", Nx.Kehribar) { git("karne") }
        } else {
            V6AnalizModul("Kopya cüzdanlar", "Trader karneleri ve takip sonuçları", Nx.Gok) { git("cuzdanlar") }
            V6AnalizModul("İşlem geçmişi", "Kendi paper işlemleriniz", Nx.Lila) { git("islemler") }
            Text("Yönetici analizleri bu görünümde paylaşılmaz.", color = Nx.Soluk, fontSize = 12.sp)
        }
    }
}

@Composable
private fun V6AnalizModul(ad: String, alt: String, renk: Color, git: () -> Unit) {
    NeonKart(Modifier.fillMaxWidth().tiklaZipla { git() }, kenar = Brush.linearGradient(listOf(renk.copy(alpha = .8f), Nx.Cizgi))) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Box(Modifier.size(40.dp).clip(RoundedCornerShape(12.dp)).background(renk.copy(alpha = .15f)), contentAlignment = Alignment.Center) {
                IkonAkis(renk)
            }
            Column(Modifier.weight(1f)) {
                Text(ad, color = Nx.Metin, fontWeight = FontWeight.Bold, fontSize = 16.sp)
                Text(alt, color = Nx.Soluk, fontSize = 12.sp)
            }
            Text("›", color = renk, fontSize = 28.sp)
        }
    }
}

@Composable
fun V6Yonetim(git: (String) -> Unit) {
    NeonKart(Modifier.fillMaxWidth()) {
        Baslik("Yönetim Merkezi")
        listOf("bot" to "Bot ve risk yönetimi", "sistem" to "Sistem sağlığı", "yol" to "Geliştirme aşamaları", "karne" to "Performans karnesi", "yon_ayarlar" to "Uygulama ayarları").forEach { (id, label) ->
            Button(onClick = { git(id) }, modifier = Modifier.fillMaxWidth(), colors = NxGriButon()) { Text(label) }
        }
    }
}


@Composable
private fun V6Cubuk(pay: Float, renk: Color) {
    Box(Modifier.fillMaxWidth().height(7.dp).clip(RoundedCornerShape(50)).background(Nx.Cizgi)) {
        Box(Modifier.fillMaxWidth(pay.coerceIn(0f, 1f)).fillMaxHeight().background(renk))
    }
}

@Composable
private fun V6SermayeRisk(v: Veri) {
    val arr = v.komuta?.optJSONArray("motorlar")
    val gruplar = listOf(Triple("solana", "Solana", Nx.Lila), Triple("hl", "Hyperliquid", Nx.Nane), Triple("btc", "BTC", Nx.Kehribar))
    val degerler = gruplar.map { (kod, _, _) ->
        arr?.let { a -> (0 until a.length()).mapNotNull { a.optJSONObject(it) }.firstOrNull { it.optString("kod") == kod } }
            ?.optDouble("varlik")?.takeIf { it.isFinite() && it >= 0 }
    }
    val tam = degerler.all { it != null }
    val toplam = degerler.filterNotNull().sum()
    NeonKart(Modifier.fillMaxWidth()) {
        Baslik("Sermaye dağılımı", "Paper portföy değeri · USD")
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
            Box(Modifier.size(116.dp), contentAlignment = Alignment.Center) {
                Canvas(Modifier.fillMaxSize().padding(8.dp)) {
                    val w = 12.dp.toPx()
                    drawCircle(Nx.Cizgi, radius = size.minDimension / 2 - w / 2, style = Stroke(w))
                    if (tam && toplam > 0) {
                        var start = -90f
                        degerler.forEachIndexed { i, d ->
                            val sweep = ((d ?: 0.0) / toplam * 360).toFloat()
                            if (sweep > 0) drawArc(gruplar[i].third, start, sweep, false, Offset(w/2,w/2), Size(size.width-w,size.height-w), style = Stroke(w))
                            start += sweep
                        }
                    }
                }
                Text(if (tam) "$" + usd(toplam) else "—", color = Nx.Metin, fontSize = 14.sp, fontWeight = FontWeight.Bold)
            }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                gruplar.forEachIndexed { i, (_, ad, renk) ->
                    Satir(ad, degerler[i]?.let { "$" + usd(it) } ?: "—", renk)
                }
            }
        }
        if (!tam) Text("Tüm grup değerleri gelmeden dağılım oranı hesaplanmaz.", color = Nx.Soluk, fontSize = 12.sp)
    }
    val pay = v.komuta?.optJSONObject("zarar_siniri")?.optDouble("uzaklik_pct")?.takeIf { it.isFinite() && it in 0.0..100.0 }
    val renk = when { pay == null -> Nx.Soluk; pay < 25 -> Nx.Kirmizi; pay < 50 -> Nx.Kehribar; else -> Nx.Nane }
    NeonKart(Modifier.fillMaxWidth()) {
        Baslik("Zarar sınırı", "Günlük limite kalan güvenlik payı")
        Box(Modifier.fillMaxWidth().height(100.dp), contentAlignment = Alignment.BottomCenter) {
            Canvas(Modifier.size(180.dp, 96.dp)) {
                val w = 12.dp.toPx()
                val d = minOf(size.width - w, (size.height - w) * 2)
                val pos = Offset((size.width-d)/2,w/2)
                drawArc(Nx.Cizgi, 180f, 180f, false, pos, Size(d,d), style = Stroke(w, cap = StrokeCap.Round))
                if (pay != null && pay > 0) drawArc(renk, 180f, (pay*1.8).toFloat(), false, pos, Size(d,d), style = Stroke(w, cap = StrokeCap.Round))
            }
            Text(pay?.let { yuzde(it) } ?: "—", color = renk, fontSize = 26.sp, fontWeight = FontWeight.Bold)
        }
        Text(if (pay == null) "Risk verisi bekleniyor" else "Sunucunun bildirdiği günlük zarar sınırı payı; genel risk puanı değildir.", color = Nx.Soluk, fontSize = 12.sp)
    }
}
