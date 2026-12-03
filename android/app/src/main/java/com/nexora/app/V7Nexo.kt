package com.nexora.app

import androidx.compose.animation.core.*
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.unit.Dp
import kotlinx.coroutines.delay
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.sin

/*
 * Nexo 2.0 (7.0 · 03.12.2026, sahip onaylı). Özgün çizim: mor–lacivert cam kask, turkuaz→mor→pembe kenar ışığı, nokta-matris LED
 * gözler (ifade gözlerle anlatılır), iki yanda sinyal yayları, yörünge halkası ve üzerinde dönen ışık, havada süzülme gölgesi.
 * Mikro animasyon: süzülme, göz kırpma, yörünge ışığı, sinyal nabzı. "Animasyonları azalt" açıkken durağan. Tamamen vektör.
 */

enum class NexoHal(val desen: List<String>, val renk: Color, val agiz: Int) {
    NORMAL(listOf(".###.", "#####", "#####", "#####", ".###."), Color(0xFF3DF2FF), 1),
    MUTLU(listOf(".....", "..#..", ".#.#.", "#...#", "....."), Color(0xFF3DF2FF), 2),
    ODAK(listOf(".....", ".....", "#####", "#####", "....."), Color(0xFF3DF2FF), 0),
    DUSUN(listOf(".....", "...##", "..#..", ".#...", "....."), Color(0xFF3DF2FF), 0),
    KAZANC(listOf("..#..", ".###.", "#####", ".###.", ".#.#."), Color(0xFF00F58A), 2),
    DIKKAT(listOf("..#..", "..#..", "..#..", ".....", "..#.."), Color(0xFFFFB800), 0),
    UYKU(listOf(".....", ".....", "#...#", ".###.", "....."), Color(0xFF6B7AA8), 0),
}

/** Verinin durumuna göre Nexo'nun ifadesi (sunucunun kural tabanlı yorumu + bağlantı + acil durdurma). */
fun nexoHali(v: Veri): NexoHal {
    val yas = if (v.guncelleme > 0) System.currentTimeMillis() / 1000.0 - v.guncelleme else 0.0
    if (v.acilDurdurma) return NexoHal.UYKU
    if (!v.bagli && v.guncelleme > 0 && yas > 45) return NexoHal.DIKKAT
    val k = v.komuta
    val kz = k?.optJSONObject("bugun")?.optDouble("kz", 0.0) ?: 0.0
    return when (k?.optJSONObject("nexo")?.str("ifade")) {
        "ENDISE" -> NexoHal.DIKKAT
        "UYKU" -> NexoHal.UYKU
        "SEVINC" -> if (kz > 2.0) NexoHal.KAZANC else NexoHal.MUTLU
        else -> NexoHal.NORMAL
    }
}

@Composable
fun Nexo2(boyut: Dp, hal: NexoHal = NexoHal.NORMAL, modifier: Modifier = Modifier, halka: Boolean = true, golge: Boolean = true) {
    val sade = Gorunum.sade
    val t: State<Float> = if (sade) remember { mutableFloatStateOf(0.25f) }
        else rememberInfiniteTransition(label = "nexo").animateFloat(0f, 1f, infiniteRepeatable(tween(6000, easing = LinearEasing)), label = "t")
    var goz by remember { mutableFloatStateOf(1f) }
    LaunchedEffect(sade) {
        if (sade) return@LaunchedEffect
        while (true) {
            delay(3600)
            val a = Animatable(1f)
            a.animateTo(0.08f, tween(90)) { goz = value }
            a.animateTo(1f, tween(150)) { goz = value }
        }
    }
    Canvas(modifier.size(boyut)) { nexoCiz(hal, t.value, goz, halka, golge) }
}

private val KENAR = listOf(Color(0xFF7CF7FF), Color(0xFFA855F7), Color(0xFFFF5BD8))
private val YORUNGE = listOf(Color(0xFF3DF2FF), Color(0xFFA855F7), Color(0xFFFF5BD8))

fun DrawScope.nexoCiz(hal: NexoHal, t: Float, goz: Float, halka: Boolean, golge: Boolean) {
    val u = size.width / 200f
    fun o(x: Float, y: Float) = Offset(x * u, y * u)
    val faz = t * 2f * Math.PI.toFloat()
    val suzul = sin(faz * 2f) * 3.5f                                    // ±3.5 birim süzülme
    if (golge) {
        val g = 1f - 0.12f * (suzul / 3.5f)
        drawOval(Brush.radialGradient(listOf(Color(0x8C7C3AED), Color(0x007C3AED)), o(100f, 186f), 52f * u * g),
                 o(100f - 52f * g, 177f), Size(104f * g * u, 18f * u))
    }
    translate(top = suzul * u) {
        val m = o(100f, 89f); val rx = 86f * u; val ry = 24f * u
        val isik = faz * 1.5f
        fun yorungeNoktasi(a: Float): Offset {                       // -10° döndürülmüş elips üzerinde nokta
            val x = rx * cos(a); val y = ry * sin(a); val r = Math.toRadians(-10.0)
            return Offset(m.x + (x * cos(r) - y * sin(r)).toFloat(), m.y + (x * sin(r) + y * cos(r)).toFloat())
        }
        if (halka) rotate(-10f, m) {
            drawArc(Brush.horizontalGradient(YORUNGE, m.x - rx, m.x + rx), 180f, 180f, false, Offset(m.x - rx, m.y - ry), Size(2 * rx, 2 * ry),
                    alpha = 0.55f, style = Stroke(2.2f * u))
        }
        if (halka && sin(isik) < 0) drawCircle(Color(0xFFFF5BD8).copy(alpha = 0.6f), 4f * u, yorungeNoktasi(isik))
        // sinyal yayları
        val nabiz = 0.55f + 0.45f * ((sin(faz * 4f) + 1f) / 2f)
        for (yon in listOf(-1f, 1f)) {
            fun yay(x0: Float, x1: Float, yari: Float, a: Float) {
                val p = Path().apply { moveTo((100f + yon * x0) * u, (100f - yari) * u)
                    quadraticBezierTo((100f + yon * x1) * u, 100f * u, (100f + yon * x0) * u, (100f + yari) * u) }
                drawPath(p, Color(0xFF3DF2FF).copy(alpha = a), style = Stroke(3f * u, cap = StrokeCap.Round))
            }
            yay(70f, 78f, 14f, 0.85f * nabiz); yay(80f, 91f, 20f, 0.5f * nabiz)
        }
        // anten
        drawLine(Brush.verticalGradient(KENAR, 24f * u, 40f * u), o(100f, 40f), o(100f, 24f), 3f * u, StrokeCap.Round)
        drawCircle(Brush.radialGradient(listOf(Color(0x66FF5BD8), Color(0x00FF5BD8)), o(100f, 20f), 13f * u), 13f * u, o(100f, 20f))
        drawCircle(Color(0xFFFF5BD8), 5.5f * u, o(100f, 20f)); drawCircle(Color.White.copy(alpha = 0.8f), 1.8f * u, o(98f, 18f))
        // kask
        val kTl = o(38f, 40f); val kS = Size(124f * u, 116f * u); val kr = CornerRadius(50f * u)
        drawRoundRect(Brush.linearGradient(0f to Color(0xFF4A35B5), 0.55f to Color(0xFF20236A), 1f to Color(0xFF0D1238), start = kTl,
                                           end = Offset(kTl.x + kS.width, kTl.y + kS.height)), kTl, kS, kr)
        drawRoundRect(Brush.linearGradient(KENAR, kTl, Offset(kTl.x + kS.width, kTl.y + kS.height)), kTl, kS, kr, style = Stroke(3f * u))
        val parlama = Path().apply { moveTo(62f * u, 52f * u); quadraticBezierTo(100f * u, 40f * u, 140f * u, 54f * u)
            quadraticBezierTo(112f * u, 50f * u, 70f * u, 62f * u); close() }
        drawPath(parlama, Color.White.copy(alpha = 0.22f))
        // vizör
        val vTl = o(50f, 66f); val vS = Size(100f * u, 70f * u); val vr = CornerRadius(30f * u)
        drawRoundRect(Brush.radialGradient(listOf(Color(0xFF0B1440), Color(0xFF03050F)), o(100f, 90f), 70f * u), vTl, vS, vr)
        drawRoundRect(Color(0x593DF2FF), vTl, vS, vr, style = Stroke(1.5f * u))
        // gözler (nokta matris); göz kırpma satırları ortaya toplar
        for (cx in listOf(78f, 122f)) for ((r, satir) in hal.desen.withIndex()) for ((c, ch) in satir.withIndex()) {
            val dy = (r - 2) * 6.2f * goz
            val nokta = o(cx + (c - 2) * 6.2f, 96f + dy)
            if (ch == '#' && (goz > 0.4f || r == 2)) {
                drawCircle(hal.renk.copy(alpha = 0.35f), 4.4f * u, nokta); drawCircle(hal.renk, 2.6f * u, nokta)
            } else if (goz > 0.4f) drawCircle(Color(0xFF13204A), 2.2f * u, nokta)
        }
        when (hal.agiz) {
            1 -> for (i in listOf(-0.5f, 0.5f)) drawCircle(hal.renk.copy(alpha = 0.6f), 1.8f * u, o(100f + i * 6.2f, 122f))
            2 -> for (i in listOf(-1.5f, -0.5f, 0.5f, 1.5f)) drawCircle(hal.renk.copy(alpha = 0.9f), 2f * u, o(100f + i * 6.2f, if (abs(i) > 1f) 119f else 122f))
        }
        drawCircle(Color(0x80FF5BD8), 3.2f * u, o(62f, 118f)); drawCircle(Color(0x80FF5BD8), 3.2f * u, o(138f, 118f))
        // yörünge ön yarısı ve ışık
        if (halka) {
            rotate(-10f, m) {
                drawArc(Brush.horizontalGradient(YORUNGE, m.x - rx, m.x + rx), 0f, 180f, false, Offset(m.x - rx, m.y - ry), Size(2 * rx, 2 * ry),
                        alpha = 0.95f, style = Stroke(2.6f * u))
            }
            if (sin(isik) >= 0) {
                val p = yorungeNoktasi(isik)
                drawCircle(Color(0x66FF5BD8), 8f * u, p); drawCircle(Color(0xFFFF5BD8), 5f * u, p)
            }
        }
    }
}
