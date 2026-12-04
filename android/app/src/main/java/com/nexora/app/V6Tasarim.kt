package com.nexora.app

import androidx.compose.animation.core.*
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.composed
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sin

/*
 * NEXORA AI 6.0 · tasarım sistemi (02.12.2026, sahip onaylı görsel). Cam kartlar, kontrollü neon parıltı, grup kimlikleri,
 * çizilmiş vektör ikonlar, grafikler ve göstergeler. Hepsi saf Compose (Canvas): ek kütüphane yok, düşük maliyet.
 * Veri yoksa bileşenler "—" ya da "Veri alınamadı" gösterir; hiçbir bileşen kendiliğinden sayı uydurmaz.
 */

val V6_TR: Locale = Locale("tr")

/** Dört bağımsız işlem grubu ve renk kimlikleri (7.1: Scalping eklendi; hepsi PAPER). */
enum class Grup(val kod: String, val ad: String, val r1: Color, val r2: Color) {
    SOL("solana", "Solana", Color(0xFFA855F7), Color(0xFF00E5FF)),
    HL("hl", "Hyperliquid", Color(0xFF10E3A0), Color(0xFF00E5FF)),
    BTC("btc", "BTC", Color(0xFFFFB800), Color(0xFFFF8A00)),
    SCALP("scalp", "Scalping", Color(0xFFFF3EA5), Color(0xFF2563EB));
    val firca: Brush get() = Brush.linearGradient(listOf(r1, r2))
    companion object { fun bul(kod: String) = values().firstOrNull { it.kod == kod } }
}

// ---------------------------------------------------------------- biçim
fun v6Para(x: Double?, ondalik: Int = 2): String = if (x == null || x.isNaN()) "—" else "$" + String.format(V6_TR, "%,.${ondalik}f", x)
fun v6Isaretli(x: Double?, ondalik: Int = 2): String =
    if (x == null || x.isNaN()) "—" else (if (x >= 0) "+" else "−") + "$" + String.format(V6_TR, "%,.${ondalik}f", abs(x))
fun v6Yuzde(x: Double?, ondalik: Int = 1, isaret: Boolean = true): String =
    if (x == null || x.isNaN()) "—" else (if (!isaret) "" else if (x >= 0) "+" else "−") + "%" + String.format(V6_TR, "%.${ondalik}f", abs(x))
fun v6Renk(x: Double?): Color = when { x == null -> Nx.Soluk; x > 0.0001 -> Nx.Nane; x < -0.0001 -> Nx.Kirmizi; else -> Nx.Soluk }
fun v6Once(ts: Double?): String {
    if (ts == null || ts <= 0) return "—"
    val sn = (System.currentTimeMillis() / 1000.0 - ts).toLong().coerceAtLeast(0)
    return when { sn < 60 -> "az önce"; sn < 3600 -> "${sn / 60} dk önce"; sn < 86400 -> "${sn / 3600} sa önce"; else -> "${sn / 86400} gün önce" }
}
fun v6Saat(ts: Double?): String = if (ts == null || ts <= 0) "—" else SimpleDateFormat("d MMM HH:mm", V6_TR).format(Date((ts * 1000).toLong()))
fun JSONObject.dblYol(vararg yol: String): Double? {
    var o: JSONObject = this
    for (k in yol.dropLast(1)) o = o.optJSONObject(k) ?: return null
    return o.dbl(yol.last())
}
fun JSONArray?.nesneler(): List<JSONObject> = if (this == null) emptyList() else (0 until length()).mapNotNull { optJSONObject(it) }
fun seriOku(a: JSONArray?): List<Pair<Double, Double>> = if (a == null) emptyList() else (0 until a.length()).mapNotNull { i ->
    a.optJSONArray(i)?.let { it.optDouble(0) to it.optDouble(1) }?.takeIf { !it.first.isNaN() && !it.second.isNaN() }
}

// ---------------------------------------------------------------- yüzeyler
/** Kontrollü neon dış parıltı: kartın arkasına giderek saydamlaşan birkaç kenar çizer (bulanıklık efekti gerektirmez). */
fun Modifier.parilti(renk: Color, kose: Dp = 20.dp, guc: Float = 1f): Modifier = drawBehind {
    val r = kose.toPx()
    for (i in 1..4) {
        val p = i * 2.2f * density
        drawRoundRect(renk.copy(alpha = 0.10f * guc / i), Offset(-p, -p), Size(size.width + 2 * p, size.height + 2 * p),
                      CornerRadius(r + p), style = Stroke(2.4f * density))
    }
}

/** Cam kart: yarı saydam koyu dolgu, üstten hafif ışık, ince gradyan kenar; vurgu rengi verilirse kenar ve parıltı o renkte. */
fun Modifier.cam(kose: Dp = 20.dp, vurgu: Color? = null, parla: Boolean = false, vurgu2: Color? = null): Modifier {
    // 7.0 Aurora: saydam cam (beyaz %4,5), saç teli kenar; vurgu rengi yalnızca kenarda ve köşede hafif bir ışık olarak
    val sekil = RoundedCornerShape(if (kose < 22.dp) kose + 2.dp else kose)
    val k1 = vurgu?.copy(alpha = 0.40f) ?: Color(0x17FFFFFF)
    val k2 = (vurgu2 ?: vurgu)?.copy(alpha = 0.12f) ?: Color(0x0FFFFFFF)
    return (if (parla && vurgu != null) this.parilti(vurgu, kose, 0.45f) else this)
        .clip(sekil)
        .background(Color(0x0CFFFFFF))
        .background(Brush.linearGradient(listOf((vurgu ?: Color.White).copy(alpha = if (vurgu != null) 0.10f else 0.02f), Color.Transparent),
                                         Offset.Zero, Offset(700f, 700f)))
        .border(1.dp, Brush.linearGradient(listOf(k1, k2)), sekil)
}

@Composable
fun CamKart(modifier: Modifier = Modifier, vurgu: Color? = null, parla: Boolean = false, kose: Dp = 20.dp, ic: Dp = 14.dp,
            aralik: Dp = 10.dp, vurgu2: Color? = null, icerik: @Composable ColumnScope.() -> Unit) {
    Column(modifier.fillMaxWidth().belir().cam(kose, vurgu, parla, vurgu2).padding(ic), verticalArrangement = Arrangement.spacedBy(aralik), content = icerik)
}

/** Bölüm başlığı: solda renkli çubuk, başlık, gri açıklama; sağda bağlantı ("Tüm Gruplar ›"). */
@Composable
fun BolumBasligi(baslik: String, aciklama: String? = null, renk: Color = Nx.Nane, sag: String? = null, sagTikla: (() -> Unit)? = null) {
    Row(Modifier.fillMaxWidth().padding(top = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.width(4.dp).height(20.dp).clip(RoundedCornerShape(2.dp)).background(Brush.verticalGradient(listOf(renk, renk.copy(alpha = 0.4f)))))
        Spacer(Modifier.width(10.dp))
        Column(Modifier.weight(1f)) {
            Text(baslik, color = Nx.Metin, fontSize = 18.sp, fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (aciklama != null) Text(aciklama, color = Nx.Soluk, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        if (sag != null) Text("$sag ›", color = Nx.Gok, fontSize = 13.sp, fontWeight = FontWeight.SemiBold,
                              modifier = Modifier.clip(RoundedCornerShape(8.dp)).let { if (sagTikla != null) it.tiklaZipla(tikla = sagTikla) else it }
                                  .padding(horizontal = 4.dp, vertical = 12.dp))
    }
}

/** Kart içi başlık: ikon + başlık (+ alt satır) + sağ öğe. */
@Composable
fun KartBasligi(ikon: Ik?, baslik: String, alt: String? = null, renk: Color = Nx.Lila, sag: @Composable (() -> Unit)? = null) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        if (ikon != null) NxIkon(ikon, renk, 26.dp)
        Column(Modifier.weight(1f)) {
            Text(baslik, color = Nx.Metin, fontSize = 16.sp, fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (alt != null) Text(alt, color = Nx.Soluk, fontSize = 12.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
        if (sag != null) sag()
    }
}

/** Durum hapı: çalışıyor (yeşil), durduruldu (kırmızı), bağlantı yok (kehribar), kapalı/bekliyor (gri). */
@Composable
fun DurumHapi(durum: String?, kucuk: Boolean = false) {
    val (metin, renk) = when (durum) {
        "calisiyor" -> "Çalışıyor" to Nx.Nane
        "durduruldu" -> "Durduruldu" to Nx.Kirmizi
        "baglanti_yok" -> "Bağlantı yok" to Nx.Kehribar
        "kapali" -> "Kapalı" to Nx.Soluk
        "kilitli" -> "Kurucuya özel" to Nx.Soluk
        "yukleniyor" -> "Yükleniyor" to Nx.Soluk          // 7.1.2: grup verisi henüz gelmedi
        "veri_yok" -> "Veri yok" to Nx.Kehribar           // 7.1.2: istek başarısız (zaman aşımı vb.)
        null, "" -> "Bekliyor" to Nx.Soluk
        else -> durum to Nx.Soluk
    }
    Row(Modifier.clip(RoundedCornerShape(30.dp)).background(renk.copy(alpha = 0.12f)).border(1.dp, renk.copy(alpha = 0.55f), RoundedCornerShape(30.dp))
        .padding(horizontal = if (kucuk) 7.dp else 9.dp, vertical = if (kucuk) 2.dp else 4.dp), verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(5.dp)) {
        Box(Modifier.size(if (kucuk) 6.dp else 7.dp).clip(CircleShape).background(renk))
        Text(metin, color = renk, fontSize = if (kucuk) 10.sp else 11.5.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
    }
}

@Composable
fun V6Cip(metin: String, renk: Color, dolu: Boolean = false, tikla: (() -> Unit)? = null) {
    val sekil = RoundedCornerShape(30.dp)
    Text(metin, color = if (dolu) Nx.Zemin else renk, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, maxLines = 1,
         modifier = Modifier.clip(sekil).background(if (dolu) renk else renk.copy(alpha = 0.10f)).border(1.dp, renk.copy(alpha = 0.5f), sekil)
             .let { if (tikla != null) it.tiklaZipla(tikla = tikla) else it }.padding(horizontal = 11.dp, vertical = 6.dp))
}

/** Sayısal kutu (Taranan / Yeni / Yüksek skor gibi). Değer yoksa "—". */
@Composable
fun SayiKutusu(deger: String, etiket: String, modifier: Modifier = Modifier, renk: Color = Nx.Metin) {
    Column(modifier.clip(RoundedCornerShape(14.dp)).background(Color(0x66080F24)).border(1.dp, Color(0xFF26355F), RoundedCornerShape(14.dp))
        .padding(vertical = 9.dp, horizontal = 6.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Text(deger, color = renk, fontSize = 19.sp, fontWeight = FontWeight.Bold, fontFamily = Orbitron, maxLines = 1)
        Text(etiket, color = Nx.Soluk, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, textAlign = TextAlign.Center)
    }
}

/** Gradyan düğme (en az 48 dp). */
@Composable
fun NeonDugme(metin: String, renk: Color, modifier: Modifier = Modifier, ikon: Ik? = null, dolu: Boolean = false, etkin: Boolean = true,
              tikla: () -> Unit) {
    val sekil = RoundedCornerShape(14.dp)
    Row(modifier.heightIn(min = 48.dp).parilti(renk.copy(alpha = if (etkin) 0.7f else 0f), 14.dp, 0.8f).clip(sekil)
        .background(if (dolu) Brush.horizontalGradient(listOf(renk, renk.copy(alpha = 0.75f))) else Brush.horizontalGradient(listOf(renk.copy(alpha = 0.16f), renk.copy(alpha = 0.06f))))
        .border(1.5.dp, renk.copy(alpha = if (etkin) 0.9f else 0.3f), sekil).tiklaZipla(etkin, tikla).padding(horizontal = 6.dp, vertical = 8.dp),
        horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically) {
        if (ikon != null) { NxIkon(ikon, if (dolu) Color.White else renk, 17.dp); Spacer(Modifier.width(5.dp)) }
        Text(metin, color = if (dolu) Color.White else if (etkin) Nx.Metin else Nx.Soluk, fontSize = 12.5.sp, fontWeight = FontWeight.Bold, maxLines = 1,
             overflow = TextOverflow.Ellipsis)
    }
}

/** Yükleniyor iskeleti: parlayan gri bloklar (sonsuz döner yerine). */
@Composable
fun Iskelet(modifier: Modifier = Modifier, satir: Int = 3) {
    val t = if (Gorunum.sade) 0.5f else rememberInfiniteTransition(label = "iskelet").animateFloat(0f, 1f, infiniteRepeatable(tween(1200)), label = "i").value
    Column(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        repeat(satir) { i ->
            Box(Modifier.fillMaxWidth(if (i == satir - 1) 0.6f else 1f).height(14.dp).clip(RoundedCornerShape(7.dp))
                .background(Brush.linearGradient(listOf(Color(0xFF16213F), Color(0xFF243466), Color(0xFF16213F)),
                                                 Offset(-400f + 1200f * t, 0f), Offset(1200f * t, 0f))))
        }
    }
}

/** Veri bayatlığı / hata satırı: son başarılı veri zamanıyla. */
@Composable
fun VeriDurumu(ts: Double?, hata: String?, yenile: (() -> Unit)? = null) {
    val yas = if (ts != null && ts > 0) System.currentTimeMillis() / 1000.0 - ts else null
    val (metin, renk) = when {
        hata != null && ts == null -> "Veri alınamadı: $hata" to Nx.Kirmizi
        hata != null -> "Bağlantı sorunu · son veri ${v6Once(ts)}" to Nx.Kehribar
        yas != null && yas > 180 -> "Güncel değil · son veri ${v6Once(ts)}" to Nx.Kehribar
        else -> return
    }
    Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(renk.copy(alpha = 0.10f)).padding(horizontal = 12.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically) {
        NxIkon(Ik.UYARI, renk, 16.dp); Spacer(Modifier.width(8.dp))
        Text(metin, color = renk, fontSize = 12.sp, modifier = Modifier.weight(1f), maxLines = 2)
        if (yenile != null) Text("Yenile", color = Nx.Gok, fontSize = 12.sp, fontWeight = FontWeight.Bold,
                                 modifier = Modifier.clip(RoundedCornerShape(8.dp)).tiklaZipla(tikla = yenile).padding(8.dp))
    }
}

// ---------------------------------------------------------------- grafikler
/** Mini performans grafiği: gradyan çizgi, altında dolgu, sonda parlayan nokta. */
@Composable
fun MiniGrafik(n: List<Pair<Double, Double>>, r1: Color, r2: Color, modifier: Modifier) {
    Canvas(modifier) {
        if (n.size < 2) { drawLine(r1.copy(alpha = 0.3f), Offset(0f, size.height * 0.7f), Offset(size.width, size.height * 0.7f), 2f); return@Canvas }
        val (cizgi, alan, son) = grafikYolu(n, size.width, size.height, 0.12)
        drawPath(alan, Brush.verticalGradient(listOf(r2.copy(alpha = 0.30f), Color.Transparent)))
        drawPath(cizgi, r1.copy(alpha = 0.25f), style = Stroke(5.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
        drawPath(cizgi, Brush.horizontalGradient(listOf(r1, r2)), style = Stroke(2.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
        drawCircle(r2.copy(alpha = 0.35f), 5.dp.toPx(), son); drawCircle(r2, 2.5.dp.toPx(), son)
    }
}

private fun grafikYolu(n: List<Pair<Double, Double>>, w: Float, h: Float, pay: Double): Triple<Path, Path, Offset> {
    val t0 = n.first().first; val t1 = maxOf(n.last().first, t0 + 1)
    var lo = n.minOf { it.second }; var hi = n.maxOf { it.second }
    if (hi - lo < 1e-9) { lo -= 1; hi += 1 }
    val p = (hi - lo) * pay; lo -= p; hi += p
    fun x(t: Double) = ((t - t0) / (t1 - t0) * w).toFloat()
    fun y(d: Double) = (h - (d - lo) / (hi - lo) * h).toFloat()
    val cizgi = Path(); val alan = Path()
    n.forEachIndexed { i, (t, d) ->
        if (i == 0) { cizgi.moveTo(x(t), y(d)); alan.moveTo(x(t), h); alan.lineTo(x(t), y(d)) } else { cizgi.lineTo(x(t), y(d)); alan.lineTo(x(t), y(d)) }
    }
    alan.lineTo(x(n.last().first), h); alan.close()
    return Triple(cizgi, alan, Offset(x(n.last().first), y(n.last().second)))
}

/** Etkileşimli değer grafiği: dokun/sürükle → o andaki tarih ve değer. */
@Composable
fun EtkilesimliGrafik(n: List<Pair<Double, Double>>, r1: Color, r2: Color, modifier: Modifier, bicim: (Double) -> String = { v6Para(it) }) {
    var secili by remember(n) { mutableStateOf<Int?>(null) }
    Box(modifier) {
        Canvas(Modifier.fillMaxSize().pointerInput(n) {
            fun sec(x: Float) { if (n.size >= 2) secili = ((x / size.width) * (n.size - 1)).roundToInt().coerceIn(0, n.size - 1) }
            detectTapGestures(onPress = { sec(it.x); tryAwaitRelease() })
        }.pointerInput(n) {
            detectDragGestures(onDragEnd = { }, onDrag = { c, _ -> if (n.size >= 2) secili = ((c.position.x / size.width) * (n.size - 1)).roundToInt().coerceIn(0, n.size - 1) })
        }) {
            // ızgara
            for (i in 1..3) drawLine(Color(0x1AFFFFFF), Offset(0f, size.height * i / 4), Offset(size.width, size.height * i / 4), 1f,
                                     pathEffect = PathEffect.dashPathEffect(floatArrayOf(6f, 8f)))
            if (n.size < 2) return@Canvas
            val (cizgi, alan, son) = grafikYolu(n, size.width, size.height, 0.15)
            drawPath(alan, Brush.verticalGradient(listOf(r1.copy(alpha = 0.35f), r2.copy(alpha = 0.05f), Color.Transparent)))
            drawPath(cizgi, r2.copy(alpha = 0.22f), style = Stroke(9.dp.toPx() / 2, cap = StrokeCap.Round, join = StrokeJoin.Round))
            drawPath(cizgi, Brush.horizontalGradient(listOf(r1, r2)), style = Stroke(2.5.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
            val s = secili
            if (s == null) { drawCircle(r2.copy(alpha = 0.3f), 7.dp.toPx(), son); drawCircle(r2, 3.5.dp.toPx(), son) }
            else {
                val t0 = n.first().first; val t1 = maxOf(n.last().first, t0 + 1)
                val x = ((n[s].first - t0) / (t1 - t0) * size.width).toFloat()
                drawLine(Color(0x88FFFFFF), Offset(x, 0f), Offset(x, size.height), 1.5f)
                var lo = n.minOf { it.second }; var hi = n.maxOf { it.second }
                if (hi - lo < 1e-9) { lo -= 1; hi += 1 }
                val p = (hi - lo) * 0.15; lo -= p; hi += p
                val y = (size.height - (n[s].second - lo) / (hi - lo) * size.height).toFloat()
                drawCircle(Color.White, 5.dp.toPx(), Offset(x, y)); drawCircle(r1, 3.dp.toPx(), Offset(x, y))
            }
        }
        val s = secili
        if (s != null && s < n.size) {
            Column(Modifier.align(Alignment.TopStart).clip(RoundedCornerShape(10.dp)).background(Color(0xE6080F24))
                .border(1.dp, r1.copy(alpha = 0.6f), RoundedCornerShape(10.dp)).padding(horizontal = 9.dp, vertical = 5.dp)) {
                Text(v6Saat(n[s].first), color = Nx.Soluk, fontSize = 10.5.sp)
                Text(bicim(n[s].second), color = Nx.Metin, fontSize = 13.sp, fontWeight = FontWeight.Bold)
            }
        }
    }
}

/** Aralık seçici (1G 7G 30G 90G Tümü). */
@Composable
fun AralikSecici(secili: String, araliklar: List<String> = listOf("1G", "7G", "30G", "90G", "TUM"),
                 etiket: (String) -> String = { if (it == "TUM") "Tümü" else it }, sec: (String) -> Unit) {
    Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(Color(0x66080F24)).padding(3.dp), horizontalArrangement = Arrangement.spacedBy(3.dp)) {
        araliklar.forEach { a ->
            val s = a == secili
            Box(Modifier.weight(1f).heightIn(min = 36.dp).clip(RoundedCornerShape(11.dp))
                .background(if (s) Brush.horizontalGradient(listOf(Nx.Menekse, Nx.Mavi)) else Brush.horizontalGradient(listOf(Color.Transparent, Color.Transparent)))
                .tiklaZipla { sec(a) }, contentAlignment = Alignment.Center) {
                Text(etiket(a), color = if (s) Color.White else Nx.Soluk, fontSize = 12.5.sp, fontWeight = FontWeight.Bold)
            }
        }
    }
}

/** Halka (donut) grafik: dilimler arası boşluklu, gradyan; ortada içerik. Değerler yoksa gri halka. */
@Composable
fun HalkaGrafik(dilimler: List<Triple<Float, Color, Color>>, boyut: Dp, kalinlik: Dp = 16.dp, icerik: @Composable () -> Unit) {
    val a = remember { Animatable(0f) }
    LaunchedEffect(dilimler.size) { a.animateTo(1f, tween(if (Gorunum.sade) 0 else 900, easing = FastOutSlowInEasing)) }
    Box(Modifier.size(boyut), contentAlignment = Alignment.Center) {
        Canvas(Modifier.fillMaxSize()) {
            val k = kalinlik.toPx(); val ofs = Offset(k / 2, k / 2); val s = Size(size.width - k, size.height - k)
            drawArc(Color(0xFF1A2548), 0f, 360f, false, ofs, s, style = Stroke(k))
            val toplam = dilimler.sumOf { it.first.toDouble() }.toFloat()
            if (toplam <= 0f) return@Canvas
            var bas = -90f
            dilimler.forEach { (v, c1, c2) ->
                val sw = 360f * v / toplam * a.value
                drawArc(c1.copy(alpha = 0.25f), bas + 1.5f, (sw - 3f).coerceAtLeast(0.5f), false, Offset(ofs.x - k * 0.25f, ofs.y - k * 0.25f),
                        Size(s.width + k * 0.5f, s.height + k * 0.5f), style = Stroke(k * 1.5f, cap = StrokeCap.Butt))
                drawArc(Brush.sweepGradient(listOf(c1, c2, c1), center), bas + 1.5f, (sw - 3f).coerceAtLeast(0.5f), false, ofs, s, style = Stroke(k))
                bas += sw
            }
        }
        icerik()
    }
}

/** Yarım daire risk göstergesi (yeşil → sarı → turuncu → kırmızı). skor null ise "Veri yok". */
@Composable
fun RiskGostergesi(skor: Int?, seviye: String?, modifier: Modifier = Modifier) {
    val a = remember { Animatable(0f) }
    LaunchedEffect(skor) { a.animateTo((skor ?: 0) / 100f, tween(if (Gorunum.sade) 0 else 900, easing = FastOutSlowInEasing)) }
    val renk = seviyeRengi(seviye)
    Box(modifier.aspectRatio(1.7f), contentAlignment = Alignment.BottomCenter) {
        Canvas(Modifier.fillMaxSize()) {
            val k = size.width * 0.075f
            val r = min(size.width / 2 - k, size.height - k * 0.6f)
            val m = Offset(size.width / 2, size.height - k * 0.3f)
            val tl = Offset(m.x - r, m.y - r); val s = Size(2 * r, 2 * r)
            drawArc(Color(0xFF1A2548), 180f, 180f, false, tl, s, style = Stroke(k, cap = StrokeCap.Round))
            val renkler = Brush.sweepGradient(0f to Nx.Kirmizi, 0.5f to Nx.Nane, 0.62f to Nx.Nane, 0.75f to Nx.Kehribar, 0.87f to Nx.Turuncu, 1f to Nx.Kirmizi, center = m)
            if (skor != null) {
                drawArc(renkler, 180f, 180f * a.value, false, tl, s, style = Stroke(k, cap = StrokeCap.Round))
                val aci = PI * (1 + a.value)
                val uc = Offset(m.x + (r * cos(aci)).toFloat(), m.y + (r * sin(aci)).toFloat())
                drawCircle(Color.White, k * 0.42f, uc); drawCircle(renk, k * 0.25f, uc)
            }
        }
        Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.padding(bottom = 2.dp)) {
            Text(if (skor == null) "—" else "%$skor", color = Nx.Metin, fontSize = 26.sp, fontWeight = FontWeight.Black, fontFamily = Orbitron)
            Text("Genel Risk", color = Nx.Soluk, fontSize = 12.sp)
            Text(if (seviye == null) "(veri yok)" else "(${seviyeAdi(seviye)})", color = renk, fontSize = 12.5.sp, fontWeight = FontWeight.Bold)
        }
    }
}

fun seviyeRengi(s: String?): Color = when (s) { "dusuk" -> Nx.Nane; "orta" -> Nx.Kehribar; "yuksek" -> Nx.Turuncu; "kritik" -> Nx.Kirmizi; else -> Nx.Soluk }
fun seviyeAdi(s: String?): String = when (s) { "dusuk" -> "Düşük"; "orta" -> "Orta"; "yuksek" -> "Yüksek"; "kritik" -> "Kritik"; else -> "—" }

/** Dairesel ölçüm (CPU / RAM / Disk). Değer yoksa "Veri alınamadı". */
@Composable
fun DaireGosterge(etiket: String, deger: Double?, r1: Color, r2: Color, boyut: Dp = 84.dp) {
    val a = remember { Animatable(0f) }
    LaunchedEffect(deger) { a.animateTo(((deger ?: 0.0) / 100).toFloat().coerceIn(0f, 1f), tween(if (Gorunum.sade) 0 else 800)) }
    Box(Modifier.size(boyut), contentAlignment = Alignment.Center) {
        Canvas(Modifier.fillMaxSize()) {
            val k = size.width * 0.085f; val ofs = Offset(k / 2, k / 2); val s = Size(size.width - k, size.height - k)
            drawArc(Color(0xFF1A2548), 0f, 360f, false, ofs, s, style = Stroke(k))
            if (deger != null) {
                drawArc(r2.copy(alpha = 0.25f), -90f, 360f * a.value, false, ofs, s, style = Stroke(k * 2f, cap = StrokeCap.Round))
                drawArc(Brush.sweepGradient(listOf(r1, r2, r1), center), -90f, 360f * a.value, false, ofs, s, style = Stroke(k, cap = StrokeCap.Round))
            }
        }
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(etiket, color = Nx.Metin, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
            Text(if (deger == null) "Veri\nalınamadı" else "%" + deger.roundToInt(), color = if (deger == null) Nx.Soluk else Nx.Metin,
                 fontSize = if (deger == null) 9.sp else 17.sp, fontWeight = FontWeight.Bold, textAlign = TextAlign.Center, lineHeight = 11.sp)
        }
    }
}

/** Yazısız küçük ilerleme halkası. */
@Composable
fun KucukHalka(oran: Float, r1: Color, r2: Color, boyut: Dp = 30.dp) {
    Canvas(Modifier.size(boyut)) {
        val k = size.width * 0.14f; val ofs = Offset(k / 2, k / 2); val s = Size(size.width - k, size.height - k)
        drawArc(Color(0xFF1A2548), 0f, 360f, false, ofs, s, style = Stroke(k))
        drawArc(Brush.sweepGradient(listOf(r1, r2, r1), center), -90f, 360f * oran.coerceIn(0f, 1f), false, ofs, s, style = Stroke(k, cap = StrokeCap.Round))
    }
}

/** Neon ilerleme çubuğu. */
@Composable
fun NeonIlerleme(oran: Float, modifier: Modifier = Modifier, yukseklik: Dp = 10.dp) {
    Box(modifier.fillMaxWidth().height(yukseklik).clip(RoundedCornerShape(yukseklik)).background(Color(0xFF1A2548))) {
        Box(Modifier.fillMaxWidth(oran.coerceIn(0.02f, 1f)).fillMaxHeight().clip(RoundedCornerShape(yukseklik))
            .background(Brush.horizontalGradient(listOf(Nx.Gok, Nx.Mavi, Nx.Lila, Nx.Pembe))))
    }
}

// ---------------------------------------------------------------- grup logoları
/** Grup logosu: koyu daire içinde çizilmiş işaret (Solana üç şerit, Hyperliquid iki lob, BTC ₿, Scalping şimşek). */
@Composable
fun GrupLogosu(g: Grup, boyut: Dp = 40.dp) {
    Box(Modifier.size(boyut).parilti(g.r1, boyut / 2, 0.8f).clip(CircleShape)
        .background(if (g == Grup.BTC) Brush.linearGradient(listOf(g.r1, g.r2)) else Brush.linearGradient(listOf(Color(0xFF0B1025), Color(0xFF151B3A))))
        .border(1.5.dp, g.firca, CircleShape), contentAlignment = Alignment.Center) {
        when (g) {
            Grup.BTC -> Text("₿", color = Color.White, fontSize = (boyut.value * 0.55f).sp, fontWeight = FontWeight.Black)
            Grup.SOL -> Canvas(Modifier.size(boyut * 0.56f)) {
                val w = size.width; val h = size.height; val k = h * 0.2f; val egim = w * 0.18f
                listOf(0f, 0.4f, 0.8f).forEachIndexed { i, y0 ->
                    val y = h * y0
                    val p = Path().apply {
                        if (i == 1) { moveTo(0f, y); lineTo(w - egim, y); lineTo(w, y + k); lineTo(egim, y + k) }
                        else { moveTo(egim, y); lineTo(w, y); lineTo(w - egim, y + k); lineTo(0f, y + k) }
                        close()
                    }
                    drawPath(p, Brush.linearGradient(listOf(Color(0xFF00FFA3), Color(0xFFDC1FFF)), Offset(0f, h), Offset(w, 0f)))
                }
            }
            Grup.HL -> Canvas(Modifier.size(boyut * 0.6f)) {
                val w = size.width; val h = size.height
                val p = Path().apply {
                    moveTo(w * 0.5f, h * 0.5f)
                    cubicTo(w * 0.35f, h * 0.05f, -w * 0.08f, h * 0.2f, w * 0.06f, h * 0.5f)
                    cubicTo(-w * 0.08f, h * 0.8f, w * 0.35f, h * 0.95f, w * 0.5f, h * 0.5f)
                    cubicTo(w * 0.65f, h * 0.05f, w * 1.08f, h * 0.2f, w * 0.94f, h * 0.5f)
                    cubicTo(w * 1.08f, h * 0.8f, w * 0.65f, h * 0.95f, w * 0.5f, h * 0.5f)
                    close()
                }
                drawPath(p, Brush.linearGradient(listOf(Color(0xFF97FCE4), Color(0xFF10E3A0))))
            }
            Grup.SCALP -> Canvas(Modifier.size(boyut * 0.58f)) {
                val w = size.width; val h = size.height
                val p = Path().apply {
                    moveTo(w * 0.64f, 0f); lineTo(w * 0.14f, h * 0.58f); lineTo(w * 0.47f, h * 0.58f)
                    lineTo(w * 0.36f, h); lineTo(w * 0.88f, h * 0.40f); lineTo(w * 0.55f, h * 0.40f); close()
                }
                drawPath(p, Brush.linearGradient(listOf(Color(0xFFFF7AC6), Color(0xFF6EA8FF)), Offset(w * 0.2f, 0f), Offset(w * 0.8f, h)))
            }
        }
    }
}

// ---------------------------------------------------------------- ikonlar (çizgisel, 24 birimlik ızgara)
enum class Ik { EV, KATMAN, HEDEF, SUNUCU, KULLANICILAR, KOD, DISLI, ZIL, KISI, ROBOT, OKLAR, CUBUK, TAKVIM, CUZDAN, KALKAN, BEYIN, CIP,
    OYNAT, DURAKLAT, SIMSEK, NABIZ, RAPOR, LISTE, KILIT, UYARI, ONAY, ARTI, KALEM, DURBUN, PARA, TAC, CIKIS, GERI, SAG, YENILE }

@Composable
fun NxIkon(ik: Ik, renk: Color, boyut: Dp = 22.dp, modifier: Modifier = Modifier) {
    Canvas(modifier.size(boyut)) { ikonCiz(ik, renk) }
}

fun DrawScope.ikonCiz(ik: Ik, renk: Color) {
    val u = size.width / 24f
    val st = Stroke(1.8f * u, cap = StrokeCap.Round, join = StrokeJoin.Round)
    fun p(vararg n: Float): Path = Path().apply { moveTo(n[0] * u, n[1] * u); var i = 2; while (i < n.size) { lineTo(n[i] * u, n[i + 1] * u); i += 2 } }
    fun cizgi(vararg n: Float) = drawPath(p(*n), renk, style = st)
    fun kutu(x: Float, y: Float, w: Float, h: Float, r: Float = 2f) = drawRoundRect(renk, Offset(x * u, y * u), Size(w * u, h * u), CornerRadius(r * u), style = st)
    fun daire(x: Float, y: Float, r: Float, dolu: Boolean = false) = if (dolu) drawCircle(renk, r * u, Offset(x * u, y * u)) else drawCircle(renk, r * u, Offset(x * u, y * u), style = st)
    when (ik) {
        Ik.EV -> { cizgi(3f, 11f, 12f, 3.5f, 21f, 11f); cizgi(5.5f, 9.5f, 5.5f, 20f, 18.5f, 20f, 18.5f, 9.5f); kutu(10f, 14f, 4f, 6f, 1f) }
        Ik.KATMAN -> { cizgi(12f, 3f, 21f, 7.5f, 12f, 12f, 3f, 7.5f, 12f, 3f); cizgi(3f, 12f, 12f, 16.5f, 21f, 12f); cizgi(3f, 16.5f, 12f, 21f, 21f, 16.5f) }
        Ik.HEDEF -> { daire(12f, 12f, 8.5f); daire(12f, 12f, 4.5f); daire(12f, 12f, 1.3f, true); cizgi(14.5f, 9.5f, 19.5f, 4.5f) }
        Ik.SUNUCU -> { kutu(4f, 3.5f, 16f, 5f); kutu(4f, 9.5f, 16f, 5f); kutu(4f, 15.5f, 16f, 5f); daire(7f, 6f, 0.9f, true); daire(7f, 12f, 0.9f, true); daire(7f, 18f, 0.9f, true) }
        Ik.KULLANICILAR -> { daire(9f, 8f, 3.5f); cizgi(2.5f, 20f, 2.8f, 17f, 6f, 14.5f, 12f, 14.5f, 15.2f, 17f, 15.5f, 20f); daire(17f, 8.5f, 2.6f); cizgi(17.5f, 13.5f, 20f, 14.5f, 21.5f, 17f, 21.5f, 19f) }
        Ik.KOD -> { cizgi(8f, 7f, 3f, 12f, 8f, 17f); cizgi(16f, 7f, 21f, 12f, 16f, 17f); cizgi(13.5f, 4.5f, 10.5f, 19.5f) }
        Ik.DISLI -> {
            daire(12f, 12f, 3.2f)
            for (i in 0 until 8) { val a = i * PI / 4; drawLine(renk, Offset((12 + 6.2 * cos(a)).toFloat() * u, (12 + 6.2 * sin(a)).toFloat() * u),
                                                                Offset((12 + 9 * cos(a)).toFloat() * u, (12 + 9 * sin(a)).toFloat() * u), 2.6f * u, StrokeCap.Round) }
            daire(12f, 12f, 6.4f)
        }
        Ik.ZIL -> { cizgi(6f, 16.5f, 6f, 10.5f); drawArc(renk, 180f, 180f, false, Offset(6f * u, 4.5f * u), Size(12f * u, 12f * u), style = st); cizgi(18f, 10.5f, 18f, 16.5f, 19.5f, 18f, 4.5f, 18f, 6f, 16.5f); cizgi(10f, 20.5f, 14f, 20.5f) }
        Ik.KISI -> { daire(12f, 8f, 4f); cizgi(4f, 21f, 4.5f, 17.5f, 8f, 14.5f, 16f, 14.5f, 19.5f, 17.5f, 20f, 21f) }
        Ik.ROBOT -> { kutu(4.5f, 7.5f, 15f, 11f, 3.5f); daire(9f, 12.5f, 1.4f, true); daire(15f, 12.5f, 1.4f, true); cizgi(12f, 7.5f, 12f, 4.5f); daire(12f, 3.5f, 1f, true); cizgi(2.5f, 11f, 2.5f, 15f); cizgi(21.5f, 11f, 21.5f, 15f); cizgi(9.5f, 16f, 14.5f, 16f) }
        Ik.OKLAR -> { cizgi(4f, 8f, 19f, 8f); cizgi(15f, 4f, 19f, 8f, 15f, 12f); cizgi(20f, 16f, 5f, 16f); cizgi(9f, 12f, 5f, 16f, 9f, 20f) }
        Ik.CUBUK -> { cizgi(5f, 20f, 5f, 14f); cizgi(10f, 20f, 10f, 9f); cizgi(15f, 20f, 15f, 12f); cizgi(20f, 20f, 20f, 5f) }
        Ik.TAKVIM -> { kutu(3.5f, 5f, 17f, 15.5f); cizgi(3.5f, 10f, 20.5f, 10f); cizgi(8f, 3f, 8f, 7f); cizgi(16f, 3f, 16f, 7f) }
        Ik.CUZDAN -> { kutu(3f, 6f, 18f, 13.5f, 3f); cizgi(3f, 9.5f, 18f, 9.5f); kutu(14f, 11.5f, 7f, 4.5f, 1.5f); cizgi(5f, 6f, 15f, 3f, 17f, 6f) }
        Ik.KALKAN -> { cizgi(12f, 3f, 20f, 6f, 20f, 12f); drawPath(Path().apply { moveTo(20f * u, 12f * u); cubicTo(20f * u, 17f * u, 16f * u, 20f * u, 12f * u, 21.5f * u); cubicTo(8f * u, 20f * u, 4f * u, 17f * u, 4f * u, 12f * u) }, renk, style = st); cizgi(4f, 12f, 4f, 6f, 12f, 3f); cizgi(8.5f, 12f, 11f, 14.5f, 15.5f, 9.5f) }
        Ik.BEYIN -> {
            drawPath(Path().apply { moveTo(12f * u, 4f * u); cubicTo(7f * u, 2f * u, 3f * u, 6f * u, 4.5f * u, 10f * u); cubicTo(2f * u, 13f * u, 4f * u, 18f * u, 8f * u, 18f * u); cubicTo(9f * u, 21f * u, 12f * u, 21f * u, 12f * u, 19f * u) }, renk, style = st)
            drawPath(Path().apply { moveTo(12f * u, 4f * u); cubicTo(17f * u, 2f * u, 21f * u, 6f * u, 19.5f * u, 10f * u); cubicTo(22f * u, 13f * u, 20f * u, 18f * u, 16f * u, 18f * u); cubicTo(15f * u, 21f * u, 12f * u, 21f * u, 12f * u, 19f * u) }, renk, style = st)
            cizgi(12f, 4f, 12f, 19f); cizgi(8f, 9f, 10f, 11f); cizgi(16f, 9f, 14f, 11f); cizgi(8f, 14.5f, 10f, 13.5f); cizgi(16f, 14.5f, 14f, 13.5f)
        }
        Ik.CIP -> { kutu(6f, 6f, 12f, 12f); kutu(9f, 9f, 6f, 6f, 1f); for (x in listOf(9f, 12f, 15f)) { cizgi(x, 3f, x, 6f); cizgi(x, 18f, x, 21f); cizgi(3f, x, 6f, x); cizgi(18f, x, 21f, x) } }
        Ik.OYNAT -> drawPath(Path().apply { moveTo(7f * u, 4.5f * u); lineTo(19.5f * u, 12f * u); lineTo(7f * u, 19.5f * u); close() }, renk)
        Ik.DURAKLAT -> { drawRoundRect(renk, Offset(6f * u, 4.5f * u), Size(4f * u, 15f * u), CornerRadius(1.2f * u)); drawRoundRect(renk, Offset(14f * u, 4.5f * u), Size(4f * u, 15f * u), CornerRadius(1.2f * u)) }
        Ik.SIMSEK -> drawPath(Path().apply { moveTo(13.5f * u, 2.5f * u); lineTo(5f * u, 13.5f * u); lineTo(11.5f * u, 13.5f * u); lineTo(10.5f * u, 21.5f * u); lineTo(19f * u, 10.5f * u); lineTo(12.5f * u, 10.5f * u); close() }, renk)
        Ik.NABIZ -> cizgi(2.5f, 12f, 7f, 12f, 9.5f, 6f, 13.5f, 18.5f, 16f, 12f, 21.5f, 12f)
        Ik.RAPOR -> { kutu(5f, 3f, 14f, 18f); cizgi(8.5f, 8f, 15.5f, 8f); cizgi(8.5f, 12f, 15.5f, 12f); cizgi(8.5f, 16f, 12.5f, 16f) }
        Ik.LISTE -> { cizgi(9f, 6f, 20f, 6f); cizgi(9f, 12f, 20f, 12f); cizgi(9f, 18f, 20f, 18f); daire(4.5f, 6f, 1f, true); daire(4.5f, 12f, 1f, true); daire(4.5f, 18f, 1f, true) }
        Ik.KILIT -> { kutu(5f, 10.5f, 14f, 10f); drawArc(renk, 180f, 180f, false, Offset(8f * u, 4f * u), Size(8f * u, 10f * u), style = st); cizgi(8f, 9f, 8f, 10.5f); cizgi(16f, 9f, 16f, 10.5f) }
        Ik.UYARI -> { cizgi(12f, 3.5f, 21.5f, 20f, 2.5f, 20f, 12f, 3.5f); cizgi(12f, 9.5f, 12f, 14f); daire(12f, 17f, 0.9f, true) }
        Ik.ONAY -> { daire(12f, 12f, 9f); cizgi(7.5f, 12.5f, 10.5f, 15.5f, 16.5f, 9f) }
        Ik.ARTI -> { daire(12f, 12f, 9f); cizgi(12f, 7.5f, 12f, 16.5f); cizgi(7.5f, 12f, 16.5f, 12f) }
        Ik.KALEM -> { cizgi(4f, 20f, 4.5f, 16f, 15.5f, 5f, 19f, 8.5f, 8f, 19.5f, 4f, 20f); cizgi(13f, 7.5f, 16.5f, 11f) }
        Ik.DURBUN -> { daire(7f, 15.5f, 4.2f); daire(17f, 15.5f, 4.2f); cizgi(4f, 12.5f, 6f, 5f, 9.5f, 5f, 10f, 12f); cizgi(20f, 12.5f, 18f, 5f, 14.5f, 5f, 14f, 12f); cizgi(10.5f, 13f, 13.5f, 13f) }
        Ik.PARA -> { daire(12f, 12f, 9f); cizgi(15f, 8.5f, 10.5f, 8.5f, 9f, 10f, 10.5f, 11.8f, 13.5f, 12.2f, 15f, 14f, 13.5f, 15.5f, 9f, 15.5f); cizgi(12f, 6.5f, 12f, 17.5f) }
        Ik.TAC -> drawPath(Path().apply { moveTo(3f * u, 8f * u); lineTo(7.5f * u, 12f * u); lineTo(12f * u, 5f * u); lineTo(16.5f * u, 12f * u); lineTo(21f * u, 8f * u); lineTo(19f * u, 18f * u); lineTo(5f * u, 18f * u); close() }, renk)
        Ik.CIKIS -> { cizgi(14f, 4f, 5f, 4f, 5f, 20f, 14f, 20f); cizgi(10f, 12f, 21f, 12f); cizgi(17.5f, 8.5f, 21f, 12f, 17.5f, 15.5f) }
        Ik.GERI -> { cizgi(15f, 5f, 8f, 12f, 15f, 19f) }
        Ik.SAG -> { cizgi(9f, 5f, 16f, 12f, 9f, 19f) }
        Ik.YENILE -> { drawArc(renk, -60f, 290f, false, Offset(4f * u, 4f * u), Size(16f * u, 16f * u), style = st); cizgi(16f, 3.5f, 16.5f, 6.5f, 13.5f, 7.5f) }
    }
}

/** Seviye için küçük renkli metin. */
@Composable
fun SeviyeYazisi(seviye: String?, boy: TextUnit = 13.sp) {
    Text(seviyeAdi(seviye), color = seviyeRengi(seviye), fontSize = boy, fontWeight = FontWeight.Bold)
}

/** Etiket–değer satırı. */
@Composable
fun DegerSatiri(etiket: String, deger: String, renk: Color = Nx.Metin, ikon: Ik? = null) {
    Row(Modifier.fillMaxWidth().padding(vertical = 2.dp), verticalAlignment = Alignment.CenterVertically) {
        if (ikon != null) { NxIkon(ikon, Nx.Soluk, 16.dp); Spacer(Modifier.width(8.dp)) }
        Text(etiket, color = Nx.Soluk, fontSize = 13.sp, modifier = Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
        Text(deger, color = renk, fontSize = 13.5.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
    }
}

val V6_MONO: FontFamily = FontFamily.Monospace
