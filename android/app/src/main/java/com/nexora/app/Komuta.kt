package com.nexora.app

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.runtime.Composable
import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.abs
import kotlin.math.roundToInt

/*
 * 5.37 · Ana ekran "Kokpit" (yön B, sahip seçimi 01.12.2026: "mevcut renkler ve şeritler korunsun").
 * Uygulamanın renkleri (Nx), neon kenarlar, üst başlık ve alt menü aynen kalır; düzen komuta ekranı gibidir:
 * ortada hologram NEXO ve köşe göstergeleri, NEXO'nun canlı yorumu, motor kadranları, sinyal hunisi, günlük akış, eylemler.
 * Veri: GET /komuta (Veri.komuta). BTC kadranı BTC Motoru ekranını, Hyperliquid kadranı Trader Laboratuvarı'nı açar.
 */

private val TR = Locale("tr")
private val MONO = FontFamily.Monospace
private fun dolar(x: Double): String = (if (x >= 0) "+" else "−") + String.format(TR, "%.2f", abs(x)) + "$"
private fun yuzdeTr(x: Double): String = (if (x >= 0) "+" else "−") + String.format(TR, "%.1f", abs(x)) + "%"
private fun bakiye(x: Double?): String = if (x == null) "—" else "$" + String.format(TR, "%.2f", x)
private fun hesapRengi(h: String): Color = when (h) { "SOL" -> Nx.Gok; "HL" -> Nx.Pembe; "BTC" -> Nx.Kehribar; else -> Nx.Lila }

/** Köşeli kokpit paneli: koyu yüzey, ince camgöbeği kenar, sol üst ve sağ alt köşede parlak yay. */
fun Modifier.koseli(kose: Dp = 14.dp): Modifier = this
    .clip(RoundedCornerShape(kose))
    .background(Color(0xD115122B))
    .border(1.dp, Nx.Gok.copy(alpha = 0.25f), RoundedCornerShape(kose))
    .drawWithContent {
        drawContent()
        val s = 2.dp.toPx(); val r = kose.toPx(); val st = Stroke(s, cap = StrokeCap.Round)
        drawArc(Nx.Gok, 180f, 90f, false, Offset(s / 2, s / 2), Size(2 * r, 2 * r), style = st)
        drawArc(Nx.Gok, 0f, 90f, false, Offset(size.width - 2 * r - s / 2, size.height - 2 * r - s / 2), Size(2 * r, 2 * r), style = st)
    }

/** Sunucu /komuta'yı tanımıyorsa (güncellenmemiş) ya da henüz gelmediyse: elimizdeki Solana verisinden AYNI düzende kokpit verisi.
 *  Bugün/hafta gerçekleşen K/Z, seri, zarar sınırına uzaklık (gün başı değeri değer eğrisinden), bugünün sinyal hunisi (son
 *  işlem kayıtlarından), son işlemler ve aynı rakamlarla NEXO yorumu. Kurucuda Hyperliquid ve BTC kadranları yer tutucu ("—")
 *  olarak durur; böylece ekran sunucu güncellenmeden de kokpit tasarımıyla aynı görünür. */
fun yerelKomuta(v: Veri): JSONObject {
    val c = java.util.Calendar.getInstance().apply {
        set(java.util.Calendar.HOUR_OF_DAY, 0); set(java.util.Calendar.MINUTE, 0); set(java.util.Calendar.SECOND, 0); set(java.util.Calendar.MILLISECOND, 0)
    }
    val bugunBas = c.timeInMillis / 1000.0
    val satis = v.islemler.filter { it.karar == "KOPYALANDI" && it.yon == "sell" }
    val bugun = satis.filter { it.ts >= bugunBas }.sumOf { it.kz }
    val hafta = satis.filter { it.ts >= bugunBas - 6 * 86400 }.sumOf { it.kz }
    var seri = 0
    var g = if (bugun > 0) bugunBas else bugunBas - 86400
    while (seri < 30) {
        val gun = g
        if (satis.filter { it.ts >= gun && it.ts < gun + 86400 }.sumOf { it.kz } > 0) { seri++; g -= 86400 } else break
    }
    val gunBasi = degerAni(v.gecmis, bugunBas, v.baslangic)
    val limit = v.ayarlar.optDouble("daily_loss_pct", 0.05).takeIf { it > 0 } ?: 0.05
    val kayip = if (gunBasi > 0) ((gunBasi - v.toplam) / gunBasi).coerceAtLeast(0.0) else 0.0
    val uzaklik = 100.0 * (1 - (kayip / limit).coerceAtMost(1.0))
    val erken = listOf("token ", "likidite", "fiyat etkisi", "al-sat kaybı", "geri satış teklifi", "teklif tutarsız", "alış teklifi yok",
                       "sinyal bayat", "model olasılığı")
    val sin = v.islemler.filter { it.yon == "buy" && it.ts >= bugunBas && it.neden != "cüzdan yalnızca izleniyor" }
    val erkenRed = sin.count { it.karar != "KOPYALANDI" && erken.any { e -> it.neden.startsWith(e) } }
    val acik = v.pozisyonlar.size; val kap = v.ayarlar.optInt("max_positions", 8)
    val son = v.islemler.firstOrNull { it.karar == "KOPYALANDI" }
    val durdu = v.acilDurdurma
    val metin = if (durdu) "Acil durdurma açık: yeni alım yapmıyorum. Açık pozisyonlar yerinde, başlatınca nöbete dönerim." else buildString {
        append(when { bugun > 0.004 -> "Bugün ${dolar(bugun)} öndeyiz!"; bugun < -0.004 -> "Bugün ${dolar(bugun)} gerideyiz; risk sınırları devrede."
                      else -> "Bugün henüz kapanan işlem yok." })
        append(" $acik/$kap pozisyon açık.")
        if (son != null) append(" Son: " + son.sembol.ifEmpty { kisa(son.token) } + if (son.yon == "sell") " satıldı." else " alındı.")
        if (seri >= 2) append(" $seri gündür artıdayız.")
    }
    val ifade = when { durdu -> "UYKU"; bugun > 0.004 -> "SEVINC"; bugun < -0.004 -> "ENDISE"; else -> "GULUS" }
    val akis = JSONArray()
    v.islemler.filter { it.karar == "KOPYALANDI" }.take(5).forEach { i ->
        val o = JSONObject().put("ts", i.ts).put("hesap", "SOL")
            .put("metin", i.sembol.ifEmpty { kisa(i.token) } + if (i.yon == "sell") " satıldı" else " alındı")
        if (i.yon == "sell") o.put("kz", i.kz)
        akis.put(o)
    }
    val motorlar = JSONArray().put(JSONObject().put("kod", "solana").put("ad", "Solana").put("acik", acik).put("kapasite", kap)
        .put("bugun", bugun).put("varlik", v.toplam).put("durum", if (durdu) "durduruldu" else "çalışıyor"))
    if (v.kurucu) {
        motorlar.put(JSONObject().put("kod", "hl").put("ad", "Hyperliquid").put("yok", true))
        motorlar.put(JSONObject().put("kod", "btc").put("ad", "BTC").put("yok", true))
    }
    val k = JSONObject().put("yerel", true).put("bugun", JSONObject().put("kz", bugun)).put("seri", seri)
        .put("hafta", JSONObject().put("toplam", hafta)).put("motorlar", motorlar)
        .put("calisan", if (durdu) 0 else 1).put("akis", akis)
        .put("huni", JSONObject().put("gelen", sin.size).put("guvenlik", sin.size - erkenRed).put("kopyalanan", sin.count { it.karar == "KOPYALANDI" }))
        .put("nexo", JSONObject().put("metin", metin).put("ifade", ifade).put("poz", if (bugun > 0.004) "SEVINC" else "SELAM"))
    if (v.gecmis.isNotEmpty()) k.put("zarar_siniri", JSONObject().put("uzaklik_pct", uzaklik).put("limit_pct", 100 * limit))
    return k
}

private fun kk(v: Veri): JSONObject = v.komuta ?: yerelKomuta(v)

@Composable
private fun KpEtiket(metin: String, renk: Color = Nx.Soluk) {
    Text(metin, color = renk, fontFamily = MONO, fontSize = 10.sp, letterSpacing = 1.6.sp, maxLines = 1)
}

fun LazyListScope.kokpit(v: Veri, git: (String) -> Unit, durdur: () -> Unit, devam: () -> Unit) {
    item(key = "kp_holo") { HologramPaneli(v) }
    item(key = "kp_nexo") {
        val metin = kk(v).optJSONObject("nexo")?.str("metin")?.ifEmpty { null } ?: "Sinyalleri tartıyorum."
        Column(Modifier.fillMaxWidth().belir().koseli().padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            KpEtiket("NEXO ›", Nx.Nane)
            Text(metin, color = Nx.Metin, fontFamily = MONO, fontSize = 12.sp, lineHeight = 18.sp)
        }
    }
    item(key = "kp_kadran") {
        val m = kk(v).optJSONArray("motorlar")
        if (m != null && m.length() > 0) Row(Modifier.fillMaxWidth().belir().koseli().padding(horizontal = 8.dp, vertical = 12.dp),
                                              horizontalArrangement = Arrangement.spacedBy(6.dp, Alignment.CenterHorizontally)) {
            for (i in 0 until m.length()) {
                val x = m.getJSONObject(i)
                Kadran(x, if (m.length() > 1) Modifier.weight(1f) else Modifier.width(140.dp)) { kod ->
                    git(when (kod) { "btc" -> "btc"; "hl" -> "hlana"; else -> "islemler" })
                }
            }
        }
    }
    item(key = "kp_huni") {
        kk(v).optJSONObject("huni")?.let { h ->
            Column(Modifier.fillMaxWidth().belir().koseli().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                KpEtiket("SİNYAL HUNİSİ · BUGÜN")
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                    Text("${h.optInt("gelen")} sinyal", color = Nx.Lila, fontFamily = MONO, fontSize = 12.sp, maxLines = 1)
                    Text("━▶", color = Color(0xFF4B4580), fontSize = 12.sp)
                    Text("${h.optInt("guvenlik")} güvenli", color = Nx.Gok, fontFamily = MONO, fontSize = 12.sp, maxLines = 1)
                    Text("━▶", color = Color(0xFF4B4580), fontSize = 12.sp)
                    Text("${h.optInt("kopyalanan")} KOPYA", color = Nx.Nane, fontFamily = MONO, fontSize = 12.sp, fontWeight = FontWeight.ExtraBold, maxLines = 1)
                }
            }
        }
    }
    item(key = "kp_gunluk") {
        val a = kk(v).optJSONArray("akis")
        if (a != null && a.length() > 0) Column(Modifier.fillMaxWidth().belir().koseli().padding(12.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
            KpEtiket("GÜNLÜK")
            val f = SimpleDateFormat("HH:mm", TR)
            for (i in 0 until minOf(5, a.length())) {
                val x = a.getJSONObject(i); val h = x.str("hesap")
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("[" + f.format(Date((x.optDouble("ts", 0.0) * 1000).toLong())) + "] ", color = Color(0xFFD9D4F5), fontFamily = MONO, fontSize = 11.sp)
                    Text(h.padEnd(4), color = hesapRengi(h), fontFamily = MONO, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                    Text(x.str("metin"), color = Color(0xFFD9D4F5), fontFamily = MONO, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                         modifier = Modifier.weight(1f, fill = false))
                    val pct = x.dbl("pct"); val kz = x.dbl("kz")
                    val ek = when { pct != null -> " " + yuzdeTr(pct); kz != null -> " " + dolar(kz); else -> "" }
                    if (ek.isNotEmpty()) Text(ek, color = if ((pct ?: kz)!! >= 0) Nx.Nane else Nx.Kirmizi, fontFamily = MONO, fontSize = 11.sp, maxLines = 1)
                }
            }
        }
    }
    item(key = "kp_eylem") {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (v.kurucu) {
                if (v.acilDurdurma) KokpitDugmesi("▶ DEVAM", Modifier.weight(1f), Nx.Nane) { devam() }
                else KokpitDugmesi("■ ACİL DURDUR", Modifier.weight(1f), Nx.Kirmizi) { durdur() }
            }
            KokpitDugmesi("İŞLEMLER", Modifier.weight(1f)) { git("islemler") }
            KokpitDugmesi(if (v.kurucu) "TRADER'LAR" else "CÜZDANLAR", Modifier.weight(1f)) { git(if (v.kurucu) "hlana" else "cuzdanlar") }
        }
    }
    if (v.komutaYok && v.kurucu) item(key = "kp_eski") {          // tek satır: sunucu güncellenince HL/BTC kadranları dolar
        Text("⚠ Sunucu güncel değil: Hyperliquid ve BTC kadranları için sunucuda guncelle.sh çalıştırın.", color = Nx.Kehribar,
             fontFamily = MONO, fontSize = 10.5.sp, lineHeight = 14.sp)
    }
}

/** Ortada hologram NEXO (radar halkaları, ızgara), dört köşede bugün · seri · hafta · zarar sınırı; altta zarar sınırı şeridi. */
@Composable
private fun HologramPaneli(v: Veri) {
    val k = kk(v)
    val nx = k.optJSONObject("nexo")
    val ifade = runCatching { NexoIfade.valueOf(nx?.str("ifade") ?: "") }.getOrDefault(NexoIfade.GULUS)
    val poz = runCatching { NexoPoz.valueOf(nx?.str("poz") ?: "") }.getOrDefault(NexoPoz.SELAM)
    val kz = k.optJSONObject("bugun")?.optDouble("kz", 0.0) ?: 0.0
    val seri = k.optInt("seri")
    val hafta = k.optJSONObject("hafta")?.optDouble("toplam", 0.0) ?: 0.0
    val zs = k.optJSONObject("zarar_siniri")
    val pay = zs?.optDouble("uzaklik_pct", 100.0)?.coerceIn(0.0, 100.0)
    val durdu = v.acilDurdurma
    Column(Modifier.fillMaxWidth().belir().neonIsik(Nx.Lila, 24.dp).clip(RoundedCornerShape(24.dp))
        .background(Brush.linearGradient(listOf(Color(0xFF2A145C), Color(0xFF140F2E)))).padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("NEXORA // KOMUTA", color = Nx.Gok, fontFamily = MONO, fontSize = 11.sp, letterSpacing = 1.sp, modifier = Modifier.weight(1f), maxLines = 1)
            NabizNokta(if (durdu) Nx.Kirmizi else Nx.Nane, 5.dp)
            Text(if (durdu) "DURDURULDU" else "${k.optInt("calisan")} MOTOR AKTİF", color = if (durdu) Nx.Kirmizi else Nx.Nane,
                 fontFamily = MONO, fontSize = 11.sp, letterSpacing = 1.sp, maxLines = 1)
        }
        Box(Modifier.fillMaxWidth().height(245.dp).clip(RoundedCornerShape(14.dp)).drawBehind {
            val adim = 20.dp.toPx(); val izgara = Nx.Gok.copy(alpha = 0.05f)
            var x = 0f
            while (x < size.width) { drawLine(izgara, Offset(x, 0f), Offset(x, size.height), 1f); x += adim }
            var y = 0f
            while (y < size.height) { drawLine(izgara, Offset(0f, y), Offset(size.width, y), 1f); y += adim }
            val m = Offset(size.width / 2, size.height / 2)
            drawCircle(Brush.radialGradient(listOf(Nx.Gok.copy(alpha = 0.16f), Color.Transparent), m, 90.dp.toPx()), 90.dp.toPx(), m)
            drawCircle(Nx.Gok.copy(alpha = 0.4f), 113.dp.toPx(), m, style = Stroke(1.dp.toPx(), pathEffect = PathEffect.dashPathEffect(floatArrayOf(10f, 10f))))
            drawCircle(Nx.Lila.copy(alpha = 0.45f), 83.dp.toPx(), m, style = Stroke(1.dp.toPx()))
        }) {
            Nexo(124.dp, ifade, poz, Modifier.align(Alignment.Center))
            KoseDegeri("BUGÜN", dolar(kz), if (kz >= 0) Nx.Nane else Nx.Kirmizi, 24.sp, Modifier.align(Alignment.TopStart).padding(6.dp))
            KoseDegeri("SERİ", if (seri >= 1) "🔥 $seri GÜN" else "—", Nx.Kehribar, 22.sp, Modifier.align(Alignment.TopEnd).padding(6.dp), sag = true)
            KoseDegeri("HAFTA", dolar(hafta), if (hafta >= 0) Nx.Metin else Nx.Kirmizi, 17.sp, Modifier.align(Alignment.BottomStart).padding(6.dp))
            KoseDegeri("ZARAR SINIRI", if (pay == null) "—" else "%${pay.roundToInt()} PAY", if ((pay ?: 100.0) >= 40) Nx.Nane else Nx.Kirmizi, 17.sp,
                       Modifier.align(Alignment.BottomEnd).padding(6.dp), sag = true)
        }
        if (pay != null) Box(Modifier.fillMaxWidth().height(8.dp).clip(RoundedCornerShape(8.dp)).background(Color(0x14FFFFFF))) {
            Box(Modifier.fillMaxWidth((pay / 100.0).toFloat().coerceAtLeast(0.02f)).fillMaxHeight().clip(RoundedCornerShape(8.dp))
                .background(Brush.horizontalGradient(listOf(Nx.Gok, Nx.Nane, Nx.Kehribar))))
        }
    }
}

@Composable
private fun KoseDegeri(baslik: String, deger: String, renk: Color, boy: TextUnit, mod: Modifier, sag: Boolean = false) {
    Column(mod, horizontalAlignment = if (sag) Alignment.End else Alignment.Start) {
        KpEtiket(baslik)
        Text(deger, color = renk, fontSize = boy, fontWeight = FontWeight.Black, fontFamily = Orbitron, maxLines = 1)
    }
}

/** Yarım daire motor kadranı: Solana/HL açık pozisyon / kapasite, BTC maruziyet; altında bakiye ve bugünkü sonuç. */
@Composable
private fun Kadran(m: JSONObject, mod: Modifier, tikla: (String) -> Unit) {
    val kod = m.str("kod")
    val renk = when (kod) { "hl" -> Nx.Pembe; "btc" -> Nx.Kehribar; else -> Nx.Gok }
    val btc = kod == "btc"
    val oran: Float; val merkez: String; val alt: String
    if (m.optBoolean("yok")) {
        oran = 0f; merkez = "—"; alt = "sunucu güncellenince"
    } else if (btc) {
        val mz = m.dbl("maruziyet")
        oran = (mz ?: 0.0).toFloat(); merkez = if (mz == null) "—" else "%" + (mz * 100).roundToInt()
        alt = (m.dbl("kz_pct")?.let { yuzdeTr(it) } ?: "—") + " · tut " + (m.dbl("tut_pct")?.let { yuzdeTr(it) } ?: "—")
    } else {
        val a = m.optInt("acik"); val kap = m.optInt("kapasite", 0)
        oran = if (kap > 0) a.toFloat() / kap else 0f; merkez = if (kap > 0) "$a/$kap" else "$a"
        alt = dolar(m.optDouble("bugun", 0.0)) + " bugün"
    }
    val ad = when (kod) { "hl" -> "HYPER"; "btc" -> "BTC"; else -> "SOLANA" }
    Column(mod.clickable { tikla(kod) }, horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Box(Modifier.fillMaxWidth().aspectRatio(100f / 58f), contentAlignment = Alignment.BottomCenter) {
            Canvas(Modifier.fillMaxSize()) {
                val sc = size.width / 100f; val st = Stroke(7f * sc, cap = StrokeCap.Round)
                drawArc(Color(0xFF26244A), 180f, 180f, false, Offset(8f * sc, 10f * sc), Size(84f * sc, 84f * sc), style = st)
                drawArc(renk, 180f, 180f * oran.coerceIn(0f, 1f), false, Offset(8f * sc, 10f * sc), Size(84f * sc, 84f * sc), style = st)
            }
            Text(merkez, color = Nx.Metin, fontSize = 15.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron, maxLines = 1,
                 modifier = Modifier.padding(bottom = 2.dp))
        }
        Text(ad, color = renk, fontFamily = MONO, fontSize = 10.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp, maxLines = 1)
        Text(bakiye(m.dbl("varlik")), color = Nx.Metin, fontSize = 12.sp, fontWeight = FontWeight.ExtraBold, maxLines = 1)
        Text(alt, color = Nx.Soluk, fontFamily = MONO, fontSize = 9.5.sp, maxLines = 2, textAlign = TextAlign.Center, lineHeight = 12.sp)
        if (m.str("durum") == "durduruldu") Text("DURDURULDU", color = Nx.Kirmizi, fontFamily = MONO, fontSize = 9.5.sp)
    }
}

@Composable
private fun KokpitDugmesi(metin: String, mod: Modifier, renk: Color? = null, tikla: () -> Unit) {
    val sekil = RoundedCornerShape(12.dp)
    Box(mod.clip(sekil).background(renk?.copy(alpha = 0.16f) ?: Color(0x0DFFFFFF)).border(1.dp, renk?.copy(alpha = 0.6f) ?: Color(0x1FFFFFFF), sekil)
        .tiklaZipla(tikla = tikla).padding(vertical = 10.dp, horizontal = 2.dp), contentAlignment = Alignment.Center) {
        Text(metin, color = if (renk == null) Nx.Metin else renk, fontFamily = MONO, fontSize = 11.sp, fontWeight = FontWeight.Bold,
             letterSpacing = 0.8.sp, maxLines = 1)
    }
}
