package com.nexora.app

import androidx.compose.animation.core.*
import androidx.compose.foundation.LocalIndication
import androidx.compose.foundation.background
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.composed
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.TileMode
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.unit.Dp
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** NEXORA AI 6.0 teması (02.12.2026, sahip onaylı tasarım): derin lacivert zemin, cam kartlar, mor–mavi–turkuaz neon.
 *  Eski adlar korunur (tüm ekranlar aynı paleti kullanır): Nane = pozitif yeşil, Gok = neon turkuaz, Lila = neon mor,
 *  Kehribar = altın, Kirmizi = negatif. Grup kimlikleri: Solana mor+turkuaz, Hyperliquid zümrüt+turkuaz, BTC altın+turuncu. */
object Nx {
    val Zemin = Color(0xFF05060F)         // ana arka plan (7.0 Aurora)
    val Arka2 = Color(0xFF080F24)         // ikincil arka plan
    val Yuzey = Color(0xFF10182F)         // kart
    val Yuzey2 = Color(0xFF16213F)        // kart içi yükseltilmiş alan, çip
    val Cizgi = Color(0xFF223056)
    val Nane = Color(0xFF00F58A)          // pozitif değer, "çalışıyor"
    val Gok = Color(0xFF00E5FF)           // neon turkuaz
    val Lila = Color(0xFFA855F7)          // neon mor
    val Menekse = Color(0xFF7C3AED)       // elektrik moru
    val Kehribar = Color(0xFFFFB800)      // altın sarısı
    val Turuncu = Color(0xFFFF8A00)       // yönetici modu, BTC ikinci rengi
    val Mor = Lila
    val MorKoyu = Menekse
    val MorAcik = Color(0xFFC084FC)
    val Pembe = Color(0xFFE040FB)         // neon pembe
    val Camgobegi = Gok
    val Mavi = Color(0xFF2563EB)          // elektrik mavisi
    val Zumrut = Color(0xFF10E3A0)        // Hyperliquid zümrüt yeşili
    val Yesil = Nane
    val Limon = Color(0xFFA7FFD9)
    val Kirmizi = Color(0xFFFF4567)       // negatif değer
    val Sari = Kehribar
    val Metin = Color(0xFFF5F7FF)
    val Soluk = Color(0xFFA0ACC5)
    val UstMetin = Color(0xFF00210F)      // neon yeşil zemin üstündeki koyu yazı
    val Kahraman = Color(0xFF10182F)
    val SeciliZemin = Color(0xFF1D1F52)
    val AiRenkler = listOf(Gok, Mavi, Lila, Pembe)
    val Kenar = Brush.linearGradient(listOf(Color(0xFF2B3A6E), Color(0xFF1A2448)))
    val KenarParlak = Brush.linearGradient(AiRenkler)
    val KenarYesil = Brush.linearGradient(listOf(Color(0xFF0E7A55), Color(0xFF0A5A40)))
    val DolguMor = Brush.linearGradient(listOf(Color(0xFF141E3C), Color(0xFF0C1329)))
}

val NxRenkler = darkColorScheme(
    primary = Nx.Mor, secondary = Nx.Camgobegi, tertiary = Nx.Pembe,
    background = Nx.Zemin, surface = Nx.Yuzey, surfaceVariant = Nx.Yuzey2,
    onPrimary = Nx.UstMetin, onSecondary = Nx.UstMetin, onBackground = Nx.Metin, onSurface = Nx.Metin,
    onSurfaceVariant = Nx.Soluk, error = Nx.Kirmizi, outline = Nx.Cizgi,
)

/** 7.0 Aurora tipografisi: tüm metinler varsayılan olarak Inter (MaterialTheme üzerinden). */
val NxYazi: Typography = Typography().let { t ->
    fun TextStyleDegis(x: androidx.compose.ui.text.TextStyle) = x.copy(fontFamily = Inter)
    Typography(displayLarge = TextStyleDegis(t.displayLarge), displayMedium = TextStyleDegis(t.displayMedium), displaySmall = TextStyleDegis(t.displaySmall),
               headlineLarge = TextStyleDegis(t.headlineLarge), headlineMedium = TextStyleDegis(t.headlineMedium), headlineSmall = TextStyleDegis(t.headlineSmall),
               titleLarge = TextStyleDegis(t.titleLarge), titleMedium = TextStyleDegis(t.titleMedium), titleSmall = TextStyleDegis(t.titleSmall),
               bodyLarge = TextStyleDegis(t.bodyLarge), bodyMedium = TextStyleDegis(t.bodyMedium), bodySmall = TextStyleDegis(t.bodySmall),
               labelLarge = TextStyleDegis(t.labelLarge), labelMedium = TextStyleDegis(t.labelMedium), labelSmall = TextStyleDegis(t.labelSmall))
}

fun kisa(a: String): String = if (a.length > 10) a.take(4) + "…" + a.takeLast(4) else a
fun saat(ts: Double): String = SimpleDateFormat("HH:mm:ss", Locale.getDefault()).format(Date((ts * 1000).toLong()))
fun gunAy(ts: Double): String = SimpleDateFormat("d MMM", Locale("tr")).format(Date((ts * 1000).toLong()))
fun usd(x: Double): String = String.format(Locale.US, "%.2f", x)
fun isaretli(x: Double): String = (if (x >= 0) "+" else "") + usd(x)
fun yuzde(x: Double, ondalik: Int = 1): String = "%" + String.format(Locale.US, "%.${ondalik}f", x)
fun kzRenk(x: Double): Color = if (x > 0.004) Nx.Yesil else if (x < -0.004) Nx.Kirmizi else Nx.Soluk

/** Kart ilk göründüğünde yumuşakça yükselerek belirir (yalnızca çizim katmanı: yeniden düzen hesaplanmaz). */
fun Modifier.belir(): Modifier = composed {
    val a = remember { Animatable(0f) }
    LaunchedEffect(Unit) { a.animateTo(1f, tween(420, easing = FastOutSlowInEasing)) }
    graphicsLayer { alpha = a.value; translationY = (1f - a.value) * 36f; val s = 0.97f + 0.03f * a.value; scaleX = s; scaleY = s }
}

/** Basınca hafifçe küçülen, bırakınca yaylanan tıklama. */
fun Modifier.tiklaZipla(etkin: Boolean = true, tikla: () -> Unit): Modifier = composed {
    val kaynak = remember { MutableInteractionSource() }
    val basili by kaynak.collectIsPressedAsState()
    val o by animateFloatAsState(if (basili) 0.93f else 1f, spring(dampingRatio = 0.45f, stiffness = 500f), label = "zipla")
    graphicsLayer { scaleX = o; scaleY = o }.clickable(kaynak, LocalIndication.current, enabled = etkin, onClick = tikla)
}

/** Yapay zekâ kenarı: nane→gök→lila→pembe geçişi kenar boyunca sürekli akar (yalnızca çizim aşamasında canlanır). */
fun Modifier.aiKenar(kose: Dp, kalinlik: Dp = 1.5.dp): Modifier = composed {
    val t = rememberInfiniteTransition(label = "aiKenar").animateFloat(0f, 1f, infiniteRepeatable(tween(5000, easing = LinearEasing)), label = "k")
    drawWithContent {
        drawContent()
        val k = t.value * size.width * 2f
        val f = Brush.linearGradient(Nx.AiRenkler + Nx.AiRenkler.first(), Offset(k, 0f), Offset(k + size.width, size.height), TileMode.Repeated)
        val w = kalinlik.toPx()
        drawRoundRect(f, Offset(w / 2, w / 2), Size(size.width - w, size.height - w), CornerRadius(kose.toPx()), style = Stroke(w))
    }
}

/** Neon kenarlı kart. Parlak (yapay zekâ) kenar verilirse kenar akar. */
@Composable
fun NeonKart(modifier: Modifier = Modifier, kenar: Brush = Nx.Kenar, dolgu: Brush? = null, icerik: @Composable ColumnScope.() -> Unit) {
    val sekil = RoundedCornerShape(24.dp)
    val parlak = kenar === Nx.KenarParlak
    Column(
        modifier
            .belir()
            .clip(sekil)
            .background(dolgu ?: Brush.linearGradient(listOf(Nx.Yuzey, Nx.Yuzey)))
            .then(if (parlak) Modifier.aiKenar(24.dp) else Modifier.border(1.dp, kenar, sekil))
            .padding(18.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
        content = icerik,
    )
}

/** Sade kart (ince kenar). */
@Composable
fun Kart(modifier: Modifier = Modifier, icerik: @Composable ColumnScope.() -> Unit) {
    val sekil = RoundedCornerShape(20.dp)
    Column(
        modifier.belir().clip(sekil).background(Nx.Yuzey.copy(alpha = 0.92f)).border(1.dp, Nx.Cizgi, sekil).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
        content = icerik,
    )
}

@Composable
fun Etiket(metin: String, renk: Color) {
    Box(
        Modifier.clip(RoundedCornerShape(50)).background(renk.copy(alpha = 0.14f))
            .padding(horizontal = 10.dp, vertical = 4.dp)
    ) { Text(metin, color = renk, fontSize = 12.sp, fontWeight = FontWeight.Medium) }
}

fun kararRengi(karar: String): Color = when {
    karar.startsWith("KOPYALANDI") || karar == "kopyalanabilir" || karar == "aktif" || karar == "ileri" -> Nx.Yesil
    karar.startsWith("REDDED") || karar == "zararda" || karar == "bot" || karar == "bot şüphesi" -> Nx.Kirmizi
    karar == "karantina" || karar == "zayıf" || karar == "devam" -> Nx.Sari
    else -> Nx.Soluk
}

@Composable
fun Baslik(metin: String, alt: String? = null) {
    Column {
        Text(metin, color = Nx.Metin, fontSize = 20.sp, fontWeight = FontWeight.SemiBold)
        if (alt != null) Text(alt, color = Nx.Soluk, fontSize = 13.sp)
    }
}

@Composable
fun Satir(sol: String, sag: String, sagRenk: Color = Nx.Metin) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
        Text(sol, color = Nx.Soluk, fontSize = 14.sp, modifier = Modifier.weight(1f))
        Text(sag, color = sagRenk, fontSize = 14.sp, fontWeight = FontWeight.Medium)
    }
}

/** Birincil düğme: menekşe, beyaz yazı. */
@Composable
fun NxButonRenk() = ButtonDefaults.buttonColors(containerColor = Nx.Menekse, contentColor = Color.White)

@Composable
fun NxYesilButon() = ButtonDefaults.buttonColors(containerColor = Nx.Nane, contentColor = Nx.UstMetin)

@Composable
fun NxGriButon() = ButtonDefaults.buttonColors(containerColor = Nx.Yuzey2, contentColor = Nx.Metin)

@Composable
fun Nokta(renk: Color) { Box(Modifier.size(8.dp).clip(CircleShape).background(renk)) }
