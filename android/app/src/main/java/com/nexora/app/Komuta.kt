package com.nexora.app

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.basicMarquee
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.layout.layout
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.delay
import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.abs
import kotlin.math.roundToInt

/*
 * 5.38 · Yeni ana sayfa (sahip onaylı tasarım, 01.12.2026): ekranda NEXO yok. Başlıkta canlılık etiketi, kenardan kenara
 * canlı fiyat şeridi, tüm paper hesapların toplam değer grafiği, Solana kopya · Hyperliquid radar · BTC rejim canlı kartları
 * ve "Bugün" halkaları. Veri: GET /komuta (Veri.komuta). Sunucu eski sürümdeyse yerelKomuta() telefondaki Solana verisiyle
 * aynı düzeni doldurur; HL/BTC kartları o durumda kısa bir "sunucu güncellenince" notuyla durur.
 */

private val TR = Locale("tr")
private val MONO = FontFamily.Monospace
private fun dolar(x: Double): String = (if (x >= 0) "+" else "−") + String.format(TR, "%.2f", abs(x)) + "$"
private fun yuzdeTr(x: Double, b: Int = 1): String = (if (x >= 0) "+" else "−") + String.format(TR, "%.${b}f", abs(x)) + "%"
private fun bakiye(x: Double?): String = if (x == null) "—" else "$" + String.format(TR, "%,.2f", x)
private fun pxBicim(x: Double): String = when {
    x >= 1000 -> String.format(TR, "%,.0f", x); x >= 1 -> String.format(TR, "%,.2f", x); else -> String.format(TR, "%.4f", x)
}
private fun onceKisa(ts: Double): String {
    val sn = (System.currentTimeMillis() / 1000.0 - ts).toInt().coerceAtLeast(0)
    return when { sn < 60 -> "şimdi"; sn < 3600 -> "${sn / 60} dk"; sn < 86400 -> "${sn / 3600} sa"; else -> "${sn / 86400} g" }
}
private val JETON_RENK = listOf(Color(0xFFFB923C), Color(0xFF38BDF8), Color(0xFFF472B6), Color(0xFF39FF88), Color(0xFFA78BFA), Color(0xFFFBBF24))

/** LazyColumn'un yan boşluğunu (contentPadding) aşıp ekranın bir kenarından ötekine uzanan öğe: fiyat şeridi. */
private fun Modifier.tasma(pay: Dp): Modifier = layout { olcen, kisit ->
    val p = pay.roundToPx()
    val g = kisit.maxWidth + 2 * p
    val y = olcen.measure(kisit.copy(minWidth = g, maxWidth = g))
    layout(kisit.maxWidth, y.height) { y.place(-p, 0) }
}

/** Sunucu /komuta'yı tanımıyorsa (eski sürüm) ya da henüz gelmediyse: telefondaki Solana verisinden aynı biçimde veri.
 *  Bugün/hafta gerçekleşen K/Z, zarar sınırına uzaklık, bugünün sinyal hunisi, son işlemler ve değer eğrisinden toplam seri. */
fun yerelKomuta(v: Veri): JSONObject {
    val c = java.util.Calendar.getInstance().apply {
        set(java.util.Calendar.HOUR_OF_DAY, 0); set(java.util.Calendar.MINUTE, 0); set(java.util.Calendar.SECOND, 0); set(java.util.Calendar.MILLISECOND, 0)
    }
    val simdi = System.currentTimeMillis() / 1000.0
    val bugunBas = c.timeInMillis / 1000.0
    val satis = v.islemler.filter { it.karar == "KOPYALANDI" && it.yon == "sell" }
    val bugun = satis.filter { it.ts >= bugunBas }.sumOf { it.kz }
    val hafta = satis.filter { it.ts >= bugunBas - 6 * 86400 }.sumOf { it.kz }
    val gunBasi = degerAni(v.gecmis, bugunBas, v.baslangic)
    val limit = v.ayarlar.optDouble("daily_loss_pct", 0.05).takeIf { it > 0 } ?: 0.05
    val kayip = if (gunBasi > 0) ((gunBasi - v.toplam) / gunBasi).coerceAtLeast(0.0) else 0.0
    val erken = listOf("token ", "likidite", "fiyat etkisi", "al-sat kaybı", "geri satış teklifi", "teklif tutarsız", "alış teklifi yok",
                       "sinyal bayat", "model olasılığı")
    val sin = v.islemler.filter { it.yon == "buy" && it.ts >= bugunBas && it.neden != "cüzdan yalnızca izleniyor" }
    val erkenRed = sin.count { it.karar != "KOPYALANDI" && erken.any { e -> it.neden.startsWith(e) } }
    val akis = JSONArray()
    v.islemler.filter { it.karar == "KOPYALANDI" }.take(5).forEach { i ->
        val o = JSONObject().put("ts", i.ts).put("hesap", "SOL")
            .put("metin", i.sembol.ifEmpty { kisa(i.token) } + if (i.yon == "sell") " satıldı" else " alındı")
        if (i.yon == "sell") o.put("kz", i.kz)
        akis.put(o)
    }
    val seriler = JSONObject()
    for ((ad, sure, adim) in listOf(Triple("1G", 86400.0, 3600.0), Triple("7G", 7 * 86400.0, 6 * 3600.0), Triple("30G", 30 * 86400.0, 86400.0))) {
        val a = JSONArray()
        var t = simdi - sure
        while (t < simdi) { a.put(JSONArray().put(t).put(degerAni(v.gecmis, t, v.baslangic))); t += adim }
        a.put(JSONArray().put(simdi).put(v.toplam))
        seriler.put(ad, a)
    }
    val motorlar = JSONArray().put(JSONObject().put("kod", "solana").put("acik", v.pozisyonlar.size)
        .put("kapasite", v.ayarlar.optInt("max_positions", 8)).put("bugun", bugun).put("varlik", v.toplam)
        .put("durum", if (v.acilDurdurma) "durduruldu" else "çalışıyor"))
    val k = JSONObject().put("yerel", true).put("bugun", JSONObject().put("kz", bugun)).put("hafta", JSONObject().put("toplam", hafta))
        .put("motorlar", motorlar).put("calisan", if (v.acilDurdurma) 0 else 1).put("akis", akis)
        .put("huni", JSONObject().put("gelen", sin.size).put("guvenlik", sin.size - erkenRed).put("kopyalanan", sin.count { it.karar == "KOPYALANDI" }))
        .put("toplam", JSONObject().put("deger", v.toplam).put("seriler", seriler))
    if (v.gecmis.isNotEmpty()) k.put("zarar_siniri", JSONObject().put("uzaklik_pct", 100.0 * (1 - (kayip / limit).coerceAtMost(1.0))))
    return k
}

private fun kk(v: Veri): JSONObject = v.komuta ?: yerelKomuta(v)
private fun motor(k: JSONObject, kod: String): JSONObject? {
    val m = k.optJSONArray("motorlar") ?: return null
    for (i in 0 until m.length()) if (m.getJSONObject(i).str("kod") == kod) return m.getJSONObject(i)
    return null
}

/** Saniyede bir artan saat (geri sayım ve canlılık etiketi için). */
@Composable
private fun saniyeSaati(): Long {
    var simdi by remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(Unit) { while (true) { delay(1000); simdi = System.currentTimeMillis() } }
    return simdi
}

/** Başlıktaki canlılık etiketi: son başarılı yenilemeden geçen süre (yeşil ≤45 sn, kehribar ≤2 dk, sonra kırmızı). */
@Composable
fun CanliHap(v: Veri, tikla: () -> Unit) {
    val simdi = saniyeSaati()
    val yas = if (v.guncelleme > 0) (simdi / 1000.0 - v.guncelleme).toInt().coerceAtLeast(0) else -1
    val (metin, renk) = when {
        yas < 0 -> "BAĞLANIYOR" to Nx.Kehribar
        yas <= 45 -> "CANLI · $yas sn" to Nx.Nane
        yas <= 120 -> "GECİKMELİ · $yas sn" to Nx.Kehribar
        else -> "BAĞLANTI YOK" to Nx.Kirmizi
    }
    val sekil = RoundedCornerShape(30.dp)
    Row(Modifier.clip(sekil).background(renk.copy(alpha = 0.12f)).border(1.dp, renk.copy(alpha = 0.4f), sekil).clickable { tikla() }
        .padding(start = 4.dp, end = 11.dp, top = 4.dp, bottom = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        NabizNokta(renk, 5.dp)
        Text(metin, color = renk, fontSize = 11.sp, fontWeight = FontWeight.Bold, maxLines = 1)
    }
}

/** Ana sayfanın gövdesi. [toplamKarti]: kurucuda tüm paper hesapların toplam kartı (üyede kendi bakiye kartı zaten üstte). */
fun LazyListScope.anaPanorama(v: Veri, toplamKarti: Boolean, git: (String) -> Unit, durdur: () -> Unit, devam: () -> Unit) {
    item(key = "an_serit") { FiyatSeridi(v) }
    if (toplamKarti) item(key = "an_toplam") { ToplamKarti(v) }
    item(key = "an_sol") { SolanaKarti(v, git, durdur, devam) }
    if (v.kurucu) {
        item(key = "an_hl") { HlRadarKarti(v) { git("hlana") } }
        item(key = "an_btc") { BtcRejimKarti(v) { git("btc") } }
    }
    item(key = "an_bugun") { BugunHalkalari(v) }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun FiyatSeridi(v: Veri) {
    val f = v.komuta?.optJSONObject("piyasa")?.optJSONArray("fiyatlar")
    if (f == null || f.length() == 0) return
    val metin = buildAnnotatedString {
        for (i in 0 until f.length()) {
            val x = f.getJSONObject(i)
            if (i > 0) append("    ·    ")
            withStyle(SpanStyle(fontWeight = FontWeight.Bold, color = Nx.Metin)) { append(x.str("coin")) }
            append(" " + pxBicim(x.optDouble("fiyat")) + " ")
            x.dbl("degisim_pct")?.let { d ->
                withStyle(SpanStyle(color = if (d >= 0) Nx.Nane else Nx.Kirmizi)) {
                    append((if (d >= 0) "▲" else "▼") + String.format(TR, "%.2f", abs(d)) + "%")
                }
            }
        }
        append("        ")
    }
    Box(Modifier.tasma(16.dp).background(Color(0xE615122B)).drawBehind {
        drawLine(Nx.Cizgi, Offset(0f, 0f), Offset(size.width, 0f), 1f)
        drawLine(Nx.Cizgi, Offset(0f, size.height), Offset(size.width, size.height), 1f)
    }.padding(vertical = 8.dp)) {
        Text(metin, color = Color(0xFFD9D4F5), fontFamily = MONO, fontSize = 11.5.sp, maxLines = 1, softWrap = false,
             modifier = if (Gorunum.sade) Modifier.padding(start = 16.dp)
                        else Modifier.basicMarquee(iterations = Int.MAX_VALUE))
    }
}

/** Parlayan gradyan çizgili değer grafiği (camgöbeği → lila → pembe), altında dolgu, son noktada parlayan nokta. */
@Composable
private fun ParlakGrafik(n: List<Pair<Double, Double>>, mod: Modifier) {
    Canvas(mod) {
        if (n.size < 2) return@Canvas
        val w = size.width; val h = size.height
        val t0 = n.first().first; val t1 = maxOf(n.last().first, t0 + 1)
        var lo = n.minOf { it.second }; var hi = n.maxOf { it.second }
        if (hi - lo < 0.5) { val o = (hi + lo) / 2; lo = o - 0.25; hi = o + 0.25 }
        val pay = (hi - lo) * 0.15; lo -= pay; hi += pay
        fun x(t: Double) = ((t - t0) / (t1 - t0) * w).toFloat()
        fun y(d: Double) = (h - (d - lo) / (hi - lo) * h).toFloat()
        val cizgi = Path(); val alan = Path()
        n.forEachIndexed { i, (t, d) ->
            if (i == 0) { cizgi.moveTo(x(t), y(d)); alan.moveTo(x(t), h); alan.lineTo(x(t), y(d)) }
            else { cizgi.lineTo(x(t), y(d)); alan.lineTo(x(t), y(d)) }
        }
        alan.lineTo(x(n.last().first), h); alan.close()
        drawPath(alan, Brush.verticalGradient(listOf(Nx.Lila.copy(alpha = 0.32f), Color.Transparent)))
        drawPath(cizgi, Nx.Lila.copy(alpha = 0.25f), style = Stroke(12f, cap = StrokeCap.Round))
        drawPath(cizgi, Brush.horizontalGradient(listOf(Nx.Gok, Nx.Lila, Nx.Pembe)), style = Stroke(6f, cap = StrokeCap.Round))
        val s = Offset(x(n.last().first), y(n.last().second))
        drawCircle(Nx.Pembe.copy(alpha = 0.35f), 16f, s); drawCircle(Nx.Pembe, 8f, s)
    }
}

@Composable
private fun ToplamKarti(v: Veri) {
    val k = kk(v)
    val t = k.optJSONObject("toplam")
    var aralik by remember { mutableStateOf("1G") }
    val kz = k.optJSONObject("bugun")?.optDouble("kz", 0.0) ?: 0.0
    Column(Modifier.fillMaxWidth().belir().neonIsik(Nx.Lila, 24.dp).clip(RoundedCornerShape(24.dp))
        .background(Brush.linearGradient(listOf(Color(0xFF2A145C), Nx.Yuzey))).padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text("Toplam paper değer", color = Nx.Soluk, fontSize = 12.sp)
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            SayanSayi(t?.dbl("deger") ?: v.toplam, { "$" + String.format(TR, "%,.2f", it) }) {
                Text(it, color = Nx.Metin, fontSize = 34.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron, maxLines = 1)
            }
            Text((if (kz >= 0) "▲ " else "▼ ") + dolar(kz) + " bugün", color = if (kz >= 0) Nx.UstMetin else Color.White, fontSize = 12.sp,
                 fontWeight = FontWeight.Bold, maxLines = 1,
                 modifier = Modifier.clip(RoundedCornerShape(20.dp)).background(if (kz >= 0) Nx.Nane else Nx.Kirmizi).padding(horizontal = 9.dp, vertical = 4.dp))
        }
        val dizi = t?.optJSONObject("seriler")?.optJSONArray(aralik)
        val noktalar = if (dizi == null) emptyList() else (0 until dizi.length()).mapNotNull { i ->
            dizi.optJSONArray(i)?.let { it.optDouble(0) to it.optDouble(1) }?.takeIf { !it.first.isNaN() && !it.second.isNaN() }
        }
        if (noktalar.size >= 2) ParlakGrafik(noktalar, Modifier.fillMaxWidth().height(110.dp).padding(vertical = 4.dp))
        else Text("Grafik, işlemler kapandıkça oluşur.", color = Nx.Soluk, fontSize = 12.sp, modifier = Modifier.padding(vertical = 20.dp))
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(5.dp), verticalAlignment = Alignment.CenterVertically) {
            motor(k, "solana")?.let { HesapCipi("SOL", it.dbl("varlik"), Nx.Gok) }
            motor(k, "hl")?.let { HesapCipi("HL", it.dbl("varlik"), Nx.Pembe) }
            motor(k, "btc")?.let { HesapCipi("BTC", it.dbl("varlik"), Nx.Kehribar) }
            Spacer(Modifier.weight(1f))
            listOf("1G", "7G", "30G").forEach { a ->
                Text(a, color = if (a == aralik) Nx.UstMetin else Nx.Soluk, fontSize = 11.sp, fontWeight = FontWeight.Bold,
                     modifier = Modifier.clip(RoundedCornerShape(20.dp)).background(if (a == aralik) Nx.Gok else Color(0x14FFFFFF))
                         .clickable { aralik = a }.padding(horizontal = 8.dp, vertical = 4.dp))
            }
        }
    }
}

@Composable
private fun HesapCipi(ad: String, deger: Double?, renk: Color) {
    Text("● $ad " + (deger?.let { "$" + String.format(TR, "%.0f", it) } ?: "—"), color = renk, fontSize = 10.5.sp, fontWeight = FontWeight.Bold,
         maxLines = 1, modifier = Modifier.clip(RoundedCornerShape(20.dp)).background(renk.copy(alpha = 0.14f)).padding(horizontal = 7.dp, vertical = 4.dp))
}

/** Motor kartı iskeleti: sol kenarda renk şeridi, renkli ince kenar, başlık + nabız noktası + sağda kısa bilgi. */
@Composable
private fun MotorKarti(baslik: String, renk: Color, tikla: () -> Unit, sag: @Composable () -> Unit, icerik: @Composable ColumnScope.() -> Unit) {
    val sekil = RoundedCornerShape(22.dp)
    Column(Modifier.fillMaxWidth().belir().clip(sekil).background(Nx.Yuzey).border(1.dp, renk.copy(alpha = 0.35f), sekil)
        .drawBehind { drawRect(renk, Offset.Zero, Size(4.dp.toPx(), size.height)) }.clickable { tikla() }
        .padding(start = 16.dp, end = 14.dp, top = 12.dp, bottom = 12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(baslik, color = renk, fontSize = 13.sp, fontWeight = FontWeight.Black, letterSpacing = 1.5.sp, maxLines = 1)
            NabizNokta(renk, 4.dp)
            Spacer(Modifier.weight(1f))
            sag()
        }
        icerik()
    }
}

@Composable
private fun SolanaKarti(v: Veri, git: (String) -> Unit, durdur: () -> Unit, devam: () -> Unit) {
    val k = kk(v); val m = motor(k, "solana") ?: JSONObject()
    val bugun = k.optJSONObject("bugun")?.optJSONObject("hesaplar")?.dbl("solana") ?: m.optDouble("bugun", 0.0)
    val hafta = k.optJSONObject("hafta")?.optDouble("toplam", 0.0) ?: 0.0
    MotorKarti(if (v.kurucu) "SOLANA KOPYA" else "KOPYA HESABIN", Nx.Gok, { git("islemler") }, {
        Text("${m.optInt("acik", v.pozisyonlar.size)}/${m.optInt("kapasite", 8)} açık", color = Nx.Soluk, fontSize = 12.sp)
    }) {
        Row(verticalAlignment = Alignment.Bottom) {
            Column(Modifier.weight(1f)) {
                Text(bakiye(m.dbl("varlik") ?: v.toplam), color = Nx.Metin, fontSize = 24.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron, maxLines = 1)
                Text(dolar(bugun) + " bugün · " + dolar(hafta) + " hafta", color = if (bugun >= 0) Nx.Nane else Nx.Kirmizi, fontSize = 12.5.sp,
                     fontWeight = FontWeight.Bold, maxLines = 1)
            }
            Row(horizontalArrangement = Arrangement.spacedBy(3.dp)) {
                v.pozisyonlar.take(4).forEach { p ->
                    Box(Modifier.size(28.dp).clip(RoundedCornerShape(9.dp)).background(JETON_RENK[(p.token.hashCode() and 0x7fffffff) % JETON_RENK.size]),
                        contentAlignment = Alignment.Center) {
                        Text(p.sembol.ifEmpty { p.token }.take(1).uppercase(), color = Color(0xFF120A1F), fontSize = 12.sp, fontWeight = FontWeight.Black)
                    }
                }
            }
        }
        val akis = k.optJSONArray("akis")
        var son: JSONObject? = null
        if (akis != null) for (i in 0 until akis.length()) if (akis.getJSONObject(i).str("hesap") == "SOL") { son = akis.getJSONObject(i); break }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(son?.let { "⚡ " + SimpleDateFormat("HH:mm", TR).format(Date((it.optDouble("ts", 0.0) * 1000).toLong())) + " " + it.str("metin") +
                                (it.dbl("kz")?.let { z -> " · " + dolar(z) } ?: "") } ?: "Henüz kopyalanan işlem yok.",
                 color = Color(0xFFD9D4F5), fontFamily = MONO, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
            if (v.kurucu) {
                val (yazi, renk) = if (v.acilDurdurma) "▶ Devam" to Nx.Nane else "■ Durdur" to Nx.Kirmizi
                Text(yazi, color = renk, fontSize = 11.sp, fontWeight = FontWeight.Bold,
                     modifier = Modifier.padding(start = 8.dp).clip(RoundedCornerShape(20.dp)).border(1.dp, renk.copy(alpha = 0.6f), RoundedCornerShape(20.dp))
                         .clickable { if (v.acilDurdurma) devam() else durdur() }.padding(horizontal = 9.dp, vertical = 4.dp))
            }
        }
    }
}

/** Dönen radar: kopyalanan (yeşil), denenen (kehribar), kopyalanabilir (lila) trader'lar ve taranan diğerleri nokta olarak. */
@Composable
private fun Radar(lab: JSONObject?, mod: Modifier) {
    val donus: State<Float> = if (Gorunum.sade) remember { mutableFloatStateOf(40f) }
        else rememberInfiniteTransition(label = "radar").animateFloat(0f, 360f, infiniteRepeatable(tween(4000, easing = LinearEasing), RepeatMode.Restart), label = "r")
    val kop = lab?.optInt("kopya") ?: 0; val den = lab?.optInt("deneniyor") ?: 0; val kab = lab?.optInt("kopyalanabilir") ?: 0
    val nok = listOf(0.62f to 0.28f, 0.30f to 0.40f, 0.62f to 0.70f, 0.24f to 0.66f, 0.80f to 0.56f, 0.44f to 0.18f, 0.72f to 0.40f, 0.36f to 0.80f)
    Canvas(mod) {
        val r = size.minDimension / 2; val m = Offset(size.width / 2, size.height / 2)
        drawCircle(Nx.Pembe.copy(alpha = 0.06f), r, m)
        drawCircle(Nx.Pembe.copy(alpha = 0.35f), r - 1, m, style = Stroke(1.5f))
        drawCircle(Nx.Pembe.copy(alpha = 0.25f), r * 0.64f, m, style = Stroke(1f))
        drawCircle(Nx.Pembe.copy(alpha = 0.2f), r * 0.3f, m, style = Stroke(1f))
        rotate(donus.value, m) {
            drawArc(Brush.sweepGradient(0.83f to Color.Transparent, 1f to Nx.Pembe.copy(alpha = 0.45f), center = m), -60f, 60f, true,
                    Offset(m.x - r, m.y - r), Size(2 * r, 2 * r))
        }
        nok.forEachIndexed { i, (x, y) ->
            val (renk, boy) = when {
                i < kop -> Nx.Nane to 5f; i < kop + den -> Nx.Kehribar to 4f; i < kop + den + kab -> Nx.Lila to 3.5f
                else -> Nx.Soluk.copy(alpha = 0.5f) to 3f
            }
            drawCircle(renk, boy * density / 2, Offset(size.width * x, size.height * y))
        }
    }
}

@Composable
private fun RCip(metin: String, renk: Color) {
    Text(metin, color = renk, fontSize = 11.sp, fontWeight = FontWeight.Bold, maxLines = 1,
         modifier = Modifier.clip(RoundedCornerShape(20.dp)).background(renk.copy(alpha = 0.14f)).padding(horizontal = 8.dp, vertical = 3.dp))
}

@Composable
private fun HlRadarKarti(v: Veri, tikla: () -> Unit) {
    val r = kk(v).optJSONObject("hl_radar")
    MotorKarti("HYPERLIQUID RADAR", Nx.Pembe, tikla, { Text("paper " + bakiye(r?.dbl("varlik")), color = Nx.Soluk, fontSize = 12.sp) }) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Radar(r, Modifier.size(88.dp))
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Row(verticalAlignment = Alignment.Bottom) {
                    Text("${r?.optInt("analiz") ?: 0}", color = Nx.Metin, fontSize = 24.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron)
                    Text("  trader tarandı", color = Nx.Soluk, fontSize = 12.sp, modifier = Modifier.padding(bottom = 3.dp))
                }
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    RCip("${r?.optInt("kopyalanabilir") ?: 0} kopyalanabilir", Nx.Nane)
                    RCip("${r?.optInt("deneniyor") ?: 0} deneniyor", Nx.Kehribar)
                }
                val kop = r?.optInt("kopya") ?: 0
                if (kop > 0) RCip("$kop trader kopyalanıyor · ${r?.optInt("acik") ?: 0} açık", Nx.Pembe)
            }
        }
        val h = r?.optJSONArray("hareketler")
        when {
            r == null -> Text("Sunucu güncellenince radar dolar: Trader DNA, gölge yarış ve canlı hareketler.", color = Nx.Soluk, fontSize = 11.5.sp)
            h == null || h.length() == 0 -> Text("İlk tarama sürüyor; trader'lar analiz edildikçe hareketleri burada akar.", color = Nx.Soluk, fontSize = 11.5.sp)
            else -> repeat(h.length()) { i ->
                val x = h.getJSONObject(i)
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(x.str("yon").padEnd(5), color = if (x.str("yon") == "LONG") Nx.Nane else Nx.Kirmizi, fontFamily = MONO, fontSize = 11.5.sp,
                         fontWeight = FontWeight.Bold)
                    Text(x.str("coin"), color = Nx.Metin, fontFamily = MONO, fontSize = 11.5.sp, fontWeight = FontWeight.Bold)
                    Text(x.str("wallet") + (x.dbl("puan")?.let { " · DNA ${it.roundToInt()}" } ?: ""), color = Nx.Soluk, fontFamily = MONO,
                         fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                    Text(onceKisa(x.optDouble("ts", 0.0)), color = Nx.Soluk, fontFamily = MONO, fontSize = 11.sp)
                }
            }
        }
    }
}

@Composable
private fun BtcRejimKarti(v: Veri, tikla: () -> Unit) {
    val k = kk(v); val m = motor(k, "btc")
    val piyasa = k.optJSONObject("piyasa")
    val btc = piyasa?.optJSONArray("fiyatlar")?.let { a -> (0 until a.length()).map { a.getJSONObject(it) }.firstOrNull { it.str("coin") == "BTC" } }
    val mum = piyasa?.optJSONArray("btc_mum")
    val simdi = saniyeSaati()
    val sonraki = m?.dbl("sonraki_karar_ts")
    MotorKarti("BTC REJİM", Nx.Kehribar, tikla, {
        if (sonraki != null) {
            val kalan = (sonraki - simdi / 1000.0).toLong().coerceAtLeast(0)
            Text(buildAnnotatedString {
                append("sonraki karar ")
                withStyle(SpanStyle(color = Nx.Metin, fontWeight = FontWeight.Bold, fontFamily = MONO)) {
                    append(String.format(TR, "%02d:%02d:%02d", kalan / 3600, kalan % 3600 / 60, kalan % 60))
                }
            }, color = Nx.Soluk, fontSize = 12.sp, maxLines = 1)
        }
    }) {
        Row(verticalAlignment = Alignment.Bottom) {
            Column(Modifier.weight(1f)) {
                Text(btc?.let { "$" + pxBicim(it.optDouble("fiyat")) } ?: "—", color = Nx.Metin, fontSize = 24.sp, fontWeight = FontWeight.Black,
                     fontFamily = Orbitron, maxLines = 1)
                val d = btc?.dbl("degisim_pct")
                Text(if (d == null) "canlı fiyat sunucu güncellenince" else (if (d >= 0) "▲ " else "▼ ") + String.format(TR, "%.2f", abs(d)) + "% · 24 saat",
                     color = if (d == null) Nx.Soluk else if (d >= 0) Nx.Nane else Nx.Kirmizi, fontSize = 12.5.sp, fontWeight = FontWeight.Bold, maxLines = 1)
            }
            if (mum != null && mum.length() >= 2) {
                val n = (0 until mum.length()).map { mum.optDouble(it) }.filter { !it.isNaN() }
                if (n.size >= 2) Canvas(Modifier.width(130.dp).height(42.dp)) {
                    val lo = n.min(); val hi = maxOf(n.max(), lo + 1e-9)
                    val p = Path()
                    n.forEachIndexed { i, c ->
                        val px = i.toFloat() / (n.size - 1) * size.width; val py = (size.height - (c - lo) / (hi - lo) * size.height).toFloat()
                        if (i == 0) p.moveTo(px, py) else p.lineTo(px, py)
                    }
                    drawPath(p, Nx.Kehribar.copy(alpha = 0.3f), style = Stroke(8f, cap = StrokeCap.Round))
                    drawPath(p, Nx.Kehribar, style = Stroke(4f, cap = StrokeCap.Round))
                }
            }
        }
        val oy = m?.dbl("oy")?.roundToInt() ?: -1
        val toplamOy = m?.optInt("oy_sayisi", 6)?.takeIf { it > 0 } ?: 6
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            for (i in 0 until toplamOy) Box(Modifier.weight(1f).height(8.dp).clip(RoundedCornerShape(4.dp))
                .background(if (i < oy) Nx.Kehribar else Color(0xFF26244A)))
        }
        Row(Modifier.fillMaxWidth()) {
            val mz = m?.dbl("maruziyet")
            Text((if (oy >= 0) "Trend $oy/$toplamOy " + (if (oy * 2 >= toplamOy) "↑" else "↓") else "Trend —") +
                 (if (mz != null) " · BTC'de %${(mz * 100).roundToInt()}" else ""), color = Nx.Soluk, fontSize = 12.sp, modifier = Modifier.weight(1f), maxLines = 1)
            val kz = m?.dbl("kz_pct"); val tut = m?.dbl("tut_pct")
            Text(buildAnnotatedString {
                withStyle(SpanStyle(color = if ((kz ?: 0.0) >= 0) Nx.Nane else Nx.Kirmizi, fontWeight = FontWeight.Bold)) { append(kz?.let { yuzdeTr(it) } ?: "—") }
                append(" · tutmak " + (tut?.let { yuzdeTr(it) } ?: "—"))
            }, color = Nx.Soluk, fontSize = 12.sp, maxLines = 1)
        }
    }
}

@Composable
private fun BugunHalkalari(v: Veri) {
    val k = kk(v); val h = k.optJSONObject("huni") ?: return
    val gelen = h.optInt("gelen"); val guv = h.optInt("guvenlik"); val kop = h.optInt("kopyalanan")
    val pay = k.optJSONObject("zarar_siniri")?.dbl("uzaklik_pct")
    val sekil = RoundedCornerShape(22.dp)
    Column(Modifier.fillMaxWidth().belir().clip(sekil).background(Nx.Yuzey).border(1.dp, Nx.Cizgi, sekil).padding(14.dp),
           verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("BUGÜN", color = Nx.Lila, fontSize = 13.sp, fontWeight = FontWeight.Black, letterSpacing = 1.5.sp, modifier = Modifier.weight(1f))
            if (pay != null) Text(buildAnnotatedString {
                append("günlük zarar sınırı: ")
                withStyle(SpanStyle(color = if (pay >= 40) Nx.Nane else Nx.Kirmizi, fontWeight = FontWeight.Bold)) {
                    append(if (pay >= 40) "güvenli" else "dikkat · %${pay.roundToInt()} pay")
                }
            }, color = Nx.Soluk, fontSize = 12.sp, maxLines = 1)
        }
        Row(Modifier.fillMaxWidth()) {
            for ((n, ad, renk) in listOf(Triple(gelen, "sinyal", Nx.Lila), Triple(guv, "güvenli", Nx.Gok), Triple(kop, "kopya", Nx.Nane))) {
                Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    PuanHalkasi(if (gelen > 0) n.toFloat() / gelen else 0f, renk, 64.dp) {
                        Text("$n", color = Nx.Metin, fontSize = 15.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron)
                    }
                    Text(ad, color = Nx.Soluk, fontSize = 11.sp)
                }
            }
        }
    }
}
