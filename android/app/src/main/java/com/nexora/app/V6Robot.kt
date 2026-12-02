package com.nexora.app

import androidx.compose.animation.core.*
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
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
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.unit.Dp
import kotlinx.coroutines.delay

/*
 * NEXORA AI 6.0 · özgün robot maskot (vektör, 02.12.2026). Beyaz–lila kask, koyu vizör, turkuaz parlayan gözler,
 * mor kulaklıklar, göğüste N rozeti; isteğe bağlı iki holografik analiz ekranı. Mikro animasyon: yavaş süzülme ve göz kırpma
 * (yalnızca çizim katmanı; "Animasyonları azalt" açıkken durağan). Ağır 3D çizim yoktur.
 */

@Composable
fun NexoraRobot(boyut: Dp, modifier: Modifier = Modifier, hologram: Boolean = false) {
    val sade = Gorunum.sade
    val suzul = if (sade) 0f else rememberInfiniteTransition(label = "robot").animateFloat(-1f, 1f,
        infiniteRepeatable(tween(2800, easing = FastOutSlowInEasing), RepeatMode.Reverse), label = "s").value
    var goz by remember { mutableFloatStateOf(1f) }
    LaunchedEffect(sade) {
        if (sade) return@LaunchedEffect
        while (true) {
            delay(3800)
            val a = Animatable(1f)
            a.animateTo(0.1f, tween(90)) { goz = value }
            a.animateTo(1f, tween(140)) { goz = value }
        }
    }
    Box(modifier.size(boyut)) {
        Canvas(Modifier.size(boyut).graphicsLayer { translationY = suzul * size.height * 0.02f }) {
            if (hologram) hologramlar(suzul)
            robotCiz(goz)
        }
    }
}

private fun DrawScope.hologramlar(t: Float) {
    val w = size.width; val h = size.height
    fun panel(x: Float, y: Float, pw: Float, ph: Float, aci: Float, renk: Color, cubuk: Boolean) {
        rotate(aci, Offset(x + pw / 2, y + ph / 2)) {
            drawRoundRect(Brush.linearGradient(listOf(renk.copy(alpha = 0.28f), renk.copy(alpha = 0.06f)), Offset(x, y), Offset(x + pw, y + ph)),
                          Offset(x, y), Size(pw, ph), CornerRadius(pw * 0.08f))
            drawRoundRect(renk.copy(alpha = 0.8f), Offset(x, y), Size(pw, ph), CornerRadius(pw * 0.08f), style = Stroke(w * 0.008f))
            if (cubuk) {
                for (i in 0 until 4) {
                    val bh = ph * (0.25f + 0.15f * i + 0.04f * t)
                    drawRect(renk.copy(alpha = 0.85f), Offset(x + pw * (0.15f + i * 0.19f), y + ph * 0.85f - bh), Size(pw * 0.11f, bh))
                }
            } else {
                val p = Path(); val n = 7
                for (i in 0 until n) {
                    val px = x + pw * (0.1f + 0.8f * i / (n - 1)); val py = y + ph * (0.75f - 0.5f * i / (n - 1) + if (i % 2 == 0) 0.08f else -0.04f)
                    if (i == 0) p.moveTo(px, py) else p.lineTo(px, py)
                }
                drawPath(p, renk, style = Stroke(w * 0.012f, cap = StrokeCap.Round))
            }
        }
    }
    panel(w * 0.0f, h * 0.28f, w * 0.26f, h * 0.2f, -12f, Color(0xFF00E5FF), true)
    panel(w * 0.74f, h * 0.24f, w * 0.26f, h * 0.2f, 12f, Color(0xFFE040FB), false)
}

private fun DrawScope.robotCiz(goz: Float) {
    val w = size.width; val h = size.height
    val cx = w / 2
    // gövde ve omuzlar
    val govde = Path().apply {
        moveTo(cx - w * 0.24f, h * 0.98f)
        cubicTo(cx - w * 0.26f, h * 0.80f, cx - w * 0.17f, h * 0.70f, cx, h * 0.70f)
        cubicTo(cx + w * 0.17f, h * 0.70f, cx + w * 0.26f, h * 0.80f, cx + w * 0.24f, h * 0.98f)
        close()
    }
    drawPath(govde, Brush.verticalGradient(listOf(Color(0xFFF4F2FF), Color(0xFFB9B2F0)), h * 0.70f, h))
    drawPath(govde, Color(0xFF8B7FE8).copy(alpha = 0.6f), style = Stroke(w * 0.008f))
    // göğüs rozeti
    val rm = Offset(cx, h * 0.85f); val rr = w * 0.07f
    drawCircle(Color(0xFF00E5FF).copy(alpha = 0.25f), rr * 1.5f, rm)
    drawCircle(Brush.linearGradient(listOf(Color(0xFF7C3AED), Color(0xFF2563EB)), Offset(rm.x - rr, rm.y - rr), Offset(rm.x + rr, rm.y + rr)), rr, rm)
    val n = Path().apply {
        moveTo(rm.x - rr * 0.45f, rm.y + rr * 0.45f); lineTo(rm.x - rr * 0.45f, rm.y - rr * 0.45f)
        lineTo(rm.x + rr * 0.45f, rm.y + rr * 0.45f); lineTo(rm.x + rr * 0.45f, rm.y - rr * 0.45f)
    }
    drawPath(n, Color.White, style = Stroke(w * 0.016f, cap = StrokeCap.Round))
    // boyun
    drawRoundRect(Color(0xFF6D63C9), Offset(cx - w * 0.07f, h * 0.62f), Size(w * 0.14f, h * 0.1f), CornerRadius(w * 0.03f))
    // anten
    drawLine(Color(0xFFC9C3FF), Offset(cx, h * 0.14f), Offset(cx, h * 0.06f), w * 0.018f, StrokeCap.Round)
    drawCircle(Color(0xFFE040FB).copy(alpha = 0.35f), w * 0.045f, Offset(cx, h * 0.05f))
    drawCircle(Color(0xFFE040FB), w * 0.025f, Offset(cx, h * 0.05f))
    // kulaklıklar
    for (yon in listOf(-1f, 1f)) {
        val km = Offset(cx + yon * w * 0.3f, h * 0.38f)
        drawCircle(Brush.linearGradient(listOf(Color(0xFFA855F7), Color(0xFF5B21B6)), Offset(km.x - w * 0.08f, km.y - w * 0.08f), Offset(km.x + w * 0.08f, km.y + w * 0.08f)), w * 0.075f, km)
        drawCircle(Color(0xFF00E5FF), w * 0.075f, km, style = Stroke(w * 0.012f))
        drawCircle(Color(0xFF00E5FF).copy(alpha = 0.6f), w * 0.025f, km)
    }
    // kask
    val kTl = Offset(cx - w * 0.29f, h * 0.13f); val kS = Size(w * 0.58f, h * 0.52f)
    drawRoundRect(Brush.verticalGradient(listOf(Color(0xFFFFFFFF), Color(0xFFD9D4FF), Color(0xFFB0A6F2)), kTl.y, kTl.y + kS.height),
                  kTl, kS, CornerRadius(w * 0.2f))
    drawRoundRect(Color(0xFF8B7FE8).copy(alpha = 0.5f), kTl, kS, CornerRadius(w * 0.2f), style = Stroke(w * 0.008f))
    // vizör
    val vTl = Offset(cx - w * 0.23f, h * 0.24f); val vS = Size(w * 0.46f, h * 0.3f)
    drawRoundRect(Brush.verticalGradient(listOf(Color(0xFF1B1450), Color(0xFF070A1E)), vTl.y, vTl.y + vS.height), vTl, vS, CornerRadius(w * 0.13f))
    drawRoundRect(Color(0xFF00E5FF).copy(alpha = 0.35f), vTl, vS, CornerRadius(w * 0.13f), style = Stroke(w * 0.01f))
    // parlama
    drawRoundRect(Color.White.copy(alpha = 0.12f), Offset(vTl.x + w * 0.04f, vTl.y + h * 0.025f), Size(vS.width * 0.45f, h * 0.035f), CornerRadius(w * 0.02f))
    // gözler
    for (yon in listOf(-1f, 1f)) {
        val gm = Offset(cx + yon * w * 0.095f, h * 0.39f)
        val gw = w * 0.085f; val gh = h * 0.1f * goz.coerceIn(0.1f, 1f)
        drawCircle(Color(0xFF00E5FF).copy(alpha = 0.22f), w * 0.09f, gm)
        drawRoundRect(Color(0xFF00E5FF), Offset(gm.x - gw / 2, gm.y - gh / 2), Size(gw, gh), CornerRadius(gw / 2))
        drawRoundRect(Color.White.copy(alpha = 0.85f), Offset(gm.x - gw * 0.2f, gm.y - gh * 0.35f), Size(gw * 0.25f, gh * 0.3f), CornerRadius(gw * 0.12f))
    }
    // ağız (küçük gülümseme çizgisi)
    drawArc(Color(0xFF00E5FF).copy(alpha = 0.8f), 20f, 140f, false, Offset(cx - w * 0.05f, h * 0.43f), Size(w * 0.1f, h * 0.06f),
            style = Stroke(w * 0.012f, cap = StrokeCap.Round))
}
